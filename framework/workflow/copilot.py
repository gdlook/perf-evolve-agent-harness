from framework.agents.permissions import Permissions
from framework.workflow.state import StateStore


class Copilot:
    def __init__(self, state: StateStore):
        self.state = state
        self.permissions = Permissions()

    def hang(self, reason: str, step: str, detail: str = "") -> None:
        self.permissions.check("copilot", "hang")
        if self.state.data["status"] in ("blocked_human", "rejected", "terminated", "completed"):
            raise ValueError("cannot replace an existing block or terminal decision")
        self.state.data["status"] = "blocked_human"
        self.state.data["step"] = step
        self.state.data["blocked"] = {"reason": reason, "step": step, "detail": detail}
        self.state.transition("copilot_hang", reason=reason, step=step, detail=detail)

    def resume(self, decision: str, note: str = "") -> None:
        self.permissions.check("copilot", "resume")
        blocked = self.state.data.get("blocked") or {}
        if self.state.data["status"] != "blocked_human" or not blocked:
            raise ValueError("no pending approval")
        if decision not in ("approve", "reject", "replan", "terminate"):
            raise ValueError(f"unknown decision: {decision}")
        reason = blocked["reason"]
        if decision in ("approve", "replan") and (
            reason in ("RESULT_UNKNOWN", "CHECKPOINT_INVALID", "ENV_DRIFT", "REPLAN_LIMIT")
            or self.state.data.get("inflight")
        ):
            raise ValueError("reconcile the external result or checkpoint before starting a new run")
        if decision == "approve" and reason != "NEED_HUMAN":
            raise ValueError("approval cannot override failed checks")
        self.state.data.pop("blocked")
        self.state.data["status"] = {"reject": "rejected", "terminate": "terminated"}.get(decision, "running")
        if decision == "replan":
            self.state.data["replan"] = {"step": blocked["step"], "reason": note or blocked.get("detail") or reason}
        elif decision == "approve":
            self.state.data["approval"] = {"step": blocked["step"], "note": note}
        self.state.data["step"] = blocked.get("step", self.state.data.get("step"))
        self.state.data["copilot"] = {"decision": decision, "note": note}
        self.state.transition("copilot_resume", decision=decision, step=blocked["step"], note=note)
