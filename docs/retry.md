# Retries, gates and recovery

**English** · [简体中文](retry.zh-CN.md) · [Project home](../README.md)

Retry a transient tool failure, replan when an experiment misses its target, and stop when a write has an unknown outcome. These are distinct actions with separate rules.

## Command failures

[RetryPolicy](../framework/workflow/retry.py) wraps module commands, not every model call. It classifies `TimeoutError`, `ConnectionError`, exception names containing `timeout`, and messages containing `timeout` or `429` as `TRANSIENT`. Other exceptions default to `FATAL`. A generic HTTP 5xx is not automatically retried.

There are **three attempts total**, with waits of 2 and 8 seconds before attempts two and three. Offline waits are zero. A missing artifact, invalid decision or unhandled command failure stops the run. Returning `error_class: TRANSIENT` in JSON is not a substitute for a retryable command exception.

Mark external writes `side_effect: true`. An exception or interrupted write leaves a persisted `inflight` marker. Do not retry the write blindly. Check the external system, reconcile the result and use a new directory when it is safe to proceed.

## Error classification and operator actions

The original seven categories describe different points in the workflow. The retry policy classifies command exceptions; the orchestrator also interprets structured `error_class` fields. A structured error and an exception with similar wording are not interchangeable.

| Category | Example | Handling |
|---|---|---|
| `TRANSIENT` | A retryable observation times out. | Repeat the command within the attempt limit. |
| `RESULT_UNKNOWN` | A marked deployment times out after submission. | Stop, look up its real outcome and reconcile. |
| `FATAL` | A command fails without a recognized recovery path. | Inspect the failure, fix its cause and retry deliberately. |
| `CAPACITY` | A plugin reports an exhausted resource pool. | Block. Replan only if budget and write protection allow it. |
| `NEED_HUMAN` | A role asks for confirmation of scope. | Block and record an explicit operator decision. |
| `ENV_DRIFT` | The plugin detects a changed driver or host. | Re-establish a comparable baseline in a fresh directory. |
| `GATE_FAIL` | Functional validation fails or a gate aborts. | Do not retry the same measurement automatically. |

Capacity and environment changes require detection by the module. The framework does not recognize arbitrary log messages as a changed device or an invalid baseline. A plugin can explicitly report the following non-success result:

```json
{"ok": false, "error_class": "ENV_DRIFT", "detail": "Loaded runtime differs from baseline"}
```

## Gate decisions

- `PASS`: proceed to review in the demo. A passing gate alone does not complete the run.
- `CONTINUE`: retain the observation and diagnosis, save feedback, invalidate the plan and downstream checkpoints and try another candidate. The same budget covers a verifier or reviewer requesting `replan`.
- `ROLLBACK` and `EARLY_ABORT`: block with `GATE_FAIL`, even if the gate writes its decision and exits nonzero. These labels do **not** roll back external state.

The [generic gate](../framework/workflow/gates.py) checks functional parity, effect, P99 regression and configured SLOs. The [demo gate](../modules/demo-service/scripts/gate.py) also checks the fetch ratio. The decision loop can block failed effect or functional checks before benchmarking.

## Pausing and resuming

For a planned checkpoint, use `--stop-after plan`. Run the same command again without `--stop-after`; do not add `--resume` unless the state is `blocked_human`. Use one process per run directory.

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run --stop-after plan
python -m framework --module modules/_mock --run-dir runs/_mock/pause --dry-run
```

The host checks module identity, mode, configuration and committed artifact digests. A changed configuration needs a new directory. A missing or modified committed artifact blocks with `CHECKPOINT_INVALID`. A leftover file without a committed step cannot skip that step.

## Human decisions

Inspect `state.json` and `events.jsonl` first. Running a blocked workflow without an explicit decision leaves it blocked. A CLI process can exit normally while returning `blocked_human`; check the JSON status, not just the exit code.

```shell
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --hang-reason NEED_HUMAN
python -m framework --module modules/_mock --run-dir runs/_mock/approval --dry-run --resume --decision approve --note "Scope confirmed"
```

- `approve` applies only to `NEED_HUMAN`. It permits another attempt, not a waiver of checks.
- `replan` requests a new plan after a failed gate, `REVIEW_REJECTED`, `CAPACITY` or an approval request, subject to budget and write protection. Without a decision loop or remaining budget, the run blocks with `REPLAN_LIMIT`.
- `reject` and `terminate` persist `rejected` and `terminated`. Neither resumes automatically.
- `RESULT_UNKNOWN`, `CHECKPOINT_INVALID`, `ENV_DRIFT`, `REPLAN_LIMIT` or a pending external write cannot be overridden by approval or replanning. Investigate before starting a new run.

## Troubleshooting by run state

### The process stopped after producing a verdict

Read `verdict.json` and `state.json` together. A verdict containing `ROLLBACK` can be written before a nonzero exit. The host must preserve `blocked_human` and must not mark the gate complete. Starting the same workflow again returns the block. A valid replan or an explicit terminal decision is required.

### The new plan did not run

Check `feedback` length against `max_replans`. Check whether an already committed step at or after `plan` declared an external write. A remaining plan budget does not authorize repetition of a previous external write. An exhausted probe budget only removes inspection choices; it does not itself authorize or forbid a new candidate.

### The workflow is blocked after a machine restart

Inspect `blocked.reason`, `blocked.step` and `inflight` before rerunning. If a write was in progress, use the external system's operation record rather than assuming failure. If a checksum differs, preserve both the state and the output for diagnosis. Do not manually mark a step complete or copy a successful verdict from another run.
