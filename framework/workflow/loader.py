import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List

import jsonschema
import yaml

from framework.errors import ModuleLoadError

__all__ = ["ModuleLoadError", "ModulePlugin", "load_module", "DEFAULT_STEPS"]

SCHEMA_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "schemas"))
DEFAULT_STEPS = [
    "restore_env",
    "observe",
    "diagnose",
    "plan",
    "implement",
    "verify_effect",
    "verify_func",
    "bench",
    "gate_and_decide",
    "digest",
]


def _read_yaml(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ModuleLoadError(f"{path} must be a mapping")
    return data


def _validate(data: Dict[str, Any], schema_name: str, path: str) -> None:
    schema_path = os.path.join(SCHEMA_DIR, schema_name)
    with open(schema_path, encoding="utf-8") as fh:
        schema = json.load(fh)
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as exc:
        raise ModuleLoadError(f"{path} schema invalid: {exc.message}") from exc


@dataclass
class ModulePlugin:
    root: str
    name: str
    steps: List[str]
    commands: Dict[str, Any]
    slo: Dict[str, Any] = field(default_factory=dict)
    baseline: Dict[str, Any] = field(default_factory=dict)
    runtime: Dict[str, str] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)


def load_module(module_dir: str) -> ModulePlugin:
    module_dir = os.path.abspath(module_dir)
    manifest = os.path.join(module_dir, "module.yaml")
    if not os.path.isfile(manifest):
        raise ModuleLoadError(f"missing module.yaml: {manifest}")

    raw = _read_yaml(manifest)
    _validate(raw, "module.schema.json", manifest)

    commands_path = os.path.join(module_dir, raw.get("commands", "commands.yaml"))
    if not os.path.isfile(commands_path):
        raise ModuleLoadError(f"missing commands file: {commands_path}")
    commands = _read_yaml(commands_path)
    _validate(commands, "commands.schema.json", commands_path)

    slo = {}
    slo_path = os.path.join(module_dir, raw.get("slo", "slo.yaml"))
    if os.path.isfile(slo_path):
        slo = _read_yaml(slo_path)

    baseline = {}
    baseline_path = os.path.join(module_dir, raw.get("baseline", "baseline.yaml"))
    if os.path.isfile(baseline_path):
        baseline = _read_yaml(baseline_path)

    steps = list(raw.get("steps") or DEFAULT_STEPS)
    return ModulePlugin(
        root=module_dir,
        name=raw["name"],
        steps=steps,
        commands=commands.get("commands", commands),
        slo=slo,
        baseline=baseline,
        runtime=dict(raw.get("runtime") or {}),
        raw=raw,
    )
