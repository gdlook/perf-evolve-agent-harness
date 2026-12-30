"""Small, typed decision space. Only the host invokes plugin commands."""
from typing import Any, Dict

import jsonschema

from framework.agents.runtime import AgentRuntime


GOALS = {
    "diagnoser": "Identify the bottleneck from the observation.",
    "planner": "Pick one allowed candidate targeting the diagnosis. Use feedback to revise the plan.",
    "executor": "Select an allowed parameter for the approved candidate.",
    "verifier": "Independently check effect and functional evidence against the plan.",
    "reviewer": "Review measured results, verification and gate. Never override a failed gate.",
}

TEXT = {"type": "string", "pattern": r"\S", "maxLength": 1000}


def _object(**fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def output_schema(role, candidates, plan, probes):
    if role == "diagnoser":
        final = _object(mechanism=TEXT)
    elif role == "planner":
        final = _object(candidate={"enum": list(candidates)})
    elif role == "executor":
        choice = plan["candidate"]
        final = _object(candidate={"const": choice}, parameter={"enum": candidates[choice]})
    else:
        final = _object(decision={"enum": ["accept", "replan", "reject"]}, reason=TEXT)
    variants = [final, _object(action={"const": "ask_human"}, reason=TEXT)]
    if probes:
        variants.append(_object(action={"const": "inspect"}, tool={"enum": list(probes)}))
    return {"oneOf": variants}


def validate_decision(payload, schema):
    # Metadata is attached by RoleAgent, never interpreted as instructions.
    fields = {k: v for k, v in payload.items()
              if k not in {"role", "runtime", "mode", "retrieval", "ok", "dry_run"}}
    jsonschema.validate(fields, schema)
    return fields


class OfflineRuntime(AgentRuntime):
    """Deterministic contract fixture, not a substitute for a model evaluation."""
    name = "offline"

    def invoke(self, role: str, context: Dict[str, Any]) -> Dict[str, Any]:
        if role == "diagnoser":
            return {"mechanism": context["observation_summary"][:200] or "baseline"}
        if role == "planner":
            if context["available_probes"]:
                return {"action": "inspect", "tool": context["available_probes"][0]}
            choices = list(context["candidates"])
            return {"candidate": choices[context["attempt"] % len(choices)]}
        if role == "executor":
            choice = context["evidence"]["plan"]["candidate"]
            return {"candidate": choice, "parameter": context["candidates"][choice][0]}
        return {"decision": "accept", "reason": "offline fixture; deterministic checks still required"}
