# Perf Evolve Agent Harness

**English** · [简体中文](README.zh-CN.md)

Run a performance experiment, check that the result is still correct, and use the measurements to decide what to try next. Python controls the workflow. Five agent roles make decisions within a search space defined by the module.

The [local demo](modules/demo-service/README.md) scores 512 keys in order. With a 64-entry cache it computes just 32 scores; with 128-key batches it computes 128. Both strategies must reproduce the full baseline output. These are local operation counts, not production latency claims.

## Quick start

Run from the repository root in a Python environment with `pip`. The examples use `python`; use `python3` if that is your interpreter. No model CLI or GPU is required for the offline demo.

```shell
python -m pip install -r requirements.txt
python -m framework --module modules/demo-service --run-dir runs/demo-service/first --dry-run
```

Expected final output:

```json
{"status": "completed", "step": "digest"}
```

In `runs/demo-service/first/`, open `bench.json` for measurements, `verdict.json` for the gate decision and `events.jsonl` for the decision history. Repeating the command resumes the same run. Use a new directory for a fresh experiment.

> **Use trusted modules only.** `--dry-run` replaces model calls, not module commands. Scripts still run, measurements are taken, and `digest` appends a record to module memory when its directory exists. Use a disposable copy if you need a clean checkout.

## What the harness is for

An optimization can look successful for the wrong reason. The new configuration may never have loaded, a faster path may have dropped work, or the benchmark may have used a different input distribution. A useful experiment must distinguish these cases before it claims a gain.

The harness breaks a manual tuning session into steps with explicit outputs. An operator can pause after planning, inspect the evidence behind the chosen strategy, resume in another process and see why the gate accepted or rejected the result. The same framework can drive other workloads without embedding service-specific build or benchmark commands.

### Core capabilities

1. **Separate orchestration from business logic.** The host owns transitions, budgets and checkpoints. A module owns how to observe its workload, apply changes, compare outputs and measure cost.
2. **Keep control flow deterministic.** Python checks step results and advances the state machine. Moving from one step to the next does not itself require a model call.
3. **Give each role a verifiable output.** Diagnosis, planning, implementation, verification and review have different contracts. The host checks that the plugin preserves the proposed mechanism and candidate.
4. **Route work by role.** A module can use different CLI backends for planning, execution and review. This makes cost and quality trade-offs testable without changing the workflow.
5. **Retrieve before generating.** When a memory file exists, roles receive relevant methods and evidence references. A replay can additionally expose prior answers to test whether they help.
6. **Keep tool evidence.** Foreground calls record arguments, duration, return code and previews. Long jobs emit lifecycle events. Oversized foreground output is stored separately from the role context.
7. **Separate correctness from speed.** A candidate has to take effect and preserve behavior before the demo measures it. An independent review follows a passing performance gate.
8. **Distinguish retry, replan and escalation.** A transient tool error can retry the same command. A missed target can trigger a different plan. An ambiguous external write requires reconciliation.
9. **Constrain authority.** The framework limits the decision space, checks role actions and reserves shared-memory writes for the orchestrator. These checks do not replace process-level isolation.

## System architecture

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

The diagram shows component relationships. The [execution flow](docs/architecture.md) shows when each role runs and where the loop can stop. A plugin may use the shared gate evaluator, but the plugin defines the metric and supplies the verdict.

## How the loop works

1. **Observe and diagnose.** Collect evidence and identify the bottleneck. The default `blind` mode filters historical answers; `--mode replay` allows them.
2. **Plan and execute.** The planner can request a named probe before selecting a candidate. The executor selects an allowed parameter. The plugin applies the decision; the demo never evaluates model text as code.
3. **Verify and measure.** Check that the change took effect and preserved behavior. A verifier reviews this evidence before the benchmark. A reviewer checks the results after the performance gate passes.
4. **Replan or stop.** A missed target can send the plan and measurements back to the planner. The demo allows two replans. A failed check can block the run for human intervention; restarting does not count as approval.

### One complete experiment

The default workflow has ten steps. The full demo adds two independent role calls, marked below. Inspection calls happen inside planning and do not create extra committed steps.

1. `restore_env` — prepare the baseline; the demo records a simulated build.
2. `observe` — collect the initial observation in `obs/summary.json`.
3. `diagnose` — identify a mechanism and preserve the supporting retrieval results in `diagnosis.json`.
4. `plan` — inspect the workload if necessary and select a candidate in `plan.json`.
5. `implement` — apply the allowed parameter. The demo writes `implement.json` and a configuration diff.
6. `verify_effect` — prove the intended path ran, not just that a setting was written.
7. `verify_func` — compare every output with its baseline counterpart.
8. `verify` — **additional role**: inspect the plan and check results before benchmarking.
9. `bench` — run comparable measurements and record `bench.json`.
10. `gate_and_decide` — compare the candidate against the baseline and objective, then write `verdict.json`.
11. `review` — **additional role**: inspect the measured result and gate decision.
12. `digest` — summarize the accepted run and record its outcome for later retrieval.

