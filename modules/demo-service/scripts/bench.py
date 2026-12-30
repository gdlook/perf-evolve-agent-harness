#!/usr/bin/env python3
from common import read_json, write_json
from workload import measure

write_json("bench.json", {"source": "local_microbenchmark", "baseline": measure({}),
                          "current": measure(read_json("implement.json"))})
