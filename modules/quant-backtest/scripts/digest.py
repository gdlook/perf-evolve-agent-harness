#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import mode, read_json, write_json

plan = read_json("plan.json")
implement = read_json("implement.json")
verdict = read_json("verdict.json")
bench = read_json("bench.json")
base_ops = bench.get("baseline", {}).get("indicator_ops")
cur_ops = bench.get("current", {}).get("indicator_ops")
write_json("digest.json", {
    "ok": True,
    "mode": mode(),
    "diagnosis": read_json("diagnosis.json").get("mechanism"),
    "candidate": plan.get("candidate"),
    "parameter": implement.get("parameter"),
    "verdict": verdict.get("decision"),
    "indicator_op_ratio": round(cur_ops / base_ops, 4) if base_ops else None,
})
