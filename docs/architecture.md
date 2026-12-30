# 架构

系统按生产级 Agent 内核建设，覆盖 Agent、RAG、工具调用、工作流、AI Copilot 和 Context Engineering。内核与业务解耦：编排、状态、记忆、权限和工具审计放在 `framework/`；编译、部署、压测等命令只出现在模块目录。

## 设计原则

- **确定性编排**：OrchestratorAgent 用 Python 推进状态机，不把步骤推进交给模型。
- **已提交检查点**：成功步骤保存路径和内容摘要，仅在两者与状态一致时跳过。文件存在不表示验证通过。
- **单写者**：只有 Orchestrator 写 `state.json` 和长期记忆。
- **角色只交接产物**：Diagnoser、Planner、Executor、Verifier、Reviewer 不靠长对话传状态。
- **命令与内核分离**：模块自己声明命令和脚本；内核只负责加载、执行、审计、重试和门禁。
- **Runtime 可替换**：默认后端是 `codex` / `claude`，缺失时降级，不把内核绑死在某一个 CLI 上。

## 分层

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

- **OrchestratorAgent**：独占推进状态机，写 `state.json`（`framework/orchestrator.py`）
- **Role Agent**：诊断、方案、改代码、验证、评审（`framework/agents/`）。`commands.yaml` 里声明了角色的步骤，由 Orchestrator 调用对应 Role Agent。
- **Agent Runtime**：可替换后端，默认 `codex` / `claude`（`framework/agents/runtime.py`）
- **模块插件**：`module.yaml` + `commands.yaml` + SLO / 基线 / 脚本

默认 Runtime 映射：

- Planner / Executor：`codex`
- Diagnoser / Reviewer / 日志文本：`claude`
- 编译、上传、压测：只走模块工具

模块可在 `module.yaml` 的 `runtime` 中覆盖映射。开启 `decision_loop` 后，离线测试使用 `OfflineRuntime`；普通模块 dry-run 使用 `FakeRuntime`。模型按角色输出结构化决策，经 JSON Schema 校验后由插件消费，Verifier 和 Reviewer 的决定直接由内核处理。Planner 可请求只读探针并根据反馈调整选择。`digest` 完成后，Orchestrator 将结论写入运行目录和模块记忆。门禁失败或产物声明 `need_human` 时自动挂起，状态变为 `blocked_human`。详见[插件契约](plugin-contract.md)。

## 内核目录

- `framework/orchestrator.py`：入口，加载模块并按步骤推进
- `framework/workflow/`：`loader.py`、`state.py`、`retry.py`、`copilot.py`、`gates.py`
- `framework/tools/`：`tools.py`、`jobs.py`、`spill.py`、`audit.py`
- `framework/agents/`：`agents.py`、`runtime.py`、`permissions.py`
- `framework/memory/`：`memory.py`、`retrieval.py`、`context.py`
- `framework/schemas/`：模块与状态 JSON Schema
- 入口：`PYTHONPATH=. python3 -m framework.orchestrator`（`python3 -m framework` 等价）

运行时向模块脚本注入：

- `HARNESS_RUN_DIR`：本轮产物目录
- `HARNESS_DRY_RUN`：是否 dry-run
- `HARNESS_MODE`：`blind` 或 `replay`

## 权限

| 角色 | 允许动作 |
|---|---|
| orchestrator | 写状态、写记忆、跑工具、挂起、恢复 |
| diagnoser | 读观测、读记忆、写产物 |
| planner | 读记忆、写产物 |
| executor | 改代码、写产物、跑工具 |
| verifier | 跑工具、写产物 |
| reviewer | 读观测、写产物 |
| copilot | 挂起、恢复、读状态 |

Executor 不能写记忆，Reviewer 不能改代码。

## 已落地能力

- 默认可配置的 10 步状态机与有摘要的检查点
- 跨 Session 从 `state.json` 和已有产物续跑
- 工具流水线：执行、超时、spill、`tool_call.jsonl` 审计
- 长任务 jobs，完成后写 `job_completed`
- TRANSIENT 重试与 RESULT_UNKNOWN 不重试
- Role Agent 契约与可替换 Runtime
- RAG 检索：blind 只返回非答案条目，replay 可返回已验证方案
- 上下文装配只给任务状态、摘要、证据引用和召回结果
- Copilot：`blocked_human` 挂起后可按原步骤恢复
- `--module modules/demo-service` 可 dry-run 五角色 12 步并按反馈重规划
- replay 夹具、SLO / 功能门禁、坏版本拦截
- mock 第二模块可在不改 `framework/` 的情况下接入

更完整的目标与验收见 [`plan.md`](plan.md)，当前进度见 [`STATUS.md`](STATUS.md)。
