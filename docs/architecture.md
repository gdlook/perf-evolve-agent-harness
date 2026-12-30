# Architecture and data flow

**English** · [简体中文](architecture.zh-CN.md) · [Project home](../README.md)

The [orchestrator](../framework/orchestrator.py) controls the order of operations. A role proposes a decision, the host validates it, and a module script performs the domain work. This separates the question “what should we try?” from “what is allowed to run?”

## Layers and ownership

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

The diagram separates the decisions made by a role from the state transitions made by the host. For instance, `reviewer` may recommend another attempt, but the orchestrator decides whether the budget and any prior external writes permit it. A plugin can produce a measurement; it cannot create a valid checkpoint merely by leaving a file on disk.

### Role responsibilities and declared permissions

The following matrix reflects [the role definitions](../framework/agents/permissions.py). It describes actions checked by the framework, not process privileges. A role's permission to request a tool is not permission to invent a command.

| Role | Declared actions | Responsibility in a run |
|---|---|---|
| `orchestrator` | `write_state`, `write_memory`, `run_tool`, `hang`, `resume` | Validate, schedule, commit and retain outcomes. |
| `diagnoser` | `read_obs`, `read_memory`, `write_artifact` | Name a plausible cause based on observations. |
| `planner` | `read_memory`, `write_artifact` | Select a strategy; the host runs requested probes. |
| `executor` | `write_code`, `write_artifact`, `run_tool` | Select a permitted implementation parameter in the demo. |
| `verifier` | `run_tool`, `write_artifact` | Assess evidence of activation and correctness. |
| `reviewer` | `read_obs`, `write_artifact` | Assess measurements and the passing verdict. |
| `copilot` | `hang`, `resume`, `read_state` | Record an operator's decision and note. |

The [memory store](../framework/memory/memory.py) checks the writer role. A reviewer does not have `write_code`, and an executor does not have `write_memory`. The [role tests](../tests/test_phase2.py) exercise these checks. CLI processes and plugin scripts are separate trust boundaries; the matrix does not restrict their operating-system access.

## Decision loop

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

This is the demo's normal path. A role can also request human input. The base workflow omits `verify` and `review`. The planner's probe loop is bounded separately from the number of attempts.

## Components

- [Module loader](../framework/workflow/loader.py) validates the manifest and command map against [JSON schemas](../framework/schemas/), checks step ordering and rejects conflicting artifact paths. Module scripts and measurement policy live under `modules/`.
- [RoleAgent](../framework/agents/agents.py) assembles context and records the runtime response in `agents/<step>.json`. [Decision schemas](../framework/workflow/decisions.py) restrict the planner to available probes and candidates and bind the executor to the chosen candidate. An invalid response stops execution before the plugin consumes it.
- [ToolRunner](../framework/tools/tools.py) runs foreground commands. Completed subprocess calls record the command, role, duration, exit code and output previews in `tool_call.jsonl`. Large outputs spill to `spill/`. [JobRegistry](../framework/tools/jobs.py) runs long jobs on a worker thread and emits start and completion events. The orchestrator waits for the job before advancing.
- [Copilot](../framework/workflow/copilot.py) records human decisions. A human `reject` ends the run; an agent `reject` requests human review. See [recovery rules](retry.md).

## Runtime selection

[Runtime selection](../framework/agents/runtime.py) honors an injected runtime first. Otherwise the CLI's `--dry-run` uses `OfflineRuntime` for a decision loop and `FakeRuntime` for ordinary role steps. Offline responses are deterministic test fixtures.

For live runs the demo maps planner and executor to `codex exec`, and diagnoser, verifier and reviewer to `claude -p`. The selector may fall back to another installed CLI. Check `runtime` in the role artifact to see which backend actually ran. A missing backend or malformed response is not treated as a successful decision.

## Context and memory

The [retriever](../framework/memory/retrieval.py) reads JSONL entries, filters by module, scores keyword matches and returns up to five hits by default. `blind` excludes records marked `answer: true`; `replay` allows them. This is a metadata filter, not an isolation guarantee or vector search.

The [context assembler](../framework/memory/context.py) supplies task metadata, observation summaries, evidence paths and retrieval results. Decision steps additionally receive the goal, output schema, candidates, inspection results, feedback and any approval note. Committed JSON artifacts up to 8 KiB are included directly; larger or non-JSON artifacts are represented by a path and checksum.

On `digest`, the orchestrator records the outcome in `memory.jsonl` and, if the module has a memory directory, `memory/entries.jsonl`. The digest ID is derived from the module and absolute run directory. Repeating the same digest does not append a second record.

### What each role sees

The base `task_state` contains `module`, `step`, `slo`, `baseline` and `status`, rather than the full execution history. When available, the orchestrator extracts `hotspot`, `summary` and `mechanism` from `obs/summary.json` for retrieval. If no observation is available, it can use the step name as a query.

The retriever normalizes case, splits the query on whitespace and underscores and counts matching terms across `kind`, `mechanism`, `text` and `id`. Entries for other modules are excluded unless shared. Ties are resolved by ID. The role receives only `id`, `kind`, `text` and `evidence` for each hit.

For the bounded loop the host adds these fields:

- `goal` and `output_schema` describe this invocation, including allowed choices. The schema changes after a probe is used or the planner selects a candidate.
- `evidence` maps committed step names to JSON or references. `observations` contains successful inspections for this attempt only.
- `attempt` starts at zero. `feedback` contains the source and reason for each replan plus available results from `plan`, `verify`, `bench`, `gate_and_decide` and `review`. A verifier that requests replanning before measurement will have no benchmark for that attempt.
- `approval` contains the approved step and operator note, if applicable. Committing the step clears it.

### Example: a planner requests evidence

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

The second request cannot repeat `profile_keys` within this attempt. The planner artifact is overwritten by the later response, while `agent_decision` events preserve the sequence. The module's `plan.json` must match the candidate before the executor is called.

## Durable state and trust boundary

[StateStore](../framework/workflow/state.py) replaces `state.json` via a temporary file. A committed step records its artifact path and SHA-256. The event log is an audit trail, not the source of checkpoint validity. Live job threads are not persisted.

Use one writer per run directory. [Role permissions](../framework/agents/permissions.py) govern framework actions such as writing memory or requesting approval; they do not sandbox CLI processes or plugin scripts. Only load trusted modules.

### Checkpoint lifecycle

1. On startup, the host compares the module name, the offline flag, retrieval mode and a fingerprint of the manifest, commands, SLO and baseline. This fingerprint is not a hash of the service binary or script source. Preserve those separately when comparing runs.
2. A command removes the prior uncommitted output at its declared path before execution. The host checks exit status, required outputs and business verdicts. Only then does it record the path, summary and checksum in `steps_done`.
3. On restart, previously committed steps are checked before a `step_skipped` event is emitted. A missing digest in an old snapshot is not implicitly trusted. Start a new run instead.
4. Replanning removes checkpoints from `plan` onward and clears inspection and approval state. Earlier evidence is retained. A previous external write in the part to be repeated prevents automatic replay.

See the [plugin contract](plugin-contract.md) for the exact command environment, and [failure handling](retry.md) for actions permitted after a block.
