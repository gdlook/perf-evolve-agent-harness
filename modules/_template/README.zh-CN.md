# 模块接入模板

[English](README.md) · **简体中文** · [项目首页](../../README.zh-CN.md)

这是**接入脚手架**，不是可直接运行的模块。配置中引用的 Bash 脚本需要自行实现或替换。如需先试运行，请使用 [demo-service](../demo-service/README.zh-CN.md)。

## 创建模块

1. 复制本目录为 `modules/my-service/`。替换 [module.yaml](module.yaml) 中的 `CHANGE_ME`，选择所需步骤。
2. 在 [baseline.yaml](baseline.yaml) 中设置基线，在 [slo.yaml](slo.yaml) 中设置验收阈值，明确哪些指标可跨轮对比。
3. 实现 [commands.yaml](commands.yaml) 声明的命令，每个步骤使用唯一的产物路径。在 Windows 上需要提供 Bash 或换用受支持的命令。
4. 向 `HARNESS_RUN_DIR` 写入产物。在执行外部操作前检查 `HARNESS_DRY_RUN`。外部写操作标记 `side_effect: true`。`gate_and_decide` 验收通过时必须明确返回 `PASS`。
5. 脚本实现后，再从仓库根目录测试。每个独立实验使用新目录。

```shell
python -m framework --module modules/my-service --run-dir runs/my-service/first --dry-run
```

## 加入角色决策

仅配置 `runtime` 不会启用角色。需在相应命令上指定 `role`。若要启用有界决策闭环，请按[插件契约](../../docs/plugin-contract.zh-CN.md)配置 `decision_loop`、两个纯决策步骤和允许的候选。可对照[示例清单](../demo-service/module.yaml)与[示例命令](../demo-service/commands.yaml)。

命令和业务规则应保留在插件目录内。请把中英文模板文档替换为新模块的使用说明。

## 首次接入：先跑通观测步骤

在接入构建或部署前，先验证框架能发现模块、执行本地命令并提交产物。在复制后的模板中使用以下两份小配置。这个冒烟测试不依赖 Agent 运行时。

`module.yaml`:

```yaml
name: my-service
steps: [observe]
```

`commands.yaml`:

```yaml
commands:
  observe:
    command: ["python3", "scripts/observe.py"]
    artifact: obs/summary.json
    timeout_s: 30
```

在副本中创建 `scripts/observe.py`：

```python
import json
import os
from pathlib import Path

out = Path(os.environ["HARNESS_RUN_DIR"]) / "obs" / "summary.json"
out.parent.mkdir(parents=True, exist_ok=True)
sample = {"ok": True, "summary": "Local smoke test", "source": "fixture"}
out.write_text(json.dumps(sample), encoding="utf-8")
```

执行上文创建模块时给出的命令，预期返回 `{"status":"completed","step":"observe"}`。检查 `state.json` 中的 `observe` 记录和 `tool_call.jsonl` 中的前台命令记录。在同一目录再次运行，应跳过已提交步骤。

冒烟测试通过后，在副本中恢复完整步骤与命令定义。将样例换成真实观测，明确基线比较方式，在启用外部写入前先实现异常分支。修改配置后需另建运行目录。
