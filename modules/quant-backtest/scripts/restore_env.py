#!/usr/bin/env python3
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, module_root, write_json
from workload import CONFIGS, dataset_csv_text, data_path, generate_ohlcv, load_dataset

path = data_path()
if not os.path.isfile(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(dataset_csv_text(generate_ohlcv()))

dataset = load_dataset()
with open(os.path.join(module_root(), "baseline.yaml"), encoding="utf-8") as fh:
    baseline = yaml.safe_load(fh) or {}
expected = baseline.get("data_sha256")
if expected and dataset["data_sha256"] != expected:
    write_json("env.json", {
        "ok": False,
        "error_class": "ENV_DRIFT",
        "detail": "dataset checksum mismatch",
        "expected": expected,
        "actual": dataset["data_sha256"],
    })
    raise SystemExit(1)

write_json("env.json", {
    "ok": True,
    "dry_run": dry_run(),
    "bars": len(dataset["closes"]),
    "configs": len(CONFIGS),
    "data_sha256": dataset["data_sha256"],
    "baseline": "modules/quant-backtest/baseline.yaml",
    "code_level_restore": True,
})
