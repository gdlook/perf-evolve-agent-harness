# 架构与数据流

[English](architecture.md) · **简体中文** · [项目首页](../README.zh-CN.md)

[编排器](../framework/orchestrator.py)控制执行顺序。角色提出决策，内核校验决策，模块脚本执行业务动作。这样就把“下一步尝试什么”和“系统允许执行什么”分开了。

## 分层设计与职责归属

```mermaid
flowchart LR
  subgraph Workflow
    O[Orchestrator] --> L[ModuleLoader]
    O <--> S[StateStore]
    O <--> C[Copilot]
    O --> D[Decision schema]
  end
  subgraph Reasoning
    A[RoleAgent] --> X[ContextAssembler]
    X --> R[Retriever]
    A --> M[AgentRuntime]
  end
  subgraph Execution
    T[RetryPolicy] --> F[ToolRunner]
    T --> J[JobRegistry]
    F --> P[Module scripts]
    J --> P
    P --> V[Artifacts and verdicts]
  end
  O --> A
  A --> D
  O --> T
  V --> O
  O --> W[MemoryStore]
```

图中把角色的业务判断和内核的状态迁移分开。例如 `reviewer` 可以建议重新尝试，但预算是否足够、先前是否发生过外部写入，都由编排器判断。插件负责产出测量结果，仅在磁盘留下文件并不构成有效检查点。

### 角色职责与声明权限

下表对应[角色定义](../framework/agents/permissions.py)。它说明框架检查的动作，并非进程权限。角色能请求工具不等于可以任意构造命令。

| 角色 | 声明动作 | 一轮中的职责 |
|---|---|---|
| `orchestrator` | `write_state`、`write_memory`、`run_tool`、`hang`、`resume` | 校验、调度、提交检查点并沉淀结果。 |
| `diagnoser` | `read_obs`、`read_memory`、`write_artifact` | 根据观测提出瓶颈机制。 |
| `planner` | `read_memory`、`write_artifact` | 选择策略，请求的探针由内核调用。 |
| `executor` | `write_code`、`write_artifact`、`run_tool` | 示例中只选择允许的实现参数。 |
| `verifier` | `run_tool`、`write_artifact` | 判断改动生效及正确性证据是否充分。 |
| `reviewer` | `read_obs`、`write_artifact` | 评审实测数据与通过门禁的结论。 |
| `copilot` | `hang`、`resume`、`read_state` | 记录操作者的决定与意见。 |

[记忆存储](../framework/memory/memory.py)校验写入角色。Reviewer 没有 `write_code`，Executor 没有 `write_memory`。[角色测试](../tests/test_phase2.py)覆盖这些检查。CLI 进程与业务脚本是独立的信任边界，这张表不限制它们的系统访问权限。

## 决策闭环

```mermaid
flowchart TD
  Start[restore_env + observe] --> D[diagnose]
  D --> P[plan]
  P -->|inspect| I[read-only probe]
  I -->|observation| P
  P -->|candidate| E[implement]
  E --> C[verify_effect + verify_func]
  C -->|checks pass| V[verify]
  V -->|accept| B[bench]
  B --> G[gate_and_decide]
  G -->|PASS| R[review]
  R -->|accept| End[digest]
  V -->|replan| F[feedback + budget check]
  G -->|CONTINUE| F
  R -->|replan| F
  F -->|budget available| P
  F -->|limit reached| H[blocked_human]
  C -->|failure| H
  G -->|ROLLBACK / EARLY_ABORT| H
  R -->|reject| H
  V -->|reject| H
```

图中是示例的主要路径，角色还可请求人工介入。基础流程不含 `verify` 和 `review`。Planner 的探针次数与方案重试次数分别计数。

## 组件边界

- [模块加载器](../framework/workflow/loader.py)依据 [JSON Schema](../framework/schemas/) 校验清单和命令配置，检查步骤顺序与产物路径冲突。业务脚本与测量规则放在 `modules/`。
- [RoleAgent](../framework/agents/agents.py)装配上下文，将响应写入 `agents/<step>.json`。[决策契约](../framework/workflow/decisions.py)限制 Planner 可用的探针与候选，要求 Executor 遵循所选方案。非法响应会在插件消费前中止执行。
- [ToolRunner](../framework/tools/tools.py)执行前台命令。进程返回后，命令、角色、耗时、退出码与输出预览记入 `tool_call.jsonl`，大输出写入 `spill/`。[JobRegistry](../framework/tools/jobs.py)在线程中执行长任务，记录开始和完成事件。编排器等待该任务结束后才推进。
- [Copilot](../framework/workflow/copilot.py)记录人工决定。人工 `reject` 会结束任务，角色 `reject` 则会挂起并交由人工处理。详见[恢复规则](retry.zh-CN.md)。

