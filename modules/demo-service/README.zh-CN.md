# 示例：优化重复键查询

[English](README.md) · **简体中文** · [项目首页](../../README.zh-CN.md)

[本地负载](scripts/workload.py)按输入顺序为 512 个键评分，其中只有 32 个不同的键。目标是在不改变任何得分及其位置的前提下，减少重复计算。

## 运行示例

在仓库根目录安装[依赖](../../requirements.txt)后运行：

```shell
python -m framework --module modules/demo-service --run-dir runs/demo-service/first --dry-run
```

`--dry-run` 使用确定性角色，但实际执行 Python 计算。`restore_env` 中的构建记录是占位示例，不会修改或部署线上二进制文件。运行会生成产物并向 `memory/entries.jsonl` 追加摘要。若要保持仓库干净，请使用临时副本。

## 跟踪一个候选

1. `restore_env`、`observe`、`diagnose`：准备示例，记录基线计算量并定位瓶颈。查看 `obs/summary.json` 与 `diagnosis.json`。
2. `plan`、`implement`：Planner 可请求 `profile_keys` 了解键分布，Executor 选择允许的参数。`implement.json` 驱动实际计算，`diff.patch` 展示配置差异。
3. `verify_effect`、`verify_func`、`verify`：检查三个相同键是否只需计算一次。用六组输入逐项对比基线，覆盖空输入、负数、重复键、跨批次和逆序等情况。Verifier 独立复核证据。
4. `bench`、`gate_and_decide`：基线与候选分别测量 31 次。`bench.json` 记录 `fetches` 和 `median_ms`。[门禁](scripts/gate.py)使用[调用次数比例目标](slo.yaml)，不以耗时作为通过条件。
5. `review`、`digest`：门禁 `PASS` 后，Reviewer 评审实测结果。通过后将结论写入记忆。`events.jsonl` 记录角色决策，`state.json` 保留跨轮反馈。

## 解读结果

[模块清单](module.yaml)允许两种策略。两者必须复现基线输出，且底层计算次数不得超过 512 的一半，即 256 次。

- `cache` 容量为 64：计算 32 次。LRU 缓存容纳全部不同键，是离线运行的首选方案。
- `batch` 每批 128 个键：计算 128 次。共四批，每批各有 32 个不同键。
- `cache` 容量为 16 或 `batch` 每批 32 个键：仍计算 512 次。原因分别是工作集放不下或批内没有重复键。门禁返回 `CONTINUE`，把证据交回 Planner。示例每次尝试允许一个探针，最多重新规划两次。

## 复现一次低收益候选

默认离线运行第一次就会选到合适的缓存容量。如果希望在不修改插件、不调用真实模型的情况下观察重规划，可以在仓库根目录执行这项集成测试：

```shell
python -m unittest tests.test_decision_loop.LoopTest.test_replan_uses_measured_feedback -v
```

测试使用模块临时副本。首次尝试注入容量 16 的缓存。连续重复同一键能证明缓存已生效，但真实工作集有 32 个键。遍历一轮后，每个键再次访问前都已被淘汰。因此测量仍为 512 次计算，比例为 1.0。

`CONTINUE` 将首次候选与测量结果保留在 `feedback` 中。离线 Planner 接着选择 `batch`，块大小为 128。四个块各有 32 个不同键，总计 128 次计算，比例为 0.25。这证明反馈路径可以工作，并非真实 Planner 的推理能力评测。

## 运行产物索引

- `agents/diagnose.json` 与 `diagnosis.json`：对照角色响应、正式诊断及召回证据。
- `profile.json`、`agents/plan.json`、`plan.json`：检查可选的键分布探针结果和最终选择的候选。
- `implement.json` 与 `diff.patch`：前者驱动执行，后者说明配置差异。不会把补丁应用到业务仓库。
- `effect.json`、`func.json`、`verification.json`：依次对应生效证据、输出对账和验证角色的判断。
- `bench.json`、`verdict.json`、`review.json`、`digest.json`：依次为测量、门禁、独立评审和最终摘要。发生挂起时，可能只有前几份文件。

## 回放与测试

```shell
python -m framework --module modules/demo-service --run-dir runs/demo-service/replay --mode replay --dry-run
python -m unittest tests.test_decision_loop -v
```

回放使用[观测样例](replay/baseline_obs.json)，允许检索标记为答案的记录。样例中的服务指标不是本次实测数据。测试通过注入角色响应验证不同执行路径，不衡量真实模型质量。另见[恢复说明](../../docs/retry.zh-CN.md)和[插件契约](../../docs/plugin-contract.zh-CN.md)。
