import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch as mock_patch

from framework.orchestrator import Orchestrator
from framework.workflow.gates import evaluate_gate
from framework.workflow.state import StateStore
from framework.memory.retrieval import Retriever


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEMO = os.path.join(ROOT, "modules", "demo-service")
MOCK = os.path.join(ROOT, "modules", "_mock")


class DemoServiceLoopTest(unittest.TestCase):
    def test_demo_service_dry_run_completes(self):
        with tempfile.TemporaryDirectory() as tmp:
            demo = shutil.copytree(DEMO, os.path.join(tmp, "demo-service"))
            with mock_patch.dict(os.environ, PYTHONPATH=ROOT):
                result = Orchestrator(demo, tmp, dry_run=True, mode="blind").run()
            self.assertEqual(result["status"], "completed")
            with open(os.path.join(tmp, "diagnosis.json"), encoding="utf-8") as fh:
                diagnosis = json.loads(fh.read())
            self.assertIn("retrieval", diagnosis)
            self.assertEqual(diagnosis.get("role"), "diagnoser")
            self.assertTrue(diagnosis.get("runtime"))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "verdict.json")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "tools", "build.json")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "agents", "diagnose.json")))
            with open(os.path.join(tmp, "diff.patch"), encoding="utf-8") as fh:
                patch = fh.read()
            self.assertIn("candidate patch", patch)
            self.assertFalse(patch.lstrip().startswith("{"))

    def test_replay_diagnosis_can_see_verified_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            Orchestrator(DEMO, tmp, dry_run=True, mode="replay").run(stop_after="diagnose")
            with open(os.path.join(tmp, "diagnosis.json"), encoding="utf-8") as fh:
                diagnosis = json.loads(fh.read())
            texts = " ".join(item.get("text", "") for item in diagnosis.get("retrieval", []))
            self.assertTrue(diagnosis["retrieval"])
            with open(os.path.join(tmp, "obs", "summary.json"), encoding="utf-8") as obs_fh:
                self.assertIn("FetchOp", obs_fh.read())
            self.assertTrue("cache" in texts or "Fetch" in texts or diagnosis.get("mechanism"))
            self.assertEqual(diagnosis.get("role"), "diagnoser")

    def test_blind_diagnosis_hides_verified_answers(self):
        hits = Retriever(os.path.join(DEMO, "memory", "entries.jsonl")).search(
            query="event pool", module="demo-service", mode="blind"
        )
        self.assertFalse(any(h.get("answer") for h in hits))


class GateTest(unittest.TestCase):
    def test_func_fail_rolls_back(self):
        verdict = evaluate_gate({"p99_ms": 7}, {"p99_ms": 12}, {"p99_ms": 11}, func_ok=False, effect_checked=True)
        self.assertEqual(verdict["decision"], "ROLLBACK")

    def test_p99_worsen_early_abort(self):
        verdict = evaluate_gate({"p99_ms": 7}, {"p99_ms": 12}, {"p99_ms": 13}, func_ok=True, effect_checked=True)
        self.assertEqual(verdict["decision"], "EARLY_ABORT")

    def test_skip_effect_rolls_back(self):
        verdict = evaluate_gate({"p99_ms": 7}, {"p99_ms": 12}, {"p99_ms": 11}, func_ok=True, effect_checked=False)
        self.assertEqual(verdict["decision"], "ROLLBACK")


class MemoryAndCopilotTest(unittest.TestCase):
    def test_digest_writes_long_term_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_dir = os.path.join(tmp, "demo-service")
            shutil.copytree(DEMO, module_dir)
            run_dir = os.path.join(tmp, "run")
            old_path = os.environ.get("PYTHONPATH")
            os.environ["PYTHONPATH"] = ROOT
            try:
                result = Orchestrator(module_dir, run_dir, dry_run=True, mode="blind").run()
            finally:
                if old_path is None:
                    os.environ.pop("PYTHONPATH", None)
                else:
                    os.environ["PYTHONPATH"] = old_path
            self.assertEqual(result["status"], "completed")
            memory_path = os.path.join(module_dir, "memory", "entries.jsonl")
            with open(memory_path, encoding="utf-8") as fh:
                rows = [json.loads(line) for line in fh if line.strip()]
            self.assertTrue(any(row.get("kind") == "digest" for row in rows))
            self.assertTrue(os.path.isfile(os.path.join(run_dir, "memory.jsonl")))

    def test_gate_fail_hangs_for_copilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_dir = os.path.join(tmp, "_mock")
            shutil.copytree(MOCK, module_dir)
            gate_script = os.path.join(module_dir, "scripts", "write_gate.py")
            with open(gate_script, "w", encoding="utf-8") as fh:
                fh.write(
                    "import json, os\n"
                    "path = os.path.join(os.environ['HARNESS_RUN_DIR'], 'verdict.json')\n"
                    "json.dump({'decision': 'ROLLBACK', 'ok': False}, open(path, 'w'))\n"
                )
            commands_path = os.path.join(module_dir, "commands.yaml")
            with open(commands_path, encoding="utf-8") as fh:
                text = fh.read()
            text = text.replace(
                'command: ["python3", "scripts/write_artifact.py", "gate_and_decide", "verdict.json"]',
                'command: ["python3", "scripts/write_gate.py"]',
            )
            with open(commands_path, "w", encoding="utf-8") as fh:
                fh.write(text)
            run_dir = os.path.join(tmp, "run")
            result = Orchestrator(module_dir, run_dir, dry_run=True).run()
            self.assertEqual(result["status"], "blocked_human")
            state = StateStore(run_dir, "_mock")
            self.assertEqual(state.data["status"], "blocked_human")
            self.assertEqual(state.data["blocked"]["reason"], "GATE_FAIL")

    def test_run_does_not_advance_while_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch = Orchestrator(MOCK, tmp, dry_run=True)
            orch.state.data["status"] = "blocked_human"
            orch.state.data["blocked"] = {"reason": "NEED_HUMAN", "step": "observe"}
            orch.state._write()
            result = orch.run()
            self.assertEqual(result["status"], "blocked_human")
            self.assertFalse(os.path.isfile(os.path.join(tmp, "digest.json")))


class MockSecondModuleTest(unittest.TestCase):
    def test_mock_module_still_runs_without_framework_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = Orchestrator(MOCK, tmp, dry_run=True).run()
            self.assertEqual(result["status"], "completed")


if __name__ == "__main__":
    unittest.main()
