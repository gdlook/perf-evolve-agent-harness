# Demo: optimize repeated lookups

**English** · [简体中文](README.zh-CN.md) · [Project home](../../README.md)

The [workload](scripts/workload.py) scores 512 keys in input order. Only 32 keys are distinct. Can we avoid repeated computation without changing any score or its position?

## Run the demo

From the repository root with [dependencies](../../requirements.txt) installed:

```shell
python -m framework --module modules/demo-service --run-dir runs/demo-service/first --dry-run
```

`--dry-run` uses deterministic roles, but the Python workload actually runs. The build entry in `restore_env` is a placeholder. No production binary is modified or deployed. The run writes artifacts and appends a digest to `memory/entries.jsonl`. Use a disposable copy to keep the repository clean.

## Follow one candidate

1. `restore_env`, `observe`, `diagnose`: prepare the demo, capture baseline work and identify the bottleneck. Inspect `obs/summary.json` and `diagnosis.json`.
2. `plan`, `implement`: the planner may request `profile_keys` to inspect key distribution. The executor chooses a permitted parameter. `implement.json` drives the workload; `diff.patch` illustrates the configuration change.
3. `verify_effect`, `verify_func`, `verify`: check that three identical keys need only one fetch. Compare all scores against the baseline on six inputs, including empty, negative, repeated, cross-batch and reversed cases. The verifier independently reviews the evidence.
4. `bench`, `gate_and_decide`: measure baseline and candidate over 31 iterations each. `bench.json` contains `fetches` and `median_ms`. The [gate](scripts/gate.py) uses the [fetch ratio target](slo.yaml), not wall-clock time.
5. `review`, `digest`: after `PASS`, the reviewer evaluates the measured result. An accepted run records the outcome in memory. `events.jsonl` records role decisions; `state.json` retains feedback across attempts.

## Interpret the numbers

The [manifest](module.yaml) allows two strategies. Both must reproduce the baseline output and perform at most 256 underlying computations, half of 512.

- `cache`, capacity 64: 32 fetches. All distinct keys fit in the LRU cache. This is the first offline choice.
- `batch`, block size 128: 128 fetches. Each of four blocks contains 32 unique keys.
- `cache` with 16 entries or `batch` with 32 keys: 512 fetches. The working set exceeds the cache, or each block has no duplicates. The gate returns `CONTINUE`, sending evidence back to the planner. The demo allows one probe per attempt and two replans.

## Reproduce a low-value candidate

The default offline run chooses a good cache size on its first attempt. To exercise replanning without changing the module or calling a live model, run the focused integration test from the repository root:

```shell
python -m unittest tests.test_decision_loop.LoopTest.test_replan_uses_measured_feedback -v
```

The test runs a temporary copy of the module. It injects a 16-entry cache for the first attempt. A short sequence of identical keys proves the cache is active, but the real working set has 32 keys. After one traversal every key has been evicted before reuse. The benchmark therefore reports 512 fetches and the ratio is 1.0.

`CONTINUE` preserves the first candidate and measurements in `feedback`. The offline planner then chooses `batch` with blocks of 128 keys. Four blocks times 32 unique keys yield 128 fetches, a ratio of 0.25. This demonstrates a working feedback path; it does not measure the reasoning quality of a live planner.

## Artifact guide

- `agents/diagnose.json` and `diagnosis.json`: compare the role response with the formal explanation and retrieved evidence.
- `profile.json`, `agents/plan.json` and `plan.json`: inspect the optional key profile and the candidate actually chosen.
- `implement.json` and `diff.patch`: the first drives execution; the second explains the configuration change. The patch is not applied to a service repository.
- `effect.json`, `func.json`, `verification.json`: separate evidence of activation, output parity and the verifier's judgment.
- `bench.json`, `verdict.json`, `review.json`, `digest.json`: measurement, gate, independent review and final summary. A blocked run may have only a prefix of these files.

## Replay and test

```shell
python -m framework --module modules/demo-service --run-dir runs/demo-service/replay --mode replay --dry-run
python -m unittest tests.test_decision_loop -v
```

Replay loads [the observation fixture](replay/baseline_obs.json) and permits marked answers in retrieval. Its service metrics are examples, not current measurements. The tests inject role responses to exercise different paths. They do not measure live model quality. See [recovery](../../docs/retry.md) and [plugin contracts](../../docs/plugin-contract.md).
