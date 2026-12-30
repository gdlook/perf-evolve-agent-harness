import os
import subprocess
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from framework.tools.audit import append_jsonl, now_ts


class JobRegistry:
    def __init__(self, run_dir: str, dry_run: bool = False, mode: str = "blind"):
        self.run_dir = run_dir
        self.dry_run = dry_run
        self.mode = mode
        self._jobs: Dict[str, Dict[str, Any]] = {}
        os.makedirs(run_dir, exist_ok=True)

    def submit(self, name: str, command: List[str], cwd: Optional[str] = None,
               timeout_s: Optional[float] = None) -> str:
        job_id = uuid.uuid4().hex[:12]
        snap = {
            "id": job_id,
            "name": name,
            "status": "running",
            "command": command,
            "started_at": now_ts(),
        }
        self._jobs[job_id] = snap
        append_jsonl(os.path.join(self.run_dir, "events.jsonl"), {"ts": now_ts(), "event": "job_started", "job_id": job_id, "name": name})

        def _run() -> None:
            env = os.environ.copy()
            env["HARNESS_RUN_DIR"] = self.run_dir
            env["HARNESS_DRY_RUN"] = "1" if self.dry_run else "0"
            env["HARNESS_MODE"] = self.mode
            try:
                proc = subprocess.run(command, cwd=cwd, capture_output=True, text=True, env=env,
                                      timeout=timeout_s)
                snap["exit_code"] = proc.returncode
                snap["stdout"] = proc.stdout
                snap["stderr"] = proc.stderr
                snap["status"] = "completed" if proc.returncode == 0 else "failed"
            except subprocess.TimeoutExpired:
                snap["status"] = "timeout"
            except OSError as exc:
                snap.update(status="failed", stderr=str(exc))
            snap["ended_at"] = now_ts()
            append_jsonl(
                os.path.join(self.run_dir, "events.jsonl"),
                {"ts": now_ts(), "event": "job_completed", "job_id": job_id, "status": snap["status"]},
            )

        thread = threading.Thread(target=_run, daemon=True)
        snap["_thread"] = thread
        thread.start()
        return job_id

    def wait(self, job_id: str, timeout_s: Optional[float] = 30) -> Dict[str, Any]:
        snap = self._jobs[job_id]
        thread: threading.Thread = snap["_thread"]
        thread.join(timeout_s)
        if thread.is_alive():
            snap["status"] = "timeout"
        public = {k: v for k, v in snap.items() if k != "_thread"}
        return public
