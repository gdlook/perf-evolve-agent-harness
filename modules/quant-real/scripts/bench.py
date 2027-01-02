#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import read_json, write_json
from workload import load_dataset, measure

dataset = load_dataset()
config = read_json("implement.json")
iterations = 31
baseline = measure(dataset, "baseline", 0, iterations=iterations)
current = measure(dataset, config["candidate"], config["parameter"], iterations=iterations)
write_json("bench.json", {
    "source": "local_deterministic_counter_benchmark",
    "iterations": iterations,
    "snapshot_id": dataset["snapshot_id"],
    "as_of": dataset["as_of"],
    "symbol": dataset["symbol"],
    "bars": len(dataset["closes"]),
    "start": dataset["dates"][0] if dataset["dates"] else None,
    "end": dataset["dates"][-1] if dataset["dates"] else None,
    "data_sha256": dataset["data_sha256"],
    "baseline": baseline,
    "current": current,
})
