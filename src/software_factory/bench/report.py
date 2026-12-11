"""Turn a finished experiment's Harbor results into a table and a verdict."""

from __future__ import annotations

import csv
import json
import random
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any

from .transcripts import load_prices, summarize, usage_by_model

METRICS = ("score", "solved", "cost_usd", "minutes", "total_tokens")


def _seconds(timing: dict | None) -> float | None:
    if not timing or not timing.get("started_at") or not timing.get("finished_at"):
        return None
    start = datetime.fromisoformat(timing["started_at"])
    end = datetime.fromisoformat(timing["finished_at"])
    return (end - start).total_seconds()


def collect_trials(run_dir: Path, prices: dict) -> list[dict[str, Any]]:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for arm in manifest["arms"]:
        for result_path in sorted((run_dir / arm).glob("*/result.json")):
            r = json.loads(result_path.read_text(encoding="utf-8"))
            trial_dir = result_path.parent
            rewards = (r.get("verifier_result") or {}).get("rewards") or {}
            score = float(rewards.get("reward", 0.0))
            usage = summarize(usage_by_model(trial_dir / "agent"), prices)
            factory = {}
            fm = trial_dir / "agent" / "factory-metrics.json"
            if fm.exists():
                factory = json.loads(fm.read_text(encoding="utf-8"))
            exc = r.get("exception_info") or {}
            agent_s = _seconds(r.get("agent_execution"))
            rows.append({
                "arm": arm,
                "task": r.get("task_name", "?").split("/")[-1],
                "trial": r.get("trial_name"),
                "score": score,
                "solved": 1.0 if score >= 0.999 else 0.0,
                "minutes": round(agent_s / 60, 2) if agent_s is not None else None,
                "cost_usd": usage["cost_usd"],
                "total_tokens": usage["total_tokens"],
                "output_tokens": usage["output_tokens"],
                "transcripts": usage["transcripts"],
                "unpriced_models": ";".join(usage["unpriced_models"]),
                "interventions": factory.get("n_interventions"),
                "factory_outcome": factory.get("outcome"),
                "error": exc.get("exception_type", ""),
            })
    return rows


def _mean(xs: list[float | None]) -> float | None:
    vals = [x for x in xs if x is not None]
    return statistics.fmean(vals) if vals else None


def _sd(xs: list[float | None]) -> float | None:
    vals = [x for x in xs if x is not None]
    return statistics.stdev(vals) if len(vals) > 1 else None


def bootstrap_diff(rows: list[dict], control: str, treatment: str, metric: str,
                   iters: int = 4000, seed: int = 7) -> tuple[float, float, float] | None:
    """Mean of per-task (treatment - control) differences, with a 95% interval.

    Resamples tasks, then trials within each task and arm, so both "which tasks
    we happened to pick" and "run-to-run luck" show up in the interval.
    """
    by_task: dict[str, dict[str, list[float]]] = {}
    for row in rows:
        if row[metric] is None:
            continue
        by_task.setdefault(row["task"], {}).setdefault(row["arm"], []).append(row[metric])
    paired = {t: v for t, v in by_task.items() if control in v and treatment in v}
    if not paired:
        return None
    tasks = sorted(paired)
    point = statistics.fmean(statistics.fmean(paired[t][treatment]) - statistics.fmean(paired[t][control])
                             for t in tasks)
    rng = random.Random(seed)
    draws = []
    for _ in range(iters):
        diffs = []
        for t in rng.choices(tasks, k=len(tasks)):
            a, b = paired[t][control], paired[t][treatment]
            diffs.append(statistics.fmean(rng.choices(b, k=len(b))) - statistics.fmean(rng.choices(a, k=len(a))))
        draws.append(statistics.fmean(diffs))
    draws.sort()
    return point, draws[int(0.025 * iters)], draws[int(0.975 * iters) - 1]


def _fmt(x: float | None, kind: str) -> str:
    if x is None:
        return "n/a"
    if kind in ("score", "solved"):
        return f"{x * 100:.0f}%"
    if kind == "cost_usd":
        return f"${x:.2f}"
    if kind == "minutes":
        return f"{x:.1f} min"
    if kind == "total_tokens":
        return f"{x / 1e6:.2f}M"
    return f"{x:.2f}"


