"""`factory init`: install BMAD v7, bmad-loop and the factory skills into a project.

Every step is non-interactive, so the same code serves a person's laptop and a
benchmark container.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from importlib import resources
from pathlib import Path

from . import config
from .util import FactoryError, log, run

FACTORY_SKILLS = ("factory", "factory-interview", "factory-plan", "factory-close-epic")


def check_prereqs() -> None:
    missing = [tool for tool in ("git", "node", "npx", "uv", "tmux", "claude") if not shutil.which(tool)]
    if not missing:
        out = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip()
        parts = [int(x) for x in out.lstrip("v").split(".")[:2] if x.isdigit()]
        if len(parts) < 2 or tuple(parts) < (22, 20):
            raise FactoryError(f"Node.js 22.20 or newer is required (found {out or 'none'}).")
    if missing:
        raise FactoryError(
            "missing required tools: "
            + ", ".join(missing)
            + ". See README.md > Requirements."
        )


def _ensure_git_repo(project: Path) -> None:
    if not (project / ".git").exists():
        run(["git", "init", "-q"], cwd=project)
    has_head = subprocess.run(
        ["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=project, capture_output=True
    ).returncode == 0
    if not has_head:
        run(["git", "commit", "-q", "--allow-empty", "-m", "chore: initial commit"], cwd=project)


def install_bmad(project: Path, cfg: dict) -> None:
    b = cfg["bmad"]
    method_tag = f"v{b['method_version']}"
    refs = {
        "core-tools": method_tag,
        "method": method_tag,
        # bmad-loop's release tags don't carry the skills/ folder the installer
        # reads, so its skills follow main; the orchestrator tool itself is pinned.
        "loop": None,
        "tea": None,  # separate repo, follows its own default branch
    }
    modules = ["core-tools"] + [m for m in b["modules"] if m != "core-tools"]
    spec = ",".join(f"{m}#{refs[m]}" if refs.get(m) else m for m in modules)
    log(f"installing BMAD {b['method_version']} modules: {spec}")
    run(
        [
            "npx", "-y", f"bmad-method@{b['method_version']}", "install",
            "-d", str(project), "-m", spec, "-t", "claude-code", "-y", "--no-telemetry",
        ],
        cwd=project,
        env={**os.environ, "DO_NOT_TRACK": "1"},
    )
    _bmad_setup(project)


def _bmad_setup(project: Path) -> None:
    """Run `bmad setup` without a person: accept each config question's default."""
    import json

    skill = project / ".claude/skills/bmad"
    script = skill / "scripts/setup.py"
    base = ["uv", "run", "-q", "--no-cache", str(script), "--project-root", str(project),
            "--skill", str(skill), "--root", str(project / ".claude/skills")]
    out = run(base + ["--list-config-questions"], cwd=project, capture=True)
    questions = json.loads(out.strip().splitlines()[-1] or "[]")
    cmd = list(base)
    answers_path = None
    if questions:
        by_module: dict[str, dict[str, str]] = {}
        for q in questions:
            by_module.setdefault(q["module"], {})[q["key"]] = str(q.get("default") or "")
        body = []
        for module, answers in by_module.items():
            body.append(f'[modules."{module}"]')
            body += [f'"{k}" = {config._toml_value(v)}' for k, v in answers.items()]
            body.append("")
        fd, name = tempfile.mkstemp(prefix="bmad-answers-", suffix=".toml", dir=project)
        os.close(fd)
        answers_path = Path(name)
        answers_path.write_text("\n".join(body), encoding="utf-8")
        cmd += ["--module-answers", str(answers_path)]
    try:
        run(cmd, cwd=project, capture=True)
    finally:
        if answers_path:
            answers_path.unlink(missing_ok=True)


def install_loop_tool(cfg: dict) -> None:
    want = cfg["bmad"]["loop_version"]
    current = subprocess.run(["bmad-loop", "--version"], capture_output=True, text=True) \
        if shutil.which("bmad-loop") else None
    if current and current.returncode == 0 and want in current.stdout:
        return
    log(f"installing bmad-loop {want}")
    run(["uv", "tool", "install", "--force", "-q",
         f"bmad-loop @ git+https://github.com/bmad-code-org/bmad-loop.git@v{want}"])


def install_factory_skills(project: Path) -> None:
    src = resources.files("software_factory") / "skills"
    if not src.is_dir():  # running from a source checkout
        src = Path(__file__).resolve().parents[2] / "plugin" / "skills"
    dest = project / ".claude" / "skills"
    for name in FACTORY_SKILLS:
        target = dest / name
        if target.exists():
            shutil.rmtree(target)
        with resources.as_file(src / name) as path:
            shutil.copytree(path, target)


def write_default_config(project: Path) -> None:
    path = project / config.CONFIG_FILE
    if path.exists():
        return
    header = (
        "# Software factory settings. Every key is optional; see docs/configuration.md.\n"
        "# Benchmark experiments override these per arm.\n\n"
    )
    path.write_text(header + config.dumps(config.DEFAULTS), encoding="utf-8")


def init(project: Path, *, commit: bool = True) -> None:
    project = project.resolve()
    check_prereqs()
    _ensure_git_repo(project)
    cfg = config.load(project)
    install_bmad(project, cfg)
    install_loop_tool(cfg)
    run(["bmad-loop", "init", "--project", str(project), "--cli", "claude"], cwd=project, capture=True)
    install_factory_skills(project)
    write_default_config(project)
    gitignore = project / ".gitignore"
    lines = gitignore.read_text().splitlines() if gitignore.exists() else []
    for entry in (f"{config.STATE_DIR}/runs/",):
        if entry not in lines:
            lines.append(entry)
    gitignore.write_text("\n".join(lines) + "\n")
    if commit:
        run(["git", "add", "-A"], cwd=project)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=project).returncode:
            run(["git", "commit", "-q", "-m", "chore: install software factory (BMAD + bmad-loop)"],
                cwd=project)
    log("factory installed. Next: open Claude Code here and run /factory-interview")
