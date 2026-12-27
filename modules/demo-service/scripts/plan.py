#!/usr/bin/env python3
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from common import memory_path, mode, read_json, write_json
from framework.memory.retrieval import Retriever

diagnosis = read_json("diagnosis.json")
query = diagnosis.get("mechanism") or "baseline"
hits = Retriever(memory_path()).search(query=query, module="demo-service", mode=mode())
payload = {
    "ok": True,
    "mode": mode(),
    "target_mechanism": diagnosis.get("mechanism"),
    "candidate": "rediscover_from_measurement",
    "retrieval": [{"id": h.get("id"), "evidence": h.get("evidence")} for h in hits],
    "note": "plan uses current observation and retrieval, not hidden historical answers in blind mode",
}
agent = read_json("agents/plan.json")
if agent:
    payload["role"] = agent.get("role")
    payload["runtime"] = agent.get("runtime")
write_json("plan.json", payload)
