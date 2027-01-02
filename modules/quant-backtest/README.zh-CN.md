# 量化回测：避免指标重复计算

**简体中文** · [English](README.md) · [项目主页](../../README.zh-CN.md)

[工作负载](scripts/workload.py)在 1024 根固定合成 K 线上运行 12 组参数的 SMA 网格回测。实际只有 5 个 SMA 窗口（5、10、20、30、60），基线却重复计算了 24 条序列。能否在不改变任何仓位、成交和权益的前提下复用这些序列？

## 运行模块

在仓库根目录、已安装[依赖](../../requirements.txt)的环境下：

```shell
python -m framework --module modules/quant-backtest --run-dir runs/quant-backtest/first --dry-run
```

预期终态输出：`{"status": "completed", "step": "digest"}`。离线角色是确定性 fixture，但真实 Python 回测会执行，并在 `memory/entries.jsonl` 追加 digest；需要干净仓库请使用临时副本。

## 解读数字

[门禁](scripts/gate.py)按 `indicator_ops`（计算 SMA 时读取的窗口元素次数）与基线比较；`median_ms` 仅作观测。

| 候选 | 参数 | indicator_ops | 相对基线 | 门禁 |
|---|---|---|---|---|
| 基线 | - | 667,900 | 1.000 | - |
| `cache` | 16 | 123,100 | 0.184 | PASS |
| `cache` | 2 | 597,200 | 0.894 | CONTINUE |
| `batch` | 6 | 246,200 | 0.369 | PASS |
| `batch` | 1 | 667,900 | 1.000 | CONTINUE |

`cache 16` 覆盖全部 5 条唯一序列（5 次未命中、19 次命中）；`cache 2` 在配置轮转下反复淘汰，仍需重算 18 条序列。`batch 6` 在 2 个块内共享序列，`batch 1` 退化为基线。所有候选必须在 12 组配置上复现逐 bar 仓位、成交列表、成交笔数、期末权益和最大回撤，并通过 6 个边界数据集（空序列、单 bar、历史不足、单调上涨、横盘、跳空）。

## 复现低价值候选

离线规划器首次会选择 `cache 16`。无需改动模块即可验证 replan 路径：

```shell
python -m unittest tests.test_quant_backtest -v
```

replan 测试在首次尝试注入 `cache 2`：生效检查通过（缓存确实被使用）、输出等价性通过，但 ratio 0.894 超过 0.5 目标，门禁返回 `CONTINUE`。规划器消费 feedback、再次探测网格并改选 `batch 6`，以 0.369 通过。

## 产物指南

- `agents/diagnose.json`、`diagnosis.json`：角色响应与正式机制说明及检索证据。
- `profile.json`、`plan.json`、`implement.json`、`diff.patch`：网格画像、选定候选、参数与配置差异。
- `effect.json`、`func.json`、`verification.json`：生效证据、12 配置 × 7 数据集等价证据、验证者判断。
- `bench.json`、`verdict.json`、`review.json`、`digest.json`：测量、门禁、独立复核与最终摘要。

边界：本模块只验证引擎相对基线的等价性，不验证策略是否盈利；合成数据不是真实行情。冻结的语义与回滚方式见 [baseline.yaml](baseline.yaml)。