## 运行时选择

[运行时选择](../framework/agents/runtime.py)优先使用显式注入的运行时。未注入时，CLI 的 `--dry-run` 对决策闭环使用 `OfflineRuntime`，对普通角色步骤使用 `FakeRuntime`。离线响应是确定性测试数据。

真实调用时，示例将 Planner、Executor 映射到 `codex exec`，将 Diagnoser、Verifier、Reviewer 映射到 `claude -p`。内核可能回退到另一个已安装的 CLI，以角色产物中的 `runtime` 为准。后端缺失或响应格式错误不会被视为成功决策。

## 上下文与记忆

[检索器](../framework/memory/retrieval.py)读取 JSONL，按模块过滤、按关键词匹配计分，默认最多返回五条。`blind` 排除 `answer: true` 的记录，`replay` 允许召回。这是元数据过滤，不是隔离机制，也不是向量检索。

[上下文装配器](../framework/memory/context.py)提供任务元数据、观测摘要、证据路径和检索结果。决策步骤还会收到目标、输出契约、候选、探针结果、反馈以及审批意见。已提交且不超过 8 KiB 的 JSON 产物直接传入，其他产物只传路径和摘要。

执行 `digest` 时，编排器把结论写入运行目录的 `memory.jsonl`。若模块存在记忆目录，还会写入 `memory/entries.jsonl`。摘要 ID 由模块和运行目录绝对路径确定，相同摘要不会重复追加。

### 每个角色实际看到什么

基础 `task_state` 含 `module`、`step`、`slo`、`baseline` 和 `status`，而非完整执行历史。编排器从 `obs/summary.json` 提取 `hotspot`、`summary` 和 `mechanism` 作为检索输入。缺少观测时可使用步骤名查询。

检索器统一大小写，按空白和下划线拆分查询，在 `kind`、`mechanism`、`text`、`id` 中统计匹配词数。除共享条目外，其他模块的数据会被过滤。同分按 ID 排序。角色收到的每条命中只包含 `id`、`kind`、`text` 和 `evidence`。

在有界闭环中，内核进一步添加以下字段：

- `goal`、`output_schema` 描述本次任务和可选动作。探针被调用或方案确定后，后续请求的契约会改变。
- `evidence` 按已提交的步骤名组织 JSON 或引用。`observations` 仅保留当前尝试内的有效探针结果。
- `attempt` 从零开始。`feedback` 记录每次重规划的来源、原因，以及当时已有的 `plan`、`verify`、`bench`、`gate_and_decide`、`review` 结果。若 Verifier 在测量前请求重规划，该次尝试不会有压测结果。
- `approval` 在批准后包含对应步骤与人工意见，提交步骤后清除。

### 示例：Planner 如何补充证据

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant P as Planner
    participant T as ToolRunner
    participant M as Module
    O->>P: diagnosis + candidates + available_probes
    P-->>O: inspect profile_keys
    O->>T: validated probe name
    T->>M: configured command
    M-->>T: profile.json
    T-->>O: exit status
    O->>P: observations + narrowed output_schema
    P-->>O: candidate cache
    O->>M: run plan script
    M-->>O: plan.json
    O->>O: compare candidate and commit checksum
```

同一次尝试中，第二次请求不能重复调用 `profile_keys`。最新响应会覆盖 Planner 的角色文件，`agent_decision` 事件则保留决策顺序。只有模块产物 `plan.json` 中的候选与决策一致，才会调用 Executor。

## 持久化与信任边界

[StateStore](../framework/workflow/state.py)通过临时文件替换 `state.json`，已提交步骤记录产物路径及 SHA-256。事件日志用于审计，不用来判断检查点是否有效。运行中的任务线程不会持久化。

每个运行目录只允许一个写入进程。[角色权限](../framework/agents/permissions.py)约束写入记忆、审批等框架操作，不会隔离 CLI 进程或插件脚本。只加载可信模块。

### 检查点生命周期

1. 启动时核对模块名、离线标记、检索模式及清单、命令、SLO、基线的配置指纹。配置指纹不包含业务二进制或脚本源码，做实验对比时应单独保留这些版本。
2. 命令执行前会移除声明路径上尚未提交的旧产物。内核检查退出状态、必需输出和业务判定，通过后才把路径、摘要和校验值写入 `steps_done`。
3. 重启后，先校验已提交步骤，再记录 `step_skipped`。旧快照如果缺少校验值，不会被默认信任，应换新目录运行。
4. 重规划会从 `plan` 起清除检查点，同时清空探针及审批状态；更早的证据仍然保留。若待重跑的区间包含已完成的外部写入，内核不会自动重放。

插件命令的具体环境变量见[插件契约](plugin-contract.zh-CN.md)，挂起后的允许动作见[异常处理](retry.zh-CN.md)。
