# Design goals and acceptance criteria

**English** · [简体中文](plan.zh-CN.md) · [Project home](../README.md)

The first milestone is a testable decision loop. A successful run must demonstrate that a decision changed the executed work, the output remained correct, and the evidence justified accepting the candidate.

## Problem and scope

In a manual tuning session, an engineer reads a profile, proposes a change, builds it, compares outputs, runs a benchmark and decides whether to keep the change. A second engineer needs to know which binary ran, which data was used, what had already been ruled out and why the candidate was accepted. A chat transcript alone rarely answers all four questions.

The long-term objective is a workflow covering observation, diagnosis, constrained changes, builds, deployment, traffic replay, functional validation, benchmarking, review and memory. Not every service needs every step. The harness provides common decision and recovery mechanics; integrations must supply the domain-specific implementation.

**What is delivered now:** a single-writer Python orchestrator, configurable role runtimes, local module commands, structured retrieval, operator intervention, two runnable example workflows and a local measurement case. The demo changes a configuration, not application source code. It does not upload a binary, replay live requests or merge changes into another repository.

## Design principles

### Keep the workflow outside the model

The model is useful where several plausible mechanisms compete, additional evidence could change the decision, or a reviewer must assess an ambiguous result. Checking a return code, enforcing a limit or verifying that the outputs match should remain deterministic. A prompt should never be the only place a mandatory condition is stated.

### Separate a run from an attempt

A run has a module, a directory, a mode and a configuration. An attempt is one candidate inside that run. Inspecting the workload is part of planning; retrying an interrupted read is part of a command. Neither action is a new candidate. This distinction keeps measurement counts and operator decisions interpretable.

### Make independent decisions independently testable

A valid JSON response proves only that a role followed the response format. A matching plan proves that the plugin honored the candidate. An effect test proves the changed path was exercised. A parity test establishes the checked outputs. Only the benchmark can establish the measured difference. No single artifact proves all five.

## System design

```mermaid
flowchart TB
  Inputs[Manifest + baseline + objectives] --> Run[Run state]
  Run --> Obs[Observe and diagnose]
  Methods[Methods and evidence] --> Obs
  Obs --> Plan[Plan a candidate]
  Plan --> Apply[Apply allowed change]
  Apply --> Check[Check effect and parity]
  Check -->|verified| Measure[Measure comparable work]
  Measure --> Gate[Apply objective]
  Gate -->|target missed| Budget[Check remaining attempts]
  Budget -->|allowed| Plan
  Gate -->|passed| Review[Independent review]
  Review -->|accepted| Digest[Persist outcome]
  Review -->|revise| Budget
  Check -->|failed| Hold[Operator intervention]
  Budget -->|exhausted| Hold
  Digest -.->|future replay| Methods
```

The [architecture guide](architecture.md) maps these responsibilities to code. The [plugin contract](plugin-contract.md) specifies the machine-readable steps and response formats. The following sections explain the intended behavior, trade-offs and acceptance evidence.

## Phase 1: bounded optimization

1. **Make decisions observable.** Inject two valid role responses into the same workload. Require distinct plans, configuration patches and measured work counts, not just different agent transcripts.
2. **Maintain correctness.** Verify that the selected configuration is active. Compare every output against the baseline before measuring. Keep model review separate from deterministic checks.
3. **Use feedback.** A low-value candidate should trigger a new plan with prior evidence. Limit probes and replans, preserve the budget across restarts, and stop when it is exhausted.
4. **Recover deliberately.** Resume committed work without treating stale files as success. Never turn a rejection or failed gate into success on restart. Require reconciliation for uncertain external writes.
5. **Keep the core reusable.** The ten-step mock must still run without a decision loop. A new plugin supplies configuration, commands and artifacts without editing the framework.

## Capability requirements and verification

### 1. Role agents and runtime routing

Separate diagnosis from solution selection. A diagnosis such as “repeated fetches dominate” leaves room for several remedies; binding it immediately to one cache size prevents a meaningful comparison. The planner chooses the strategy, the executor selects a valid parameter, and the plugin owns implementation details.

Use independent verifier and reviewer calls for different questions. The verifier asks whether the change works and preserves behavior. The reviewer asks whether the measurements support accepting it. They may use the same backend; independence here refers to invocation, role and evidence, not separate model providers.

**Verification:** compare the same workload with different injected decisions. Check the formal plan, configuration diff, measured fetch count and role invocation order. Reject candidates outside the declared set before executing the module.

### 2. Workflow and recovery

