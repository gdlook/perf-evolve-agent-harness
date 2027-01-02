# Perf Evolve Agent Harness

[English](README.md) · **简体中文**

用一轮性能实验验证改动是否生效、结果是否正确，再用实测数据决定下一步。Python 负责推进流程，五个 Agent 角色在模块声明的候选范围内做决策。

[本地示例](modules/demo-service/README.zh-CN.md)按顺序为 512 个键评分。容量为 64 的缓存只需计算 32 次，每批 128 个键的去重方案需要计算 128 次。两种策略都必须逐项复现基线结果。这些数字是本地计算次数，不代表线上时延收益。

## 快速开始

在仓库根目录使用带 `pip` 的 Python 环境执行。以下示例使用 `python`，如有需要可替换为 `python3`。离线示例不需要模型 CLI 或 GPU。

```shell
python -m pip install -r requirements.txt
python -m framework --module modules/demo-service --run-dir runs/demo-service/first --dry-run
```

预期最终输出：

```json
{"status": "completed", "step": "digest"}
```

在 `runs/demo-service/first/` 下查看 `bench.json` 中的测量数据、`verdict.json` 中的门禁结论和 `events.jsonl` 中的决策记录。重复执行会续跑同一任务，新实验请换用新目录。

> **只运行可信模块。** `--dry-run` 替换的是模型调用，不会禁用模块命令。脚本仍会执行并测量；如果模块已有记忆目录，`digest` 会向其中追加记录。需要保持工作区干净时，请在临时副本中运行。

## 要解决的问题

性能数字变好，可能是新配置根本没有加载，也可能是某条路径少做了必要的计算，或者两次测量的输入分布不同。一次可信的优化实验首先要能区分这些情况。

框架把一次人工调优拆成有明确产物的步骤。开发者可以在方案生成后暂停，检查选择该策略的依据，换一个进程继续执行，最后追溯门禁为何接受或拒绝这次改动。换一个服务时，不需要把它的构建或压测命令写进通用内核。

### 核心特性

1. **内核与业务解耦。** 内核决定何时推进、还能尝试几次、从哪里恢复。模块决定如何采集业务指标、应用改动、比对输出和评估成本。
2. **确定性编排。** Python 检查步骤结果并推进状态机，流程跳转本身不需要额外调用模型。
3. **角色按契约协作。** 诊断、规划、执行、验证、评审各有不同的输出要求。内核会检查插件是否保留角色给出的诊断机制和候选方案。
4. **按角色选择运行时。** 规划、执行与评审可交给不同的 CLI 后端。无需改动流程，就能单独验证模型成本和决策质量之间的取舍。
5. **先召回再生成。** 存在记忆文件时，角色会获得相关方法和证据引用。回放时还可以引入历史答案，比较它们对诊断和规划的影响。
6. **保留工具证据。** 前台命令记录参数、耗时、退出码和输出预览，长任务记录生命周期事件。超大前台输出单独保存，避免把原始日志全部塞进角色上下文。
7. **功能与性能分开验收。** 示例先确认改动生效，再检查行为一致性；两者通过后才做性能测量。性能达标后还需独立评审。
8. **区分重试、重规划与人工介入。** 工具暂时不可用时可重试原命令；目标未达成时可换方案；外部写入结果未知时必须先查证。
9. **约束角色权限。** 框架限制决策空间，检查角色动作，并由编排器统一写入共享记忆。这些机制不等于操作系统级的进程隔离。

## 系统架构

