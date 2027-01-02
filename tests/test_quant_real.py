import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from framework.orchestrator import Orchestrator
from framework.workflow.decisions import OfflineRuntime

MODULES = Path(__file__).resolve().parents[1] / "modules"
SNAPSHOT_SHA = "9422c38db7d81f7e0d6e621ebaf4b81277e70eb64723a014a1cc3b6f3d1fb1c2"


class ScriptedRuntime(OfflineRuntime):
    def __init__(self, **responses):
        self.responses = responses
        self.calls = []

    def invoke(self, role, context):
        self.calls.append((role, context))
        if self.responses.get(role):
            return self.responses[role].pop(0)
        return super().invoke(role, context)


class QuantRealTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, PYTHONPATH=str(MODULES.parent))
        env.start()
        self.addCleanup(env.stop)
        self.module = shutil.copytree(MODULES / "quant-real", self.root / "quant-real")
        self.run_dir = self.root / "run"

    def runner(self, runtime=None):
        return Orchestrator(str(self.module), str(self.run_dir), dry_run=True, runtime=runtime)

    def read(self, name):
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))

    def test_offline_run_on_real_snapshot_passes(self):
        runtime = ScriptedRuntime()
        runner = self.runner(runtime)
        result = runner.run()
        self.assertEqual(result, {"status": "completed", "step": "digest"})

        env = self.read("env.json")
        self.assertEqual(env["snapshot_id"], "rawdata-2026-02-09")
        self.assertEqual(env["as_of"], "2026-02-09")
        self.assertEqual(env["symbol"], "sh600000")
        self.assertEqual(env["name"], "浦发银行")
        self.assertEqual(env["bars"], 1024)
        self.assertEqual(env["start"], "2021-11-23")
        self.assertEqual(env["end"], "2026-02-09")
        self.assertEqual(env["adjustment"], "qfq")
        self.assertEqual(env["data_sha256"], SNAPSHOT_SHA)
        manifest = json.loads((self.module / "data" / "snapshot_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(env["data_sha256"], manifest["symbols"][0]["sha256"])

        obs = self.read("obs/summary.json")
        self.assertEqual(obs["snapshot_id"], "rawdata-2026-02-09")
        self.assertEqual(obs["symbol"], "sh600000")
        self.assertEqual(obs["indicator_ops"], 667900)
        self.assertEqual(self.read("plan.json")["candidate"], "cache")
        self.assertEqual(self.read("implement.json"), {"candidate": "cache", "parameter": 16})
        self.assertTrue(self.read("effect.json")["checked"])
        self.assertEqual(self.read("effect.json")["configs_evaluated"], 12)

        func = self.read("func.json")
        self.assertTrue(func["ok"])
        self.assertEqual(func["failed_count"], 0)
        self.assertEqual(func["comparisons"], 84)
        self.assertEqual(func["configs"], 12)
        self.assertEqual(func["datasets"], 7)

        bench = self.read("bench.json")
        self.assertEqual(bench["snapshot_id"], "rawdata-2026-02-09")
        self.assertEqual(bench["symbol"], "sh600000")
        self.assertEqual(bench["data_sha256"], SNAPSHOT_SHA)
        self.assertEqual(bench["baseline"]["indicator_ops"], 667900)
        self.assertEqual(bench["current"]["indicator_ops"], 123100)
        self.assertEqual(bench["baseline"]["series_computes"], 24)
        self.assertEqual(bench["current"]["series_computes"], 5)

        verdict = self.read("verdict.json")
        self.assertEqual(verdict["decision"], "PASS")
        self.assertAlmostEqual(verdict["ratio"], 123100 / 667900, places=6)
        digest = self.read("digest.json")
        self.assertEqual(digest["snapshot_id"], "rawdata-2026-02-09")
        self.assertEqual(digest["candidate"], "cache")
        self.assertEqual(len(self.read("state.json")["steps_done"]), 12)

        self.assertEqual([role for role, _ in runtime.calls],
                         ["diagnoser", "planner", "planner", "executor", "verifier", "reviewer"])
        profile = runtime.calls[2][1]["observations"]["profile_grid"]
        self.assertEqual(profile["snapshot_id"], "rawdata-2026-02-09")
        self.assertEqual(profile["symbol"], "sh600000")
        self.assertEqual(profile["unique_series"], 5)
        self.assertTrue(all(not h.get("answer") for h in self.read("diagnosis.json")["retrieval"]))
        runner._write_digest_memory()
        self.assertEqual(len((self.run_dir / "memory.jsonl").read_text().splitlines()), 1)

    def test_replan_with_low_value_cache_uses_feedback(self):
        runtime = ScriptedRuntime(executor=[{"candidate": "cache", "parameter": 2}])
        self.assertEqual(self.runner(runtime).run()["status"], "completed")
        plans = [ctx for role, ctx in runtime.calls if role == "planner"]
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

    def test_tampered_slice_blocks_restore(self):
        slice_path = self.module / "data" / "snapshot" / "sh600000.csv"
        text = slice_path.read_text(encoding="utf-8")
        self.assertIn("2026-02-09,10.11,10.17", text)
        slice_path.write_text(text.replace("2026-02-09,10.11,10.17", "2026-02-09,10.11,10.18"), encoding="utf-8")
        result = self.runner().run()
        self.assertEqual(result["status"], "blocked_human")
        self.assertEqual(result["reason"], "ENV_DRIFT")
        self.assertEqual(result["step"], "restore_env")
        self.assertFalse(self.read("env.json")["ok"])
        self.assertFalse((self.run_dir / "obs" / "summary.json").exists())

    def test_manifest_drift_blocks_restore(self):
        manifest_path = self.module / "data" / "snapshot_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["snapshot_id"] = "rawdata-2026-02-06"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result = self.runner().run()
        self.assertEqual(result["status"], "blocked_human")
        self.assertEqual(result["reason"], "ENV_DRIFT")
        self.assertEqual(result["step"], "restore_env")
        self.assertIn("snapshot_id mismatch", self.read("env.json")["detail"])
        self.assertFalse((self.run_dir / "obs" / "summary.json").exists())
