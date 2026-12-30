# 重试、门禁与恢复

[English](retry.md) · **简体中文** · [项目首页](../README.zh-CN.md)

工具出现瞬时错误时可重试；实验未达标时可重新规划；外部写入结果不明时必须停止。三者的触发条件和处理方式不同。

## 命令失败

[RetryPolicy](../framework/workflow/retry.py)作用于模块命令，并不包裹所有模型调用。`TimeoutError`、`ConnectionError`、异常名称含 `timeout` 或消息含 `timeout`、`429` 时，归为 `TRANSIENT`。其他异常默认为 `FATAL`。普通 HTTP 5xx 不会自动触发重试。

默认**总共尝试三次**，第二、三次尝试前分别等待 2 秒和 8 秒，离线模式不等待。产物缺失、决策不合法或未处理的命令错误会中止执行。仅在 JSON 中填写 `error_class: TRANSIENT` 不会触发命令异常重试。

外部写操作应声明 `side_effect: true`。异常或进程中断可能留下持久化的 `inflight` 标记。不要盲目重试，应先在外部系统核对结果，确认安全后换用新目录。

## 异常分类与处置

原设计中的七类错误分属不同处理阶段。重试策略负责分类命令异常，编排器还会解释正式产物中的 `error_class` 字段。名称相似的结构化错误和执行异常并不等价。

| 分类 | 典型情况 | 处理方式 |
|---|---|---|
| `TRANSIENT` | 可重试的观测读取超时。 | 在次数限制内重试原命令。 |
| `RESULT_UNKNOWN` | 已声明的部署写入在提交后超时。 | 停止，查询实际结果并核对。 |
| `FATAL` | 命令失败，且没有识别到可恢复分支。 | 检查错误，修复原因后再决定是否重新执行。 |
| `CAPACITY` | 插件明确报告资源池耗尽。 | 挂起。在预算及写保护条件允许时重新规划。 |
| `NEED_HUMAN` | 角色请求确认改动范围。 | 挂起，记录明确的人工决定。 |
| `ENV_DRIFT` | 插件检测到驱动或机器变化。 | 更换运行目录，重新建立可比基线。 |
| `GATE_FAIL` | 功能不一致或门禁中止实验。 | 不自动重复同一轮测量。 |

容量不足和环境变化需要由插件识别。内核不会仅凭任意日志自动判断设备已变化或基线已失效。插件可以明确返回以下非成功结果：

```json
{"ok": false, "error_class": "ENV_DRIFT", "detail": "Loaded runtime differs from baseline"}
```

## 门禁决策

- `PASS`：示例进入独立评审。门禁通过不等于任务完成。
- `CONTINUE`：保留观测和诊断，保存反馈，作废计划及其下游检查点，再尝试新方案。Verifier 或 Reviewer 请求的 `replan` 也消耗同一预算。
- `ROLLBACK` 与 `EARLY_ABORT`：以 `GATE_FAIL` 挂起。即使门禁写入结论后非零退出也会拦截。这两个标签**不会直接回滚外部系统**。

[通用门禁](../framework/workflow/gates.py)检查功能一致性、改动生效、P99 回退及配置的 SLO。[示例门禁](../modules/demo-service/scripts/gate.py)还会检查底层调用次数比例。决策闭环可在压测前拦截未生效或功能不一致的方案。

## 暂停与恢复

计划内暂停使用 `--stop-after plan`。续跑时去掉 `--stop-after`，仅当状态是 `blocked_human` 时才使用 `--resume`。每个运行目录仅供一个进程使用。

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run --stop-after plan
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run
```

内核核对模块身份、运行模式、配置及已提交产物摘要。配置变化要换目录；已提交产物缺失或被改动会以 `CHECKPOINT_INVALID` 挂起。没有提交记录的残留文件不能跳过步骤。

## 人工决策

先查看 `state.json` 和 `events.jsonl`。未明确给出决定时，挂起的任务不会继续。CLI 即使正常退出，也可能返回 `blocked_human`，请检查 JSON 状态而非仅检查退出码。

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --hang-reason NEED_HUMAN
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --resume --decision approve --note "Scope confirmed"
```

- `approve` 仅适用于 `NEED_HUMAN`。批准意味着允许继续尝试，不会免除校验。
- `replan` 可在门禁失败、`REVIEW_REJECTED`、`CAPACITY` 或申请审批后请求新方案，仍受预算与写操作保护限制。未启用决策闭环或额度耗尽时以 `REPLAN_LIMIT` 挂起。
- `reject` 与 `terminate` 分别持久化为 `rejected` 和 `terminated`，不会自动恢复。
- `RESULT_UNKNOWN`、`CHECKPOINT_INVALID`、`ENV_DRIFT`、`REPLAN_LIMIT` 或待确认的外部写入，均不能通过批准或重规划跳过。请先核查再启动新任务。

## 按运行状态排查问题

### 有判定文件，但进程停止了

同时检查 `verdict.json` 与 `state.json`。脚本可能先写入 `ROLLBACK`，再非零退出。此时内核应保留 `blocked_human`，不能把门禁标为已完成。直接重启会再次返回挂起状态，后续需要合法的重规划请求或明确终止决定。

### 新方案没有执行

对照 `feedback` 的长度与 `max_replans`，再检查从 `plan` 开始是否有已提交的外部写操作。重规划次数仍有剩余，并不意味着可以重复外部写入。探针额度用尽只会移除探查选项，并不直接决定能否换候选。

### 机器重启后工作流挂起

再次运行前先查看 `blocked.reason`、`blocked.step` 和 `inflight`。若中断时正在写入，应查外部系统的操作记录，不能假定写入失败。若摘要不一致，保留状态和产物用于排查。不要手工标记完成，也不要从别的运行复制成功判定。
