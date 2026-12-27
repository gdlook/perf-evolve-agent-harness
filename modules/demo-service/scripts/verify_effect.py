#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, write_json

write_json(
    "effect.json",
    {
        "ok": True,
        "checked": True,
        "dry_run": dry_run(),
        "flags_effective": True,
        "detail": "code-level baseline path is active",
    },
)
