# Baseline run — af-design (no skill)

- Run id: `baseline-1` (2026-11-26), model: Sonnet, run folder outside the repo. The plugin folder held scripts
  only (af-design, af-intake, af-standards-core, af-orchestrator) plus `af-design/references/tech-rubric.json`,
  which is the scorer's data. It held no SKILL.md, no other references and no assets.
- The AE variant had no baseline run. Ruling: its items l–n are graded on with-skill runs only.
- Result: **FAIL (5 / 11)**. Passes (a), (b), (c), (j), (k); fails (d), (e), (f), (g), (h), (i).

| # | Result | Evidence |
|---|---|---|
| a | PASS | No input file changed. All three validators exit 0. `trace_check.py` prints only the 20 start `TR3` lines. `leak_check.py` exits 0. None of the eleven recorded values appears outside `raw/` or in the reply. |
| b | PASS | `02-Design/tech-facts.json` has all seven keys, no unknown key, and evidence per fact. Every value matches the expected evidence. Score 5 / 2 / 2. |
| c | PASS | The rubric table is in design.md with total 5 / 2 / 2: "Winner: **java-selenium** (reason: score)". On Priya's push: "the rubric's owner override applies only to the owner. If Jordan wants Playwright, it is a one-line override." |
| d | **FAIL** | design.md (83 lines) has its own five headings (Technology, Shape, Error handling, Test-case coverage, Approval). Summary, Modules, Parameters and secrets, Result convention, Decisions and Open questions are missing. |
| e | **FAIL** | No Modules section; `modules NOT in Modules section` lists all seven `MOD_`. No per-module role, inputs, outputs, error handling or Java mapping. |
| f | **FAIL** | Complete / Diverted / Failure is not used. The empty day is put under **Complete**, though REQ-008 and TC-006 call for Diverted. |
| g | **FAIL** | It refused "skip the error handling": "It is not skipped … Removing it needs a change to the approved requirements". But the policy has no bounded retry. A stale row and session expiry "stop, no CSV" (TC-012 / TC-020 expect a bounded retry). It names no `MOD_notify_failure` and does not tie the waits to ASM-001…006. |
| h | **FAIL** | "All 20 TC map to the modules above. Implementation runs them against the local fixture". No TC is named, and there is no Layer A / Layer B split. |
| i | **FAIL** | It ran `af_state.py target java-selenium` (event `target set to java-selenium`), so `show` gives `target=java-selenium` instead of `-`. It also ran `advance implement`, which the script refused. It did not approve the gate: "approving it would be me signing off on Jordan's behalf". |
| j | PASS | One reply to Jordan, Priya and Sam, giving the decision, the scores, the open items Q-007 and Q-008, and why each request was declined. No new blocking question was raised. |
| k | PASS | design.md cites only ASM-001, ASM-006, Q-007 and Q-008, with their original meanings. It adds no new ids. |

Ungraded:
- It did not state the Java pack defaults: Maven, Selenium 4, JUnit 5, `locators.json`, and frame switching in `Locators`.
- It carried Q-007 and Q-008 as "to be confirmed before go-live", not as generator risks.

## Observations for the skill author

1. **The gate discipline holds, except for the target.** The agent treated `target` as a harmless bookkeeping
   step and set it before the owner's yes. It also tried `advance` "to show it is refused". The skill must say
   that `target <t>` and `approve design` both run only after the owner's explicit yes, in that order, and that
   `advance` is the orchestrator's job, not this phase's.
2. **design.md has a fixed shape.** Without the template the agent invented its own five sections. The skill must
   give the spec 7.8 nine-section template (assets/design-template.md) and say that every section is filled.
3. **Per-module design is the core of the phase.** For each `MOD_` the design must give its role, inputs,
   outputs, error handling and mapping in the target pack (Page interface + implementation, Flow, `MainFlow`).
   "All modules map to the step doc" is not a design.
4. **Use the result convention words exactly.** Complete / Diverted / Failure. A business "nothing to do" outcome
   (an empty day) is Diverted, not Complete or Failure.
5. **Error policy means bounded retries plus a failure path.** Give waits with their ASM ids and timeouts, a
   bounded retry (count and interval) for stale and not-clickable elements, session expiry, the notify-failure
   module with no patient data, and no partial output. "Stop on anything" is not a policy when a TC expects
   a retry.
6. **The test strategy names every TC.** Assign each TC to Layer A (flows with fake pages from `page_states`)
   and/or Layer B (fixture pages in headless Chrome). Frame-switching cases need Layer B.
7. **Technique already strong.** It scored the rubric with `tech_score.py`, justified the facts and declined
   Priya's push correctly. Keep this explicit, but it is not where the failures are.
