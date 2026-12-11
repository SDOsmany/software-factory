"""Run one headless Claude Code session and report what it cost."""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .util import FactoryError, log


@dataclass
class SessionResult:
    name: str
    ok: bool
    result: str = ""
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    num_turns: int = 0
    wall_s: float = 0.0
    error: str = ""
    extra: dict = field(default_factory=dict)


def headless(
    name: str,
    prompt: str,
    *,
    cwd: Path,
    model: str = "",
    effort: str = "",
    max_budget_usd: float = 0.0,
    log_dir: Path | None = None,
    timeout_s: float | None = None,
) -> SessionResult:
    cmd = [
        "claude", "--print", "--output-format", "json",
        "--permission-mode", "bypassPermissions",
    ]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    if max_budget_usd > 0:
        cmd += ["--max-budget-usd", f"{max_budget_usd:.2f}"]
    log(f"session {name}: starting")
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd, input=prompt, cwd=cwd, text=True, capture_output=True, timeout=timeout_s
        )
    except subprocess.TimeoutExpired:
        return SessionResult(name, ok=False, error="timeout", wall_s=time.monotonic() - start)
    wall = time.monotonic() - start
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / f"{name}.json").write_text(proc.stdout or "", encoding="utf-8")
        (log_dir / f"{name}.stderr.txt").write_text(proc.stderr or "", encoding="utf-8")
    try:
        doc = json.loads(proc.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        raise FactoryError(
            f"session {name}: Claude Code returned no JSON (exit {proc.returncode}): "
            + (proc.stderr or proc.stdout or "")[-1000:]
        )
    usage = doc.get("usage") or {}
    res = SessionResult(
        name=name,
        ok=not doc.get("is_error") and proc.returncode == 0,
        result=doc.get("result") or "",
        cost_usd=float(doc.get("total_cost_usd") or 0.0),
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
        cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
        cache_creation_tokens=int(usage.get("cache_creation_input_tokens") or 0),
        num_turns=int(doc.get("num_turns") or 0),
        wall_s=wall,
        error="" if not doc.get("is_error") else str(doc.get("subtype") or "error"),
    )
    log(f"session {name}: {'ok' if res.ok else 'FAILED'} in {wall:.0f}s, ${res.cost_usd:.2f}")
    return res
