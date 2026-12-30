#!/usr/bin/env python3
from common import read_json, write_json
from workload import evaluate

config = read_json("implement.json")
_, calls = evaluate([9, 9, 9], **config)
checked = calls == 1 and config["candidate"] == read_json("plan.json")["candidate"]
write_json("effect.json", {"ok": checked, "checked": checked, "identical_key_fetches": calls})
