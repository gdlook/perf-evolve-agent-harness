#!/usr/bin/env python3
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, write_json

tool = os.path.join(os.path.dirname(__file__), "run_tool.py")
proc = subprocess.run([sys.executable, tool, "build"], capture_output=True, text=True)
if proc.returncode != 0:
    sys.stderr.write(proc.stderr or proc.stdout or "build tool failed")
    raise SystemExit(proc.returncode)

payload = {
    "ok": True,
    "dry_run": dry_run(),
    "baseline": "modules/demo-service/baseline.yaml",
    "code_level_restore": True,
}
if not dry_run():
    payload["note"] = "real restore uses the code-level baseline workspace"
write_json("env.json", payload)
