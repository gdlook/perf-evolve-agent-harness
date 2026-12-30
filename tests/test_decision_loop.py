import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import jsonschema

from framework.orchestrator import Orchestrator
from framework.workflow.copilot import Copilot
from framework.workflow.decisions import OfflineRuntime


MODULES = Path(__file__).resolve().parents[1] / "modules"


class ScriptedRuntime(OfflineRuntime):
    def __init__(self, **responses):
        self.responses = responses
        self.calls = []

    def invoke(self, role, context):
        self.calls.append((role, context))
        if self.responses.get(role):
            return self.responses[role].pop(0)
        return super().invoke(role, context)


class LoopTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, PYTHONPATH=str(MODULES.parent))
        env.start()
        self.addCleanup(env.stop)
        self.module = shutil.copytree(MODULES / "demo-service", self.root / "demo")
        self.run_dir = self.root / "run"

    def runner(self, runtime=None):
        return Orchestrator(str(self.module), str(self.run_dir), dry_run=True, runtime=runtime)

    def read(self, name):
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))

    def test_model_changes_actual_workload_and_result(self):
        patches = []
        for strategy, parameter, calls in (("cache", 64, 32), ("batch", 128, 128)):
            self.run_dir = self.root / strategy
            runtime = ScriptedRuntime(
                diagnoser=[{"mechanism": strategy}],
                planner=[{"candidate": strategy}],
                executor=[{"candidate": strategy, "parameter": parameter}],
            )
            self.assertEqual(self.runner(runtime).run()["status"], "completed")
            self.assertEqual(self.read("diagnosis.json")["mechanism"], strategy)
            self.assertEqual(self.read("plan.json")["candidate"], strategy)
            self.assertEqual(self.read("bench.json")["current"]["fetches"], calls)
            self.assertEqual(self.read("bench.json")["baseline"]["fetches"], 512)
            self.assertEqual(self.read("func.json")["failed"], [])
            self.assertEqual([r for r, _ in runtime.calls],
                             ["diagnoser", "planner", "executor", "verifier", "reviewer"])
            self.assertIn("verify_func", runtime.calls[-2][1]["evidence"])
            self.assertIn("gate_and_decide", runtime.calls[-1][1]["evidence"])
            patches.append((self.run_dir / "diff.patch").read_text())
        self.assertNotEqual(*patches)

    def test_replan_uses_measured_feedback(self):
        runtime = ScriptedRuntime(executor=[{"candidate": "cache", "parameter": 16}])
        self.assertEqual(self.runner(runtime).run()["status"], "completed")
        plans = [ctx for role, ctx in runtime.calls if role == "planner"]
        self.assertEqual(plans[1]["observations"]["profile_keys"]["unique"], 32)
        previous = plans[-1]["feedback"][0]["previous"]
        self.assertEqual(previous["bench"]["current"]["fetches"], 512)
        self.assertEqual(previous["gate_and_decide"]["decision"], "CONTINUE")
        self.assertEqual(self.read("plan.json")["candidate"], "batch")
        self.assertEqual(self.read("verdict.json")["decision"], "PASS")

    def test_verifier_replans_reviewer_rejects(self):
        runtime = ScriptedRuntime(verifier=[{"decision": "replan", "reason": "try another"}],
                                  reviewer=[{"decision": "reject", "reason": "missing evidence"}])
        result = self.runner(runtime).run()
        self.assertEqual(result["reason"], "REVIEW_REJECTED")
        self.assertEqual(self.read("state.json")["feedback"][0]["step"], "verify")
        self.assertFalse((self.run_dir / "digest.json").exists())
        self.assertEqual(self.runner().run()["status"], "blocked_human")

    def test_replan_budget_persists(self):
        runtime = ScriptedRuntime(verifier=[{"decision": "replan", "reason": "retry"}] * 3)
        self.assertEqual(self.runner(runtime).run()["reason"], "REPLAN_LIMIT")
        self.assertEqual(len(self.read("state.json")["feedback"]), 2)
        self.assertEqual(self.runner().run()["reason"], "REPLAN_LIMIT")
        self.assertFalse((self.run_dir / "bench.json").exists())

    def test_repeated_inspect_is_not_executed(self):
        runtime = ScriptedRuntime(planner=[{"action": "inspect", "tool": "profile_keys"}] * 2)
        with self.assertRaises(jsonschema.ValidationError):
            self.runner(runtime).run()
        self.assertEqual(self.read("state.json")["status"], "failed")
        self.assertFalse((self.run_dir / "plan.json").exists())

    def test_executor_cannot_swap_candidate(self):
        runtime = ScriptedRuntime(executor=[{"candidate": "batch", "parameter": 128}])
        with self.assertRaises(jsonschema.ValidationError):
            self.runner(runtime).run()
        self.assertFalse((self.run_dir / "implement.json").exists())

    def test_plugin_cannot_silently_replace_plan(self):
        runner = self.runner()
        runner.module.commands["plan"]["command"] = [
            "python3", "-c", "from scripts.common import write_json; "
            "write_json('plan.json', {'candidate':'hardcoded'})"
        ]
        with self.assertRaisesRegex(ValueError, "did not honor"):
            runner.run()
        self.assertNotIn("plan", self.read("state.json")["steps_done"])
        self.assertFalse((self.run_dir / "implement.json").exists())

    def test_approval_resumes_uncommitted_step_with_note(self):
        runtime = ScriptedRuntime(planner=[{"action": "ask_human", "reason": "confirm choice"}])
        self.assertEqual(self.runner(runtime).run()["reason"], "NEED_HUMAN")
        runner = self.runner(runtime)
        self.assertNotIn("plan", runner.state.data["steps_done"])
        Copilot(runner.state).resume("approve", note="approved")
        self.assertEqual(runner.run(stop_after="plan")["status"], "paused")
        self.assertEqual(runtime.calls[-1][1]["approval"]["note"], "approved")

    def test_reject_and_terminate_are_terminal(self):
        for decision, status in (("reject", "rejected"), ("terminate", "terminated")):
            self.run_dir = self.root / status
            runner = self.runner()
            co = Copilot(runner.state)
            co.hang("NEED_HUMAN", "plan")
            co.resume(decision)
            self.assertEqual(self.runner().run()["status"], status)
            with self.assertRaises(ValueError):
                co.resume("approve")

    def test_failed_gate_nonzero_exit_cannot_be_skipped(self):
        runner = self.runner()
        runner.module.commands["gate_and_decide"]["command"] = [
            "python3", "-c", "from scripts.common import write_json; "
            "write_json('verdict.json', {'decision':'ROLLBACK','ok':False}); raise SystemExit(2)"
        ]
        self.assertEqual(runner.run()["reason"], "GATE_FAIL")
        again = self.runner()
        self.assertEqual(again.run()["status"], "blocked_human")
        self.assertNotIn("gate_and_decide", again.state.data["steps_done"])
        with self.assertRaises(ValueError):
            Copilot(again.state).resume("approve")
        self.assertFalse((self.run_dir / "digest.json").exists())
        Copilot(again.state).resume("replan", "pick another")
        self.assertEqual(again.run()["status"], "completed")
        self.assertEqual(self.read("plan.json")["candidate"], "batch")

    def test_uncommitted_files_ignored_changed_commits_block(self):
        runner = self.runner()
        path = self.run_dir / "env.json"
        path.write_text('{"stale":true}')
        runner.run(stop_after="restore_env")
        self.assertNotIn("stale", self.read("env.json"))
        path.write_text('{"changed":true}')
        self.assertEqual(self.runner().run()["reason"], "CHECKPOINT_INVALID")

    def test_unknown_write_never_retried(self):
        runner = self.runner()
        runner.module.commands["restore_env"]["side_effect"] = True
        with patch.object(runner.tools, "run", side_effect=TimeoutError("timeout")) as invoke:
            self.assertEqual(runner.run()["reason"], "RESULT_UNKNOWN")
            self.assertEqual(invoke.call_count, 1)
        self.assertEqual(self.runner().run()["status"], "blocked_human")
        with self.assertRaises(ValueError):
            Copilot(runner.state).resume("replan")

    def test_restart_with_inflight_write_requires_reconciliation(self):
        runner = self.runner()
        runner.state.data["inflight"] = "implement"
        runner.state.transition("write_started", step="implement")
        self.assertEqual(self.runner().run()["reason"], "RESULT_UNKNOWN")
        self.assertFalse((self.run_dir / "env.json").exists())

    def test_drift_is_not_retried_or_approved(self):
        runner = self.runner()
        with patch.object(runner, "_execute_step", return_value={"error_class": "ENV_DRIFT"}):
            self.assertEqual(runner.run()["reason"], "ENV_DRIFT")
        with self.assertRaises(ValueError):
            Copilot(runner.state).resume("approve")

    def test_changed_mode_requires_new_run(self):
        self.runner().run(stop_after="restore_env")
        with self.assertRaises(ValueError):
            Orchestrator(str(self.module), str(self.run_dir), dry_run=False)

    def test_digest_is_idempotent(self):
        runner = self.runner()
        runner.run()
        runner._write_digest_memory()
        self.assertEqual(len((self.run_dir / "memory.jsonl").read_text().splitlines()), 1)
