# Harness 借鉴清单

本内核借鉴通用 Agent Harness 的生产机制：能力缝、会话日志、工具流水线、审批、子 Agent Runtime。不整仓搬迁外部运行时。

这些机制已经落到当前架构里，而不是停留在对照清单。

## 已落地

| 机制 | 当前实现 |
|---|---|
| 能力缝 | 模块插件、Agent Runtime、Role Agent 分开定义 |
| 会话日志是事实源 | `state.json`、步骤产物、`events.jsonl`、`tool_call.jsonl` |
| 工具流水线 | 执行、超时、spill、审计 |
| 后台 jobs | `bench` 等长任务走 `JobRegistry`，完成后写 `job_completed` |
| 审批 / 问人 | Copilot 挂起与恢复 |
| 子 Agent Runtime | 默认可替换为 `codex` / `claude`，缺失时降级到 FakeRuntime |
| 会话检索 | 结构化记忆检索，支持 `blind` / `replay` |
| 循环卫生 | 工具超时、步骤失败即停 |
| 快照回放测试 | `runs/snapshots/` 保存 dry-run 产物 |

## 当前约定

- 进入角色上下文的内容必须能从任务状态、证据引用和检索结果重建
- 超大工具输出落盘，上下文只留预览和路径
- 模块命令只出现在模块目录
- Runtime 名称可替换，内核不绑定某一个 CLI

## 本阶段不纳入

- 整仓引入外部 Agent 运行时
- Web、Desktop、Computer Use、插件市场
- 独立向量库；当前先做结构化文件检索
