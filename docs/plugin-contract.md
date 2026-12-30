# 插件契约

其他模块接入时只新增 `modules/<name>/`，不改内核。内核通过模块清单加载步骤、命令、SLO 和基线。

## 必填文件

- `module.yaml`：模块名、代码根、服务名、步骤、Runtime 映射
- `commands.yaml`：每步命令、产物路径、超时、角色、是否长任务
- `slo.yaml`：模块自己的目标，例如 `qps`、`p99_ms`、`success_rate`
- `baseline.yaml`：可执行基线

可选文件：

- `memory/entries.jsonl`：模块记忆，供诊断和方案检索
- `replay/`：回放夹具
- `scripts/`：各步脚本
- `README.md`：模块用法

## module.yaml

至少包含 `name`。常用字段：

- `code_root`：模块对应代码根
- `service`：服务名
- `commands` / `slo` / `baseline`：相对模块目录的文件名
- `steps`：本模块启用的工作流步骤；省略时使用内核默认 10 步
- `runtime`：角色到 CLI / 模型后端的映射。内核会按该映射为对应 Role Agent 选择 Runtime；未声明时使用默认 `codex` / `claude`

默认步骤：

1. `restore_env`
2. `observe`
3. `diagnose`
4. `plan`
5. `implement`
6. `verify_effect`
7. `verify_func`
8. `bench`
9. `gate_and_decide`
10. `digest`

## commands.yaml

每个步骤至少声明：

- `command`：字符串数组
- `artifact`：相对本轮 `run-dir` 的产物路径

可选字段：

- `timeout_s`：超时秒数
- `long_running`：是否走后台 jobs
- `role`：执行角色，默认 `orchestrator`。若为 `diagnoser` / `planner` / `executor` / `verifier` / `reviewer`，Orchestrator 会先调用对应 Role Agent，并按模块 `runtime` 映射选择模型

非零退出不能表示成功。正式 JSON 产物须是非空对象；`ok: false`、失败门禁、待人工确认不能当成成功。已提交步骤在 `state.json` 记录产物路径和 SHA-256，重启时逐项核对。未提交文件不能续跑跳步。不同命令的 `artifact` 必须不同。每个目录限一个写者，切换模块、配置或模式请新建目录。

外部写操作必须显式标记 `side_effect: true`。内核在调用前持久化 `inflight`，不自动重试写命令；超时、异常或进程中断后按 `RESULT_UNKNOWN` 挂起。已完成外部写的步骤也不会被重规划自动重放。外部系统仍需自己实现幂等与结果查证。

## 可选 decision_loop

参考 [示例清单](../modules/demo-service/module.yaml)。在默认步骤中加入 `verify`（在 `verify_func` 后）和 `review`（在 `gate_and_decide` 后）。这两个步骤配置 `decision_only: true`、`role` 和 `artifact`，不配置 `command`。`candidates` 是候选名到允许参数列表的映射。`probes` 引用 `commands.yaml` 中独立的只读命令，返回不超过 8 KiB 的 JSON 对象。

- `diagnoser` 输出 `{"mechanism":"..."}`。插件将诊断写入 `diagnosis.json`。
- `planner` 输出 `{"candidate":"cache"}` 或 `{"action":"inspect","tool":"profile_keys"}`。每个探针每轮最多一次，且受 `max_inspections` 限制（默认 2，上限 5）。探针结果放进下一次请求的 `observations`。正式 `plan.json` 必须保留 `candidate`。
- `executor` 输出 `{"candidate":"cache","parameter":64}`。必须与计划一致，参数不得超出候选范围。插件从 `agents/implement.json` 读取并落实决策。
- `verifier` 和 `reviewer` 分别输出 `{"decision":"accept","reason":"..."}`，也可以选择 `replan` 或 `reject`。两者是独立调用，不能覆盖确定性校验失败。`verify_effect` 需要 `checked: true`，`verify_func` 需要 `ok: true`。门禁必须明确给出 `PASS`、`CONTINUE`、`ROLLBACK` 或 `EARLY_ABORT`。
- 任一角色可请求 `{"action":"ask_human","reason":"..."}`。人工同意后重新调用该角色，并在 `approval` 中传递审批意见。角色上下文包含已提交的 `evidence`、历史 `feedback`、当前 `attempt` 和本次 `output_schema`。
- `CONTINUE` 或 `replan` 会保存前一次证据摘要，作废计划及其后续检查点，从 `plan` 重新开始。`max_replans` 默认 1，上限 10；超限挂起。示例保留两次重规划机会。单轮候选和参数空间由插件声明，不能任意生成执行命令。

## 脚本约定

内核执行模块命令时，工作目录是模块根目录，并注入：

- `HARNESS_RUN_DIR`：本轮产物目录
- `HARNESS_DRY_RUN`：`1` 表示 dry-run
- `HARNESS_MODE`：`blind` 或 `replay`

脚本成功时必须写出 `commands.yaml` 里声明的产物。dry-run 也要写出合法产物，不能只打印日志。

## 接入步骤

1. 复制 `modules/_template/` 为 `modules/<name>/`
2. 填写清单、SLO、基线和脚本
3. 运行：

```bash
PYTHONPATH=. python3 -m framework.orchestrator \
  --module modules/<name> \
  --run-dir runs/<name>/round_001 \
  --dry-run
```

不要改 `framework/`。参考实现见 `modules/demo-service/` 和 `modules/_mock/`。
