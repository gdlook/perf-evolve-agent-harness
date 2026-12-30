"""Local repeated-key lookup workload. No model-generated code is executed."""
from functools import lru_cache
from statistics import median
from time import perf_counter_ns

from common import write_json

KEYS = tuple(i % 32 for i in range(512))


def evaluate(keys, candidate="baseline", parameter=0):
    calls = 0

    def fetch(key):
        nonlocal calls
        calls += 1
        # Stand-in for a deterministic per-key scoring operation.
        return sum((key * i + i * i) % 997 for i in range(1, 65))

    if candidate == "baseline":
        scores = list(map(fetch, keys))
    elif candidate == "cache" and parameter in (16, 64):
        scores = list(map(lru_cache(parameter)(fetch), keys))
    elif candidate == "batch" and parameter in (32, 128):
        scores = []
        for start in range(0, len(keys), parameter):
            block = keys[start:start + parameter]
            by_key = {k: fetch(k) for k in set(block)}
            scores.extend(by_key[k] for k in block)
    else:
        raise ValueError("unsupported lookup strategy")
    return scores, calls


def measure(config, iterations=31):
    samples = []
    for _ in range(iterations):
        start = perf_counter_ns()
        _, calls = evaluate(KEYS, **config)
        samples.append(perf_counter_ns() - start)
    return {"median_ms": median(samples) / 1e6, "iterations": iterations, "fetches": calls,
            "strategy": config.get("candidate", "baseline")}


if __name__ == "__main__":
    write_json("profile.json", {"requests": len(KEYS), "unique": len(set(KEYS)),
                               "locality": "32 keys repeated in order",
                               "cache": "parameter = LRU capacity",
                               "batch": "parameter = deduplication block size"})
