# Benchmarking the factory, explained from scratch

This guide assumes you've never run a benchmark. By the end you should know
what our benchmark measures, why it's built the way it is, how to run it, and
how to read the result without fooling yourself.

## 1. What question are we answering?

A benchmark is an experiment. Every experiment starts with one question you can
answer with numbers. Ours is:

> Given the same product brief, the same model and the same time limit, does
> Claude Code **with the BMAD Method** build software that passes more hidden
> acceptance tests than **plain Claude Code**, and what does it cost in tokens
> and time?

Everything below exists to make sure the answer is about BMAD, and not about
luck, a different model, an easier test, or a quieter afternoon on the API.

## 2. The core idea: change exactly one thing

You run the same tasks two ways, called **arms**:

| | Control arm: `claude-code` | Treatment arm: `bmad` |
| --- | --- | --- |
| Container image | same | same |
| Claude Code version | same (pinned) | same (pinned) |
| Model and effort | same | same |
| Time limit per task | same | same |
| Web access | off | off |
| The brief it receives | word for word the same | word for word the same |
| **What runs** | **`claude --print` with the brief** | **BMAD plans (PRD, architecture, tickets), then bmad-loop builds, reviews and verifies each ticket** |
| Grading | same hidden tests | same hidden tests |

If the treatment does better, the only thing that can explain it is the one
thing you changed. That's called **holding everything else constant**, and it's
the single most important idea in this guide. The experiment file
`bench/experiments/claude-code-vs-bmad.toml` keeps every shared setting under
`[constants]`, so you can see at a glance that both arms get them.

How the code makes sure of it:

