# Plugin contract

**English** · [简体中文](plugin-contract.zh-CN.md) · [Project home](../README.md)

Start from the [template](../modules/_template/README.md) for a command workflow or the [demo](../modules/demo-service/README.md) for a decision loop. A plugin owns its scripts and decides how to measure success.

## Module layout

```text
modules/my-service/
├── module.yaml
├── commands.yaml
├── baseline.yaml
├── slo.yaml
├── scripts/
├── memory/entries.jsonl
├── replay/
├── README.md
└── README.zh-CN.md
```

The manifest names the module and orders the steps. The command map says how to execute them. Keep the baseline separate from the target: the baseline describes what ran before the change; the SLO describes what an acceptable result must achieve.

The optional `memory/entries.jsonl` file supplies reusable methods, previous answers and evidence references. The optional `replay/` directory contains fixtures selected by module scripts. The loader does not automatically replay arbitrary files from this directory.

### Manifest fields

- `name` identifies the plugin in checkpoints and retrieval filters. Do not reuse an existing run directory after renaming a module.
- `code_root` and `service` describe the module for integration code. The current command runner uses the module directory as its working directory, not `code_root`.
- `steps` is an ordered list of distinct step names. Every selected step requires a command specification. Probe names must not appear as ordinary steps.
- `runtime` chooses the CLI for each role; `role` on a command activates the role. Configuring a backend without assigning the role does not invoke it.

## Manifest and commands

`module.yaml` requires `name`. The loader resolves `commands`, `slo` and `baseline` relative to the module root, defaulting to `commands.yaml`, `slo.yaml` and `baseline.yaml`. The command file is required. Missing SLO or baseline files yield empty mappings, but a plugin may require them. `runtime` maps roles to CLI names.

If `steps` is omitted the default is:

```text
restore_env → observe → diagnose → plan → implement → verify_effect
→ verify_func → bench → gate_and_decide → digest
```

Each entry under `commands` needs a unique, run-relative `artifact` and either a nonempty argument array in `command` or a supported `decision_only` role. This excerpt shows the two forms; see the [full command file](../modules/demo-service/commands.yaml).

```yaml
commands:
  plan:
    role: planner
    command: ["python3", "scripts/plan.py"]
    artifact: plan.json
    timeout_s: 30
  verify:
    role: verifier
    decision_only: true
    artifact: verification.json
```

- `timeout_s` is positive and defaults to 60 seconds. `long_running: true` selects the job runner. A leading `python3` is replaced with the interpreter running the framework.
- Mark any operation that writes to an external system `side_effect: true`. The host persists `inflight` before the command and suppresses automatic retries. The plugin must handle external idempotency and reconciliation.
- Scripts run in the module root. `HARNESS_RUN_DIR` is the absolute output directory; `HARNESS_DRY_RUN` is `1` or `0`; `HARNESS_MODE` is `blind` or `replay`. Honor the flags and create the artifact even offline.

## Opting into the decision loop

Add `verify` immediately after `verify_func` and `review` after `gate_and_decide` in the default sequence. Both require `decision_only: true`, `role` and `artifact`, without `command`. Declare probes as separate read-only commands outside `steps`. Example from [module.yaml](../modules/demo-service/module.yaml):

```yaml
decision_loop:
  max_replans: 2
  max_inspections: 1
  probes: [profile_keys]
  candidates:
    cache: [64, 16]
    batch: [128, 32]
```

`max_inspections` counts distinct probes per attempt (default 2, range 0–5). `max_replans` counts additional plans after the initial plan (default 1, range 0–10). A value of zero disables the corresponding action.

## Role outputs

The host validates each response against the current `output_schema`. Commands read decisions from `agents/<step>.json`. The examples below show the decision fields, without runtime metadata.

1. `diagnose` / `diagnoser`: `{"mechanism":"redundant fetches"}`. Preserve `mechanism` in the formal JSON artifact.
2. `plan` / `planner`: `{"action":"inspect","tool":"profile_keys"}` requests a declared probe at most once per attempt. Its JSON object must fit in 8 KiB. The next request receives it under `observations`. Finish with `{"candidate":"cache"}` and preserve that candidate in the plan artifact.
3. `implement` / `executor`: `{"candidate":"cache","parameter":64}`. The candidate must match the plan and the parameter must belong to its allowlist. The plugin implements the action.
4. `verify` / `verifier` and `review` / `reviewer`: `{"decision":"accept","reason":"checks passed"}`. Each can instead request `replan` or `reject`, with a reason. These calls are independent and cannot overturn a failed deterministic check.

Any role can return `{"action":"ask_human","reason":"confirm scope"}`. After approval the role is called again with the note in `approval`.

## Artifact acceptance

Return exit code zero and write a nonempty artifact. A `.json` artifact must be a nonempty object. If present, `ok` must be `true` for success. In a decision loop, `verify_effect` must include `checked: true` and `verify_func` must include `ok: true`. A gate must return an explicit decision. See [retries and recovery](retry.md).

References: [manifest schema](../framework/schemas/module.schema.json), [command schema](../framework/schemas/commands.schema.json), [decision validation](../framework/workflow/decisions.py).

## Implementing a command

The following example runs as `scripts/plan.py` in a module with a planner role. It preserves the selected candidate and adds a reference to the diagnosis. The host verifies that the formal candidate matches the role response.

```python
import json
import os
from pathlib import Path

run = Path(os.environ["HARNESS_RUN_DIR"])
proposal = json.loads((run / "agents/plan.json").read_text(encoding="utf-8"))
plan = {
    "ok": True,
    "candidate": proposal["candidate"],
    "diagnosis_ref": "diagnosis.json",
}
target = run / "plan.json"
pending = target.with_suffix(".tmp")
pending.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
pending.replace(target)
```

Do not emit a fixed fallback candidate when the response is missing. A successful script that silently replaces the proposal invalidates the experiment. For an executable example, compare [the planner](../modules/demo-service/scripts/plan.py) with [the executor](../modules/demo-service/scripts/implement.py).

## Integration checklist

1. Load the module with all declared steps. Verify distinct artifact paths and correct ordering of verification, benchmark, gate and review.
2. Test two candidates with different measurable effects. Verify that role decisions reach the formal artifacts and that executor parameters are actually applied.
3. Supply a deliberately incorrect output in a disposable test. Confirm that no benchmark or successful digest follows a failed functional check.
4. Stop and restart the same run. Verify that already committed commands are not executed again, and that an uncommitted leftover does not skip validation.
5. Check the behavior of every external write on timeout before allowing live execution. Document where an operator can verify the actual external result.
