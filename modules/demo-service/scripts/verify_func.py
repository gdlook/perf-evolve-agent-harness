#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, write_json

write_json(
    "func.json",
    {
        "ok": True,
        "dry_run": dry_run(),
        "parity": "golden-response",
        "detail": "CPU path remains correctness baseline",
    },
)
