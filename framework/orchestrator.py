import argparse
import json
import os
from typing import Any, Dict, Optional

from framework.agents.agents import RoleAgent
from framework.agents.runtime import FakeRuntime
from framework.memory.memory import MemoryStore
from framework.memory.retrieval import Retriever
from framework.tools.jobs import JobRegistry
from framework.tools.tools import ToolRunner
from framework.workflow.copilot import Copilot
from framework.workflow.loader import load_module
from framework.workflow.retry import RetryPolicy
from framework.workflow.state import StateStore

ROLE_AGENT_ROLES = {"diagnoser", "planner", "executor", "verifier", "reviewer"}


class Orchestrator:
    def __init__(self, module_dir: str, run_dir: str, dry_run: bool = False, mode: str = "blind"):
        self.module = load_module(module_dir)
        self.run_dir = run_dir
        self.dry_run = dry_run
        self.mode = mode
        self.state = StateStore(run_dir, self.module.name)
        self.tools = ToolRunner(run_dir, dry_run=dry_run, mode=mode)
        self.jobs = JobRegistry(run_dir, dry_run=dry_run, mode=mode)
        self.retry = RetryPolicy(backoff_s=(0, 0, 0) if dry_run else (2, 8, 30))

    def run(self, stop_after: Optional[str] = None) -> Dict[str, Any]:
        if self.state.data.get("status") == "blocked_human":
            blocked = self.state.data.get("blocked") or {}
            return {"status": "blocked_human", "step": blocked.get("step") or self.state.data.get("step")}
        for step in self.module.steps:
            spec = self.module.commands.get(step)
            if not spec:
                raise RuntimeError(f"module {self.module.name} missing command for step {step}")
            artifact_rel = spec["artifact"]
            artifact_path = os.path.join(self.run_dir, artifact_rel)
            if self._artifact_ready(artifact_path):
                if step not in self.state.data["steps_done"]:
                    self.state.mark_done(step, artifact_rel, "resumed-from-artifact")
                else:
                    self.state.mark_skipped(step, artifact_rel)
                if stop_after == step:
                    return {"status": "paused", "step": step}
                continue

            self._execute_step(step, spec, artifact_path)
            artifact = self._read_json(artifact_path) if artifact_path.endswith(".json") else {}
            if artifact.get("need_human") or artifact.get("decision") == "NEED_HUMAN":
                self.state.mark_done(step, artifact_rel, "NEED_HUMAN")
                Copilot(self.state).hang(reason="NEED_HUMAN", step=step, detail=str(artifact.get("detail") or ""))
                return {"status": "blocked_human", "step": step, "reason": "NEED_HUMAN"}
            if step == "gate_and_decide":
                verdict = artifact or self._read_json(artifact_path)
                decision = verdict.get("decision")
                if decision in ("ROLLBACK", "EARLY_ABORT"):
                    self.state.mark_done(step, artifact_rel, decision)
                    Copilot(self.state).hang(reason="GATE_FAIL", step=step, detail=decision)
                    return {"status": "blocked_human", "step": step, "decision": decision, "reason": "GATE_FAIL"}
            if step == "digest":
                self._write_digest_memory()
            self.state.mark_done(step, artifact_rel, "ok")
            if stop_after == step:
                self.state.set_status("paused")
                return {"status": "paused", "step": step}

        self.state.set_status("completed")
        return {"status": "completed", "step": self.module.steps[-1]}

    def _artifact_ready(self, path: str) -> bool:
        return os.path.isfile(path) and os.path.getsize(path) > 0

    def _read_json(self, path: str) -> Dict[str, Any]:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}

    def _memory_retriever(self) -> Optional[Retriever]:
        path = os.path.join(self.module.root, "memory", "entries.jsonl")
        if os.path.isfile(path):
            return Retriever(path)
        return None

    def _observation_summary(self) -> str:
        obs_path = os.path.join(self.run_dir, "obs", "summary.json")
        if not os.path.isfile(obs_path):
            return ""
        data = self._read_json(obs_path)
        return " ".join(str(data.get(k, "")) for k in ("hotspot", "summary", "mechanism") if data.get(k))

    def _run_role_agent(self, step: str, spec: Dict[str, Any], artifact_path: str, role: str) -> Dict[str, Any]:
        runtime = FakeRuntime({"ok": True, "dry_run": True}) if self.dry_run else None
        agent = RoleAgent(
            role=role,
            runtime=runtime,
            retriever=self._memory_retriever(),
            mode=self.mode,
            runtime_map=self.module.runtime,
        )
        evidence = []
        obs_rel = os.path.join("obs", "summary.json")
        if os.path.isfile(os.path.join(self.run_dir, obs_rel)):
            evidence.append(obs_rel)
        task_state = dict(self.state.data)
        task_state["module"] = self.module.name
        task_state["step"] = step
        task_state["slo"] = self.module.slo
        task_state["baseline"] = self.module.baseline
        agent_dir = os.path.join(self.run_dir, "agents")
        os.makedirs(agent_dir, exist_ok=True)
        agent_path = os.path.join(agent_dir, f"{step}.json")
        payload = agent.run(
            task_state=task_state,
            query=self._observation_summary() or step,
            output_path=agent_path,
            evidence_refs=evidence,
            observation_summary=self._observation_summary(),
        )
        return payload

    def _write_digest_memory(self) -> None:
        diagnosis = self._read_json(os.path.join(self.run_dir, "diagnosis.json"))
        verdict = self._read_json(os.path.join(self.run_dir, "verdict.json"))
        record = {
            "id": f"{self.module.name}-digest-{len(self.state.data.get('history') or [])}",
            "kind": "digest",
            "module": self.module.name,
            "mechanism": diagnosis.get("mechanism") or "",
            "text": f"digest verdict={verdict.get('decision') or ''}",
            "evidence": "digest.json",
            "answer": False,
        }
        MemoryStore(os.path.join(self.run_dir, "memory.jsonl")).append(record, role="orchestrator")
        module_memory_dir = os.path.join(self.module.root, "memory")
        if os.path.isdir(module_memory_dir):
            MemoryStore(os.path.join(module_memory_dir, "entries.jsonl")).append(record, role="orchestrator")

    def _execute_step(self, step: str, spec: Dict[str, Any], artifact_path: str) -> None:
        os.makedirs(os.path.dirname(artifact_path) or self.run_dir, exist_ok=True)
        command = list(spec["command"])
        timeout_s = spec.get("timeout_s", 60)
        role = spec.get("role", "orchestrator")
        cwd = self.module.root

        if role in ROLE_AGENT_ROLES:
            self._run_role_agent(step, spec, artifact_path, role)


        def _call():
            if spec.get("long_running"):
                job_id = self.jobs.submit(step, command, cwd=cwd)
                snap = self.jobs.wait(job_id, timeout_s=timeout_s)
                if snap["status"] != "completed":
                    raise RuntimeError(f"job {step} failed: {snap}")
                return snap
            result = self.tools.run(step, command, role=role, timeout_s=timeout_s, cwd=cwd)
            if result["exit_code"] != 0:
                raise RuntimeError(f"step {step} failed: {result['stderr']}")
            return result

        self.retry.run(_call)
        if not self._artifact_ready(artifact_path):
            raise RuntimeError(f"step {step} finished without artifact {artifact_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one optimization workflow round")
    parser.add_argument("--module", required=True)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--mode", default="blind", choices=("blind", "replay"))
    parser.add_argument("--stop-after")
    parser.add_argument("--hang-reason")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--decision", default="approve")
    args = parser.parse_args()
    orch = Orchestrator(module_dir=args.module, run_dir=args.run_dir, dry_run=args.dry_run, mode=args.mode)
    if args.hang_reason:
        from framework.workflow.copilot import Copilot

        Copilot(orch.state).hang(reason=args.hang_reason, step=orch.state.data.get("step") or "gate_and_decide")
        print(json.dumps({"status": "blocked_human"}, ensure_ascii=False))
        return
    if args.resume:
        from framework.workflow.copilot import Copilot

        Copilot(orch.state).resume(decision=args.decision)
    print(json.dumps(orch.run(stop_after=args.stop_after), ensure_ascii=False))


if __name__ == "__main__":
    main()
