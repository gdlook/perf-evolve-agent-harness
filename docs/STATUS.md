# 当前任务运行状态

本文件记录当前项目进度。设计目标、架构和验收口径见 [`plan.md`](plan.md) 与 [`architecture.md`](architecture.md)。

## 当前架构状态

| 部分 | 状态 | 说明 |
|---|---|---|
| 契约与骨架 | 已完成 | 目录、插件契约、文档已落地 |
| 生产内核 | 已完成 | 10 步状态机、续跑、工具审计、重试 |
| Agent / RAG / Copilot | 已完成 | Role Agent 出决策，模块脚本落地产物；digest 回写记忆；门禁失败自动挂起 |
| 示例基线 | 已完成 | `demo-service` 提供可 dry-run 的通用基线 |
| 示例插件 | 已完成 | `--module modules/demo-service` 可离线运行 12 步，含独立验证、评审和有界重规划 |
| 回放与门禁 | 已完成 | replay 夹具、SLO / 功能门禁、坏版本拦截 |
| 协作验收 | 已完成 | mock 第二模块与单测覆盖内核 |

当前示例使用本地重复键评分微基准验证实际策略差异；不包含生产服务压测、外部回滚、真实模型能力评估或自动合入业务仓库。详见[决策闭环案例](../modules/demo-service/README.md)。

## dry-run 运行快照

旧版历史产物位于 `runs/snapshots/`，不含新版检查点摘要，不用于续跑：

- `runs/snapshots/dry-run-demo/`：demo-service 10 步 dry-run
- `runs/snapshots/dry-run-mock/`：mock 模块闭环

这些快照只证明工作流可跑通，不代表真实性能结论。dry-run 观测里的 p99 / QPS 是夹具数字。快照中不保留运行时间戳。

## 怎么运行

```bash
cd perf-evolve-agent-harness
PYTHONPATH=. python3 -m unittest discover -s tests -v
PYTHONPATH=. python3 -m framework.orchestrator \
  --module modules/demo-service \
  --run-dir runs/demo-service/round_001 \
  --dry-run
```

## 相关文档

- [`../README.md`](../README.md)：设计目标、架构、运行与接入
- [`plan.md`](plan.md)：系统设计与验收口径
- [`architecture.md`](architecture.md)：内核分层、权限与运行时约定
- [`plugin-contract.md`](plugin-contract.md)：模块接入契约
- [`retry.md`](retry.md)：重试、门禁与 Copilot
- [`harness-adoption.md`](harness-adoption.md)：已落地的 Harness 机制
- [`../modules/demo-service/README.md`](../modules/demo-service/README.md)：示例插件用法