- Both arms run through [Harbor](https://github.com/harbor-framework/harbor),
  the runner behind Terminal-Bench. The control arm is Harbor's stock Claude Code
  agent. The treatment arm is a subclass of that same agent, so Claude Code is
  installed the same way in both. Only `run()` differs.
- Setup isn't timed. Installing BMAD happens in Harbor's setup phase, so the
  treatment isn't charged for it, and isn't hiding it either: it's logged.
- Tokens are counted the same way for both arms, by reading the raw transcripts
  every Claude Code session writes (`src/software_factory/bench/transcripts.py`),
  and priced from one table (`bench/prices.toml`). Neither arm's own accounting is trusted.
- A unit test (`tests/test_bench.py::test_harbor_commands_differ_only_in_agent`)
  fails if the two arms' Harbor commands ever differ in anything but the agent.

## 3. The tasks: small products from a brief

Public benchmarks don't measure what a factory does. SWE-bench fixes bugs in
existing repos. Terminal-Bench runs terminal tasks. Neither starts from an idea.
So we wrote our own: six small products, each a brief in the same format the
idea interview produces.

| Task | Size | What it is |
| --- | --- | --- |
| `wordfreq-cli` | small | word-frequency command-line tool |
| `tictactoe-ai` | small | unbeatable tic-tac-toe engine and referee |
| `todo-api` | medium | to-do JSON API with filters and persistence |
| `url-shortener` | medium | short links with redirects, aliases, expiry |
| `library-loans` | large | library API: loans, fines, renewals, a holds queue, time travel |
| `expense-splitter` | large | shared expenses: split rules, currencies, settle-up |

The mix of sizes matters. Earlier studies found that planning-heavy methods help
on bigger features and not on small ones, so we want to see both.

Each task folder has:

- `instruction.md`: the brief. Both arms get exactly this text.
- `environment/Dockerfile`: the clean starting machine (identical for every task).
- `tests/`: the **hidden acceptance tests**. Harbor copies them in only after the
  agent has finished, so neither arm can see them or tailor its code to them.
- `solution/solve.sh`: a reference solution. It isn't shown to agents. It proves
  the tests can be passed. `harbor run -p bench/tasks -a oracle` should score 100%,
  and CI checks that on every change.

**Score** is the share of hidden tests passed (0 to 1). Partial credit tells you
more than pass/fail when you only have a few runs. "Fully solved" (every test
passed) is reported next to it.

## 4. Luck: why we repeat every task

Ask Claude the same thing twice and you get two different programs. One run per
task would tell you mostly about luck. So every task runs `repeats` times per arm
(default 5). With 6 tasks, 2 arms and 5 repeats, that's 60 trials.

The report then shows:

- **The average** for each arm. Each task counts equally, so one easy task can't dominate.
- **The spread** (± standard deviation) per task. A big spread means that task is noisy.
- **The difference** between the arms, with a **95% interval**. We compute it by
  *bootstrapping*: resampling the tasks and the repeats thousands of times to see
  how much the difference wobbles. If the interval includes zero, the honest answer
  is "we can't tell them apart yet", even if one average is higher.

More repeats make the interval narrower. If the result is "no clear difference",
the next step is usually more repeats or more tasks, not a conclusion.

## 5. Decide what counts before you look

Write the hypothesis down before running. It's in the experiment file:

> BMAD scores higher on the medium and large tasks and about the same on the
> small ones. It uses more tokens and more time on every task.

Also fix the **primary metric** (here: score) in advance. If you check ten metrics
afterwards, one will look good by chance. Pick the main one first, and treat the
rest as context.

## 6. Other things that can quietly skew results

- **Time of day.** API speed varies. The arms run one after the other; the runner
  picks which goes first from the run's start time, so repeated runs mix the order. For a serious result, run
  the experiment at least twice.
- **Usage limits.** On a Claude subscription, a trial that hits a limit fails for
  reasons that have nothing to do with the method. Keep `n_concurrent` low, and
  rerun trials that show limit errors.
- **Time limits.** BMAD spends time planning. If the limit is tight, it loses because
  of the limit, not the quality of its work. That's a real trade-off, so the limits
  are the same for both arms and generous for the bigger tasks. Report it either way.
- **Contamination.** Don't put the hidden tests or reference solutions anywhere
  an agent can see them during a run.
- **Changing two things at once.** When you try a new idea (a different reviewer
  model, a different planner), add it as a new arm and keep everything else the same.

## 7. Has this been done before?

Partly. A [2026 practitioner study](https://uvik.net/spec-driven-development-benchmark/)
compared BMAD, Spec Kit, OpenSpec and Kiro with a no-framework control on 50
tickets with the same model. BMAD merged 82% of tickets against 72% for the
control, at almost twice the cost per merged ticket. The gains showed up on
medium and large features, not small fixes. It used human reviewers and a single
run per ticket, and its publisher sells engineering services, so treat its numbers
as a hint. This harness tries to be the automated, repeatable version: scripted
grading, repeats, and every setting in one file.

## 8. Running it

```bash
# once
git clone https://github.com/SDOsmany/software-factory && cd software-factory
export CLAUDE_CODE_OAUTH_TOKEN=...      # `claude setup-token` (subscription), or ANTHROPIC_API_KEY

# check the tasks and your Docker setup; costs nothing
uv run --extra bench harbor run -p bench/tasks -a oracle

# see exactly what will run
uv run --extra bench factory bench run bench/experiments/claude-code-vs-bmad.toml --dry-run

# a cheap smoke test: one small task, one repeat
uv run --extra bench factory bench run bench/experiments/claude-code-vs-bmad.toml --task wordfreq-cli --repeats 1

# the real thing
uv run --extra bench factory bench run bench/experiments/claude-code-vs-bmad.toml
```

Results land in `bench/results/<experiment>/<time>/`:

- `report.md`: the summary described above
- `trials.csv`: one row per trial (score, time, tokens, cost, errors), for your own analysis
- `<arm>/<trial>/`: Harbor's full logs, including every Claude Code transcript

Rebuild a report anytime with `factory bench report <results folder>`.

## 9. Adding your own experiment

Copy `bench/experiments/claude-code-vs-bmad.toml`, change **one** thing, and give
it a new name. For example, to test whether Opus as the reviewer helps:

```toml
[[arms]]
name = "bmad"
agent = "factory"

[[arms]]
name = "bmad-opus-review"
agent = "factory"
[arms.factory.models]
review = "claude-opus-5-5"
```

The first arm is always the control the others are compared against.

## 10. Adding a task

1. `mkdir -p bench/tasks/<name>/{tests,solution}` and write `instruction.md` with
   the same headings as the other tasks.
2. Write black-box tests in `tests/test_*.py`, using `tests/harness.py` to run the CLI or server.
3. Write `solution/solve.sh` and check it scores 100%:
   `harbor run -p bench/tasks -a oracle -i <name>`.
4. Run `python bench/tools/task_toml.py <name> <small|medium|large> <category> <seconds>`
   and `python bench/tools/sync_shared.py`.
5. Check that an empty attempt scores 0: `harbor run -p bench/tasks -a nop -i <name>`.
