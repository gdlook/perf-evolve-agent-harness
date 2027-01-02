#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import mode, read_json, write_json

obs = read_json("obs/summary.json")
agent = read_json("agents/diagnose.json")
payload = {
    "ok": True,
    "mode": mode(),
    "mechanism": agent["mechanism"],
    "observation": obs.get("summary", ""),
    "retrieval": agent["retrieval"],
    "role": agent["role"],
    "runtime": agent["runtime"],
}
write_json("diagnosis.json", payload)
