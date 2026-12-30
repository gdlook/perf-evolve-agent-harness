# 插件契约

[English](plugin-contract.md) · **简体中文** · [项目首页](../README.zh-CN.md)

普通命令工作流可从[模板](../modules/_template/README.zh-CN.md)开始，决策闭环可参考[示例](../modules/demo-service/README.zh-CN.md)。插件维护自身脚本，并定义如何判断成功。

## 模块目录与文件职责

```text
modules/my-service/
├── module.yaml
├── commands.yaml
├── baseline.yaml
├── slo.yaml
├── scripts/
├── memory/entries.jsonl
├── replay/
├── README.md
└── README.zh-CN.md
```

清单定义模块身份与步骤顺序，命令表定义具体执行方式。基线与目标要分开：基线描述改动前运行了什么，SLO 描述可接受的结果必须达到什么条件。

可选的 `memory/entries.jsonl` 提供可复用方法、历史答案和证据引用。可选的 `replay/` 存放由模块脚本选择的输入样例。加载器不会自动回放目录中的任意文件。

### 清单字段

- `name` 标识检查点和检索过滤器中的模块。模块改名后不要复用已有运行目录。
- `code_root` 和 `service` 提供给集成代码使用。当前命令执行器的工作目录是模块目录，不会自动切换到 `code_root`。
- `steps` 是有序且不重复的步骤列表。选中的每个步骤必须有对应命令配置。探针名不能同时作为普通流程步骤。
- `runtime` 选择各角色使用的 CLI，命令上的 `role` 才会启用角色。仅配置后端而没有绑定角色，不会触发调用。

## 清单与命令

`module.yaml` 必须声明 `name`。`commands`、`slo` 和 `baseline` 相对模块根目录解析，默认分别指向 `commands.yaml`、`slo.yaml` 和 `baseline.yaml`。命令文件必需。SLO 或基线缺失时加载为空映射，但具体插件可能依赖这些文件。`runtime` 将角色映射到 CLI 名称。

省略 `steps` 时默认执行：

```text
restore_env → observe → diagnose → plan → implement → verify_effect
→ verify_func → bench → gate_and_decide → digest
```

`commands` 下的每个条目必须提供唯一的运行目录相对路径 `artifact`，以及非空的 `command` 参数数组或符合要求的 `decision_only` 角色。以下是两种形式的节选，详见[完整命令文件](../modules/demo-service/commands.yaml)。

```yaml
commands:
  plan:
    role: planner
    command: ["python3", "scripts/plan.py"]
    artifact: plan.json
    timeout_s: 30
  verify:
    role: verifier
    decision_only: true
    artifact: verification.json
```

- `timeout_s` 必须为正数，默认 60 秒。`long_running: true` 使用长任务执行器。若命令以 `python3` 开头，会替换为运行框架的 Python 解释器。
- 写入外部系统的操作必须标记 `side_effect: true`。内核先持久化 `inflight`，再执行命令，且不自动重试。外部幂等与结果查证仍由插件负责。
- 脚本工作目录为模块根目录。`HARNESS_RUN_DIR` 是输出目录绝对路径，`HARNESS_DRY_RUN` 为 `1` 或 `0`，`HARNESS_MODE` 为 `blind` 或 `replay`。脚本应遵守这些标志，离线运行也要生成产物。

## 启用决策闭环

在默认顺序的 `verify_func` 后加入 `verify`，在 `gate_and_decide` 后加入 `review`。两者都需要 `decision_only: true`、`role` 和 `artifact`，不配置 `command`。探针应是独立的只读命令，不加入 `steps`。以下是 [module.yaml](../modules/demo-service/module.yaml) 中的示例：

```yaml
decision_loop:
  max_replans: 2
  max_inspections: 1
  probes: [profile_keys]
  candidates:
    cache: [64, 16]
    batch: [128, 32]
```

`max_inspections` 限制每次尝试中不同探针的数量（默认 2，范围 0–5）。`max_replans` 限制初始方案之外的重规划次数（默认 1，范围 0–10）。设为零会禁用对应动作。

## 角色输出

内核按本次 `output_schema` 校验响应。命令从 `agents/<step>.json` 读取决策。以下示例仅展示决策字段，不含运行时元数据。

1. `diagnose` / `diagnoser`：返回 `{"mechanism":"redundant fetches"}`，正式 JSON 产物必须保留 `mechanism`。
2. `plan` / `planner`：用 `{"action":"inspect","tool":"profile_keys"}` 请求已声明的探针。每次尝试中同一探针最多一次，返回的 JSON 对象不超过 8 KiB。下一次请求通过 `observations` 读取结果。最终返回 `{"candidate":"cache"}`，方案产物必须保留该候选。
3. `implement` / `executor`：返回 `{"candidate":"cache","parameter":64}`。候选必须与计划一致，参数必须在该候选允许的范围内，实际动作由插件执行。
4. `verify` / `verifier` 与 `review` / `reviewer`：返回 `{"decision":"accept","reason":"checks passed"}`。也可选择 `replan` 或 `reject` 并给出理由。两次调用彼此独立，均不能覆盖确定性校验失败。

任一角色均可返回 `{"action":"ask_human","reason":"confirm scope"}`。人工批准后会重新调用该角色，并通过 `approval` 传入审批意见。

## 产物验收

成功时返回退出码零并写出非空产物。`.json` 产物必须是非空对象，若提供 `ok`，成功时必须为 `true`。决策闭环中，`verify_effect` 必须包含 `checked: true`，`verify_func` 必须包含 `ok: true`。门禁必须明确返回决策。详见[重试与恢复](retry.zh-CN.md)。

参考：[清单契约](../framework/schemas/module.schema.json)、[命令契约](../framework/schemas/commands.schema.json)、[决策校验](../framework/workflow/decisions.py)。

## 实现一个命令

下例适用于已绑定 Planner 的模块，可作为 `scripts/plan.py` 使用。脚本保留角色选定的候选，并附上诊断引用。内核会核对正式计划与角色响应中的候选是否一致。

```python
import json
import os
from pathlib import Path

run = Path(os.environ["HARNESS_RUN_DIR"])
proposal = json.loads((run / "agents/plan.json").read_text(encoding="utf-8"))
plan = {
    "ok": True,
    "candidate": proposal["candidate"],
    "diagnosis_ref": "diagnosis.json",
}
target = run / "plan.json"
pending = target.with_suffix(".tmp")
pending.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
pending.replace(target)
```

缺少响应时不能悄悄填入预设候选。即使脚本成功退出，擅自替换方案也会使实验结论失效。可对照示例中的[规划脚本](../modules/demo-service/scripts/plan.py)和[执行脚本](../modules/demo-service/scripts/implement.py)。

## 接入验收清单

1. 加载模块全部步骤，检查产物路径互不冲突，验证、测量、门禁与评审的先后顺序正确。
2. 测试两个效果可区分的候选。确认角色决定进入正式产物，且执行参数确实生效。
3. 在临时测试中提供一个明确错误的输出，确认功能校验失败后不会继续压测，也不会写入成功摘要。
4. 中断后重启同一任务，确认已提交命令不会再次执行，未提交的残留文件也不能跳过验证。
5. 启用真实执行前检查每一项外部写入超时后的行为，记录操作者应到哪里核实实际结果。
