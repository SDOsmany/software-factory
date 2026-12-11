"""Run an experiment: every arm x every task x N repeats, through Harbor."""

from __future__ import annotations

import fnmatch
import json
import shutil
import subprocess
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..util import FactoryError, log

AGENTS = {
    # The control arm is Harbor's own Claude Code integration, untouched.
    "claude-code": "claude-code",
    "factory": "software_factory.bench.agents:FactoryAgent",
}


def repo_root() -> Path:
    root = Path(__file__).resolve().parents[3]
    if not (root / "bench" / "tasks").is_dir():
        raise FactoryError("run benchmarks from a source checkout of software-factory "
                           "(git clone, then `uv run --extra bench factory bench ...`)")
    return root


def load_experiment(path: Path) -> dict[str, Any]:
    exp = tomllib.loads(path.read_text(encoding="utf-8"))
    for key in ("name", "question", "hypothesis", "arms", "constants"):
        if key not in exp:
            raise FactoryError(f"{path}: missing `{key}`")
    names = [a["name"] for a in exp["arms"]]
    if len(set(names)) != len(names):
        raise FactoryError(f"{path}: arm names must be unique")
    for arm in exp["arms"]:
        if arm.get("agent") not in AGENTS:
            raise FactoryError(f"{path}: arm {arm['name']}: agent must be one of {sorted(AGENTS)}")
    exp.setdefault("repeats", 5)
    exp.setdefault("tasks", ["*"])
    exp.setdefault("primary_metric", "score")
    return exp


def select_tasks(tasks_dir: Path, patterns: list[str]) -> list[str]:
    names = sorted(p.name for p in tasks_dir.iterdir() if (p / "task.toml").is_file())
    chosen = [n for n in names if any(fnmatch.fnmatch(n, pat) for pat in patterns)]
    if not chosen:
        raise FactoryError(f"no tasks in {tasks_dir} match {patterns}")
    return chosen


def build_wheel(root: Path, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", str(out)], cwd=root, check=True)
    wheels = sorted(out.glob("software_factory-*.whl"))
    if not wheels:
        raise FactoryError("uv build produced no wheel")
    return wheels[-1]


def harbor_command(exp: dict[str, Any], arm: dict[str, Any], *, tasks_dir: Path, tasks: list[str],
                   job_dir: Path, repeats: int, wheel: Path | None) -> list[str]:
    c = exp["constants"]
    harbor = shutil.which("harbor", path=str(Path(sys.executable).parent)) or "harbor"
    cmd = [harbor, "run", "-p", str(tasks_dir), "-a", AGENTS[arm["agent"]],
           "-k", str(repeats), "-n", str(c.get("n_concurrent", 2)),
           "-o", str(job_dir.parent), "--job-name", job_dir.name, "--yes", "--quiet"]
    for t in tasks:
        cmd += ["-i", t]
    if c.get("model"):
        cmd += ["-m", c["model"]]
    if c.get("claude_code_version"):
        cmd += ["--ak", f"version={c['claude_code_version']}"]
    if c.get("effort"):
        cmd += ["--ak", f"reasoning_effort={c['effort']}"]
    if c.get("timeout_multiplier"):
        cmd += ["--timeout-multiplier", str(c["timeout_multiplier"])]
    # Same web policy for both arms: tasks are offline-buildable, and web search
    # would let an arm look things up the other can't.
    if c.get("disable_web", True):
        cmd += ["--ak", "disallowed_tools=WebSearch,WebFetch"]
    if arm["agent"] == "factory":
        assert wheel is not None
        cmd += ["--ak", f"wheel={wheel}"]
        if arm.get("factory"):
            cmd += ["--ak", f"factory_overrides={json.dumps(arm['factory'])}"]
    return cmd


def run_experiment(exp_path: Path, *, repeats: int | None = None, task_patterns: list[str] | None = None,
                   arm_names: list[str] | None = None, dry_run: bool = False,
                   out_root: Path | None = None) -> Path:
    root = repo_root()
    exp = load_experiment(exp_path)
    tasks_dir = root / "bench" / "tasks"
    tasks = select_tasks(tasks_dir, task_patterns or exp["tasks"])
    arms = [a for a in exp["arms"] if not arm_names or a["name"] in arm_names]
    n = repeats or int(exp["repeats"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = (out_root or root / "bench" / "results") / exp["name"] / stamp
    wheel = None
    if any(a["agent"] == "factory" for a in arms) and not dry_run:
        wheel = build_wheel(root, run_dir / "wheel")
    elif dry_run:
        wheel = run_dir / "wheel" / "software_factory-DRYRUN.whl"

    manifest = {"experiment": exp, "tasks": tasks, "repeats": n, "started_at": stamp,
                "arms": [a["name"] for a in arms], "commands": {}}
    for arm in arms:
        cmd = harbor_command(exp, arm, tasks_dir=tasks_dir, tasks=tasks,
                             job_dir=run_dir / arm["name"], repeats=n, wheel=wheel)
        manifest["commands"][arm["name"]] = cmd
    if dry_run:
        for name, cmd in manifest["commands"].items():
            print(f"# arm {name}\n" + " ".join(_quote(c) for c in cmd) + "\n")
        return run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log(f"experiment {exp['name']}: {len(arms)} arms x {len(tasks)} tasks x {n} repeats "
        f"= {len(arms) * len(tasks) * n} trials -> {run_dir}")
    # Arms run one after another, not interleaved, so neither arm gets a
    # systematically quieter API. Order is alternated between experiment runs.
    order = arms if int(stamp[-3:-1]) % 2 == 0 else list(reversed(arms))
    for arm in order:
        log(f"arm {arm['name']}: starting")
        subprocess.run(manifest["commands"][arm["name"]], check=False)
    return run_dir


def _quote(s: str) -> str:
    import shlex
    return shlex.quote(s)
