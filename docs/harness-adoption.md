# Harness design choices

**English** · [简体中文](harness-adoption.zh-CN.md) · [Project home](../README.md)

The harness keeps a small set of mechanisms for running repeatable experiments. It does not embed an external agent platform. This guide explains why each mechanism exists and how to check it.

## Adoption checklist and code map

The original checklist covers nine mechanisms. Some are enforced by the core, some depend on module authors, and some are limited to local execution. The last column identifies the evidence to inspect when extending a module.

| Mechanism | Where it lives | What to inspect |
|---|---|---|
| Capability boundaries | [Loader](../framework/workflow/loader.py), [roles](../framework/agents/agents.py) | Which configuration, runtime or script needs to change? |
| Session record | [StateStore](../framework/workflow/state.py) | `state.json`, committed artifacts and `events.jsonl` |
| Tool pipeline | [ToolRunner](../framework/tools/tools.py), [spill](../framework/tools/spill.py) | `tool_call.jsonl`, previews and large output files |
| Background jobs | [JobRegistry](../framework/tools/jobs.py) | Pair `job_started` and `job_completed` by job ID. |
| Approval | [Copilot](../framework/workflow/copilot.py) | `copilot_hang`, `copilot_resume`, operator note and final status |
| Role runtime | [Runtime adapters](../framework/agents/runtime.py) | Compare the requested backend with `runtime` in each role artifact. |
| Session retrieval | [Retriever](../framework/memory/retrieval.py) | Check retrieved IDs and evidence in `blind` and `replay`. |
| Loop control | [Decision schemas](../framework/workflow/decisions.py), [retry policy](../framework/workflow/retry.py) | Separate probe limits, plan limits and transient command attempts. |
| Replay tests | [Fixtures](../modules/demo-service/replay/), [historical snapshots](../runs/snapshots/) | Replay an input fixture; never treat an old output snapshot as a current checkpoint. |

### Choosing the right extension point

- For a new service, keep the roles and add measurement scripts and artifact conventions. An implementation that needs to know a particular executable belongs in the module.
- For a new model backend, implement the [runtime interface](../framework/agents/runtime.py). A backend adapts requests and responses; it should not decide which steps to skip.
- For a new decision type, define the valid fields, when it is allowed, how it affects downstream checkpoints and how it is tested. Changing only a prompt does not define a new state transition.

## Decisions are not commands

The model chooses among named actions. A plugin owns their implementation. For example, a planner can request `profile_keys`, but the executable and arguments come from [commands.yaml](../modules/demo-service/commands.yaml). The host rejects an undeclared probe, a changed candidate or an out-of-range executor parameter.

**Check:** compare `agents/plan.json`, `plan.json` and `implement.json` in a demo run. The same candidate should reach all three files.

## Evidence replaces conversation history

Each role receives the current task, evidence, retrieved memories and its decision schema. A probe adds an observation. Replanning keeps a summary of the previous attempt instead of replaying an entire conversation.

**Check:** inspect `agent_decision`, `observation` and `replan` events in `events.jsonl`. The final per-step agent file can be overwritten by later calls; consult the events for earlier decisions.

## Recovery distinguishes progress from success

A script can write a verdict and still exit with an error. The orchestrator interprets a failed gate before marking the step done. A checkpoint is reusable only when the committed path and checksum agree. External writes require explicit declaration and reconciliation if interrupted.

**Check:** see the [decision-loop tests](../tests/test_decision_loop.py) for nonzero gate exits, rejected approvals, interrupted writes and changed artifacts.

## Reconstructing an experiment

Suppose the final `plan.json` shows a batch strategy, but the first agent message proposed a cache. To explain the difference, work backwards from the accepted result.

1. Check `state.json` for the latest status, committed steps and `feedback`. Distinguish an earlier attempt from the current plan.
2. Find the `replan` event. The triggering step tells you whether a verifier, the performance gate, the reviewer or a human requested another attempt.
3. Compare the previous measurement with the actual candidate. Use `agent_decision` events for earlier role responses, not just the last `agents/implement.json`.
4. Inspect the tool records and job events. A foreground command finishing successfully does not establish that the gate passed; a completed job is not the same as a completed workflow.
5. If an operator intervened, check the recorded note and whether execution resumed, replanned or stopped. The audit sequence matters more than the existence of a final file.

## Operational conventions

Keep observations small and retain paths to raw data. Do not assume log files are immutable archives: later calls can reuse the same spill filename. If every attempt must be reproducible, the module should archive raw data by run and attempt.

Keep commands in modules and backend-specific invocation details in adapters. Treat each module as trusted executable code. Dry-run is appropriate for testing the contract only after confirming what its scripts actually do.

## What remains outside the harness

Local files, keyword retrieval and in-process jobs suit a single writer. The harness does not provide a distributed scheduler, a process sandbox, a vector database, a plugin marketplace or a graphical client. [Architecture](architecture.md) describes the implemented boundaries; [status](STATUS.md) separates tested behavior from future work.
