import os
import tempfile
import unittest

from framework.workflow.loader import ModuleLoadError, load_module


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class LoaderTest(unittest.TestCase):
    def test_missing_module_yaml_fails_loud(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ModuleLoadError):
                load_module(tmp)

    def test_load_mock_module(self):
        module = load_module(os.path.join(ROOT, "modules", "_mock"))
        self.assertEqual(module.name, "_mock")
        self.assertIn("observe", module.commands)
        self.assertEqual(module.steps[0], "restore_env")
        self.assertEqual(module.steps[-1], "digest")

    def test_load_demo_service_baseline(self):
        module = load_module(os.path.join(ROOT, "modules", "demo-service"))
        self.assertEqual(module.name, "demo-service")
        self.assertEqual(module.baseline["git_sha"], "demo-baseline")
        self.assertTrue(module.baseline["rollback"])

    def test_load_demo_service_runtime_mapping(self):
        module = load_module(os.path.join(ROOT, "modules", "demo-service"))
        self.assertEqual(module.runtime["planner"], "codex")
        self.assertEqual(module.runtime["executor"], "codex")
        self.assertEqual(module.runtime["diagnoser"], "claude")
        self.assertEqual(module.runtime["logs"], "claude")


if __name__ == "__main__":
    unittest.main()
