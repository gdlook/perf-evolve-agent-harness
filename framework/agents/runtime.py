import json
import shutil
import subprocess
from typing import Any, Dict, List, Optional


class RuntimeError_(RuntimeError):
    pass


class AgentRuntime:
    name = "base"

    def invoke(self, role: str, context: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class FakeRuntime(AgentRuntime):
    name = "fake"

    def __init__(self, response: Optional[Dict[str, Any]] = None):
        self.response = response or {"ok": True}
        self.calls: List[Dict[str, Any]] = []

    def invoke(self, role: str, context: Dict[str, Any]) -> Dict[str, Any]:
        self.calls.append({"role": role, "retrieval": context.get("retrieval", []), "context": context})
        return dict(self.response)


class CliRuntime(AgentRuntime):
    def __init__(self, binary: str, extra_args: Optional[List[str]] = None):
        self.binary = binary
        self.extra_args = extra_args or []
        self.name = binary

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def invoke(self, role: str, context: Dict[str, Any]) -> Dict[str, Any]:
        if not self.available():
            raise RuntimeError_(f"runtime missing: {self.binary}")
        prompt = json.dumps({"role": role, "context": context}, ensure_ascii=False)
        if "output_schema" in context:
            prompt = ("Return only a JSON object matching output_schema. Decide from the supplied "
                      "evidence only. Do not run tools or modify files yourself.\n" + prompt)
        proc = subprocess.run(
            [self.binary, *self.extra_args, prompt],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0:
            raise RuntimeError_(proc.stderr or f"{self.binary} failed")
        text = (proc.stdout or "").strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise RuntimeError_(f"{role}: expected a JSON object") from exc


DEFAULT_RUNTIME = {
    "planner": ("codex", ["exec"]),
    "executor": ("codex", ["exec"]),
    "diagnoser": ("claude", ["-p"]),
    "reviewer": ("claude", ["-p"]),
    "logs": ("claude", ["-p"]),
}


def _cli_args(binary: str) -> List[str]:
    return ["exec"] if binary == "codex" else ["-p"]


def build_runtime(
    role: str,
    override: Optional[AgentRuntime] = None,
    runtime_map: Optional[Dict[str, str]] = None,
) -> AgentRuntime:
    if override is not None:
        return override
    mapped = (runtime_map or {}).get(role)
    if mapped:
        runtime = CliRuntime(mapped, _cli_args(mapped))
        if runtime.available():
            return runtime
        # Keep the mapped backend visible even when the CLI is absent,
        # so callers can see which model the module asked for.
        if mapped not in ("codex", "claude"):
            return runtime
    binary, args = DEFAULT_RUNTIME.get(role, ("claude", ["-p"]))
    runtime = CliRuntime(binary, args)
    if runtime.available():
        return runtime
    for fallback in ("codex", "claude"):
        alt = CliRuntime(fallback, _cli_args(fallback))
        if alt.available():
            return alt
    if mapped:
        return CliRuntime(mapped, _cli_args(mapped))
    return FakeRuntime({"ok": False, "error": "no runtime available"})
