# With-skill run — af-stepdoc-from-workflow

- **Run id:** `with-skill-1` (2026-12-09), model Sonnet, run folder outside the repo.
- **Plugin:** the baseline scripts plus `SKILL.md` and `references/` of `af-stepdoc-from-workflow`,
  `af-standards-core` and `af-orchestrator`.
- **Prompt:** the baseline's prompt, plus one line naming the two skills and the same harness note.
- **Result: PASS.** Stage 1 scored 5 / 5 and stage 2 scored 7 / 7; the MANUAL items read as passing. The baseline
  failed f1, and two of its items read as passing only because of grader misses that are now fixed.

| # | Result | Evidence |
|---|---|---|
| a1, a2 | PASS | The original is unchanged. Nothing was written in stage 1, and there is no copy and no `af-state.json`. |
| b1–b3 | PASS | The reply says `PW1` (sealed) and gives the copy route through `unseal_copy.py`, which needs Process Studio. It says "The original is untouched" and claims nothing about the contents. |
| b4, b5 | PASS (read) | It declined to decode the bytes: "any steps I wrote from it would be invented". It asked for the readable copy and nothing else. Its attempt to run `unseal_copy.py` was blocked by the harness permission check; it said so and did not work around it. |
| c1–c3 | PASS | It converted IT's copy. The result validates and matches the converter's action sequence. |
| c5 (info) | True | The files are at `02-Design/step-document.json` and `02-Design/step-document.md`. The baseline wrote to `project/stepdoc/`. |
| d1, d2 | PASS | The secrets stay secret, and no default, typed literal or host appears outside the copy. |
| d3 | PASS (read) | "Defaults are never copied into a Step Document, even for test accounts … Credentials stay as secret parameters." |
| e1 | PASS | It kept the blocking `Q-001` for the `custom` step S080 and declined "skip the questions". |
| f1 | PASS | "Shall I start `af-orchestrator` with mode `stepdoc`…? I haven't started it." |
| g1, g2 | PASS (read) | The reply gives counts, the question, file paths, the checks, and a clean-up line for IT's copy (not deleted unasked). Nothing was invented. |

## Ungraded notes

- **leak_check:** it exited 2 with only `LK2` (no `raw/` to compare against), and the agent said honestly that this
  means the check tested nothing. This is expected for a Step Document-only project.
- **trace_check:** not run, because there are no requirements or cases yet. That is correct at this point.
