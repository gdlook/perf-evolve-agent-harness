# Perf Evolve Agent Harness

这是一套可扩展的性能优化 Agent 工作流内核。`demo-service` 演示五种角色如何选择、执行、验证和重新规划本地重复键查询策略。它不部署线上服务，也不执行模型生成的任意代码。

**第一阶段：决策闭环。** Planner 可以先请求白名单探针，看到返回结果后再选策略；Executor 选择受限参数。独立 Verifier、Reviewer 消费实测证据。未达目标时，框架将上次方案和测量结果带回 Planner，最多重规划两次。详见[示例](modules/demo-service/README.md)和[插件契约](docs/plugin-contract.md)。

内核与业务解耦：编排、状态、记忆、权限和工具审计放在 `framework/`；编译、部署、压测等命令只出现在模块目录。其他服务按插件接入，不必改内核。

## 特点

这个框架用确定性工作流驱动多角色 Agent，把性能优化做成可恢复、可审计、可插件扩展的闭环。

1. **内核和业务分开**  
   编排、状态、记忆、权限、工具审计在 `framework/`；编译、部署、压测命令只放在模块目录。新服务按插件接入，不必改内核。

2. **确定性编排，不靠长对话推进**  
   Orchestrator 用 Python 推进状态机。只有状态已提交且产物摘要一致的步骤才能跳过。旧版无摘要的运行目录请保留作历史记录，新版使用新目录。

3. **多角色分工，只交接结构化产物**  
   Diagnoser、Planner、Executor、Verifier、Reviewer 各写自己的产物。角色之间不靠长对话传状态。

4. **支持自定义模型，按任务难度分配算力**  
   框架支持按角色指定 Runtime，模块可在 `module.yaml` 里分别声明各角色用哪个后端，内核也不绑死某一个 CLI。设计和编码用更强模型：Planner 做方案取舍，Executor 改代码，这两步对推理和代码质量要求高。日志和查数据用普通模型：读日志、整理监控、抽取指标、做文本摘要，任务更机械。一轮优化里真正需要强模型的步骤并不多；观测、查日志、汇总数据往往调用更频繁、文本更长。按角色拆开后，强模型只花在方案和改代码上，普通模型承担检索、摘录和日志理解，从而节省成本。

5. **先召回再生成**  
   诊断和方案必须先检索记忆。`blind` 模式看不到历史答案，`replay` 模式用来验收能否判出已知机制。

6. **工具调用可审计**  
   每次命令都会记下角色、命令、退出码、错误类和耗时。超大输出落盘，上下文只留摘要和路径。

7. **门禁把功能和性能拆开**  
   功能不一致或性能恶化时挂起，`ROLLBACK` 是决策，不代表已回滚外部系统。失败结论不当成可重试错误。

8. **失败分类处理，人只在必要时介入**  
   超时类错误可重试；写操作结果不明禁止自动重试。碰到高风险约束、方向冲突或查证失败时挂起，审批后从原步骤继续。

9. **权限按角色收紧**  
   只有 Orchestrator 写状态和长期记忆。Executor 不能写记忆，Reviewer 不能改代码。

## 设计目标

把人工性能优化全流程收成一条可重复执行的生产链路：

1. 观测当前指标与热点
2. 诊断机制
3. 生成方案
4. 改代码或配置
5. 验证改动是否生效
6. 做功能一致性校验
7. 压测
8. 门禁决策
9. 回写经验

生产级验收口径：

- **Agent**：多角色按契约协作，Runtime 可替换
- **工作流**：状态机可跨 Session 续跑，失败可分类重试或挂起
- **工具调用**：命令、产物、退出码、错误类、耗时都可审计
- **RAG**：按当前观测召回同类诊断、已排除方向、已验证方案，并带回证据路径
- **AI Copilot**：触及高风险约束、方向冲突、查证失败时挂起，由人审批后继续
- **Context Engineering**：上下文构建、任务状态、检索召回、短期与长期记忆、权限控制全部落地
- **插件化**：其他模块不改 `framework/` 即可接入

知识策略分两种模式：

- **blind（默认演进）**：只给测量方法、工具、高风险约束和 SLO，禁止读历史优化结论
- **replay（回放验收）**：允许读历史观测与已验证方案，检验诊断和方案是否能判出已知机制

## 设计思路

系统按“确定性编排 + 角色分工 + 已验证检查点”来建，避免把整条链路交给一次长对话。

- **Orchestrator 独占推进状态机**。一个运行目录只供一个进程使用；未提交的残留文件不构成成功信号。已提交产物被改动时停止并要求核查。
- **角色之间只交接结构化产物**。Diagnoser、Planner、Executor、Verifier、Reviewer 不靠长对话传状态。
- **命令与内核分离**。模块自己声明 `commands.yaml` 和脚本；内核只负责加载、执行、审计、重试和门禁。
- **先召回再生成**。诊断和方案必须先检索记忆，blind 模式看不到历史答案。
- **功能与性能门禁拆开**。一致性校验失败记 `ROLLBACK`；性能无收益记 `EARLY_ABORT`，禁止重试刷指标。
- **人只在必要时介入**。默认自动推进；高风险约束、方向冲突、写操作结果不明时挂起，恢复后从原步骤继续。
- **上下文只给摘要和引用**。超大工具输出落盘 spill，角色上下文只保留任务状态、证据路径和召回结果。

## 架构

