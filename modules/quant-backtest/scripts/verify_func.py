#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import read_json, write_json
from workload import CONFIGS, compare_outputs, edge_datasets, load_dataset, run_grid

config = read_json("implement.json")
dataset = load_dataset()
cases = {"full_1024": {"opens": dataset["opens"], "closes": dataset["closes"]}}
cases.update(edge_datasets(dataset))

failed = []
max_abs = 0.0
comparisons = 0
for name, ds in cases.items():
    base_outputs, _ = run_grid(ds, "baseline", 0)
    cand_outputs, _ = run_grid(ds, config["candidate"], config["parameter"])
    for cfg in CONFIGS:
        key = cfg["key"]
        diffs, diff_max = compare_outputs(base_outputs[key], cand_outputs[key])
        comparisons += 1
        max_abs = max(max_abs, diff_max)
        if diffs:
            failed.extend(f"{name}:{key}:{d}" for d in diffs[:2])

write_json("func.json", {
    "ok": not failed,
    "configs": len(CONFIGS),
    "datasets": len(cases),
    "comparisons": comparisons,
    "failed_count": len(failed),
    "failed": failed[:10],
    "max_abs_diff": max_abs,
    "tolerance": 1e-9,
})
