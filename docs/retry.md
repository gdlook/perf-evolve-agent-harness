# 重试与异常

内核把失败分成七类。Orchestrator 执行每一步时走 `RetryPolicy`：只有 `TRANSIENT` 会自动重试。

## 错误类与动作

| 错误类 | 典型情况 | 动作 |
|---|---|---|
| TRANSIENT | 超时、连接失败、429、5xx | 最多 3 次；非 dry-run 时按 2s / 8s / 30s 退避 |
| RESULT_UNKNOWN | 发布、流量切换、改配置等写操作超时 | 禁止自动重试，改为查证 |
| FATAL | 编译失败、开关未生效、未知异常 | 立即失败 |
| CAPACITY | pool exhausted、OOM | 换参数后作为新实验 |
| NEED_HUMAN | 触及高风险约束或方向冲突 | 挂起等待 Copilot |
| ENV_DRIFT | 换机、换驱动、换运行时 | 作废 baseline |
| GATE_FAIL | 一致性校验失败、跳过生效校验、p99 恶化 | 回滚后进入下一候选，不重试刷指标 |

## 当前实现

- `classify_error()` 把 `TimeoutError`、`ConnectionError`，以及异常名或文本中带 `timeout` / `429` 的情况归为 `TRANSIENT`，其余归为 `FATAL`。
- 标记为 `side_effect: true` 的命令会以 `RESULT_UNKNOWN` 策略执行，禁止自动重试。插件可以在正式 JSON 中明确返回 `error_class`，包括 `ENV_DRIFT`、`CAPACITY`、`NEED_HUMAN`、`GATE_FAIL`、`RESULT_UNKNOWN`，由编排器挂起。其他未识别错误按失败处理。
- dry-run 时退避间隔为 0，便于单测和本地闭环。
- 某步命令退出码非 0，或命令结束后产物仍不存在，Orchestrator 会失败并停止本轮。

## 门禁与重试的边界

- 一致性校验失败：`ROLLBACK`
- 跳过生效校验：`ROLLBACK`
- p99 相对基线恶化：`EARLY_ABORT`
- 指标达到 SLO：`PASS`
- 有改善但未达 SLO：`CONTINUE`

`ROLLBACK` 和 `EARLY_ABORT` 都表示本轮被门禁拦住。即使脚本写完失败判定后以非零状态退出，内核也会保存挂起原因，而非跳过门禁。它们不是可重试错误，也不代表已实际回滚外部系统。

## Copilot

需要人工介入时，用 `--hang-reason` 把状态写成 `blocked_human`。恢复时用 `--resume --decision approve`，然后从原步骤继续。挂起期间不推进后续步骤。

主循环也会自动挂起：

- 步骤产物里 `need_human=true` 或 `decision=NEED_HUMAN`
- `gate_and_decide` 给出 `ROLLBACK` 或 `EARLY_ABORT`，原因记为 `GATE_FAIL`

处于 `blocked_human` 时，直接 `run()` 会立即返回，不会继续执行后续步骤。`--resume` 必须显式给出 `--decision`，可附 `--note`：

- `approve` 只允许恢复 `NEED_HUMAN`，重新执行未提交步骤，不覆盖门禁失败。
- `reject` / `terminate` 进入持久终态，不再续跑。
- `replan` 在预算内保留已验证的观测与诊断，重新规划。无决策循环或超出预算时挂起。
- 写结果不明、环境漂移或检查点不一致需要人工核查，不能用批准或重规划跳过。核实后用新目录启动。
