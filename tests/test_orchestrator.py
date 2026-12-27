import json
import os
import tempfile
import unittest

from framework.orchestrator import Orchestrator


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MOCK = os.path.join(ROOT, "modules", "_mock")


class OrchestratorTest(unittest.TestCase):
    def test_dry_run_completes_all_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch = Orchestrator(module_dir=MOCK, run_dir=tmp, dry_run=True)
            result = orch.run()
            self.assertEqual(result["status"], "completed")
            with open(os.path.join(tmp, "state.json"), encoding="utf-8") as fh:
                state = json.loads(fh.read())
            self.assertEqual(state["step"], "digest")
            self.assertEqual(len(state["steps_done"]), 10)
            self.assertTrue(os.path.exists(os.path.join(tmp, "tool_call.jsonl")))

    def test_resume_skips_completed_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch = Orchestrator(module_dir=MOCK, run_dir=tmp, dry_run=True)
            orch.run(stop_after="observe")
            with open(os.path.join(tmp, "state.json"), encoding="utf-8") as fh:
                first = json.loads(fh.read())
            self.assertIn("observe", first["steps_done"])
            self.assertNotIn("digest", first["steps_done"])

            resumed = Orchestrator(module_dir=MOCK, run_dir=tmp, dry_run=True)
            result = resumed.run()
            self.assertEqual(result["status"], "completed")
            with open(os.path.join(tmp, "events.jsonl"), encoding="utf-8") as fh:
                events = [json.loads(line) for line in fh]
            skipped = [e for e in events if e.get("event") == "step_skipped"]
            self.assertTrue(any(e.get("step") == "observe" for e in skipped))

    def test_framework_has_no_module_commands(self):
        framework_dir = os.path.join(ROOT, "framework")
        banned = ("build demo-service", "demo_service.tgz", "modules/demo-service")
        for dirpath, _, files in os.walk(framework_dir):
            for name in files:
                if name.endswith((".py", ".json", ".md")):
                    with open(os.path.join(dirpath, name), encoding="utf-8") as fh:
                        text = fh.read()
                    for token in banned:
                        self.assertNotIn(token, text)


if __name__ == "__main__":
    unittest.main()
