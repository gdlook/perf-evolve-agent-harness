from typing import Any, Dict, Optional


def evaluate_gate(
    slo: Dict[str, Any],
    baseline: Dict[str, Any],
    current: Dict[str, Any],
    func_ok: bool,
    effect_checked: bool,
) -> Dict[str, Any]:
    if not func_ok:
        return {"decision": "ROLLBACK", "reason": "GATE_FAIL", "detail": "functional verify failed"}
    if not effect_checked:
        return {"decision": "ROLLBACK", "reason": "GATE_FAIL", "detail": "effect verify skipped"}
    base_p99 = _num(baseline.get("p99_ms"))
    cur_p99 = _num(current.get("p99_ms"))
    if base_p99 is not None and cur_p99 is not None and cur_p99 > base_p99:
        return {"decision": "EARLY_ABORT", "reason": "GATE_FAIL", "detail": "p99 worsened"}
    slo_p99 = _num(slo.get("p99_ms"))
    slo_qps = _num(slo.get("qps"))
    slo_ok = _num(current.get("success_rate"))
    meets = True
    if slo_p99 is not None and (cur_p99 is None or cur_p99 > slo_p99):
        meets = False
    if slo_qps is not None and (_num(current.get("qps")) or 0) < slo_qps:
        meets = False
    target_ok = _num(slo.get("success_rate"))
    if target_ok is not None and (slo_ok is None or slo_ok < target_ok):
        meets = False
    if meets:
        return {"decision": "PASS", "reason": "SLO_MET", "detail": "current metrics meet slo"}
    return {"decision": "CONTINUE", "reason": "NEED_NEXT", "detail": "metrics improved or incomplete, continue evolution"}


def _num(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    return float(value)
