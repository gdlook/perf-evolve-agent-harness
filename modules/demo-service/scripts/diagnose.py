#!/usr/bin/env python3
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from common import memory_path, mode, read_json, write_json
from framework.memory.retrieval import Retriever

obs = read_json("obs/summary.json")
query = " ".join(
    str(obs.get(k, "")) for k in ("hotspot", "summary", "mechanism")
) or "server_latency"
hits = Retriever(memory_path()).search(query=query, module="demo-service", mode=mode())
mechanism = "data_fetch"
if hits:
    mechanism = hits[0].get("mechanism") or mechanism
payload = {
    "ok": True,
    "mode": mode(),
    "mechanism": mechanism,
    "observation": obs.get("summary", ""),
    "retrieval": [
        {"id": h.get("id"), "kind": h.get("kind"), "evidence": h.get("evidence"), "text": h.get("text")}
        for h in hits
    ],
}
agent = read_json("agents/diagnose.json")
if agent:
    payload["role"] = agent.get("role")
    payload["runtime"] = agent.get("runtime")
    if agent.get("retrieval"):
        payload["retrieval"] = agent.get("retrieval")
write_json("diagnosis.json", payload)
