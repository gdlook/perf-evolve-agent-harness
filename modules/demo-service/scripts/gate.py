#!/usr/bin/env python3
import os
import sys

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from common import module_root, read_json, write_json
from framework.workflow.gates import evaluate_gate

with open(os.path.join(module_root(), "slo.yaml"), encoding="utf-8") as fh:
    slo = yaml.safe_load(fh) or {}
func = read_json("func.json")
effect = read_json("effect.json")
bench = read_json("bench.json")
baseline = bench["baseline"]
verdict = evaluate_gate(
    slo=slo,
    baseline=baseline,
    current=bench["current"],
    func_ok=bool(func.get("ok")),
    effect_checked=bool(effect.get("checked")),
)
ratio = bench["current"]["fetches"] / baseline["fetches"]
if verdict["decision"] == "PASS":
    passed = ratio <= slo["max_fetch_ratio"]
    verdict.update(decision="PASS" if passed else "CONTINUE",
                   reason="FETCH_TARGET_MET" if passed else "TOO_MANY_FETCHES",
                   detail=f"fetch ratio {ratio:.3f}, target <= {slo['max_fetch_ratio']}")
verdict["ok"] = verdict["decision"] in ("PASS", "CONTINUE")
write_json("verdict.json", verdict)
if not verdict["ok"]:
    raise SystemExit(2)
