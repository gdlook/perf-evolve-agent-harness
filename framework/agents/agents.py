import json
import os
from typing import Any, Dict, List, Optional

from framework.agents.permissions import Permissions
from framework.agents.runtime import AgentRuntime, build_runtime
from framework.memory.context import ContextAssembler
from framework.memory.retrieval import Retriever


class RoleAgent:
    def __init__(
        self,
        role: str,
        runtime: Optional[AgentRuntime] = None,
        retriever: Optional[Retriever] = None,
        mode: str = "blind",
        runtime_map: Optional[Dict[str, str]] = None,
    ):
        self.role = role
        self.runtime = build_runtime(role, runtime, runtime_map=runtime_map)
        self.retriever = retriever
        self.mode = mode
        self.runtime_map = runtime_map or {}
        self.permissions = Permissions()
        self.assembler = ContextAssembler(mode=mode)

    def run(
        self,
        task_state: Dict[str, Any],
        query: str,
        output_path: str,
        evidence_refs: List[str],
        observation_summary: str,
    ) -> Dict[str, Any]:
        self.permissions.check(self.role, "write_artifact")
        context = self.assembler.build(
            role=self.role,
            task_state=task_state,
            observation_summary=observation_summary,
            evidence_refs=evidence_refs,
            retriever=self.retriever,
            query=query,
        )
        result = self.runtime.invoke(self.role, context)
        payload = dict(result)
        payload["role"] = self.role
        payload["runtime"] = self.runtime.name
        payload["mode"] = self.mode
        payload["retrieval"] = list(context.get("retrieval") or [])
        if "mechanism" not in payload:
            for hit in payload["retrieval"]:
                if hit.get("kind") in ("method", "verified") and hit.get("text"):
                    payload["mechanism"] = hit.get("id") or hit.get("text")
                    break
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return payload
