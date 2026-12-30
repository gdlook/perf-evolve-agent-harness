#!/usr/bin/env python3
import json
import os
import sys

step = sys.argv[1]
run_dir = os.environ["HARNESS_RUN_DIR"]
artifact = sys.argv[2]
path = os.path.join(run_dir, artifact)
os.makedirs(os.path.dirname(path) or run_dir, exist_ok=True)
with open(path, "w", encoding="utf-8") as fh:
    payload = {"step": step, "ok": True}
    if step == "gate_and_decide":
        payload["decision"] = "PASS"
    json.dump(payload, fh)
print(f"wrote {path}")
