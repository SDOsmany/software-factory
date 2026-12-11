# factory.toml

`factory init` writes this file with every default. Every key is optional.
`factory run --set table.key=value` overrides a key for one run, and benchmark
arms override keys with `[arms.factory]`.

| Key | Default | Meaning |
| --- | --- | --- |
| `factory.brief` | `.factory/brief.md` | Where the interview writes the brief and where `factory run` reads it |
| `models.planning` | `""` | Model for the planning and epic-closing sessions (empty = Claude Code's default) |
| `models.dev` | `""` | Model for bmad-loop's build sessions |
| `models.review` | `""` | Model for bmad-loop's review sessions (empty = same as dev) |
| `models.effort` | `""` | Effort level (`low` to `max`) passed to every session |
| `bmad.method_version` | `7.2.1` | BMAD Method release to install |
| `bmad.loop_version` | `0.13.2` | bmad-loop orchestrator release to install |
| `bmad.modules` | `["method", "loop"]` | BMAD modules (`tea` adds the test architect) |
| `loop.isolation` | `worktree` | `worktree` builds each story on its own branch; `none` builds in place |
| `loop.rollback_on_failure` | `true` | With `isolation = "none"`, undo a failed attempt instead of pausing |
| `loop.max_review_cycles` | `3` | Review rounds per story |
| `loop.max_dev_attempts` | `2` | Build attempts per story before it is deferred |
| `loop.session_timeout_min` | `90` | Longest a single session may run |
| `loop.max_tokens_per_story` | `2000000` | Token budget per story (bmad-loop's weighted count) |
| `loop.verify` | `[]` | Extra verify commands, added to the ones the planner chooses |
| `autonomy.auto_close_epics` | `true` | Close finished epics headlessly instead of stopping for a person |
| `autonomy.max_resumes` | `20` | Most automatic resumes in one run |
| `autonomy.max_budget_usd` | `0` | Cap on the factory's own headless sessions (0 = none) |

`factory run` regenerates `.bmad-loop/policy.toml` from this file each run, so
change settings here rather than in the policy.
