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


class QuantBacktestTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, PYTHONPATH=str(MODULES.parent))
        env.start()
        self.addCleanup(env.stop)
        self.module = shutil.copytree(MODULES / "quant-backtest", self.root / "quant")
        self.run_dir = self.root / "run"

    def runner(self, runtime=None):
        return Orchestrator(str(self.module), str(self.run_dir), dry_run=True, runtime=runtime)

    def read(self, name):
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))

    def test_offline_run_uses_cache_and_passes(self):
        runtime = ScriptedRuntime()
        runner = self.runner(runtime)
        result = runner.run()
        self.assertEqual(result, {"status": "completed", "step": "digest"})
        self.assertEqual(self.read("plan.json")["candidate"], "cache")
        implement = self.read("implement.json")
        self.assertEqual(implement, {"candidate": "cache", "parameter": 16})
        self.assertTrue(self.read("effect.json")["checked"])
        self.assertEqual(self.read("effect.json")["configs_evaluated"], 12)
        self.assertTrue(self.read("func.json")["ok"])
        self.assertEqual(self.read("func.json")["failed_count"], 0)
        bench = self.read("bench.json")
        self.assertEqual(bench["baseline"]["indicator_ops"], 667900)
        self.assertEqual(bench["current"]["indicator_ops"], 123100)
        self.assertEqual(bench["baseline"]["series_computes"], 24)
        self.assertEqual(bench["current"]["series_computes"], 5)
        self.assertEqual(bench["current"]["configs"], 12)
        verdict = self.read("verdict.json")
        self.assertEqual(verdict["decision"], "PASS")
        self.assertAlmostEqual(verdict["ratio"], 123100 / 667900, places=6)
        self.assertEqual(len(self.read("state.json")["steps_done"]), 12)
        self.assertEqual(self.read("digest.json")["candidate"], "cache")
        self.assertTrue(all(not h.get("answer") for h in self.read("diagnosis.json")["retrieval"]))
        roles = [role for role, _ in runtime.calls]
        self.assertEqual(roles, ["diagnoser", "planner", "planner", "executor", "verifier", "reviewer"])
        planner_contexts = [ctx for role, ctx in runtime.calls if role == "planner"]
        self.assertEqual(planner_contexts[1]["observations"]["profile_grid"]["unique_series"], 5)
        self.assertEqual(planner_contexts[1]["observations"]["profile_grid"]["configs"], 12)
        runner._write_digest_memory()
        self.assertEqual(len((self.run_dir / "memory.jsonl").read_text().splitlines()), 1)

    def test_pause_and_resume_skips_committed_steps(self):
        runtime = ScriptedRuntime()
        runner = self.runner(runtime)
        self.assertEqual(runner.run(stop_after="plan"), {"status": "paused", "step": "plan"})
        self.assertIn("plan", self.read("state.json")["steps_done"])
        self.assertEqual([role for role, _ in runtime.calls], ["diagnoser", "planner", "planner"])
        self.assertEqual(self.runner(runtime).run(), {"status": "completed", "step": "digest"})
        self.assertEqual([role for role, _ in runtime.calls][3:], ["executor", "verifier", "reviewer"])
        self.assertEqual(self.read("plan.json")["candidate"], "cache")

    def test_replay_mode_uses_fixture_and_verified_memory(self):
        self.run_dir = self.root / "replay"
        runner = Orchestrator(str(self.module), str(self.run_dir), dry_run=True, mode="replay",
                              runtime=ScriptedRuntime())
        self.assertEqual(runner.run()["status"], "completed")
        self.assertEqual(self.read("obs/summary.json")["source"], "replay_fixture")
        retrieved = [h["id"] for h in self.read("diagnosis.json")["retrieval"]]
        self.assertIn("quant-verified-cache", retrieved)
        self.assertEqual(self.read("verdict.json")["decision"], "PASS")

    def test_replan_with_low_value_cache_uses_feedback(self):
        runtime = ScriptedRuntime(executor=[{"candidate": "cache", "parameter": 2}])
        self.assertEqual(self.runner(runtime).run()["status"], "completed")
        plans = [ctx for role, ctx in runtime.calls if role == "planner"]
        self.assertEqual(plans[0]["attempt"], 0)
        self.assertEqual(plans[-1]["attempt"], 1)
        previous = plans[-1]["feedback"][0]["previous"]
        self.assertEqual(previous["bench"]["current"]["indicator_ops"], 597200)
        self.assertEqual(previous["gate_and_decide"]["decision"], "CONTINUE")
        self.assertEqual(previous["plan"]["candidate"], "cache")
        self.assertEqual(self.read("plan.json")["candidate"], "batch")
        self.assertEqual(self.read("implement.json"), {"candidate": "batch", "parameter": 6})
        self.assertEqual(self.read("bench.json")["current"]["indicator_ops"], 246200)
        self.assertEqual(self.read("bench.json")["current"]["blocks"], 2)
        self.assertTrue(self.read("func.json")["ok"])
        self.assertEqual(self.read("verdict.json")["decision"], "PASS")
        self.assertEqual(len(self.read("state.json")["feedback"]), 1)

    def test_functional_failure_blocks_before_bench(self):
        runner = self.runner()
        runner.module.commands["verify_func"]["command"] = [
            "python3", "-c",
            "from scripts.common import write_json; "
            "write_json('func.json', {'ok': False, 'failed': ['injected']})"
        ]
        result = runner.run()
        self.assertEqual(result["status"], "blocked_human")
        self.assertEqual(result["reason"], "GATE_FAIL")
        self.assertEqual(result["step"], "verify_func")
        self.assertFalse((self.run_dir / "bench.json").exists())
        self.assertFalse((self.run_dir / "verdict.json").exists())
        self.assertFalse((self.run_dir / "digest.json").exists())
        self.assertEqual(self.runner().run()["status"], "blocked_human")
        with self.assertRaises(ValueError):
            Copilot(runner.state).resume("approve")

    def test_executor_parameter_must_be_in_allowlist(self):
        runtime = ScriptedRuntime(executor=[{"candidate": "cache", "parameter": 4}])
        with self.assertRaises(jsonschema.ValidationError):
            self.runner(runtime).run()
        self.assertFalse((self.run_dir / "implement.json").exists())
        self.assertEqual(self.read("state.json")["status"], "failed")

    def test_changed_dataset_blocks_restore(self):
        data = self.module / "data" / "ohlcv_1024.csv"
        data.write_text(data.read_text(encoding="utf-8").replace("\n", "\r\n"), encoding="utf-8")
        result = self.runner().run()
        self.assertEqual(result["status"], "blocked_human")
        self.assertEqual(result["reason"], "ENV_DRIFT")
        self.assertEqual(result["step"], "restore_env")
        self.assertFalse((self.run_dir / "obs" / "summary.json").exists())
