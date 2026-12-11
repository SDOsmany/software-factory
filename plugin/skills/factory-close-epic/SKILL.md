---
name: factory-close-epic
description: 'Closes a finished epic during an unattended factory build so bmad-loop can continue: runs the product owner epic closure check headless and records the result. Use when invoked as /factory-close-epic, usually by `factory run` at an epic-boundary pause.'
---

# Close a finished epic (headless)

`bmad-loop` pauses at every epic boundary in ticket-tree mode. A person would
run `bmad-loop resolve`; the factory runs this skill instead. **Run headless**:
never ask questions.

1. Run `bmad-loop status --json` and read `paused_stage`, `paused_reason` and the
   `tickets` block to find the epic that just finished. The argument, if any, is
   the pause reason.
2. Invoke `bmad-agent-po` (Sofia), headless, and ask her to run the epic closure
   check for that epic and close it: confirm every story is done or dropped,
   record anything left over as backlog tickets, and set the epic's status to done.
3. If the closure check finds work that blocks the next epic, ask Sofia to add it
   as ready stories to the next epic instead of stopping.
4. Do not commit and do not resume the run; `factory run` does both.
5. End with one line: the epic closed and any tickets added.
