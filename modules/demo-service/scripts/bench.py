#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, write_json

write_json(
    "bench.json",
    {
        "ok": True,
        "dry_run": dry_run(),
        "qps": 800,
        "p99_ms": 12.4,
        "success_rate": 0.999,
        "note": "dry-run metrics are fixtures, not a real measurement",
    },
)
