#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import mode, read_json, write_json

diagnosis = read_json("diagnosis.json")
agent = read_json("agents/plan.json")
payload = {
    "ok": True,
    "mode": mode(),
    "target_mechanism": diagnosis.get("mechanism"),
    "candidate": agent["candidate"],
    "retrieval": [{"id": h["id"], "evidence": h["evidence"]} for h in agent["retrieval"]],
    "role": agent["role"],
    "runtime": agent["runtime"],
}
write_json("plan.json", payload)