```mermaid
flowchart TB
  subgraph Core["Workflow core"]
    Loader[ModuleLoader] --> Orch[Orchestrator]
    Orch --> State[StateStore]
    Orch --> Policy[RetryPolicy]
    Orch <--> Human[Copilot]
    Orch --> Schema[Decision validation]
  end
  subgraph Roles["Role decisions"]
    Context[ContextAssembler] --> Role[RoleAgent]
    Memory[Retriever] --> Context
    Role --> Runtime[AgentRuntime]
    Runtime --> CLI[Codex / Claude]
    Runtime --> Offline[OfflineRuntime]
  end
  subgraph Plugin["Module plugin"]
    Manifest[module.yaml + commands.yaml]
    Scripts[Module scripts] --> Files[Step artifacts]
    Scripts --> Gate[Domain gate]
    Gate --> Files
  end
  Manifest --> Loader
  Orch --> Context
  Role --> Schema
  Schema -->|validated choice| Tools[ToolRunner / JobRegistry]
  Policy --> Tools
  Tools --> Scripts
  Files --> Orch
  Orch -->|digest| Store[MemoryStore]
  Store --> Memory
```

上图展示组件之间的关系。[执行流程](docs/architecture.zh-CN.md)进一步说明角色何时被调用、哪些分支会停止。插件可以使用通用门禁函数，但业务指标的定义与最终判定由插件负责。

## 决策流程

1. **观测与诊断。** 收集证据、识别瓶颈。默认 `blind` 模式过滤标记为答案的历史记录；`--mode replay` 允许召回这些记录。
2. **规划与执行。** Planner 可先请求指定探针，再选择候选。Executor 选择允许的参数，由插件落实决策。示例不会把模型文本当代码执行。
3. **验证与测量。** 先检查改动是否生效、行为是否一致。Verifier 在测量前复核证据，Reviewer 在性能门禁通过后评审结果。
4. **重规划或停止。** 未达标时可把方案和测量结果交回 Planner。示例最多重规划两次。校验失败可挂起等待人工处理，重启不等于批准。

### 单轮实验的完整过程

默认工作流有十个步骤。完整示例再增加两个独立角色调用，下文已标注。探针调用发生在规划步骤内部，不单独计入已提交步骤数。

1. `restore_env`：准备基线环境，示例只记录模拟构建。
2. `observe`：采集初始观测，写入 `obs/summary.json`。
3. `diagnose`：识别瓶颈机制，在 `diagnosis.json` 中保存诊断与召回依据。
4. `plan`：按需探查负载，选择候选并写入 `plan.json`。
5. `implement`：应用允许的参数。示例写入 `implement.json` 和配置差异。
6. `verify_effect`：确认目标路径确实运行，而不只是配置写入成功。
7. `verify_func`：逐项对照基线输出，检查结果和顺序。
8. `verify`：**新增角色步骤**，在测量前复核计划、生效证据与功能校验结果。
9. `bench`：在可比条件下测量，写入 `bench.json`。
10. `gate_and_decide`：对照基线与目标判断候选是否可接受，将结论写入 `verdict.json`。
11. `review`：**新增角色步骤**，评审实测数据与门禁判定。
12. `digest`：总结通过验收的实验，并保存结论供后续检索。

### 第二次尝试会改变什么？

以容量 16 的 LRU 缓存为例，实际输入由 32 个不同的键循环组成。连续输入三个相同键时能命中缓存，因此生效检查通过，得分也与基线一致。但在完整负载下，每个键再次出现前都已被淘汰，仍然需要计算 512 次。

此时示例门禁返回 `CONTINUE`。内核保留原观测与诊断，把未达标的方案和测量结果交回 Planner，从 `plan` 开始作废下游检查点。若改为每批 128 个键去重，计算次数会降至 128。复现方法见[示例指南](modules/demo-service/README.zh-CN.md)。

### 按角色配置运行时

```yaml
runtime:
  diagnoser: claude
  planner: codex
  executor: codex
  verifier: claude
  reviewer: claude
  logs: claude
```

映射选择的是 CLI，不直接指定模型版本或 Token 预算。具体模型取决于 CLI 配置。例如，可以为策略选择分配推理能力更强的后端，让成本较低的后端承担日志摘录。判断是否节省成本前，需要对比决策质量、调用次数和费用。配置中的 `logs` 不会为示例增加第六个角色。

