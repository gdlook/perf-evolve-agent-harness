#!/usr/bin/env python3
import json
import os
import subprocess
from typing import Any, Dict, List


def run_dir() -> str:
    return os.environ["HARNESS_RUN_DIR"]


def dry_run() -> bool:
    return os.environ.get("HARNESS_DRY_RUN", "0") == "1"


def mode() -> str:
    return os.environ.get("HARNESS_MODE", "blind")


def module_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def write_json(rel: str, payload: Dict[str, Any]) -> str:
    path = os.path.join(run_dir(), rel)
    os.makedirs(os.path.dirname(path) or run_dir(), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def read_json(rel: str) -> Dict[str, Any]:
    path = os.path.join(run_dir(), rel)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, dict) else {}


def run_cmd(command: List[str], timeout_s: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout_s)


def memory_path() -> str:
    return os.path.join(module_root(), "memory", "entries.jsonl")
