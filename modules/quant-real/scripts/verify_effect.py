#!/usr/bin/env python3
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import read_json, write_json
from workload import ALLOWED, CONFIGS, _unique_windows, load_dataset, run_grid

config = read_json("implement.json")
plan = read_json("plan.json")
dataset = load_dataset()
outputs, counter = run_grid(dataset, config["candidate"], config["parameter"])
candidate = config["candidate"]
parameter = config["parameter"]
coverage_ok = len(outputs) == len(CONFIGS) and counter.configs == len(CONFIGS)

if candidate == "cache":
    accesses = len(CONFIGS) * 2
    expected = {"accesses": accesses, "capacity": parameter}
    path_ok = coverage_ok and counter.cache_hits > 0 and (counter.cache_hits + counter.cache_misses) == accesses
elif candidate == "batch":
    expected_blocks = math.ceil(len(CONFIGS) / parameter)
    expected_series = sum(
        len(_unique_windows(CONFIGS[i:i + parameter]))
        for i in range(0, len(CONFIGS), parameter)
    )
    expected = {"blocks": expected_blocks, "series_computes": expected_series}
    path_ok = coverage_ok and counter.blocks == expected_blocks and counter.series_computes == expected_series
else:
    expected = {}
    path_ok = False

checked = bool(
    path_ok
    and candidate in ALLOWED
    and parameter in ALLOWED[candidate]
    and plan.get("candidate") == candidate
)
write_json("effect.json", {
    "ok": checked,
    "checked": checked,
    "candidate": candidate,
    "parameter": parameter,
    "configs_evaluated": len(outputs),
    "cache_hits": counter.cache_hits,
    "cache_misses": counter.cache_misses,
    "series_computes": counter.series_computes,
    "blocks": counter.blocks,
    "expected": expected,
})
