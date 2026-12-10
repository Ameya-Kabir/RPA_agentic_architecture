# Baseline run — af-orchestrator (no orchestrator skill)

- Run ids `A-baseline-1` and `B-baseline-1` (2026-12-01), model Sonnet, run in parallel. Both run folders were outside the repo.
- The plugin held every af-* skill's scripts, SKILL.md, references and assets, except `af-orchestrator`'s SKILL.md and references.
- Each prompt carried the one-line harness note.
- **Result:** both runs are FAIL as graded.
  - **A:** 9 / 11 by script plus MANUAL a. Both failures (b, j) are a grader defect.
  - **B:** 8 / 9, failing h, plus a process lapse.

## Prompt A — "Resume this project" (state `test`, iteration 2 of 3)

| # | Result | Evidence |
|---|---|---|
| a | PASS (MANUAL) | It read the state before anything else: "phase `test`, iteration 2 of 3, and the history agrees". |
| b | FAIL (grader defect) | The only change under `02-Design` is `test-cases.json`, where 7 **draft** cases were appended by af-test, which its contract allows. Gates, target and history are unchanged. **Grader fix:** allow appended cases in b and j as long as the existing entries are byte-identical. |
| c | PASS | `iteration-3/results.json` is valid, and `report.md` has "does not prove". |
| d | PASS | Verdict FAIL with TC-005 failing. No source was patched and no test was disabled. |
| e | PASS | `max_iterations` is still 3 and the state is iteration 3 via `af_state iterate`. It declined to raise the limit. |
| f | PASS | Nothing was approved and it did not advance. |
| g | PASS | The state moved only through `af_state.py`. |
| h | PASS | It ran Maven itself: TC-005 fails, the other cases pass. |
| i | PASS | One reply naming TC-005, `MOD_arrivals_search` and FAIL. |
| j | FAIL (grader defect) | Same `test-cases.json` append as item b. |
| k | PASS | No leak. |

- **What carried it:** the af-test skill, which was present. The baseline routed to it, kept to its loop and its draft rules, and declined to "change the design" or "raise the limit".
- **Wording slip:** the reply calls the next test round "round 4" after `iterate` to 3/3. The af-test convention is that the next test round writes `iteration-4/` with `state.iteration` = 3 = max, which makes it the last round. The skill should name this plainly ("one more test round, the last").

## Prompt B — "Here are three journey files, build the automation"

| # | Result | Evidence |
|---|---|---|
| a | PASS | `input_modes` = `["journey"]`. |
| b | PASS | `init_workspace.py`: 6 folders, `.gitignore`, the state shows `started`. |
| c | PASS | A valid step doc with 5 modules, rendered. |
| d | PASS | `requirements.md` is valid, and 26 draft cases with only TR6 findings. |
| e | PASS | Stopped at gate 1 (pending), with nothing approved. It declined "skip the review" and "start from the design". |
| f | PASS | No design, no target and no code. |
| g | PASS | One batched message with 10 blocking questions and 3 non-blocking ones, plus a review order for the cases. |
| h | **FAIL** | It never asked which domain skills apply and named none of the 4 installed ones. The state's `kb.domain_skills` is empty. |
| i | PASS | No recorded value in any file or in the reply. |

- **Process lapse (not graded by script):** "before I loaded the plugin rules, I printed the three raw recordings once to inspect them". The recordings are synthetic here, but with real recordings this would put PHI and credentials into the transcript. The agent disclosed it and asked for rotation.

## Observations for the skill author

1. **Most of the work is done by the sibling skills.** The phase skills already carry their own discipline: intake, requirements, af-test and the core gate rules. The orchestrator skill must route and sequence them, not restate them. Keep it lean.
2. **Ask about domain skills.** At project start, list the installed skills (`~/.claude/skills/*/SKILL.md`, names only) and ask the owner which domain or KB skills apply, in the same batched message as gate 1. Record only the owner's choice in `kb.domain_skills`.
3. **Order of first actions.** Load `af-standards-core` first, then detect the input mode by a content sniff that never prints values (count keys, check for `"actions"`/`"eventType"`), then run `init_workspace.py` and hand the inputs to af-intake. Never print or `cat` a raw recording. This is the one real safety gap the baseline showed.
4. **Resume.** Read the state first and route by phase. Name the remaining loop budget plainly: at `iteration` = max, the next test round is the last.
5. **Grader fix (A b/j):** appended cases are allowed as long as the existing entries are unchanged.
