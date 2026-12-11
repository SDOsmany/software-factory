# software-factory

An agent-run software factory for Claude Code. You do one thing: a short idea
interview. Agents do the rest: they plan the product with the
[BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD), build it ticket by
ticket, review and test every change, and report what it cost.

There's also a **benchmark harness**, so every change to the factory can be
measured instead of guessed. The first built-in experiment compares plain
Claude Code against Claude Code + BMAD on the same briefs.

> Status: early (v0.1). The pipeline and the benchmark harness are complete, and the
> six benchmark tasks pass with their reference solutions. The full factory loop
> hasn't been run end to end against a live model yet. Expect rough edges, and
> please open issues.

## How it works

```
 you                        agents (unattended)
 ───                        ─────────────────────────────────────────────────────────
 /factory-interview  ──▶  .factory/brief.md
                              │
                    factory run
                              ├─ plan   John (PM) writes the PRD
                              │         Winston (architect) picks the stack and test command
                              │         Sofia (product owner) slices epics and ready stories
                              ├─ build  bmad-loop, one fresh session per story:
                              │         implement ▸ adversarial review ▸ verify ▸ commit
                              │         epic boundary ▸ headless epic close ▸ resume
                              └─ report .factory/runs/<time>/metrics.json
                                        (outcome, time, tokens, human interventions)
```

| Piece | What it is |
| --- | --- |
| [BMAD Method v7](https://github.com/bmad-code-org/BMAD-METHOD) | Planning agents and the `bmad-build-auto` dev skill, installed as Claude Code skills |
| [bmad-loop](https://github.com/bmad-code-org/bmad-loop) | BMAD's official deterministic story runner (beta) |
| `factory` CLI (this repo) | Installs and pins all of the above, writes the run policy, drives the producer loop, and collects metrics |
| Claude Code plugin (this repo) | `/factory`, `/factory-interview`, `/factory-plan`, `/factory-close-epic` |
| [Harbor](https://github.com/harbor-framework/harbor) | Runs benchmark trials in clean Docker containers (it's the Terminal-Bench runner) |

## Requirements

- Claude Code, signed in (a Claude subscription or an API key)
- Node.js 22.20+, git, tmux, Python 3.12+, and [uv](https://docs.astral.sh/uv/)
- Linux, macOS, or WSL (bmad-loop needs tmux)
- For benchmarks: Docker

## Install

```bash
# 1. The CLI
uv tool install git+https://github.com/SDOsmany/software-factory

# 2. The Claude Code plugin (inside Claude Code)
/plugin marketplace add SDOsmany/software-factory
/plugin install software-factory@software-factory
```

## Use

```bash
mkdir my-app && cd my-app
factory init            # installs pinned BMAD 7.2.1 + bmad-loop 0.13.2 and commits them
claude                  # once: accept the workspace trust prompt, then
                        # run /factory-interview and answer the questions
factory run             # plan + build, unattended
bmad-loop tui           # optional: watch it live
```

If a run stops with `needs-human`, fix what it reports with
`bmad-loop resolve <run-id>`, then run `factory run --resume`.

Settings live in `factory.toml`. See [docs/configuration.md](docs/configuration.md).

## Benchmarks

```bash
git clone https://github.com/SDOsmany/software-factory && cd software-factory
export CLAUDE_CODE_OAUTH_TOKEN=...   # from `claude setup-token`, or set ANTHROPIC_API_KEY
uv run --extra bench factory bench run bench/experiments/claude-code-vs-bmad.toml --dry-run
uv run --extra bench factory bench run bench/experiments/claude-code-vs-bmad.toml
```

New to benchmarking? Start with [docs/benchmarking.md](docs/benchmarking.md). It
explains, in plain language, how the experiment holds everything constant except
the one thing being tested, and how to read the results.

## Layout

```
src/software_factory/   CLI, installer, producer loop, benchmark runner and report
plugin/                 Claude Code plugin (skills)
bench/tasks/            benchmark tasks: brief, base image, hidden tests, reference solution
bench/experiments/      experiment definitions (arms + constants)
bench/_shared/          base image and grader shared by every task (bench/tools/sync_shared.py)
docs/                   guides
```

## License

MIT
