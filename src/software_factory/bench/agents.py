"""Harbor agents for the benchmark arms.

The control arm is Harbor's stock `claude-code` agent: the brief goes straight to
`claude --print`. The treatment arm below subclasses that same agent, so both
arms install the same Claude Code build the same way and differ only in what
happens inside `run()`: the treatment installs BMAD and runs `factory run`.

This module imports Harbor, which is only installed with the `bench` extra.
"""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

from harbor.agents.installed.base import with_prompt_template
from harbor.agents.installed.claude_code import ClaudeCode
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

NODE_VERSION = "22.24.0"
REMOTE_BRIEF = "/tmp/factory-brief.md"
REMOTE_OVERRIDES = "/tmp/factory-overrides.json"
METRICS_NAME = "factory-metrics.json"


class FactoryAgent(ClaudeCode):
    """Claude Code + BMAD Method, driven by the software-factory pipeline."""

    @staticmethod
    def name() -> str:
        return "software-factory"

    def __init__(self, logs_dir: Path, *args: Any, wheel: str | None = None,
                 factory_overrides: str | None = None, **kwargs: Any):
        if not wheel:
            raise ValueError("FactoryAgent needs --ak wheel=<path to software_factory wheel>")
        self._wheel = Path(wheel)
        # JSON object of factory.toml overrides for this arm.
        self._overrides: dict[str, Any] = json.loads(factory_overrides) if factory_overrides else {}
        super().__init__(logs_dir, *args, **kwargs)

    # -- setup -------------------------------------------------------------------
    async def install(self, environment: BaseEnvironment) -> None:
        await super().install(environment)  # identical Claude Code install to the control arm
        await self.ensure_system_dependencies(environment, ("git", "tmux", "curl", "python3", "xz-utils"))
        await self.exec_as_root(
            environment,
            command=(
                "set -e; "
                f"if ! node -e 'const [a,b]=process.versions.node.split(\".\").map(Number);process.exit(a>22||(a==22&&b>=20)?0:1)' 2>/dev/null; then "
                f"curl -fsSL https://nodejs.org/dist/v{NODE_VERSION}/node-v{NODE_VERSION}-linux-$(uname -m | sed 's/x86_64/x64/;s/aarch64/arm64/').tar.xz "
                "| tar -xJ -C /usr/local --strip-components=1; fi; "
                "node --version"
            ),
        )
        await self.exec_as_agent(
            environment,
            command=(
                "set -e; command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh; "
                'export PATH="$HOME/.local/bin:$PATH"; uv --version'
            ),
        )

    async def configure(self, environment: BaseEnvironment) -> None:
        await super().configure(environment)
        remote_wheel = f"/tmp/{self._wheel.name}"
        await environment.upload_file(self._wheel, remote_wheel)
        await self.exec_as_agent(
            environment,
            command=(
                'set -e; export PATH="$HOME/.local/bin:$PATH"; '
                f"uv tool install --force -q {shlex.quote(remote_wheel)}; "
                # Installing BMAD is setup, not agent work, so it is not timed
                # as part of the run. It writes and commits files under /app.
                "cd /app && git config --global user.email factory@example.invalid && "
                "git config --global user.name factory && factory init"
            ),
            env={"DO_NOT_TRACK": "1"},
            timeout_sec=1800,
        )

    # -- run ---------------------------------------------------------------------
    @with_prompt_template
    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        env = self._resolve_auth_env()
        model = self._resolved_model_name()
        if model:
            env["ANTHROPIC_MODEL"] = model
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["IS_SANDBOX"] = "1"
        env.update(self._resolved_env_vars)
        # Every session, including the ones bmad-loop launches in tmux, writes its
        # transcript here, so the report can count all of them.
        config_dir = (self.environment_logs_dir / "sessions").as_posix()
        env["CLAUDE_CONFIG_DIR"] = config_dir

        overrides = dict(self._overrides)
        effort = self.options.reasoning_effort
        if model or effort:
            models = overrides.setdefault("models", {})
            for role in ("planning", "dev", "review"):
                models.setdefault(role, model or "")
            models.setdefault("effort", effort or "")
        await self._upload_config_text(environment, content=instruction,
                                       remote_path=REMOTE_BRIEF, filename="brief.md")
        await self._upload_config_text(environment, content=json.dumps(overrides),
                                       remote_path=REMOTE_OVERRIDES, filename="overrides.json")
        # Pre-accept the first-run dialogs that unattended tmux sessions can't answer.
        seed = {
            "hasCompletedOnboarding": True,
            "bypassPermissionsModeAccepted": True,
            "projects": {"/app": {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}},
        }
        metrics = (self.environment_logs_dir / METRICS_NAME).as_posix()
        await self.exec_as_agent(
            environment,
            command=(
                f"mkdir -p {config_dir} && "
                f"[ -f {config_dir}/.claude.json ] || echo {shlex.quote(json.dumps(seed))} > {config_dir}/.claude.json; "
                'export PATH="$HOME/.local/bin:$PATH"; cd /app && '
                f"factory run --headless --brief {REMOTE_BRIEF} --overrides-json {REMOTE_OVERRIDES} "
                f"--metrics-out {metrics} 2>&1 | tee {(self.environment_logs_dir / 'factory.txt').as_posix()}"
            ),
            env=env,
        )

    def populate_context_post_run(self, context: AgentContext) -> None:
        try:
            super().populate_context_post_run(context)
        except Exception as exc:  # several sessions can confuse the stock parser
            self.logger.warning(f"claude-code context parsing failed: {exc}")
        path = self.logs_dir / METRICS_NAME
        if path.exists():
            metrics = json.loads(path.read_text(encoding="utf-8"))
            context.metadata = {**(context.metadata or {}), "factory": {
                k: metrics.get(k) for k in ("outcome", "n_interventions", "interventions", "phases", "error")
            }}
