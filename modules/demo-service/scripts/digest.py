#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import mode, read_json, write_json

write_json(
    "digest.json",
    {
        "ok": True,
        "mode": mode(),
        "diagnosis": read_json("diagnosis.json").get("mechanism"),
        "verdict": read_json("verdict.json").get("decision"),
    },
)
