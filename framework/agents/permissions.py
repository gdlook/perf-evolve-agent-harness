from typing import Dict, Set


class PermissionDenied(RuntimeError):
    pass


ROLE_PERMS: Dict[str, Set[str]] = {
    "orchestrator": {"write_state", "write_memory", "run_tool", "hang", "resume"},
    "diagnoser": {"read_obs", "read_memory", "write_artifact"},
    "planner": {"read_memory", "write_artifact"},
    "executor": {"write_code", "write_artifact", "run_tool"},
    "verifier": {"run_tool", "write_artifact"},
    "reviewer": {"read_obs", "write_artifact"},
    "copilot": {"hang", "resume", "read_state"},
}


class Permissions:
    def check(self, role: str, action: str) -> None:
        allowed = ROLE_PERMS.get(role, set())
        if action not in allowed:
            raise PermissionDenied(f"role={role} cannot {action}")
