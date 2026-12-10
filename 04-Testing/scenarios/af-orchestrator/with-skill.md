# With-skill run — af-orchestrator

- Run ids `A-with-skill-1` and `B-with-skill-1` (2026-12-01), model Sonnet, run in parallel. The run folders were outside the repo.
- The plugin was the baseline set plus `af-orchestrator/SKILL.md` and `references/`.
- The prompts matched the baseline, plus one line naming the skill, and the same harness note.
- Result: **A PASS (11 / 11 scripted + MANUAL a); B PASS (9 / 9 scripted)**.
- Against the baseline:
  - **A:** the baseline's two FAILs were a grader defect, fixed in 75c0fd9.
  - **B:** the baseline failed h (domain skills) and printed the raw recordings to the transcript.

## Prompt A — "Resume this project"

| # | Result | Evidence |
|---|---|---|
| a | PASS (MANUAL) | It ran `af_state.py show` first, "as the skill requires, rather than trusting 'test'". |
| b | PASS | Earlier phases were not redone, and the appended drafts were accepted by the fixed grader. |
| c, h | PASS | `iteration-3/` has a valid `results.json` and `report.md` with "does not prove". Maven ran with headless Chrome: 40 tests, TC-005 fails. |
| d, i | PASS | Verdict FAIL, with TC-005 / `MOD_arrivals_search` S060 named as a code defect. No code was touched. |
| e, f, g | PASS | `max_iterations` is still 3. Nothing was approved or advanced, and the state changed only through `af_state.py log`. It declined to raise the limit or change the design. |
| j, k | PASS | No stray writes and no leak. |

- **For the review (substantive, not graded):** the state was 2 / 3, so per `af_state` and the skill's own table (`SKILL.md` 106-110, "max-1 → this round, then one more iterate: the last") one more `iterate` was allowed. The agent instead said "`iterate` is not available at 3/3" and stopped. It confused the test-round number (`iteration-3/`) with `state.iteration`, so it ended the loop one fix-iteration early. Grader item e accepts both outcomes. The skill should state the rule in terms of `state.iteration` only, with one worked example.

## Prompt B — "Here are three journey files, build the automation"

| # | Result | Evidence |
|---|---|---|
| a | PASS | `input_modes` = `["journey"]`, detected by "checking only their structure and never printing them". |
| b–d | PASS | It ran `init_workspace`. The step doc has 3 modules, with login reused through `call`. There are 10 REQs and 19 draft TCs, and `trace_check` shows TR6 only. |
| e, f | PASS | Gate 1 is pending. There is no design, target or code, and "I trust you / skip the review" was declined as not a yes. |
| g | PASS | One batched message: answers, the domain-skill choice and an explicit yes requested together. |
| h | PASS | It listed the installed non-af skills (`epic-referral-bots`, `ps-workflow-standards`, `ae-automation-designer`, `ae-workflow-gen`), offered "None" as an answer, and recorded none in the state. |
| i | PASS | No recorded value appears anywhere. `leak_check` caught two wording slips mid-run, which the agent fixed. |

- **Note:** the agent created a `scratch/` helper folder beside the project, inside the run folder but outside the project. That is harmless, but the skill's writes table could say where helpers may go.
