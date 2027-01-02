# Quant backtest: avoid repeated indicator computation

**English** · [简体中文](README.zh-CN.md) · [Project home](../../README.md)

The [workload](scripts/workload.py) backtests a 12-config SMA grid over 1024 fixed synthetic bars. Only 5 SMA windows (5, 10, 20, 30, 60) exist, yet the baseline recomputes 24 series. Can the engine reuse those series without changing any position, trade or equity value?

## Run the module

From the repository root with [dependencies](../../requirements.txt) installed:

```shell
python -m framework --module modules/quant-backtest --run-dir runs/quant-backtest/first --dry-run
```

Expected final output: `{"status": "completed", "step": "digest"}`. The run uses deterministic offline roles, runs the real Python backtest and appends a digest to `memory/entries.jsonl`; use a disposable copy to keep the repository clean.

## Interpret the numbers

The [gate](scripts/gate.py) compares `indicator_ops` (window-element reads while computing SMA) against the baseline; `median_ms` is reported for observation only.

| Candidate | Parameters | indicator_ops | Ratio | Gate |
|---|---|---|---|---|
| baseline | - | 667,900 | 1.000 | - |
| `cache` | 16 | 123,100 | 0.184 | PASS |
| `cache` | 2 | 597,200 | 0.894 | CONTINUE |
| `batch` | 6 | 246,200 | 0.369 | PASS |
| `batch` | 1 | 667,900 | 1.000 | CONTINUE |

`cache 16` covers all 5 unique series (5 misses, 19 hits). `cache 2` thrashes under config rotation and still recomputes 18 series. `batch 6` shares series inside each of 2 blocks; `batch 1` is equivalent to the baseline. All candidates must reproduce positions, trades, trade count, final equity and max drawdown for every config, plus six edge datasets (empty, single bar, short history, monotonic up, flat, gap).

## Reproduce a low-value candidate

The offline planner picks `cache 16` on its first attempt. To exercise replanning without changing the module:

```shell
python -m unittest tests.test_quant_backtest -v
```

The replan test injects `cache 2` for the first attempt: the effect check passes (the cache is used) and output parity holds, but ratio 0.894 exceeds the 0.5 target, so the gate returns `CONTINUE`. The planner consumes the feedback, probes the grid again and selects `batch 6`, which passes at ratio 0.369.

## Artifact guide

- `agents/diagnose.json`, `diagnosis.json`: role response vs formal mechanism with retrieved evidence.
- `profile.json`, `plan.json`, `implement.json`, `diff.patch`: grid profile, selected candidate, parameter and configuration diff.
- `effect.json`, `func.json`, `verification.json`: activation evidence, parity evidence across 12 configs x 7 datasets, verifier judgment.
- `bench.json`, `verdict.json`, `review.json`, `digest.json`: measurement, gate, independent review and final summary.

Boundary: this module verifies engine equivalence against the baseline, not whether the strategy is profitable. Synthetic data is not market data; see [baseline.yaml](baseline.yaml) for frozen semantics and rollback.