### What changes on a second attempt?

Consider an LRU cache with 16 slots and a repeating sequence of 32 distinct keys. Three identical keys in a row do hit the cache, so the effect check passes. The scores are also correct. Yet the full access pattern evicts every key before it is reused: the candidate performs all 512 computations.

The demo gate returns `CONTINUE`. The host retains the original observations and diagnosis, hands the failed plan and measurements back to the planner, and invalidates checkpoints starting at `plan`. A 128-key batch can now reduce the work to 128 computations. The [walkthrough](modules/demo-service/README.md) explains how to reproduce that branch.

### Selecting a runtime

```yaml
runtime:
  diagnoser: claude
  planner: codex
  executor: codex
  verifier: claude
  reviewer: claude
  logs: claude
```

The mapping selects a CLI, not a specific model version or a token budget. The CLI configuration determines the underlying model. For example, a team may reserve a more capable backend for selecting a strategy and use a lower-cost backend for extracting observations. Compare decision quality, invocation count and cost before concluding that routing saves money. The `logs` mapping does not add a sixth role to the demo.

### Memory modes

- **Blind discovery** (`blind`, default): use methods, constraints and measurement guidance without retrieving records explicitly marked as answers. Keep known solutions out of unmarked notes.
- **Replay evaluation** (`replay`): allow known solutions and, in the demo, load the historical observation fixture. Inspect which entries were retrieved before judging a diagnosis. A replay tests access to evidence; it is not proof that a model discovered the solution independently.

## Other entry points

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/first --dry-run
python -m framework --module modules/demo-service --run-dir runs/demo-service/replay --mode replay --dry-run
python -m unittest discover -s tests -v
```

`_mock` exercises the ten-step workflow without role decisions. `demo-service` adds `verify` and `review` for twelve steps. For live model calls, configure the role backends in [module.yaml](modules/demo-service/module.yaml), install and authenticate the selected CLIs, then omit `--dry-run` and use a new directory. The workload stays local.

### Pause, inspect and resume

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run --stop-after plan
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run
```

A planned pause resumes with the ordinary command. Human approval is different: a blocked run needs an explicit decision. The following example uses a separate directory so the first command can create a new approval request.

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --hang-reason NEED_HUMAN
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --resume --decision approve --note "Scope confirmed"
```

Inspect the returned `status`, not just the process exit code. `approve` cannot override a failed gate. If a tool may already have written external state, reconcile the result instead of repeating the command. See [recovery procedures](docs/retry.md) for all decision types.

## Repository guide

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

- Start with [the orchestrator](framework/orchestrator.py) to follow a run. [The loader](framework/workflow/loader.py) checks a module before execution. [Decision schemas](framework/workflow/decisions.py) define the choices available to each role.
- Compare the [mock](modules/_mock/) with the [demo](modules/demo-service/) to see what changes when a module enables role decisions. [Historical snapshots](runs/snapshots/) document an earlier format, not restartable checkpoints.
- [Tests](tests/) exercise both successful and failed paths. The [acceptance plan](docs/plan.md) explains what those paths establish and what still requires a real deployment.

## Integrating another service

1. Copy `modules/_template/` into a new module directory and choose a stable module name. Keep commands out of `framework/`.
2. Define baseline assumptions and measurable targets. Supply observation, execution, validation, measurement and gate scripts in the module.
3. Start with the command workflow. Add decision roles, read-only probes and a bounded candidate set after you can reproduce success and failure without a model.
4. Test interruption, rejection and stale artifacts in a disposable environment before enabling external writes. See the [template instructions](modules/_template/README.md).

## Documentation

- [Demo walkthrough](modules/demo-service/README.md) · [Quant backtest module](modules/quant-backtest/README.md) · [Quant real snapshot module](modules/quant-real/README.md) · [Current status and test coverage](docs/STATUS.md)
- [Architecture and data flow](docs/architecture.md) · [Harness design choices](docs/harness-adoption.md)
- [Plugin contract](docs/plugin-contract.md) · [Module template](modules/_template/README.md)
- [Retries, gates and recovery](docs/retry.md) · [Design goals and acceptance criteria](docs/plan.md)
