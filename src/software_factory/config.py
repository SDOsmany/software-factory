"""factory.toml: the one file a project uses to configure its factory.

Every knob that an experiment might want to vary lives here, so that a
benchmark arm is just "the defaults plus these overrides".
"""

from __future__ import annotations

import copy
import re
import tomllib
from pathlib import Path
from typing import Any

CONFIG_FILE = "factory.toml"
STATE_DIR = ".factory"

# Versions are pinned so that two runs of the factory are comparable.
BMAD_METHOD_VERSION = "7.2.1"
BMAD_LOOP_VERSION = "0.13.2"

DEFAULTS: dict[str, Any] = {
    "factory": {
        # Where the idea interview writes the product brief.
        "brief": f"{STATE_DIR}/brief.md",
    },
    "models": {
        # Empty means "whatever Claude Code uses by default".
        "planning": "",
        "dev": "",
        "review": "",
        "effort": "",
    },
    "bmad": {
        "method_version": BMAD_METHOD_VERSION,
        "loop_version": BMAD_LOOP_VERSION,
        # BMAD modules to install. `loop` is the unattended story runner.
        "modules": ["method", "loop"],
    },
    "loop": {
        # Copied into .bmad-loop/policy.toml on every run.
        "isolation": "worktree",
        # Only used with isolation = "none": undo a failed attempt instead of pausing.
        "rollback_on_failure": True,
        "max_review_cycles": 3,
        "max_dev_attempts": 2,
        "session_timeout_min": 90,
        "max_tokens_per_story": 2_000_000,
        # Extra verify commands on top of the ones the planner proposes.
        "verify": [],
    },
    "autonomy": {
        # Close finished epics with a headless Product Owner session instead
        # of stopping for a human.
        "auto_close_epics": True,
        # Safety valves for a fully unattended run.
        "max_resumes": 20,
        "max_budget_usd": 0.0,  # 0 = no factory-level cap
    },
}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return base with override applied, recursing into tables."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load(project: Path, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = DEFAULTS
    path = project / CONFIG_FILE
    if path.is_file():
        cfg = deep_merge(cfg, tomllib.loads(path.read_text(encoding="utf-8")))
    if overrides:
        cfg = deep_merge(cfg, overrides)
    return cfg


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise TypeError(f"cannot write {type(value).__name__} to TOML")


def dumps(cfg: dict[str, Any], prefix: str = "") -> str:
    """Write nested tables of scalars and lists as TOML (no comments kept)."""
    lines: list[str] = []
    scalars = {k: v for k, v in cfg.items() if not isinstance(v, dict)}
    tables = {k: v for k, v in cfg.items() if isinstance(v, dict)}
    if prefix:
        lines.append(f"[{prefix}]")
    for key, value in scalars.items():
        lines.append(f"{_key(key)} = {_toml_value(value)}")
    if prefix or scalars:
        lines.append("")
    for key, value in tables.items():
        lines.append(dumps(value, f"{prefix}.{_key(key)}" if prefix else _key(key)))
    return "\n".join(lines)


def _key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _toml_value(key)
