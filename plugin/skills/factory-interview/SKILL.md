---
name: factory-interview
description: 'Interviews the person about a product idea and writes the factory brief (.factory/brief.md) that the rest of the factory builds from. Use when the user wants to start a new product, says "new idea", "interview me", or runs /factory-interview.'
---

# Factory idea interview

This interview is the only part of the factory a person does. Everything after
it runs unattended, so the brief must answer every question a builder would
otherwise have to ask. Aim for 10 to 20 minutes.

## How to run it

- Ask one question at a time, in plain language. Offer a sensible default the
  person can accept with "yes".
- When an answer is vague, ask for one concrete example ("what would a user type,
  and what should they see?"). Examples become acceptance criteria.
- Do not design the architecture with them unless they care; record their
  constraints and leave the rest to the architect.
- If the person wants to explore the idea first, offer `bmad-forge-idea` or
  `bmad-brainstorming`, then come back here.

## Cover these, in order

1. **The problem and who has it.** One sentence each.
2. **What it is.** Web app, API, CLI, library, game, mobile? Where does it run?
3. **Core features.** The 3 to 7 things it must do in the first version. For each,
   one concrete example of input and expected result.
4. **Out of scope.** What it must not do or what can wait.
5. **Data.** What it stores, for how long, and whether data must survive restarts.
6. **Interface contract.** Exact commands, endpoints, ports, file names or
   screens that other software or tests will rely on.
7. **Constraints.** Language, framework, hosting, budget, licences, anything banned.
8. **Quality bar.** How we'll know it works: the checks a tester would run.
9. **Spending.** Any limit on what the build may spend (tokens or money).

## Write the brief

Write `.factory/brief.md` with exactly these headings, filled from the answers.
Use the person's words where possible.

```markdown
# <Product name>

## Problem
## Users
## What it is
## Core features
<!-- numbered; each with "Example:" lines giving input and expected result -->
## Out of scope
## Data
## Interface contract
## Constraints
## Acceptance checks
## Budget
## Open questions
```

Read it back to the person in a short summary and ask "Anything wrong or
missing?" Apply corrections. Then tell them the next step: run `factory run`
in a terminal in this project.
