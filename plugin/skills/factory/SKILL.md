---
name: factory
description: 'The software factory hub: explains how the factory turns an idea into working software (interview, BMAD planning, unattended build, review) and what to run next. Use when the user says "factory", asks how the factory works, what is next, or wants status of a factory run.'
---

# Software factory

The factory turns one idea interview into working software. The person answers
questions once; agents do the rest, using the BMAD Method.

| Step | What happens | How to start it |
| --- | --- | --- |
| 1. Interview | You ask about the idea and write `.factory/brief.md`. | `/factory-interview` |
| 2. Plan | BMAD's PM, architect and product owner turn the brief into a PRD, an architecture and a ticket tree, headless. | part of `factory run` (or `/factory-plan .factory/brief.md`) |
| 3. Build | `bmad-loop` builds each ticket in a fresh session: implement, adversarial review, verify, commit. | part of `factory run` |
| 4. Report | Metrics land in `.factory/runs/<time>/metrics.json`. | automatic |

## What to tell the person

- Not installed yet (no `_bmad/` folder): run `factory init` in a terminal in this project.
- No `.factory/brief.md`: start `/factory-interview`.
- Brief exists: run `factory run` in a terminal (not inside this chat; the build
  launches its own Claude Code sessions in tmux). Watch it live with `bmad-loop tui`.
- A run stopped with `needs-human`: run `bmad-loop resolve <run-id>`, then `factory run --resume`.

## Status

Read the newest `.factory/runs/*/metrics.json` and summarise `outcome`,
`wall_s`, `n_interventions` and each phase in plain sentences. For live state,
run `bmad-loop status --json`.
