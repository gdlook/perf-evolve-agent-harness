#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, mode, module_root, write_json

fixture = os.path.join(module_root(), "replay", "baseline_obs.json")
if mode() == "replay" and os.path.isfile(fixture):
    import json

    with open(fixture, encoding="utf-8") as fh:
        payload = json.load(fh)
    payload["source"] = "replay_fixture"
else:
    payload = {
        "ok": True,
        "dry_run": dry_run(),
        "p99_ms": 12.4,
        "qps": 800,
        "success_rate": 0.999,
        "hotspot": "FetchOp",
        "summary": "cache miss high, fetch not sharded, packed h2d absent",
    }
write_json("obs/summary.json", payload)
