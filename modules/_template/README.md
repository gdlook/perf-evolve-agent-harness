# Module template

**English** · [简体中文](README.zh-CN.md) · [Project home](../../README.md)

This directory contains a **scaffold**, not a runnable module. Its commands reference Bash scripts that you must implement or replace. To see a runnable example first, use [demo-service](../demo-service/README.md).

## Create a module

1. Copy this directory to `modules/my-service/`. Replace `CHANGE_ME` in [module.yaml](module.yaml) and choose the workflow steps.
2. Set the baseline in [baseline.yaml](baseline.yaml) and the acceptance thresholds in [slo.yaml](slo.yaml). Decide which metrics are comparable across runs.
3. Implement the commands in [commands.yaml](commands.yaml). Use a unique artifact path for each step. On Windows, supply Bash or replace the commands with supported executables.
4. Write artifacts under `HARNESS_RUN_DIR`. Check `HARNESS_DRY_RUN` before performing external work. Mark external writes with `side_effect: true`. A successful `gate_and_decide` must explicitly report `PASS`.
5. Test from the repository root only after implementing the scripts. Use a new directory for each independent experiment.

```shell
python -m framework --module modules/my-service --run-dir runs/my-service/first --dry-run
```

## Add role decisions

The `runtime` mapping alone does not activate roles. Set `role` on the relevant commands. For a bounded decision loop, add `decision_loop`, the two decision-only steps and allowed candidates as described in the [plugin contract](../../docs/plugin-contract.md). Compare against the [demo manifest](../demo-service/module.yaml) and [demo commands](../demo-service/commands.yaml).

Keep the plugin's command strings and business rules in its own directory. Replace this guide in both languages with your module's instructions.

## First integration: start with one observation

Before wiring a build or a deployment, verify that the harness can discover your module, execute one local command and commit its artifact. In the copied template use these two small configuration files. This smoke test does not require an agent runtime.

`module.yaml`:

```yaml
name: my-service
steps: [observe]
```

`commands.yaml`:

```yaml
commands:
  observe:
    command: ["python3", "scripts/observe.py"]
    artifact: obs/summary.json
    timeout_s: 30
```

Create `scripts/observe.py` in the copied directory:

```python
import json
import os
from pathlib import Path

out = Path(os.environ["HARNESS_RUN_DIR"]) / "obs" / "summary.json"
out.parent.mkdir(parents=True, exist_ok=True)
sample = {"ok": True, "summary": "Local smoke test", "source": "fixture"}
out.write_text(json.dumps(sample), encoding="utf-8")
```

Run the command from the creation instructions above. Expect `{"status":"completed","step":"observe"}`. Check the entry for `observe` in `state.json` and the foreground command record in `tool_call.jsonl`. A second invocation in the same directory should skip the committed step.

When the smoke test passes, restore the full step list and command definitions in the copy. Replace the fixture with a real observation, specify how to compare the baseline, and implement failure cases before enabling external writes. Start a fresh run directory after changing the configuration.
