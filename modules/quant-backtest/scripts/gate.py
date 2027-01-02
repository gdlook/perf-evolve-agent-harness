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
current = bench["current"]
verdict = evaluate_gate(
    slo=slo,
    baseline=baseline,
    current=current,
    func_ok=bool(func.get("ok")),
    effect_checked=bool(effect.get("checked")),
)
base_ops = baseline["indicator_ops"]
cur_ops = current["indicator_ops"]
ratio = cur_ops / base_ops if base_ops else 0.0
if verdict["decision"] == "PASS":
    passed = ratio <= slo["max_indicator_op_ratio"]
    verdict.update(
        decision="PASS" if passed else "CONTINUE",
        reason="INDICATOR_OP_TARGET_MET" if passed else "TOO_MANY_INDICATOR_OPS",
        detail=f"indicator op ratio {ratio:.3f}, target <= {slo['max_indicator_op_ratio']}",
    )
verdict["ok"] = verdict["decision"] in ("PASS", "CONTINUE")
verdict["baseline_ops"] = base_ops
verdict["current_ops"] = cur_ops
verdict["ratio"] = round(ratio, 6)
write_json("verdict.json", verdict)
if not verdict["ok"]:
    raise SystemExit(2)
