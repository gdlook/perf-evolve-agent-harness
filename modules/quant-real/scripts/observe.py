#!/usr/bin/env python3
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, mode, module_root, write_json
from workload import CONFIGS, WINDOWS, load_dataset, run_grid

fixture = os.path.join(module_root(), "replay", "baseline_obs.json")
if mode() == "replay" and os.path.isfile(fixture):
    with open(fixture, encoding="utf-8") as fh:
        payload = json.load(fh)
    payload["source"] = "replay_fixture"
else:
    dataset = load_dataset()
    _, counter = run_grid(dataset, "baseline")
    payload = {
        "ok": True,
        "dry_run": dry_run(),
        "snapshot_id": dataset["snapshot_id"],
        "as_of": dataset["as_of"],
        "symbol": dataset["symbol"],
        "bars": len(dataset["closes"]),
        "start": dataset["dates"][0] if dataset["dates"] else None,
        "end": dataset["dates"][-1] if dataset["dates"] else None,
        "configs": len(CONFIGS),
        "unique_series": len(WINDOWS),
        "indicator_ops": counter.ops,
        "series_computes": counter.series_computes,
        "data_sha256": dataset["data_sha256"],
        "hotspot": "IndicatorWindowScan",
        "mechanism": "repeated_indicator_compute",
        "summary": (
            f"{len(CONFIGS)} grid configs share only {len(WINDOWS)} unique SMA series; "
            f"baseline recomputes {counter.series_computes} series and scans {counter.ops} window elements"
        ),
    }
write_json("obs/summary.json", payload)
