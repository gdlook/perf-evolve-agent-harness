import os
from typing import Tuple


def maybe_spill(run_dir: str, name: str, text: str, spill_bytes: int) -> Tuple[str, bool]:
    encoded = text.encode("utf-8")
    if len(encoded) <= spill_bytes:
        return text, False
    spill_dir = os.path.join(run_dir, "spill")
    os.makedirs(spill_dir, exist_ok=True)
    path = os.path.join(spill_dir, f"{name}.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    preview = text[:spill_bytes] + f"\n... spilled to {path}"
    return preview, True
