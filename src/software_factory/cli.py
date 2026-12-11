"""The `factory` command."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .util import FactoryError


def _parse_set(values: list[str]) -> dict:
    """--set loop.isolation=none -> {"loop": {"isolation": "none"}} (values parsed as JSON if possible)."""
    out: dict = {}
    for item in values:
        key, _, raw = item.partition("=")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            value = raw
        node = out
        parts = key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = value
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="factory", description=__doc__)
    parser.add_argument("--version", action="version", version=f"software-factory {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="install BMAD, bmad-loop and the factory skills into a project")
    p_init.add_argument("--project", type=Path, default=Path.cwd())
    p_init.add_argument("--no-commit", action="store_true")

    p_run = sub.add_parser("run", help="plan and build the product described in the brief")
    p_run.add_argument("--project", type=Path, default=Path.cwd())
    p_run.add_argument("--brief", type=Path, help="product brief (default: the one /factory-interview wrote)")
    p_run.add_argument("--headless", action="store_true", help="never wait for a person; stop and report instead")
    p_run.add_argument("--resume", action="store_true", help="skip planning and continue building the existing plan")
    p_run.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                       help="override a factory.toml value, e.g. --set models.dev=claude-sonnet-5-5")
    p_run.add_argument("--overrides-json", type=Path, help="file with a JSON object of factory.toml overrides")
    p_run.add_argument("--metrics-out", type=Path)

    p_bench = sub.add_parser("bench", help="benchmark the factory")
    bsub = p_bench.add_subparsers(dest="bench_cmd", required=True)
    b_run = bsub.add_parser("run", help="run an experiment")
    b_run.add_argument("experiment", type=Path, help="e.g. bench/experiments/claude-code-vs-bmad.toml")
    b_run.add_argument("--repeats", type=int)
    b_run.add_argument("--task", action="append", help="task name or glob; repeatable")
    b_run.add_argument("--arm", action="append", help="only these arms; repeatable")
    b_run.add_argument("--dry-run", action="store_true", help="print the Harbor commands only")
    b_run.add_argument("--no-report", action="store_true")
    b_rep = bsub.add_parser("report", help="(re)build report.md for a finished run")
    b_rep.add_argument("run_dir", type=Path)
    bsub.add_parser("tasks", help="list benchmark tasks")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "init":
            from .install import init
            init(args.project, commit=not args.no_commit)
        elif args.cmd == "run":
            from .pipeline import run_factory
            overrides = _parse_set(args.set)
            if args.overrides_json:
                from .config import deep_merge
                overrides = deep_merge(json.loads(args.overrides_json.read_text()), overrides)
            metrics = run_factory(args.project, brief=args.brief, headless_mode=args.headless,
                                  overrides=overrides, metrics_out=args.metrics_out, skip_plan=args.resume)
            return 0 if metrics["outcome"] == "finished" else 2
        elif args.cmd == "bench":
            from .bench import runner
            if args.bench_cmd == "tasks":
                tasks_dir = runner.repo_root() / "bench" / "tasks"
                for name in runner.select_tasks(tasks_dir, ["*"]):
                    print(name)
            elif args.bench_cmd == "run":
                run_dir = runner.run_experiment(args.experiment, repeats=args.repeats,
                                                task_patterns=args.task, arm_names=args.arm,
                                                dry_run=args.dry_run)
                if not args.dry_run and not args.no_report:
                    from .bench.report import report
                    print(report(run_dir, runner.repo_root() / "bench" / "prices.toml"))
            elif args.bench_cmd == "report":
                from .bench.report import report
                print(report(args.run_dir, runner.repo_root() / "bench" / "prices.toml"))
    except FactoryError as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
