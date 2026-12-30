import json
import os
from typing import Any, Dict, List

from framework.agents.permissions import Permissions


class MemoryWriteDenied(RuntimeError):
    pass


class MemoryStore:
    def __init__(self, path: str, writer_role: str = "orchestrator"):
        self.path = path
        self.writer_role = writer_role
        self.permissions = Permissions()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if not os.path.isfile(path):
            with open(path, "w", encoding="utf-8"):
                pass

    def load(self) -> List[Dict[str, Any]]:
        rows = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def append(self, record: Dict[str, Any], role: str) -> None:
        if role != self.writer_role:
            raise MemoryWriteDenied(f"role={role} cannot write memory")
        self.permissions.check(role, "write_memory")
        if record.get("kind") == "digest" and record.get("id"):
            with open(self.path, encoding="utf-8") as fh:
                if any(json.loads(line).get("id") == record["id"] for line in fh if line.strip()):
                    return
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