Keep the last committed result separate from the current command. A process may fail after writing output but before confirming success. Restart from the first uncommitted step, verify previous checksums and never infer approval from the presence of a verdict file.

**Verification:** stop after planning, resume in another process and verify that completed work is skipped. Change a committed artifact in a disposable copy; the run must block. Interrupt a marked write; the run must request reconciliation rather than issue another write.

### 3. Tool pipeline and long jobs

Builds, profiling and load generation have different failure modes. A command specification should make its result, timeout and side effects explicit. Prefer small structured outputs with references to large logs. An operator should be able to identify the step that failed without reading the whole conversation.

The local job registry helps track a running benchmark but is not a durable queue. A production integration needs a stable job ID, a status lookup and cancellation semantics before it can safely reconnect to work after a restart.

### 4. Retrieval and knowledge policy

Distinguish measurement methods, constraints, verified solutions and excluded directions. For example, “measure cache misses over the same interval” is a method; “capacity 64 solved this trace” is a prior answer. Keep each entry tied to an evidence path and the relevant module.

Run blind discovery and replay in different directories. Check the retrieved IDs before comparing outputs. The demo also changes the observation source in replay mode, so the two modes are not a controlled experiment on retrieval alone. A rigorous comparison would hold the observations fixed and vary only answer visibility.

### 5. Context engineering and memory

Keep three kinds of state distinct: evidence from this attempt, feedback from earlier attempts in this run, and reusable experience across runs. Probe results should expire after replanning, while the previous plan and measurements remain available as feedback. Only an accepted result should be summarized by the demo's final step.

**Verification:** inspect the context sent to the next planner. It must contain the reason for the previous failure and the available measurements. A large output should be referenced rather than copied into every request. Repeating the final step must not duplicate the same digest.

### 6. Human intervention and risk control

Ask a person when the proposed scope is unclear, an independent reviewer rejects the evidence, or a write may already have taken effect. Preserve the reason, step and decision note. A rejection is a terminal decision by the operator; a request for another plan consumes the run's existing budget.

Approval records are local workflow data. They do not establish the identity of an approver or enforce organizational authorization. A service that requires formal approval must integrate those controls separately.

### 7. Module portability

The [mock](../modules/_mock/) checks that basic orchestration works without an external model. The [template](../modules/_template/README.md) captures the minimum command layout. The [demo](../modules/demo-service/README.md) adds the optional decision loop. Keep service names, build commands and workload-specific thresholds out of the core.

## Measurement and gate design

### Establish a comparable baseline

For a real service, record the source revision, loaded binary or model identifier, hardware, runtime, request distribution, concurrency, warm-up and measurement interval. A deployment command returning zero does not establish which version served a request. Verify the loaded version independently.

The following is an **illustrative service SLO**, not the active demo target. It preserves the original service-oriented acceptance example for plugin authors.

```yaml
qps: 1000
p99_ms: 10
success_rate: 0.999
```

Collect throughput, server-side latency and successful requests over the same window. Do not average per-minute P99 values to approximate the full-window percentile. Use the request samples or a mergeable latency distribution. Keep the denominator and treatment of timeouts consistent across candidates.

### Decide what to do with the evidence

1. If the change did not take effect or the output differs, stop the candidate. Performance cannot compensate for a correctness failure.
2. If the measured P99 exceeds the comparable baseline, the generic gate can return `EARLY_ABORT`, even when the absolute SLO is still met.
3. If the objective is unmet, use `CONTINUE` to feed the measurement back. Do not repeat the same benchmark until it happens to pass.
4. On `PASS`, review evidence before writing the final digest. For external systems, a rollback verdict and a confirmed rollback operation are different events.

## Reproduce the acceptance checks

```shell
python -m unittest tests.test_decision_loop -v
python -m unittest discover -s tests -v
```

The [demo](../modules/demo-service/README.md) uses 512 requests for 32 distinct keys. All output scores must match in order, and the candidate must perform at most half as many underlying fetches as the baseline. Timing is reported separately to avoid making host load a pass condition.

## Before using a production service

- Replace demo commands with trusted integrations. Define a comparable baseline, a representative workload, accuracy criteria, an explicit measurement window and service-specific SLOs.
- Specify who may approve changes, how writes are deduplicated, how to reconcile ambiguous results and who performs rollback. Verify these procedures outside the offline fixture.
- Evaluate live model choices on held-out cases. Track task quality, intervention rate, latency and cost separately from the optimized service's own performance.

These are integration requirements, not claims about the demo. See [current status](STATUS.md) and the [plugin contract](plugin-contract.md).
