from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Mapping, Sequence


class FactoryError(RuntimeError):
    """A failure we can explain to the person in one line."""


def log(message: str) -> None:
    print(f"[factory] {message}", file=sys.stderr, flush=True)


def run(
    cmd: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    capture: bool = False,
    check: bool = True,
    timeout: float | None = None,
) -> str:
    proc = subprocess.run(
        list(cmd),
        cwd=cwd,
        env=dict(env) if env is not None else None,
        text=True,
        capture_output=capture,
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[-2000:] if capture else ""
        raise FactoryError(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{detail}")
    return proc.stdout if capture else ""
