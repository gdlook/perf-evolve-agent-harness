# Harness 设计取舍

[English](harness-adoption.md) · **简体中文** · [项目首页](../README.zh-CN.md)

本项目围绕可复现实验实现了一组必要机制，没有内嵌外部 Agent 平台。本文说明各项机制解决什么问题，以及如何验证。

## Harness 借鉴清单与代码索引

原清单涉及九项机制。有些由内核直接保证，有些需要模块作者配合，还有一些只适用于本地运行。最后一列列出扩展模块时应核查的证据。

| 借鉴机制 | 实现位置 | 验证依据 |
|---|---|---|
| 能力边界 | [模块加载器](../framework/workflow/loader.py)、[角色实现](../framework/agents/agents.py) | 需求变化时应该修改配置、运行时还是业务脚本？ |
| 会话记录 | [StateStore](../framework/workflow/state.py) | `state.json`、已提交产物和 `events.jsonl` |
| 工具流水线 | [ToolRunner](../framework/tools/tools.py)、[大输出处理](../framework/tools/spill.py) | `tool_call.jsonl`、预览与完整输出文件 |
| 后台任务 | [JobRegistry](../framework/tools/jobs.py) | 按任务 ID 关联 `job_started` 与 `job_completed`。 |
| 审批与问人 | [Copilot](../framework/workflow/copilot.py) | `copilot_hang`、`copilot_resume`、审批意见与最终状态 |
| 角色运行时 | [运行时适配器](../framework/agents/runtime.py) | 对照配置的后端与角色产物中的 `runtime`。 |
| 会话检索 | [Retriever](../framework/memory/retrieval.py) | 核对 `blind`、`replay` 模式下的召回 ID 和证据。 |
| 循环控制 | [决策契约](../framework/workflow/decisions.py)、[重试策略](../framework/workflow/retry.py) | 分别核查探针、候选方案与瞬时错误重试的次数限制。 |
| 快照与回放测试 | [输入样例](../modules/demo-service/replay/)、[历史快照](../runs/snapshots/) | 使用输入样例回放，不将旧输出快照当作当前检查点。 |

### 应该在哪一层扩展

- 新服务通常可以保留原角色，新增测量脚本和产物约定。凡是需要知道具体业务可执行文件的实现，都应放在模块中。
- 新模型后端实现[运行时接口](../framework/agents/runtime.py)。后端负责适配请求与响应，不应决定跳过哪些步骤。
- 新的决策类型需要定义合法字段、允许出现的阶段、对下游检查点的影响及相应测试。只修改提示词并不能定义一种新的状态迁移。

## 决策与命令分开

模型只能在指定动作中选择，插件负责实现。例如 Planner 可以请求 `profile_keys`，但可执行文件和参数来自 [commands.yaml](../modules/demo-service/commands.yaml)。内核会拒绝未声明的探针、被替换的候选或超出范围的执行参数。

**核对方法：** 对比示例运行目录中的 `agents/plan.json`、`plan.json` 和 `implement.json`，三处候选应一致。

## 用证据传递状态

每个角色接收当前任务、证据、召回记忆和决策契约。探针补充观测，重规划保留前一次尝试的摘要，无需重放整段对话。

**核对方法：** 查看 `events.jsonl` 中的 `agent_decision`、`observation` 和 `replan`。同一步骤的角色文件可能被后续调用覆盖，早期决策应查事件日志。

## 恢复时区分执行进度和验收结果

脚本可能写出判定结果后以非零状态退出。编排器在提交步骤前先处理失败门禁。只有已提交路径和摘要一致，检查点才能复用。外部写入必须显式标记，中断后需要查证。

**核对方法：** [决策闭环测试](../tests/test_decision_loop.py)覆盖门禁非零退出、人工拒绝、写入中断和产物被改动等场景。

## 如何复盘一次实验

假设最终 `plan.json` 是分批去重，但第一次角色响应提议使用缓存。要解释方案为什么变了，可以从已验收结果倒推。

1. 查看 `state.json` 中的最新状态、已提交步骤和 `feedback`，先分清哪些数据来自早期尝试。
2. 找到 `replan` 事件，结合触发步骤和前后事件，判断重规划来自验证、性能门禁、评审还是人工意见。
3. 对照之前的测量与实际候选。查早期角色响应要看 `agent_decision` 事件，不能只读最后一次 `agents/implement.json`。
4. 检查工具记录与任务事件。前台命令执行成功不能证明门禁通过，后台任务结束也不能证明整个流程完成。
5. 若有人介入，检查已记录的意见，确认后续是恢复、重规划还是终止。应依据事件顺序判断，不能只看最终文件是否存在。

## 工程约定

观测摘要应保持精简，并保留原始数据路径。不要把日志文件当成不可变归档：后续调用可能复用同一落盘文件名。如果要求逐次复现，插件应按运行和尝试分别归档原始数据。

命令留在模块中，后端特有的调用细节留在适配器中。模块本身是需要信任的可执行代码。先检查脚本实际行为，再用离线模式验证契约。

## 当前边界

本地文件、关键词检索和进程内任务适合单写入者。框架不提供分布式调度、进程沙箱、向量数据库、插件市场或图形客户端。[架构说明](architecture.zh-CN.md)介绍实现边界，[当前状态](STATUS.zh-CN.md)区分已验证能力和后续工作。
