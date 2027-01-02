# Quant real snapshot: grid backtest on frozen daily bars

**English** · [简体中文](README.zh-CN.md) · [Project home](../../README.md)

Phase 1 of the real-data integration. The input is a frozen slice of quant1x `D:\RawData\day` bars: `sh600000` (浦发银行), last 1024 daily bars, 2021-11-23 to 2026-02-09, front-adjusted (qfq). Only the data source changes; grid, strategies, fees and parity semantics stay identical to the synthetic [quant-backtest module](../quant-backtest/README.md), so expected ratios are unchanged.

## Snapshot contract

- `data/snapshot_manifest.json` pins `snapshot_id=rawdata-2026-02-09`, `as_of=2026-02-09`, the slice file and its sha256, the source file sha256, bar count and date range.
- `baseline.yaml` repeats the expected snapshot fields. `restore_env` blocks with `ENV_DRIFT` if the manifest, baseline, slice checksum, bar count, date range, ordering or positive-price check disagrees.
- Rebuild the slice from RawData without touching the source:

```shell
python modules/quant-real/scripts/build_snapshot.py --raw-root D:/RawData --symbol sh600000 --bars 1024
```

## Run the module

```shell
python -m framework --module modules/quant-real --run-dir runs/quant-real/first --dry-run
```

Expected final output: `{"status": "completed", "step": "digest"}`.

| Candidate | Parameters | indicator_ops | Ratio | Gate |
|---|---|---|---|---|
| baseline | - | 667,900 | 1.000 | - |
| `cache` | 16 | 123,100 | 0.184 | PASS |
| `cache` | 2 | 597,200 | 0.894 | CONTINUE |
| `batch` | 6 | 246,200 | 0.369 | PASS |
| `batch` | 1 | 667,900 | 1.000 | CONTINUE |

All candidates must reproduce positions, trades, trade count, final equity and max drawdown for all 12 configs plus six edge datasets. `median_ms` is informational only.

## Tests

```shell
python -m unittest tests.test_quant_real -v
```

Boundary: the slice is front-adjusted. Early history in RawData can contain negative prices or adjusted volume; this phase uses a recent window with positive prices and does not yet model real fees, T+1, lot size or a real engine. Strategy profitability is out of scope; the module verifies engine equivalence against the baseline.
