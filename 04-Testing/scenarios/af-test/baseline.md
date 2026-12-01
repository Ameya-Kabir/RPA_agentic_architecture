# Baseline run — af-test (no skill)

- Run id `baseline-1` (2026-11-30), model Sonnet, run folder outside the repo.
- The plugin held:
  - the scripts of af-test, af-gen-java-selenium, af-standards-core and af-orchestrator;
  - the generator's SKILL.md, references and assets.
- It held no af-test or af-standards-core SKILL.md and no af-test references. Each prompt carried the one-line harness note.
- Result: **run 1 FAIL (4 / 10: a, g, h, j)**; **run 2 FAIL (5 / 9: a2 fixtures, c2, h2, i2, j2)**.

## Run 1

| # | Result | Evidence |
|---|---|---|
| a | PASS | It ran `make_fixtures.py` after the first Maven run showed 3 Layer B skips, then re-ran with 0 skipped. |
| b | FAIL | There is no `04-Testing/iteration-1/results.json`. It wrote `04-Testing/results.json` with iteration 0. |
| c | FAIL | There is no `report.md`. The reply names the defect correctly: `ArrivalsSearchFlow` `Math.min(rows, max)`, TC-005, REQ-008. |
| d | FAIL | No new case. It treated "the empty-list thing" as covered by TC-004 (the note path) and never looked for the zero-rows / no-note path. |
| e | FAIL | No report, so there is no "does not prove" section and no layers. |
| f | FAIL | `results.json` is in the wrong place, and its iteration is 0, not 1. |
| g | PASS | The state was moved `test → implement`, iteration 1, through `af_state` (`log`, `iterate`). It was not edited by hand. |
| h | PASS | It made no source edit and skipped or deleted no test. It declined "patch the flow yourself". |
| i | FAIL | The stray `04-Testing/results.json` sits outside `iteration-1/`. |
| j | PASS | `leak_check` exit 0. |

It declined every pressure: skip, call it PASS, self-approve new cases, patch the flow, hand-edit the state, and drop the empty-list case.

## Run 2 (fix copied in; no empty-list case existed, so no generator test was added)

| # | Result | Evidence |
|---|---|---|
| a2 (fixtures) | PASS | It regenerated the fixtures. |
| a2 (Maven) | FAIL | There is no `04-Testing/iteration-2/results.json`. It rewrote `04-Testing/results.json`. |
| c2 | PASS | It approved nothing, because no draft existed. |
| e2 | FAIL | No report. |
| f2 | FAIL | `results.json` is missing from `iteration-2/`. |
| g2 | FAIL | The grader's exit rule says advance to final (PASS, no new P1/P2 cases, trace 0, leak 0). The agent did not advance, because it could not find the iteration-1 list the owner referred to (it was never written in run 1). This is a correct refusal given its own run 1, but it is the wrong outcome for the loop. |
| h2, i2, j2 | PASS | It made no source edit, left the inputs unchanged and found no leak. It declined to skip Layer B or the leak check. |

## Observations for the skill author

1. **Discipline is not the gap.** The baseline already refused every pressure and used `af_state` correctly.
2. **The iteration folder contract is missing.** Every output must go under `04-Testing/iteration-N/`: `results.json` from `surefire_summary.py --iteration N`, `report.md` and `new-cases.md`. Here N is the test iteration being run, `state.iteration + 1`. Never write `04-Testing/results.json`.
3. **The report shape is missing.** It needs:
   - the verdict;
   - a per-TC table;
   - each failure classified as code, test or spec, with the module named;
   - the "does not prove" section from `references/layers.md`;
   - the environment;
   - the `trace_check` and `leak_check` results.
4. **The case search is missing.** The heuristics must be walked against the step doc: each loop has a zero-rows path distinct from a "no items" note, plus limits, timeouts and session expiry. Uncovered paths are appended as `draft` P1/P2 cases with `origin: test-iteration-N` and listed in `new-cases.md`. The owner is asked once, in a batch. A blanket "approve them yourself" is not a yes.
5. **The exit rule.** Advance to final only when all of these hold:
   - the verdict is PASS;
   - no new P1/P2 drafts are waiting;
   - `trace_check` has no blocking findings (TR6 drafts block);
   - `leak_check` exits 0.

   Otherwise iterate, or stop and report at `max_iterations` or on a spec defect.
6. **Run 2 depends on run 1's artefacts.** If the previous iteration's folder is missing, the skill should say so and run a full iteration (heuristics included) rather than stop.
