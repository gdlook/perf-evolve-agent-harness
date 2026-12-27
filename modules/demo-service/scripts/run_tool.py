#!/usr/bin/env python3
"""Demo service tools. Command strings stay in this module."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, run_cmd, write_json

TOOLS = {
    "build": ["python3", "-c", "print('build demo-service')"],
    "export_model": ["python3", "-c", "print('export demo-service model')"],
    "upload": ["python3", "-c", "print('upload demo-service')"],
    "deploy": ["python3", "-c", "print('deploy demo-service')"],
    "traffic": ["python3", "-c", "print('replay demo-service traffic')"],
    "bench": ["python3", "-c", "print('bench demo-service')"],
    "flamegraph": ["python3", "-c", "print('flamegraph demo-service')"],
    "profile": ["python3", "-c", "print('profile demo-service')"],
    "verify_func": ["python3", "-c", "print('verify demo-service')"],
    "verify_md5": ["python3", "-c", "print('md5 demo-service')"],
}


def main() -> None:
    name = sys.argv[1]
    if name not in TOOLS:
        raise SystemExit(f"unknown tool {name}")
    payload = {"tool": name, "command": TOOLS[name], "dry_run": dry_run(), "ok": True}
    if not dry_run():
        proc = run_cmd(TOOLS[name], timeout_s=30)
        payload["exit_code"] = proc.returncode
        payload["ok"] = proc.returncode == 0
        payload["stdout"] = (proc.stdout or "")[:500]
        if proc.returncode != 0:
            write_json(f"tools/{name}.json", payload)
            raise SystemExit(proc.returncode)
    write_json(f"tools/{name}.json", payload)


if __name__ == "__main__":
    main()
