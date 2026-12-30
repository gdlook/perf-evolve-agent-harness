#!/usr/bin/env python3
from common import read_json, write_json
from workload import KEYS, evaluate

config = read_json("implement.json")
samples = [(), (0,), (-1, 0, 7, -1), KEYS, tuple(range(129)), KEYS[::-1]]
failed = [i for i, keys in enumerate(samples) if evaluate(keys)[0] != evaluate(keys, **config)[0]]
write_json("func.json", {"ok": not failed, "cases": len(samples), "failed": failed})
