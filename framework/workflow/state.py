import hashlib
import json
import os
from typing import Any, Dict, Optional

import jsonschema

from framework.tools.audit import append_jsonl, now_ts

SCHEMA_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "schemas", "state.schema.json")
)


class StateStore:
    """Single-writer store. Only Orchestrator should construct and mutate this."""

    def __init__(self, run_dir: str, module_name: str):
        self.run_dir = run_dir
        self.path = os.path.join(run_dir, "state.json")
        os.makedirs(run_dir, exist_ok=True)
        if os.path.isfile(self.path):
            self.data = self._read()
            if self.data["module"] != module_name:
                raise ValueError("run directory belongs to another module")
        else:
            self.data = {
                "module": module_name,
                "step": "",
                "status": "running",
                "steps_done": {},
                "history": [],
                "baseline_ref": {},
            }
            self._write()

    def _read(self) -> Dict[str, Any]:
        with open(self.path, encoding="utf-8") as fh:
            data = json.load(fh)
        with open(SCHEMA_PATH, encoding="utf-8") as fh:
            schema = json.load(fh)
        jsonschema.validate(data, schema)
        return data

    def _write(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def mark_done(self, step: str, artifact: str, summary: str = "") -> None:
        self.data["step"] = step
        self.data.pop("inflight", None)
        self.data.pop("approval", None)
        self.data["steps_done"][step] = {
            "path": artifact, "summary": summary, "sha256": self.checksum(artifact),
        }
        event = {"ts": now_ts(), "event": "step_done", "step": step, "path": artifact}
        self.data["history"].append(event)
        append_jsonl(os.path.join(self.run_dir, "events.jsonl"), event)
        self._write()

    def mark_skipped(self, step: str, artifact: str) -> None:
        event = {"ts": now_ts(), "event": "step_skipped", "step": step, "path": artifact}
        self.data["history"].append(event)
        append_jsonl(os.path.join(self.run_dir, "events.jsonl"), event)
        self._write()

    def set_status(self, status: str) -> None:
        self.data["status"] = status
        self._write()

    def done(self, step: str) -> Optional[Dict[str, Any]]:
        return self.data["steps_done"].get(step)

    def checksum(self, artifact: str) -> str:
        digest = hashlib.sha256()
        with open(os.path.join(self.run_dir, artifact), "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def transition(self, event: str, **fields) -> None:
        record = {"event": event, "ts": now_ts(), **fields}
        self.data["history"].append(record)
        self._write()
        append_jsonl(os.path.join(self.run_dir, "events.jsonl"), record)
