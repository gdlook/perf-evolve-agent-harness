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

每步成功的唯一信号是 `artifact` 出现且非空。命令字符串只允许出现在模块目录。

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
