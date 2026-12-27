import json
import os
import tempfile
import unittest

from framework.tools.jobs import JobRegistry
from framework.tools.tools import ToolRunner
from framework.workflow.retry import RetryPolicy, classify_error


class RetryTest(unittest.TestCase):
    def test_transient_retries_then_succeeds(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise TimeoutError("timeout")
            return "ok"

        policy = RetryPolicy(backoff_s=(0, 0, 0))
        self.assertEqual(policy.run(flaky), "ok")
        self.assertEqual(calls["n"], 3)

    def test_result_unknown_does_not_retry(self):
        calls = {"n": 0}

        def once():
            calls["n"] += 1
            raise TimeoutError("deploy timeout")

        policy = RetryPolicy(backoff_s=(0, 0, 0))
        with self.assertRaises(TimeoutError):
            policy.run(once, error_class="RESULT_UNKNOWN")
        self.assertEqual(calls["n"], 1)

    def test_classify_timeout_as_transient(self):
        self.assertEqual(classify_error(TimeoutError("x")), "TRANSIENT")


class ToolAndJobTest(unittest.TestCase):
    def test_tool_audit_and_spill(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = ToolRunner(run_dir=tmp, spill_bytes=32)
            result = runner.run(
                name="observe",
                command=["python3", "-c", "print('x'*80)"],
                role="orchestrator",
            )
            self.assertEqual(result["exit_code"], 0)
            self.assertTrue(result["spilled"])
            with open(os.path.join(tmp, "tool_call.jsonl"), encoding="utf-8") as fh:
                audit = fh.read().strip().splitlines()
            self.assertEqual(len(audit), 1)
            rec = json.loads(audit[0])
            self.assertEqual(rec["name"], "observe")
            self.assertIn("duration_s", rec)

    def test_job_completion_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            jobs = JobRegistry(run_dir=tmp)
            job_id = jobs.submit(name="bench", command=["python3", "-c", "print('done')"])
            snap = jobs.wait(job_id, timeout_s=5)
            self.assertEqual(snap["status"], "completed")
            with open(os.path.join(tmp, "events.jsonl"), encoding="utf-8") as fh:
                events = fh.read()
            self.assertIn("job_completed", events)


if __name__ == "__main__":
    unittest.main()
