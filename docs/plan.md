# 生产级性能自动演进 AI Agent 系统

## 目标与边界

建设一套生产级系统，覆盖 **Agent、RAG、工具调用、工作流、AI Copilot** 的核心链路，把人工性能优化全流程做成可恢复、可审计、可召回、可授权的闭环：观测、诊断、方案、改代码、编译部署、流量回放与压测、功能验证、门禁决策、经验回写。

**demo-service 是第一个示例模块**，用来验证这套系统能否跑通完整闭环，并把过程经验沉淀成可迁移资产。Agent 编排、RAG 召回、工具层、工作流、Copilot 介入和 Context Engineering 都不绑死在示例模块上，后续模块按插件接入。

当前交付是**通用生产内核 + 示例插件 + 回放验收**。真实多轮压测不在当前范围内。

当前示例 SLO 写在 `modules/demo-service/slo.yaml`：同一批输入下，结果一致且底层调用次数不超过基线的 50%。本地计时仅供参考，历史快照的服务端指标是夹具。

生产级验收口径：

- **Agent**：多角色 Agent 按契约协作，Runtime 可替换
- **工作流**：状态机可跨 Session 续跑，失败可分类重试或挂起
- **工具调用**：编译、部署、压测等工具可审计，命令、产物、退出码、错误类、耗时齐全
- **RAG**：按当前观测召回同类诊断、已排除方向、已验证方案，并带回证据路径
- **AI Copilot**：触及高风险约束、方向冲突、查证失败时挂起，由人审批后继续
- **Context Engineering**：上下文构建、任务状态建模、检索召回、短期与长期记忆、权限控制全部落地
- 其他模块不改内核即可接入

知识策略采用双模式：

- **blind（默认演进）**：只给测量方法、工具、高风险约束、SLO；禁止读历史优化结论。
- **replay（回放验收）**：允许读历史观测与已验证方案，检验 Diagnoser / Planner 能否判出已知机制。

## 设计思路

系统按“确定性编排 + 角色分工 + 已验证检查点”建设，避免把整条链路交给一次长对话。

- Orchestrator 独占推进状态机。未提交、校验失败的产物不能作为续跑依据。
- 中断后从 `state.json` 和已有产物续跑，已完成步骤直接跳过。
- 角色之间只交接结构化产物。
- 模块自己声明命令和脚本；内核只负责加载、执行、审计、重试和门禁。
- 诊断和方案必须先检索记忆；blind 模式看不到历史答案。
- 功能与性能门禁拆开：一致性校验失败记 `ROLLBACK`；性能无收益记 `EARLY_ABORT`。
- 默认自动推进；高风险约束、方向冲突、写操作结果不明时挂起。
- 超大工具输出落盘 spill，角色上下文只保留任务状态、证据路径和召回结果。

## 生产级能力

**Agent**

- 多角色 Agent：Orchestrator / Diagnoser / Planner / Executor / Verifier / Reviewer
- 角色之间只交接结构化 artifact，不靠长对话传状态
- Runtime 可替换；默认后端是 `codex` / `claude`
- 模块可在 `module.yaml` 按角色指定模型：设计和编码用更强模型，日志和查数据用普通模型

**工作流**

- 确定性 OrchestratorAgent 推进可配置步骤的状态机
- 步骤幂等、轮级续跑、任务级读取长期记忆
- 失败进入重试、查证、回滚或 Copilot 挂起

**工具调用**

- 编译、上传、部署、流量回放、压测、采集、一致性校验全部走模块 `commands.yaml`
- 每次调用写 `tool_call.jsonl`
- Role Agent 可以请求工具，但不能绕过审计直接操作生产环境

**RAG**

- 经验库按条目存储：诊断案例、已排除方向、已验证方案、测量陷阱
- DiagnoserAgent / PlannerAgent 先召回再生成；召回结果必须带回证据路径
- replay 时检查是否命中同类案例，blind 时检查是否泄漏历史答案

**AI Copilot**

- 系统默认自动推进；人只在触及高风险约束、方向冲突、RESULT_UNKNOWN 查证失败时介入
- 挂起时保留完整任务状态、候选方案、证据和建议动作
- 人的决定写回任务状态和长期记忆

**Context Engineering**

- 按角色装配上下文，只给任务状态、检索结果、证据摘要和允许读取的路径
- 短期记忆：本轮 `obs/`、当前候选、本轮失败原因
- 长期记忆：跨轮决策与诊断，由 OrchestratorAgent 在门禁后写入
- 按角色限制读路径、写路径、工具集和是否可见历史答案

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

- **framework/**：状态机、产物校验、门禁、重试、Agent Runtime、上下文装配、记忆检索、单写者、角色契约。禁止写死模块名、编译命令，也禁止写死某一个 CLI 名称作为唯一后端。
- **modules/_template/**：新模块接入脚手架。
- **modules/demo-service/**：示例插件，包含编译、部署、压测、采集、一致性校验的 dry-run 命令契约。
- **modules/_mock/**：内核 dry-run 用的假模块。
- 其他模块只需新增 `modules/<name>/`。

默认 Runtime 映射：

- OrchestratorAgent：确定性 Python
- PlannerAgent / ExecutorAgent：`codex`
- DiagnoserAgent / ReviewerAgent / 日志文本：`claude`
- 编译 / 上传 / 压测：只走模块工具

## 单轮闭环

仅跳过已提交、产物摘要一致的步骤。以下为默认步骤，决策闭环在功能验证和门禁后分别增加独立验证与评审。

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

功能验证与性能门禁拆开：一致性校验失败 `ROLLBACK`；性能无收益记 `EARLY_ABORT`，禁止重试刷指标。

## 目录结构

- `README.md`：设计目标、架构、运行方式和模块接入
- `docs/`：架构、插件契约、重试、借鉴与计划
- `framework/`：通用内核
- `modules/_template/`：新模块模板
- `modules/demo-service/`：示例插件
- `modules/_mock/`：假模块
- `runs/`：运行产物
- `tests/`：内核单测、插件契约测试、mock 第二模块接入测试

## 重试与异常

- TRANSIENT：超时 / 429 / 5xx，指数退避，最多 3 次
- RESULT_UNKNOWN：发布 / 流量切换 / 改配置超时，禁止自动重试
- FATAL：编译失败、开关未生效，立即失败
- CAPACITY：pool exhausted / OOM，换参数后作为新实验
- NEED_HUMAN：触及高风险约束或方向冲突，挂起
- ENV_DRIFT：换机 / 换驱动 / 换运行时，作废 baseline
- GATE_FAIL：门禁不通过，回滚后下一候选

细节见 [`retry.md`](retry.md)。

## 验收

- 指定 `--module modules/demo-service` 能 dry-run 完整 12 步，中断后可从 `state.json` 续跑
- 每次工具调用都有审计记录
- Role Agent 只通过契约读写 artifact；Runtime 可替换
- Diagnoser / Planner 能按当前观测召回相关记忆，且 blind 模式召回不到历史优化答案
- 角色上下文只含摘要和证据引用
- Executor 无法写记忆或改门禁；Reviewer 无法直接改代码
- 触及高风险约束或查证失败时挂起，恢复后从原步骤继续
- 指定 mock 模块时，内核无需改代码
- `framework/` 内检索不到模块专用命令字符串
- replay 夹具能产出合法 `diagnosis.json`
