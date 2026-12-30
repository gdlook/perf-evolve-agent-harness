#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, mode, module_root, write_json
from workload import KEYS, evaluate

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
        "requests": len(KEYS),
        "fetches": evaluate(KEYS)[1],
        "hotspot": "FetchOp",
        "summary": "repeated keys cause redundant fetches; minimize fetch count without changing scores",
    }
write_json("obs/summary.json", payload)
