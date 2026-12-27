from framework.agents.permissions import Permissions
from framework.tools.audit import append_jsonl, now_ts
from framework.workflow.state import StateStore
import os


class Copilot:
    def __init__(self, state: StateStore):
        self.state = state
        self.permissions = Permissions()

    def hang(self, reason: str, step: str, detail: str = "") -> None:
        self.permissions.check("copilot", "hang")
        self.state.data["status"] = "blocked_human"
        self.state.data["step"] = step
        self.state.data["blocked"] = {"reason": reason, "step": step, "detail": detail}
        event = {"ts": now_ts(), "event": "copilot_hang", "reason": reason, "step": step}
        self.state.data["history"].append(event)
        append_jsonl(os.path.join(self.state.run_dir, "events.jsonl"), event)
        self.state._write()

    def resume(self, decision: str, note: str = "") -> None:
        self.permissions.check("copilot", "resume")
        blocked = self.state.data.get("blocked") or {}
        self.state.data["status"] = "running"
        self.state.data["step"] = blocked.get("step", self.state.data.get("step"))
        self.state.data["copilot"] = {"decision": decision, "note": note}
        event = {"ts": now_ts(), "event": "copilot_resume", "decision": decision}
        self.state.data["history"].append(event)
        append_jsonl(os.path.join(self.state.run_dir, "events.jsonl"), event)
        self.state._write()
