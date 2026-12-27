import json
from typing import Any, Dict, List


class Retriever:
    def __init__(self, memory_path: str):
        self.memory_path = memory_path

    def _load(self) -> List[Dict[str, Any]]:
        rows = []
        with open(self.memory_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def search(self, query: str, module: str, mode: str = "blind", limit: int = 5) -> List[Dict[str, Any]]:
        tokens = [t for t in query.lower().replace("_", " ").split() if t]
        hits = []
        for row in self._load():
            if row.get("module") not in (module, "*", None):
                continue
            if mode == "blind" and row.get("answer"):
                continue
            hay = " ".join(
                str(row.get(k, "")) for k in ("kind", "mechanism", "text", "id")
            ).lower()
            score = sum(1 for t in tokens if t in hay)
            if score or not tokens:
                item = dict(row)
                item["score"] = score
                hits.append(item)
        hits.sort(key=lambda x: (-x["score"], x.get("id", "")))
        return hits[:limit]
