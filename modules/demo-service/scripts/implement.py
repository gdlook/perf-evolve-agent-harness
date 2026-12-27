#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, read_json, run_dir, write_json

plan = read_json("plan.json")
agent = read_json("agents/implement.json")
patch_path = os.path.join(run_dir(), "diff.patch")
os.makedirs(os.path.dirname(patch_path) or run_dir(), exist_ok=True)
with open(patch_path, "w", encoding="utf-8") as fh:
    fh.write("# dry-run candidate patch\n" if dry_run() else "# implement candidate\n")
    fh.write(f"# mechanism={plan.get('target_mechanism')}\n")
    if agent.get("role"):
        fh.write(f"# role={agent.get('role')} runtime={agent.get('runtime')}\n")
write_json("implement.json", {"ok": True, "dry_run": dry_run(), "patch": "diff.patch", "role": agent.get("role")})
