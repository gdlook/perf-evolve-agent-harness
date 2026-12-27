import os
import subprocess
import time
from typing import Any, Dict, List, Optional

from framework.errors import ToolDenied
from framework.tools.audit import append_jsonl, now_ts
from framework.tools.spill import maybe_spill


class ToolRunner:
    def __init__(
        self,
        run_dir: str,
        spill_bytes: int = 8192,
        allow_execute: bool = True,
        dry_run: bool = False,
        mode: str = "blind",
    ):
        self.run_dir = run_dir
        self.spill_bytes = spill_bytes
        self.allow_execute = allow_execute
        self.dry_run = dry_run
        self.mode = mode
        os.makedirs(run_dir, exist_ok=True)

    def run(
        self,
        name: str,
        command: List[str],
        role: str = "orchestrator",
        timeout_s: Optional[float] = 60,
        cwd: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self.allow_execute:
            raise ToolDenied(f"tool execution denied for role={role} name={name}")
        started = time.time()
        env = os.environ.copy()
        env["HARNESS_RUN_DIR"] = self.run_dir
        env["HARNESS_DRY_RUN"] = "1" if self.dry_run else "0"
        env["HARNESS_MODE"] = self.mode
        proc = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
        )
        duration = time.time() - started
        stdout_preview, spilled_out = maybe_spill(self.run_dir, f"{name}.stdout", proc.stdout or "", self.spill_bytes)
        stderr_preview, spilled_err = maybe_spill(self.run_dir, f"{name}.stderr", proc.stderr or "", self.spill_bytes)
        record = {
            "ts": now_ts(),
            "role": role,
            "name": name,
            "command": command,
            "exit_code": proc.returncode,
            "duration_s": round(duration, 4),
            "error_class": None if proc.returncode == 0 else "FATAL",
            "spilled": spilled_out or spilled_err,
            "stdout_preview": stdout_preview,
            "stderr_preview": stderr_preview,
        }
        append_jsonl(os.path.join(self.run_dir, "tool_call.jsonl"), record)
        result = dict(record)
        result["stdout"] = proc.stdout
        result["stderr"] = proc.stderr
        return result
