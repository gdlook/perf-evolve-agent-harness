#!/usr/bin/env python3
import os
import difflib
import json

from common import read_json, run_dir, write_json

plan = read_json("plan.json")
agent = read_json("agents/implement.json")
if plan["candidate"] != agent["candidate"]:
    raise ValueError("executor changed the plan")
config = {"candidate": agent["candidate"], "parameter": agent["parameter"]}
with open(os.path.join(run_dir(), "diff.patch"), "w", encoding="utf-8") as fh:
    fh.write("# local candidate patch\n")
    fh.writelines(difflib.unified_diff(['{"candidate": "baseline"}\n'], [json.dumps(config) + "\n"],
                                       fromfile="a/lookup.json", tofile="b/lookup.json"))
write_json("implement.json", config)
