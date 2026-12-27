from typing import Any, Dict, List, Optional

from framework.memory.retrieval import Retriever


class ContextAssembler:
    def __init__(self, mode: str = "blind"):
        self.mode = mode

    def build(
        self,
        role: str,
        task_state: Dict[str, Any],
        observation_summary: str,
        evidence_refs: List[str],
        retriever: Optional[Retriever] = None,
        query: str = "",
    ) -> Dict[str, Any]:
        retrieval = []
        if retriever is not None:
            retrieval = retriever.search(
                query=query or observation_summary,
                module=str(task_state.get("module", "")),
                mode=self.mode,
            )
        return {
            "role": role,
            "mode": self.mode,
            "task_state": {
                "module": task_state.get("module"),
                "step": task_state.get("step"),
                "slo": task_state.get("slo"),
                "baseline": task_state.get("baseline"),
                "status": task_state.get("status"),
            },
            "observation_summary": observation_summary,
            "evidence_refs": list(evidence_refs),
            "retrieval": [
                {
                    "id": hit.get("id"),
                    "kind": hit.get("kind"),
                    "text": hit.get("text"),
                    "evidence": hit.get("evidence"),
                }
                for hit in retrieval
            ],
        }
