# 量化真实快照：冻结日线上的网格回测

**简体中文** · [English](README.md) · [项目主页](../../README.zh-CN.md)

真实数据接入的第一阶段。输入是从 quant1x `D:\RawData\day` 冻结的日线切片：`sh600000`（浦发银行）最近 1024 根日线，2021-11-23 至 2026-02-09，前复权（qfq）。只替换数据源，网格、策略、费用与等价语义与合成数据模块 [quant-backtest](../quant-backtest/README.zh-CN.md) 完全一致，因此预期比值不变。

## 快照契约

- `data/snapshot_manifest.json` 固定记录 `snapshot_id=rawdata-2026-02-09`、`as_of=2026-02-09`、切片文件及其 sha256、源文件 sha256、条数与日期区间。
- `baseline.yaml` 重复登记期望的快照字段。manifest、基线、切片哈希、条数、日期区间、递增性或正价检查任一不符，`restore_env` 会写入 `ENV_DRIFT` 并阻塞。
- 需要从 RawData 重建切片时（不会修改源目录）：

```shell
python modules/quant-real/scripts/build_snapshot.py --raw-root D:/RawData --symbol sh600000 --bars 1024
```

## 运行模块

```shell
python -m framework --module modules/quant-real --run-dir runs/quant-real/first --dry-run
```

预期终态输出：`{"status": "completed", "step": "digest"}`。

| 候选 | 参数 | indicator_ops | 相对基线 | 门禁 |
|---|---|---|---|---|
| 基线 | - | 667,900 | 1.000 | - |
| `cache` | 16 | 123,100 | 0.184 | PASS |
| `cache` | 2 | 597,200 | 0.894 | CONTINUE |
| `batch` | 6 | 246,200 | 0.369 | PASS |
| `batch` | 1 | 667,900 | 1.000 | CONTINUE |

所有候选必须在 12 组配置和 6 个边界数据集上复现逐 bar 仓位、成交列表、成交笔数、期末权益与最大回撤；`median_ms` 仅作观测。

## 测试

```shell
python -m unittest tests.test_quant_real -v
```

边界：切片为前复权数据，RawData 早期历史可能出现负价或复权后的成交量/成交额，本阶段选用正价区间，且尚未接入真实费用、T+1、整手和真实引擎。本模块只验证引擎相对基线的等价性，不评估策略盈利性。
