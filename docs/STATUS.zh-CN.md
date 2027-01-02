# 当前实现状态

[English](STATUS.md) · **简体中文** · [项目首页](../README.zh-CN.md)

**第一阶段：本地决策闭环已实现。** 离线测试覆盖编排与插件契约，不证明真实模型的决策质量或线上部署就绪程度。

## 已验证范围

- [决策闭环](../tests/test_decision_loop.py)：五类角色调用、受限动作、探针结果、独立验证与评审、实测反馈、预算耗尽及拦截方案不一致。
- [工作流](../tests/test_orchestrator.py)与[加载器](../tests/test_loader.py)：十步模拟流程、清单加载、暂停续跑及业务命令与框架分离。
- [记忆与角色](../tests/test_phase2.py)及[插件集成](../tests/test_phase456.py)：检索模式、运行时选择、摘要写入、门禁判定与人工介入。
- [工具测试](../tests/test_retry_tools_jobs.py)：瞬时错误重试、写结果未知、长输出落盘和后台任务事件。
- [量化回测模块](../tests/test_quant_backtest.py)：网格指标缓存/分块候选、等价性校验、低价值候选触发重规划、数据校验失败拦截、暂停续跑、replay 检索及摘要幂等。
- [量化真实快照模块](../tests/test_quant_real.py)：真实日线快照接入、快照契约校验、等价性全流程、低价值候选重规划、切片篡改与 manifest 漂移拦截。

## 分项交付状态

| 模块 | 当前已实现 | 能力边界 |
|---|---|---|
| 模块契约 | 清单与命令校验、步骤顺序、可选决策循环 | 脚本与业务阈值由模块提供。 |
| 工作流 | 检查点校验、续跑与反馈预算 | 单写入者，不提供分布式租约。 |
| 角色 | 五类角色独立调用、结构化决策 | 离线响应是测试数据，不等于真实模型评估。 |
| 检索 | 模块过滤、关键词打分、证据引用 | 未接入独立向量库或重排序器。 |
| 工具 | 子进程执行、超大输出落盘、长任务事件 | 进程内任务状态不能跨重启恢复。 |
| 评审与恢复 | 显式决策、挂起状态、写入保护 | 不提供外部身份核验或自动回滚。 |
| 本地负载 | 两种策略、结果对账和真实计算次数 | 不代表线上 QPS 或 GPU 时延。 |

## 如何阅读验收证据

先从 `state.json` 看最终状态和已提交步骤，再对照 `plan.json`、`implement.json` 与 `bench.json`，最后检查 `verdict.json` 和 `review.json`。如果正确性校验未通过，计算次数再低也不能判为成功实验。

详细说明见[设计与验收方案](plan.zh-CN.md)、[架构](architecture.zh-CN.md)、[接入契约](plugin-contract.zh-CN.md)、[恢复手册](retry.zh-CN.md)和[机制借鉴清单](harness-adoption.zh-CN.md)。

## 本地复验

在仓库根目录安装[依赖](../requirements.txt)后执行：

```shell
python -m unittest discover -s tests -v
python -m framework --module modules/demo-service --run-dir runs/demo-service/status --dry-run
```

第一阶段基线为 58 项测试通过，其中 16 项覆盖决策闭环、7 项覆盖[量化回测模块](../modules/quant-backtest/README.zh-CN.md)、4 项覆盖[量化真实快照模块](../modules/quant-real/README.zh-CN.md)。[示例](../modules/demo-service/README.zh-CN.md)成功时提交十二个步骤，测量对象为本地 Python 负载，不涉及线上部署、生产流量回放、外部回滚或自动合并代码。

## 历史快照

[dry-run-demo](../runs/snapshots/dry-run-demo/) 和 [dry-run-mock](../runs/snapshots/dry-run-mock/) 是引入检查点校验前的十步流程样例。其中的 P99 和 QPS 是预设数据，不是测量值。请另建目录运行，不要从这些快照续跑。
