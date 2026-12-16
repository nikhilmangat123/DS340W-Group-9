"""Name-based registry so a config file can pick each block by name.

Shared infrastructure: run_pipeline.py looks up every source, transform, judge and
metric here.
"""

from __future__ import annotations

KINDS = ("source", "transform", "judge", "metric")
_REGISTRY: dict[str, dict[str, type]] = {k: {} for k in KINDS}


def register(kind: str, name: str):
    def deco(cls):
        if name in _REGISTRY[kind]:
            raise ValueError(f"{kind} {name!r} is already registered")
        _REGISTRY[kind][name] = cls
        return cls

    return deco


def names(kind: str) -> list[str]:
    return sorted(_REGISTRY[kind])


def get(kind: str, name: str) -> type:
    if name not in _REGISTRY[kind]:
        raise KeyError(f"unknown {kind} {name!r}; registered: {', '.join(names(kind))}")
    return _REGISTRY[kind][name]


def spec_name(spec: str | dict) -> str:
    return spec if isinstance(spec, str) else spec["name"]


def build(kind: str, spec: str | dict, **extra):
    """Build a block from a config entry: either "name" or {"name": ..., **params}."""
    spec = {"name": spec} if isinstance(spec, str) else dict(spec)
    return get(kind, spec.pop("name"))(**spec, **extra)