### 记忆模式

- **盲测探索**（默认 `blind`）：允许检索方法、约束与测量指引，过滤明确标为答案的记录。不要把已知解写进未标记的说明。
- **回放验收**（`replay`）：允许召回已知解；示例还会加载历史观测样例。评判诊断前应先查看召回了哪些记录。回放能验证证据是否可用，但不能证明模型独立发现了答案。

## 其他入口

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/first --dry-run
python -m framework --module modules/demo-service --run-dir runs/demo-service/replay --mode replay --dry-run
python -m unittest discover -s tests -v
```

`_mock` 验证不含角色决策的十步工作流。`demo-service` 增加 `verify` 与 `review`，共十二步。要调用真实模型，请配置 [module.yaml](modules/demo-service/module.yaml) 中的角色后端，安装并登录对应 CLI，然后去掉 `--dry-run`，换用新目录。计算任务仍在本地执行。

### 暂停、检查与恢复

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run --stop-after plan
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run
```

计划内暂停可以用普通命令继续。人工挂起不同，必须明确给出决定。下例使用不同的目录，第一条命令会创建新的审批请求。

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --hang-reason NEED_HUMAN
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --resume --decision approve --note "Scope confirmed"
```

应检查返回的 `status`，不能只看进程退出码。`approve` 不能覆盖门禁失败。若工具可能已写入外部系统，应先查证结果，不能直接重复命令。完整决策规则见[恢复手册](docs/retry.zh-CN.md)。

## 工程目录与阅读顺序

```text
framework/
  __main__.py             orchestrator.py       errors.py
  agents/                 agents.py             runtime.py        permissions.py
  workflow/               loader.py             decisions.py      state.py
                          gates.py              retry.py          copilot.py
  memory/                 context.py            retrieval.py      memory.py
  tools/                  tools.py              jobs.py           spill.py        audit.py
  schemas/                module.schema.json    commands.schema.json    state.schema.json
modules/
  _mock/                  _template/            demo-service/
  quant-backtest/         quant-real/
runs/snapshots/
tests/
docs/
```

- 从[编排器](framework/orchestrator.py)跟踪一次运行。[模块加载器](framework/workflow/loader.py)负责运行前检查，[决策契约](framework/workflow/decisions.py)定义各角色可选动作。
- 对照[模拟模块](modules/_mock/)和[示例模块](modules/demo-service/)，了解启用角色决策后增加了哪些步骤。[历史快照](runs/snapshots/)展示旧版格式，不用于续跑。
- [测试集](tests/)覆盖正常与异常路径。[验收方案](docs/plan.zh-CN.md)说明这些测试能证明什么，以及哪些结论仍需真实环境验证。

## 接入其他服务

1. 复制 `modules/_template/` 到新模块目录，选定稳定的模块名。不要把业务命令写入 `framework/`。
2. 明确基线假设与可测量的目标，在模块中实现观测、执行、校验、测量和门禁脚本。
3. 先跑通命令工作流。在不依赖模型的条件下能复现成功与失败后，再加入角色决策、只读探针和有限候选集。
4. 在临时环境验证中断、拒绝和残留文件处理，再考虑启用外部写入。详见[模板说明](modules/_template/README.zh-CN.md)。

## 文档导航

- [示例操作指南](modules/demo-service/README.zh-CN.md) · [量化回测模块](modules/quant-backtest/README.zh-CN.md) · [量化真实快照模块](modules/quant-real/README.zh-CN.md) · [当前状态与测试范围](docs/STATUS.zh-CN.md)
- [架构与数据流](docs/architecture.zh-CN.md) · [Harness 设计取舍](docs/harness-adoption.zh-CN.md)
- [插件契约](docs/plugin-contract.zh-CN.md) · [模块模板](modules/_template/README.zh-CN.md)
- [重试、门禁与恢复](docs/retry.zh-CN.md) · [设计目标与验收标准](docs/plan.zh-CN.md)
