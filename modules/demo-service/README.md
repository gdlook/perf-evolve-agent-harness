# demo-service 示例插件

本地案例：按顺序对 512 个键评分，其中只有 32 个不同的键。目标是在每项得分及其顺序完全一致的前提下，把底层计算次数降到基线的 50% 以下或等于 50%。不需要外部服务。

运行：

```bash
cd perf-evolve-agent-harness
PYTHONPATH=. python3 -m framework.orchestrator \
  --module modules/demo-service \
  --run-dir runs/demo-service/round_001 \
  --dry-run
```

`--dry-run` 用确定性角色替代模型，**仍执行本地计算**。`restore_env` 的构建记录是示例占位；`bench.json` 的调用次数和 31 次计时中位数来自本地 Python 计算，不是线上压测。运行会记录本轮记忆，并向模块 `memory/entries.jsonl` 追加 digest。去掉 `--dry-run`、换新目录并准备好对应 CLI 后，可让模型做相同范围内的决策。模型的 JSON 不合法时停止，不猜测意图。

1. Diagnoser 根据观测返回 `mechanism`。Planner 可用 `{"action":"inspect","tool":"profile_keys"}` 查询键分布，再选择 `cache` 或 `batch`。
2. Executor 只选择当前方案的参数。`implement.json` 是实际执行配置，`diff.patch` 展示它与基线的差异。插件不把模型输出当脚本运行。
3. 分别验证配置是否生效，以及空输入、负数、重复键、跨批次和逆序等六组输入的逐项结果。Verifier 独立读取证据，随后才进入测量。
4. LRU 容量 64 时计算 32 次，按 128 个键分批去重时计算 128 次；容量 16 或分批大小 32 时仍计算 512 次，门禁发出 `CONTINUE`，要求重新规划。耗时仅供参考，不作为自动化测试阈值。
5. Reviewer 接收通过门禁的候选与实测数据。只有通过复核才写 `digest`。可从 `state.json` 的 `feedback` 和 `events.jsonl` 查看重规划前的方案、原因、角色决策和探针事件。

运行 `python -m unittest tests.test_decision_loop -v` 可复验两种候选、低收益重规划、拒绝、超限、写入结果未知及损坏检查点等场景。这些测试注入了角色响应，不衡量真实大模型的正确率。