def render(run_dir: Path, rows: list[dict], manifest: dict) -> str:
    exp = manifest["experiment"]
    arms = manifest["arms"]
    control, treatments = arms[0], arms[1:]
    tasks = sorted({r["task"] for r in rows})
    lines = [f"# {exp['name']}", "", f"**Question:** {exp['question'].strip()}", "",
             f"**Hypothesis (written before running):** {exp['hypothesis'].strip()}", "",
             f"Arms: {', '.join(arms)} (control: {control}). Tasks: {len(tasks)}. "
             f"Repeats per task per arm: {manifest['repeats']}. Trials: {len(rows)}.", ""]
    c = exp["constants"]
    lines += ["Held constant: " + ", ".join(f"{k}={v}" for k, v in c.items()), ""]

    lines += ["## Overall", "", "Each task counts equally (average of per-task averages).", "",
              "| Arm | Score | Fully solved | Cost / trial | Time / trial | Tokens / trial | Errors |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for arm in arms:
        per_task = {m: [_mean([r[m] for r in rows if r["arm"] == arm and r["task"] == t]) for t in tasks]
                    for m in METRICS}
        errors = sum(1 for r in rows if r["arm"] == arm and r["error"])
        lines.append(f"| {arm} | " + " | ".join(_fmt(_mean(per_task[m]), m) for m in METRICS)
                     + f" | {errors} |")
    lines.append("")

    lines += ["## Difference from the control", "",
              "95% interval from a bootstrap over tasks and repeats. If the interval crosses zero, "
              "the data can't tell the arms apart yet.", "",
              "| Comparison | Metric | Difference | 95% interval | Verdict |",
              "| --- | --- | --- | --- | --- |"]
    for t in treatments:
        for m in ("score", "solved", "cost_usd", "minutes"):
            res = bootstrap_diff(rows, control, t, m)
            if res is None:
                continue
            point, lo, hi = res
            verdict = "no clear difference" if lo <= 0 <= hi else (f"{t} higher" if point > 0 else f"{t} lower")
            fmt = (lambda x: f"{x * 100:+.0f} pts") if m in ("score", "solved") else \
                  (lambda x: f"{x:+.2f}") if m == "cost_usd" else (lambda x: f"{x:+.1f} min")
            lines.append(f"| {t} vs {control} | {m} | {fmt(point)} | {fmt(lo)} to {fmt(hi)} | {verdict} |")
    lines.append("")

    lines += ["## Per task", "", "Mean score ± standard deviation over repeats.", "",
              "| Task | " + " | ".join(arms) + " |", "| --- |" + " --- |" * len(arms)]
    for task in tasks:
        cells = []
        for arm in arms:
            xs = [r["score"] for r in rows if r["arm"] == arm and r["task"] == task]
            m, s = _mean(xs), _sd(xs)
            cells.append("n/a" if m is None else f"{m * 100:.0f}%" + (f" ± {s * 100:.0f}" if s is not None else "")
                         + f" (n={len(xs)})")
        lines.append(f"| {task} | " + " | ".join(cells) + " |")
    lines.append("")

    factory_rows = [r for r in rows if r["interventions"] is not None]
    if factory_rows:
        needs = sum(1 for r in factory_rows if (r["interventions"] or 0) > 0)
        lines += ["## Human interventions (factory arms)", "",
                  f"{needs} of {len(factory_rows)} factory trials stopped because a person was needed. "
                  "Plain Claude Code never stops to ask in headless mode, so it has no such count.", ""]
    unpriced = sorted({m for r in rows for m in r["unpriced_models"].split(";") if m})
    if unpriced:
        lines += [f"Note: no price in bench/prices.toml for {', '.join(unpriced)}; their cost counts as $0.", ""]
    return "\n".join(lines)


def report(run_dir: Path, prices_path: Path) -> Path:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = collect_trials(run_dir, load_prices(prices_path))
    with (run_dir / "trials.csv").open("w", newline="", encoding="utf-8") as fh:
        if rows:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    out = run_dir / "report.md"
    out.write_text(render(run_dir, rows, manifest), encoding="utf-8")
    return out
