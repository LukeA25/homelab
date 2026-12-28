"""Capability index: what Nova can do, who may call it, and under which policy."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import math
import re

import yaml

from .devices import Device

CAPABILITIES_PATH = Path(__file__).with_name("capabilities.yaml")
POLICIES = {"automatic", "approval", "forbidden"}
EFFECTS = {"read", "write"}


@dataclass(frozen=True)
class Capability:
    name: str
    app: str
    scope: str
    policy: str
    effect: str
    summary: str
    description: str
    parameters: dict[str, Any] = field(hash=False)
    read_back: str | None = None
    ask: str = "always"


class ArgumentError(ValueError):
    pass


@lru_cache
def load() -> dict[str, Capability]:
    raw = yaml.safe_load(CAPABILITIES_PATH.read_text(encoding="utf-8"))
    caps: dict[str, Capability] = {}
    for entry in raw.get("capabilities") or []:
        cap = Capability(
            name=entry["name"],
            app=entry["app"],
            scope=entry["scope"],
            policy=entry["policy"],
            effect=entry["effect"],
            summary=entry["summary"].strip(),
            description=" ".join(str(entry["description"]).split()),
            parameters=entry["parameters"],
            read_back=entry.get("read_back"),
            ask=entry.get("ask", "always"),
        )
        _check(cap)
        if cap.name in caps:
            raise ValueError(f"duplicate capability {cap.name}")
        caps[cap.name] = cap
    return caps


def _check(cap: Capability) -> None:
    if not cap.app or not re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9_]+)+", cap.scope):
        raise ValueError(f"{cap.name}: invalid owner or scope")
    if cap.policy not in POLICIES:
        raise ValueError(f"{cap.name}: unknown policy {cap.policy}")
    if cap.effect not in EFFECTS:
        raise ValueError(f"{cap.name}: unknown effect {cap.effect}")
    if cap.parameters.get("type") != "object":
        raise ValueError(f"{cap.name}: parameters must be an object schema")
    if cap.parameters.get("additionalProperties") is not False:
        raise ValueError(f"{cap.name}: open parameters are not allowed")
    props = cap.parameters.get("properties", {})
    if set(cap.parameters.get("required", [])) - props.keys():
        raise ValueError(f"{cap.name}: required parameter missing from schema")
    if any(spec.get("type") not in _TYPES for spec in props.values()):
        raise ValueError(f"{cap.name}: unsupported parameter type")
    if cap.ask not in ("always", "unclear") or (cap.ask == "unclear" and cap.policy != "approval"):
        raise ValueError(f"{cap.name}: invalid ask setting")
    if cap.policy == "approval" and not cap.read_back:
        raise ValueError(f"{cap.name}: approval capabilities need read_back")


def get(name: str) -> Capability | None:
    return load().get(name)


def for_device(device: Device) -> list[Capability]:
    return [c for c in load().values() if c.policy != "forbidden" and device.allows(c.scope)]


def model_tools(caps: list[Capability]) -> list[dict[str, Any]]:
    # Keep action-dependent fields optional in Responses. Dispatch still validates every call.
    return [
        {"type": "function", "name": c.name, "description": c.description,
         "parameters": c.parameters, "strict": False}
        for c in caps
    ]


def summary(caps: list[Capability]) -> str:
    """Compact capability list for the bootstrap context."""
    by_app: dict[str, list[str]] = {}
    for c in caps:
        note = " (needs the user's yes)" if c.policy == "approval" else ""
        by_app.setdefault(c.app, []).append(f"  - {c.name}: {c.summary}{note}")
    return "\n".join(f"- {app}:\n" + "\n".join(lines) for app, lines in by_app.items())


def read_back(cap: Capability, args: dict[str, Any]) -> str:
    template = cap.read_back or cap.summary
    safe = {k: str(v) for k, v in args.items()}
    try:
        return template.format(**safe)
    except (KeyError, IndexError):
        return f"{cap.summary} {safe}"


_TYPES = {"string": str, "integer": int, "boolean": bool, "number": (int, float), "object": dict, "array": list}


def validate_args(cap: Capability, args: dict[str, Any]) -> dict[str, Any]:
    """Enough JSON Schema to enforce the shapes used in capabilities.yaml."""
    schema = cap.parameters
    props: dict[str, Any] = schema.get("properties") or {}
    if not isinstance(args, dict):
        raise ArgumentError("arguments must be an object")
    for key in schema.get("required") or []:
        if key not in args:
            raise ArgumentError(f"missing {key}")
    if schema.get("additionalProperties") is False:
        extra = set(args) - set(props)
        if extra:
            raise ArgumentError(f"unexpected {', '.join(sorted(extra))}")
    for key, value in args.items():
        spec = props.get(key)
        if not spec:
            continue
        expected = _TYPES.get(spec.get("type", ""))
        if expected and (not isinstance(value, expected) or (expected is int and isinstance(value, bool))):
            raise ArgumentError(f"{key} must be {spec['type']}")
        if spec.get("type") == "number" and (isinstance(value, bool) or (isinstance(value, float) and not math.isfinite(value))):
            raise ArgumentError(f"{key} must be a finite number")
        if "enum" in spec and value not in spec["enum"]:
            raise ArgumentError(f"{key} must be one of {', '.join(map(str, spec['enum']))}")
        if isinstance(value, list):
            item = spec.get("items", {})
            if len(value) > spec.get("maxItems", 100) or any(
                item.get("type") != "string" or not isinstance(v, str) or len(v) > item.get("maxLength", 1000)
                for v in value
            ):
                raise ArgumentError(f"Invalid items for {key}")
        if isinstance(value, str):
            if len(value) > spec.get("maxLength", 10_000):
                raise ArgumentError(f"{key} is too long")
            if len(value.strip()) < spec.get("minLength", 0):
                raise ArgumentError(f"{key} is empty")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if "minimum" in spec and value < spec["minimum"]:
                raise ArgumentError(f"{key} must be at least {spec['minimum']}")
            if "maximum" in spec and value > spec["maximum"]:
                raise ArgumentError(f"{key} must be at most {spec['maximum']}")
    if cap.name == "approve_ops_request" and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", args["request_id"]):
        raise ArgumentError("Invalid operation request ID")
    return args
