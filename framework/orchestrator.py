import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from framework.agents.agents import RoleAgent
from framework.agents.runtime import AgentRuntime, FakeRuntime
from framework.memory.memory import MemoryStore
from framework.memory.retrieval import Retriever
from framework.tools.jobs import JobRegistry
from framework.tools.tools import ToolRunner
from framework.workflow.copilot import Copilot
from framework.workflow.decisions import GOALS, OfflineRuntime, output_schema, validate_decision
from framework.workflow.loader import load_module
from framework.workflow.retry import RetryPolicy
from framework.workflow.state import StateStore

ROLE_AGENT_ROLES = {"diagnoser", "planner", "executor", "verifier", "reviewer"}


class Orchestrator:
    def __init__(self, module_dir: str, run_dir: str, dry_run: bool = False, mode: str = "blind",
                 runtime: Optional[AgentRuntime] = None):
        self.module = load_module(module_dir)
        self.run_dir = run_dir = os.path.abspath(run_dir)
        self.loop = self.module.raw.get("decision_loop", {})
        self.runtime = runtime
        self.dry_run = dry_run
        self.mode = mode
        self.state = StateStore(run_dir, self.module.name)
        config = json.dumps([self.module.raw, self.module.commands, self.module.slo, self.module.baseline],
                            sort_keys=True, default=str)
        settings = {"dry_run": dry_run, "mode": mode, "config": hashlib.sha256(config.encode()).hexdigest()}
        if self.state.data.setdefault("settings", settings) != settings:
            raise ValueError("changed execution mode or workflow; start a new run")
        self.tools = ToolRunner(run_dir, dry_run=dry_run, mode=mode)
        self.jobs = JobRegistry(run_dir, dry_run=dry_run, mode=mode)
        self.retry = RetryPolicy(backoff_s=(0, 0, 0) if dry_run else (2, 8, 30))

    def run(self, stop_after: Optional[str] = None) -> Dict[str, Any]:
        data = self.state.data
        if data["status"] in ("blocked_human", "rejected", "terminated"):
            return {"status": data["status"], "step": data["step"], **data.get("blocked", {})}
        if data.get("inflight"):
            return self._block(data["inflight"], "RESULT_UNKNOWN", "write interrupted; reconcile before retry")
        self.state.set_status("running")
        while True:
            if "replan" in data:
                result = self._replan()
                if result:
                    return result
            result = self._round(stop_after)
            if result:
                return result

    def _block(self, step, reason, detail):
        Copilot(self.state).hang(reason, step, detail)
        return {"status": "blocked_human", "step": step, "reason": reason, "detail": detail}

    def _replan(self):
        data = self.state.data
        request = data.pop("replan")
        feedback = data.setdefault("feedback", [])
        if not self.loop or len(feedback) >= self.loop.get("max_replans", 1):
            return self._block(request["step"], "REPLAN_LIMIT", request["reason"])
        start = self.module.steps.index("plan")
        invalidated = self.module.steps[start:]
        if any(self.module.commands[s].get("side_effect") and self.state.done(s) for s in invalidated):
            return self._block(request["step"], "RESULT_UNKNOWN", "cannot automatically repeat a write")
        evidence = self._evidence()
        feedback.append({**request, "previous": {s: evidence[s] for s in
                         ("plan", "verify", "bench", "gate_and_decide", "review") if s in evidence}})
        for step in invalidated:
            data["steps_done"].pop(step, None)
        data.pop("approval", None)
        data.pop("inspections", None)
        self.state.transition("replan", attempt=len(feedback), **request)

    def _round(self, stop_after):
        for step in self.module.steps:
            spec = self.module.commands.get(step)
            artifact_rel = spec["artifact"]
            artifact_path = os.path.join(self.run_dir, artifact_rel)
            done = self.state.done(step)
            if done:
                if (done["path"] != artifact_rel or not self._artifact_ready(artifact_path)
                        or done.get("sha256") != self.state.checksum(artifact_rel)):
                    return self._block(step, "CHECKPOINT_INVALID", "missing or changed committed artifact")
                self.state.mark_skipped(step, artifact_rel)
                if stop_after == step:
                    self.state.set_status("paused")
                    return {"status": "paused", "step": step}
                continue
            self.state.data["step"] = step
            try:
                artifact = self._execute_step(step, spec, artifact_path)
                if artifact.get("action") == "ask_human":
                    return self._block(step, "NEED_HUMAN", artifact["reason"])
                decision = artifact.get("decision")
                if step == "gate_and_decide" and decision in ("ROLLBACK", "EARLY_ABORT"):
                    return {**self._block(step, "GATE_FAIL", decision), "decision": decision}
                fault = artifact.get("error_class")
                if fault in ("ENV_DRIFT", "CAPACITY", "RESULT_UNKNOWN", "GATE_FAIL", "NEED_HUMAN"):
                    return self._block(step, fault, str(artifact.get("detail", "")))
                if fault:
                    raise RuntimeError(f"{step} reported {fault}")
                if artifact.get("need_human") or decision == "NEED_HUMAN":
                    return self._block(step, "NEED_HUMAN", str(artifact.get("detail", "")))
                if "ok" in artifact and artifact["ok"] is not True:
                    return self._block(step, "GATE_FAIL", f"{step} reported failure")
                if step == "gate_and_decide" and decision not in ("PASS", "CONTINUE"):
                    raise ValueError("missing or invalid gate decision")
                if self.loop and step in ("verify_effect", "verify_func"):
                    field = "checked" if step == "verify_effect" else "ok"
                    if artifact.get(field) is not True:
                        return self._block(step, "GATE_FAIL", f"missing positive {field}")
                if decision == "reject":
                    return self._block(step, "REVIEW_REJECTED", artifact["reason"])
                if decision in ("replan", "CONTINUE"):
                    self.state.data["replan"] = {"step": step, "reason": artifact.get("reason", decision)}
                if step == "digest":
                    self._write_digest_memory()
                self.state.mark_done(step, artifact_rel, decision or "ok")
            except Exception as exc:
                if self.state.data.get("inflight"):
                    return self._block(step, "RESULT_UNKNOWN", str(exc))
                self.state.set_status("failed")
                raise
            if "replan" in self.state.data:
                return None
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
        if not isinstance(data, dict) or not data:
            raise ValueError(f"invalid JSON artifact: {path}")
        return data

    def _evidence(self):
        result = {}
        for step, done in self.state.data["steps_done"].items():
            path = Path(self.run_dir, done["path"])
            if path.suffix == ".json" and path.stat().st_size <= 8192:
                result[step] = self._read_json(path)
            else:
                result[step] = {"ref": done["path"], "sha256": done["sha256"]}
        return result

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

    def _run_role_agent(self, step, role):
        runtime = self.runtime
        if self.dry_run and runtime is None:
            runtime = OfflineRuntime() if self.loop else FakeRuntime({"ok": True, "dry_run": True})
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
        data = self.state.data
        observations = data.setdefault("inspections", {})
        while True:
            context = None
            if self.loop:
                available = []
                if role == "planner" and len(observations) < self.loop.get("max_inspections", 2):
                    available = [p for p in self.loop.get("probes", []) if p not in observations]
                artifacts = self._evidence()
                choices = self.loop["candidates"]
                feedback = data.get("feedback", [])
                context = {
                    "goal": GOALS[role], "candidates": choices, "evidence": artifacts,
                    "attempt": len(feedback), "feedback": feedback, "approval": data.get("approval"),
                    "available_probes": available, "observations": dict(observations),
                    "output_schema": output_schema(role, choices, artifacts.get("plan"), available),
                }
            payload = agent.run(
                task_state=task_state, query=self._observation_summary() or step,
                output_path=agent_path, evidence_refs=evidence,
                observation_summary=self._observation_summary(), decision_context=context,
            )
            if not self.loop:
                return payload
            decision = validate_decision(payload, context["output_schema"])
            self.state.transition("agent_decision", step=step, attempt=len(feedback), decision=decision)
            if decision.get("action") != "inspect":
                return decision
            name = decision["tool"]
            probe = self.module.commands[name]
            path = Path(self.run_dir, probe["artifact"])
            self._run_command(name, probe, path)
            if path.stat().st_size > 8192:
                raise ValueError("probe must return a compact JSON summary")
            observation = self._read_json(path)
            if observation.get("error_class") or observation.get("ok", True) is not True:
                raise ValueError(f"probe {name} did not return a valid observation")
            observations[name] = observation
            self.state.transition("observation", step=step, tool=name)

    def _write_digest_memory(self) -> None:
        evidence = self._evidence()
        diagnosis = evidence.get("diagnose", {})
        verdict = evidence.get("gate_and_decide", {})
        run_id = hashlib.sha256(self.run_dir.encode()).hexdigest()[:16]
        record = {
            "id": f"{self.module.name}-digest-{run_id}",
            "kind": "digest",
            "module": self.module.name,
            "mechanism": diagnosis.get("mechanism") or "",
            "text": f"candidate={evidence.get('plan', {}).get('candidate')} verdict={verdict.get('decision')}",
            "evidence": "digest.json",
            "answer": True,
            "dry_run": self.dry_run,
        }
        MemoryStore(os.path.join(self.run_dir, "memory.jsonl")).append(record, role="orchestrator")
        module_memory_dir = os.path.join(self.module.root, "memory")
        if os.path.isdir(module_memory_dir):
            MemoryStore(os.path.join(module_memory_dir, "entries.jsonl")).append(record, role="orchestrator")

    def _execute_step(self, step, spec, artifact_path):
        path = Path(artifact_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        role = spec.get("role")
        if role in ROLE_AGENT_ROLES:
            decision = self._run_role_agent(step, role)
            if decision.get("action") == "ask_human":
                return decision
            if spec.get("decision_only"):
                path.write_text(json.dumps(decision, ensure_ascii=False), encoding="utf-8")
                return decision
        if spec.get("side_effect"):
            self.state.data["inflight"] = step
            self.state.transition("write_started", step=step)
        self._run_command(step, spec, path)
        artifact = self._read_json(path) if path.suffix == ".json" else {}
        if self.loop and step in ("diagnose", "plan") and not (
            artifact.get("error_class") or artifact.get("need_human") or artifact.get("ok") is False
        ):
            key = "mechanism" if step == "diagnose" else "candidate"
            if artifact.get(key) != decision[key]:
                raise ValueError(f"{step} plugin did not honor the {role} decision")
        return artifact

    def _run_command(self, step, spec, path):
        command = list(spec["command"])
        if command[0] == "python3":
            command[0] = sys.executable
        timeout_s = spec.get("timeout_s", 60)
        role = spec.get("role", "orchestrator")
        cwd = self.module.root
        path.parent.mkdir(parents=True, exist_ok=True)

        def _call():
            # A previous failed attempt's output must never satisfy this one.
            path.unlink(missing_ok=True)
            if spec.get("long_running"):
                job_id = self.jobs.submit(step, command, cwd=cwd, timeout_s=timeout_s)
                result = self.jobs.wait(job_id, timeout_s=None)
                if result["status"] == "timeout":
                    raise TimeoutError(step)
                if "exit_code" not in result:
                    raise RuntimeError(f"job {step} failed: {result['stderr']}")
            else:
                result = self.tools.run(step, command, role=role, timeout_s=timeout_s, cwd=cwd)
            if result["exit_code"] != 0:
                if path.suffix == ".json" and self._artifact_ready(path):
                    failure = self._read_json(path)
                    if (failure.get("error_class") or
                            (step == "gate_and_decide" and failure.get("decision") in ("ROLLBACK", "EARLY_ABORT"))):
                        return
                raise RuntimeError(f"step {step} failed: {result['stderr']}")

        self.retry.run(_call, error_class="RESULT_UNKNOWN" if spec.get("side_effect") else None)
        if not self._artifact_ready(path):
            raise RuntimeError(f"step {step} finished without artifact {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one optimization workflow round")
    parser.add_argument("--module", required=True)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--mode", default="blind", choices=("blind", "replay"))
    parser.add_argument("--stop-after")
    parser.add_argument("--hang-reason")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--decision", choices=["approve", "reject", "replan", "terminate"])
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    orch = Orchestrator(module_dir=args.module, run_dir=args.run_dir, dry_run=args.dry_run, mode=args.mode)
    if args.hang_reason:
        Copilot(orch.state).hang(reason=args.hang_reason, step=orch.state.data.get("step") or "gate_and_decide")
        print(json.dumps({"status": "blocked_human"}, ensure_ascii=False))
        return
    if args.resume:
        if not args.decision:
            parser.error("--resume requires an explicit --decision")
        Copilot(orch.state).resume(decision=args.decision, note=args.note)
    print(json.dumps(orch.run(stop_after=args.stop_after), ensure_ascii=False))


if __name__ == "__main__":
    main()
