#!/usr/bin/env python3
import difflib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import read_json, run_dir, write_json
from workload import ALLOWED

plan = read_json("plan.json")
agent = read_json("agents/implement.json")
if plan["candidate"] != agent["candidate"]:
    raise ValueError("executor changed the plan")
candidate = agent["candidate"]
parameter = agent["parameter"]
if candidate not in ALLOWED or parameter not in ALLOWED[candidate]:
    raise ValueError(f"unsupported candidate or parameter: {candidate}/{parameter}")
config = {"candidate": candidate, "parameter": parameter}
with open(os.path.join(run_dir(), "diff.patch"), "w", encoding="utf-8") as fh:
    fh.write("# local candidate patch\n")
    fh.writelines(difflib.unified_diff(
        ['{"candidate": "baseline"}\n'],
        [json.dumps(config) + "\n"],
        fromfile="a/quant.json",
        tofile="b/quant.json",
    ))
write_json("implement.json", config)
