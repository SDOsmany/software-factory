import json
from pathlib import Path

import pytest

from software_factory.bench import report, runner, transcripts

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "bench" / "experiments" / "claude-code-vs-bmad.toml"


def test_experiment_loads_and_has_two_arms():
    exp = runner.load_experiment(EXP)
    assert [a["name"] for a in exp["arms"]] == ["claude-code", "bmad"]
    assert exp["repeats"] >= 3


def test_all_tasks_are_complete():
    tasks_dir = ROOT / "bench" / "tasks"
    names = runner.select_tasks(tasks_dir, ["*"])
    assert len(names) >= 6
    for n in names:
        t = tasks_dir / n
        for rel in ("instruction.md", "task.toml", "environment/Dockerfile", "tests/test.sh", "solution/solve.sh"):
            assert (t / rel).is_file(), f"{n}: missing {rel}"


def test_harbor_commands_differ_only_in_agent(tmp_path):
    exp = runner.load_experiment(EXP)
    tasks_dir = ROOT / "bench" / "tasks"
    cmds = {a["name"]: runner.harbor_command(exp, a, tasks_dir=tasks_dir, tasks=["todo-api"],
                                             job_dir=tmp_path / a["name"], repeats=5,
                                             wheel=tmp_path / "w.whl")
            for a in exp["arms"]}
    control, treat = cmds["claude-code"], cmds["bmad"]

    def shared(cmd):
        out, skip = [], False
        for i, c in enumerate(cmd):
            if skip:
                skip = False
                continue
            if c in ("-a", "--job-name"):
                skip = True
                continue
            if c == "--ak" and cmd[i + 1].split("=")[0] in ("wheel", "factory_overrides"):
                skip = True
                continue
            out.append(c)
        return out

    assert shared(control) == shared(treat)
    assert "-m" in control and "-k" in control


def _write_transcript(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows))


def test_transcripts_dedupe_and_price(tmp_path):
    usage = {"input_tokens": 1_000_000, "output_tokens": 100_000, "cache_creation_input_tokens": 0,
             "cache_read_input_tokens": 1_000_000}
    msg = {"type": "assistant", "message": {"id": "m1", "model": "claude-opus-5-5", "usage": usage}}
    _write_transcript(tmp_path / "a" / "s1.jsonl", [msg, msg, {"type": "user"}])
    totals = transcripts.usage_by_model(tmp_path)
    s = transcripts.summarize(totals, transcripts.load_prices(ROOT / "bench" / "prices.toml"))
    assert s["input_tokens"] == 1_000_000  # duplicate line counted once
    assert s["cost_usd"] == pytest.approx(4.0 + 2.0 + 0.2)


def test_report_end_to_end(tmp_path):
    exp = runner.load_experiment(EXP)
    manifest = {"experiment": exp, "tasks": ["t1", "t2"], "repeats": 2, "arms": ["claude-code", "bmad"], "commands": {}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    scores = {"claude-code": {"t1": [0.5, 0.7], "t2": [1.0, 1.0]}, "bmad": {"t1": [0.9, 1.0], "t2": [1.0, 0.8]}}
    n = 0
    for arm, per in scores.items():
        for task, vals in per.items():
            for v in vals:
                n += 1
                d = tmp_path / arm / f"{task}__{n}"
                d.mkdir(parents=True)
                (d / "result.json").write_text(json.dumps({
                    "task_name": f"software-factory/{task}", "trial_name": d.name,
                    "verifier_result": {"rewards": {"reward": v}},
                    "agent_execution": {"started_at": "2026-01-01T00:00:00+00:00", "finished_at": "2026-01-01T00:10:00+00:00"}}))
    out = report.report(tmp_path, ROOT / "bench" / "prices.toml")
    text = out.read_text()
    assert "| claude-code | 80% |" in text
    assert "| bmad | 92% |" in text
    assert "bmad vs claude-code | score" in text
    assert (tmp_path / "trials.csv").exists()


def test_bootstrap_detects_clear_difference():
    rows = [{"arm": a, "task": f"t{i}", "score": s} for i in range(6)
            for a, s in (("A", 0.2), ("A", 0.3), ("B", 0.9), ("B", 0.8))]
    point, lo, hi = report.bootstrap_diff(rows, "A", "B", "score")
    assert point == pytest.approx(0.6) and lo > 0
