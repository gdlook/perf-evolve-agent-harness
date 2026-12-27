import json
import os
import tempfile
import unittest

from framework.agents.agents import RoleAgent
from framework.agents.permissions import PermissionDenied, Permissions
from framework.agents.runtime import FakeRuntime, build_runtime
from framework.memory.context import ContextAssembler
from framework.memory.memory import MemoryStore, MemoryWriteDenied
from framework.memory.retrieval import Retriever
from framework.workflow.copilot import Copilot
from framework.workflow.state import StateStore


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _write_memory(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = [
        {
            "id": "m1",
            "kind": "method",
            "module": "demo-service",
            "mechanism": "observe",
            "text": "先采集同一时间窗口内的延迟与失败率",
            "evidence": "docs/retry.md",
            "answer": False,
        },
        {
            "id": "e1",
            "kind": "excluded",
            "module": "demo-service",
            "mechanism": "d2h_merge",
            "text": "D2H 合并 ROI 不足，已关闭",
            "evidence": "memory/topic.md",
            "answer": True,
        },
        {
            "id": "v1",
            "kind": "verified",
            "module": "demo-service",
            "mechanism": "event_pool",
            "text": "event 池化降低每请求开销",
            "evidence": "rounds/r1/diagnosis.json",
            "answer": True,
        },
    ]
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


class RetrievalAndContextTest(unittest.TestCase):
    def test_replay_retrieves_verified_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = os.path.join(tmp, "memory.jsonl")
            _write_memory(mem)
            hits = Retriever(mem).search(query="event pool", module="demo-service", mode="replay")
            self.assertTrue(any(h["id"] == "v1" for h in hits))
            self.assertTrue(all("evidence" in h for h in hits))

    def test_blind_hides_historical_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = os.path.join(tmp, "memory.jsonl")
            _write_memory(mem)
            hits = Retriever(mem).search(query="event pool", module="demo-service", mode="blind")
            self.assertFalse(any(h.get("answer") for h in hits))
            self.assertTrue(any(h["id"] == "m1" for h in Retriever(mem).search(query="失败率", module="demo-service", mode="blind")))

    def test_context_contains_summary_and_refs_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = os.path.join(tmp, "memory.jsonl")
            _write_memory(mem)
            state = {
                "module": "demo-service",
                "step": "diagnose",
                "slo": {"qps": 1000},
                "baseline": {"git_sha": "abc"},
            }
            ctx = ContextAssembler(mode="blind").build(
                role="diagnoser",
                task_state=state,
                observation_summary="cache miss high",
                evidence_refs=["obs/summary.json"],
                retriever=Retriever(mem),
                query="cache miss",
            )
            blob = json.dumps(ctx, ensure_ascii=False)
            self.assertIn("obs/summary.json", blob)
            self.assertNotIn("D2H 合并 ROI 不足", blob)
            self.assertNotIn("event 池化降低每请求开销", blob)
            self.assertIn("task_state", ctx)
            self.assertIn("retrieval", ctx)


class PermissionMemoryAgentTest(unittest.TestCase):
    def test_executor_cannot_write_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(os.path.join(tmp, "memory.jsonl"), writer_role="orchestrator")
            with self.assertRaises(MemoryWriteDenied):
                store.append({"id": "x", "kind": "verified", "text": "nope"}, role="executor")

    def test_reviewer_cannot_write_code(self):
        perms = Permissions()
        with self.assertRaises(PermissionDenied):
            perms.check("reviewer", "write_code")

    def test_diagnoser_retrieves_before_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = os.path.join(tmp, "memory.jsonl")
            _write_memory(mem)
            runtime = FakeRuntime(response={"mechanism": "cache_miss", "ok": True})
            agent = RoleAgent(role="diagnoser", runtime=runtime, retriever=Retriever(mem), mode="replay")
            out_path = os.path.join(tmp, "diagnosis.json")
            result = agent.run(
                task_state={"module": "demo-service", "step": "diagnose"},
                query="event pool",
                output_path=out_path,
                evidence_refs=["obs/summary.json"],
                observation_summary="event create high",
            )
            self.assertTrue(runtime.calls)
            self.assertTrue(runtime.calls[0]["retrieval"])
            self.assertTrue(os.path.isfile(out_path))
            self.assertEqual(result["mechanism"], "cache_miss")

    def test_build_runtime_uses_module_mapping(self):
        runtime = build_runtime("planner", runtime_map={"planner": "strong-coder", "logs": "plain-model"})
        self.assertEqual(runtime.name, "strong-coder")

    def test_build_runtime_uses_mapped_logs_model(self):
        runtime = build_runtime("logs", runtime_map={"planner": "strong-coder", "logs": "plain-model"})
        self.assertEqual(runtime.name, "plain-model")


class CopilotTest(unittest.TestCase):
    def test_hang_and_resume_keeps_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = StateStore(tmp, "demo-service")
            copilot = Copilot(state)
            copilot.hang(reason="NEED_HUMAN", step="gate_and_decide", detail="high pressure line")
            self.assertEqual(state.data["status"], "blocked_human")
            self.assertEqual(state.data["blocked"]["step"], "gate_and_decide")
            copilot.resume(decision="approve", note="ok to continue")
            self.assertEqual(state.data["status"], "running")
            self.assertEqual(state.data["step"], "gate_and_decide")
            self.assertEqual(state.data["copilot"]["decision"], "approve")


if __name__ == "__main__":
    unittest.main()