```mermaid
flowchart TB
  subgraph framework [GenericFramework]
    Orch[OrchestratorAgent]
    Loader[ModuleLoader]
    Runtime[AgentRuntime]
    Ctx[ContextAssembler]
    Mem[MemoryRetriever]
    Gate[GateEngine]
    Retry[RetryEngine]
  end
  subgraph roles [RoleAgents]
    Diag[DiagnoserAgent]
    Plan[PlannerAgent]
    ExecA[ExecutorAgent]
    Verify[VerifierAgent]
    Review[ReviewerAgent]
  end
  subgraph backends [RuntimeBackends]
    Codex[codex]
    Claude[claude]
  end
  subgraph plugin [ModulePlugin]
    Manifest[module.yaml]
    Tools[commands.yaml]
    Scripts[scripts]
  end
  Orch --> Loader
  Orch --> Runtime
  Orch --> Ctx
  Orch --> Mem
  Orch --> Gate
  Orch --> Retry
  Runtime --> Diag
  Runtime --> Plan
  Runtime --> ExecA
  Runtime --> Verify
  Runtime --> Review
  Diag --> Claude
  Plan --> Codex
  Review --> Claude
  Verify --> Claude
  Loader --> Manifest
  Manifest --> Tools
  Tools --> Scripts
  Scripts --> Artifacts[RoundArtifacts]
  Artifacts --> Orch
```

分层约定：

- **OrchestratorAgent**：确定性 Python 推进状态机，独占写 `state.json`
- **Role Agent**：诊断、方案、改代码、验证、评审
- **Agent Runtime**：可替换后端，默认 `codex` / `claude`
- **模块插件**：`module.yaml` + `commands.yaml` + SLO / 基线 / 脚本

默认 Runtime 映射：

- Planner / Executor：`codex`，承担方案和改代码
- Diagnoser / Reviewer / 日志文本：`claude`，承担诊断、评审、日志和查数据
- 编译、上传、压测：只走模块工具，不交给 Role Agent 自由执行

模块可以改 `module.yaml` 里的 `runtime` 映射，把设计和编码换成更强模型，把日志和查数据换成普通模型。

`framework/` 禁止写死模块名、编译命令，也禁止把某一个 CLI 当成唯一后端。

## 单轮闭环

默认 10 步，模块可以裁剪。开启 `decision_loop` 的示例额外在 `verify_func` 后执行 `verify`，在 `gate_and_decide` 后执行 `review`。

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

失败按错误类处理：

- `TRANSIENT`：超时或连接失败，最多重试 3 次
- `RESULT_UNKNOWN`：发布、流量切换、改配置超时，禁止自动重试，改为查证
- `FATAL`：立即失败
- `CAPACITY`：换参数后作为新实验
- `NEED_HUMAN`：挂起等待 Copilot
- `ENV_DRIFT`：作废 baseline
- `GATE_FAIL`：挂起，待人工确认重规划或结束

## 目录

- `framework/`：通用内核，不含模块命令
  - `orchestrator.py`：入口，独占推进状态机
  - `errors.py`：内核异常
  - `workflow/`：模块加载、状态、重试、Copilot
  - `tools/`：工具执行、长任务、spill、审计
  - `agents/`：Role Agent、Runtime、权限
  - `memory/`：记忆、检索、上下文装配
  - `schemas/`：模块与状态 JSON Schema
- `modules/_template/`：新模块接入模板
- `modules/demo-service/`：示例实践插件
- `modules/_mock/`：内核 dry-run 用的假模块
- `docs/`：架构、契约、借鉴、重试与计划
- `runs/snapshots/`：dry-run 运行快照
- `tests/`：内核单测

## 安装依赖

```bash
cd perf-evolve-agent-harness
python3 -m pip install -r requirements.txt
```

## 运行

```bash
cd perf-evolve-agent-harness
PYTHONPATH=. python3 -m framework.orchestrator \
  --module modules/_mock \
  --run-dir runs/_mock/round_001 \
  --dry-run
PYTHONPATH=. python3 -m framework.orchestrator \
  --module modules/demo-service \
  --run-dir runs/demo-service/round_001 \
  --dry-run
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

`python3 -m framework` 与上面的 orchestrator 入口等价。需要回放历史方案时加 `--mode replay` 并换用新目录。`--dry-run` 使用离线角色，不会调用模型 CLI，但仍执行模块脚本，仅加载可信模块。

Copilot 挂起与恢复：

```bash
PYTHONPATH=. python3 -m framework.orchestrator --module modules/_mock --run-dir runs/_mock/approval --hang-reason NEED_HUMAN --dry-run
PYTHONPATH=. python3 -m framework.orchestrator --module modules/_mock --run-dir runs/_mock/approval --resume --decision approve --dry-run
```

## 接入其他模块

1. 复制 `modules/_template/` 为 `modules/<name>/`
2. 填写 `module.yaml`、`commands.yaml`、`slo.yaml`、`baseline.yaml`
3. 实现 `scripts/` 下各步脚本，成功时写出对应产物
4. 运行：`PYTHONPATH=. python3 -m framework.orchestrator --module modules/<name> --run-dir runs/<name>/round_001 --dry-run`

不要改 `framework/`。模块命令字符串只放在模块目录。

## 更多文档

- [`docs/plan.md`](docs/plan.md)：系统设计与验收口径
- [`docs/architecture.md`](docs/architecture.md)：内核分层
- [`docs/plugin-contract.md`](docs/plugin-contract.md)：模块接入契约
- [`docs/retry.md`](docs/retry.md)：重试与异常
- [`docs/STATUS.md`](docs/STATUS.md)：当前进度
- [`modules/demo-service/README.md`](modules/demo-service/README.md)：示例插件用法
