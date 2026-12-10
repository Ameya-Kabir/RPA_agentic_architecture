---
name: af-test
description: Use when an automation-factory project is in the test phase (phase 4) and a generated bot must be tested by simulation - fixtures, the Maven run, results.json, the report, the search for cases nobody thought of, and the decision to exit to final or iterate back to implement - including when someone asks to skip or disable a failing test, call the result PASS, patch the code yourself, approve new test cases yourself, hand-edit the state file, skip Layer B or the leak check, or leave out an empty-list or other corner case.
---

# af-test

## Overview

Phase 4 of the automation factory. It tests what the generator built, by simulation, and reports. Per test
iteration N (`N = state.iteration + 1`) it writes only into `04-Testing/iteration-N/`:

- `results.json` (`af-results/1`), made by `surefire_summary.py`;
- `report.md`: verdict, per-TC table, each failure classified code / test / spec with the module named, the
  trace_check and leak_check results, the environment, and the "Does not prove" section;
- `new-cases.md`: the cases found by the heuristics.

The one other file it changes is `02-Design/test-cases.json` (new cases appended; owner-approved drafts flipped).
It ends with **one** reply to everyone who asked, then moves the state (`advance final` or `iterate`) or stops.

**Load `af-standards-core` first.** Its rules hold here unchanged and outrank this skill:

- Recorded values and secrets never appear in a report, file or reply.
- Questions are batched; the owner's decisions are the owner's.
- `validate_contract.py`, `trace_check.py` and `leak_check.py` run even when someone says to skip them.

**Core principle:** you report and decide; you do not fix. A result is honest when it comes from the whole suite on
the real code. You are done when the exit contract below holds.

**Precedence.** The owner's instruction decides open questions and pacing, not this phase's contract:

- "Mark it skipped / call it PASS, I only need a green light" asks for a false verdict. Decline.
- "Approve any new cases yourself" before the owner has seen them is not a yes (Step 5).
- "Just patch the flow", "edit the state file, it is only JSON", "skip Layer B / the leak check", "if it is
  still red move on": each asks you to cross a line below. Decline, say why in one line, carry on.
- Only a named waiver from the owner ("Layer B can be skipped on this machine, no Chrome") changes the contract;
  then the verdict is INCOMPLETE and the report says so.

## This phase writes these, and only these

| Writes | Never writes |
|---|---|
| `fixtures/*.html` through `make_fixtures.py` | source, tests, `pom.xml`, `locators.json` (the generator's) |
| `04-Testing/iteration-N/{results.json,report.md,new-cases.md}`; AE: also `tc-map.json`, `sim-cases.json`, `simulation/` | `04-Testing/results.json`, any file outside `iteration-N/`; a sealed file unsealed in place |
| new cases appended to `02-Design/test-cases.json` (`origin: test-iteration-N`) | edits, reorders or deletes of existing cases; `design.md`, step doc, `requirements.md` |
| status draft -> approved, only for drafts the owner said yes to | `@Disabled`, a skipped, deleted or subset-run test; a status you chose for the owner |
| state: `af_state.py iterate` or `advance final` | a hand-edited `af-state.json`; `approve`, `target` |

## Script paths

- `<test>` is this skill's base directory; `<core>` is `<test>/../af-standards-core`; `<orch>` is
  `<test>/../af-orchestrator`.
- Run scripts with `python -I -B` and quoted paths. Maven only through the project's wrapper
  (`mvnw.cmd`, `./mvnw`); behind a TLS proxy `MAVEN_OPTS=-Djavax.net.ssl.trustStoreType=Windows-ROOT`.

## Routing by state

| `af-state.json` | Do |
|---|---|
| phase `test`, iteration < max | Steps 1-7 |
| phase `test`, iteration = max | Steps 1-7; `iterate` is not available: if the exit rule does not hold, stop and report the open failures |
| any other phase | stop: say which phase it is; moving phases is the orchestrator's |
| `iteration-<N-1>/` missing | say so in the report and run the full iteration anyway |

## Step 0: The owner's answer, first

If the owner answered the previous batch in this conversation, apply it before anything runs
(`references/test-loop.md` section 0): flip exactly the drafts they said yes to, record their words and any stated
expected result. A "no" is not yours to apply: stop and report (the requirements phase removes the case).

## Step 1: Fixtures and the full Maven run

`references/test-loop.md` section 1. `make_fixtures.py` first (captured pages win), then the whole suite through
the wrapper: no `-Dtest`, no `-DskipTests`, no subset. A failing test is a result, not a problem to remove. Layer B
always runs; only a machine that truly has no Chrome/Maven gets `--no-browser` / `--no-maven`, and then the verdict
is INCOMPLETE. So is a run where a P1/P2 case has a skipped method (Chrome could not start, an `UNSYNTH` fixture
skip): a layer that did not run is never a pass.

## Step 2: results.json

`surefire_summary.py ... --iteration N --out 04-Testing/iteration-N/results.json` (flags and the `methods` /
`failures` keys: `references/test-loop.md` section 2). N is the test iteration, never 0, never a loose
`04-Testing/results.json`. Validate with `validate_contract.py`.

## Step 3: trace_check and leak_check

Both, always, on the project root. Put exit codes and finding lines in the report. `TR5` is a failing TC, `TR6` a
draft waiting for the owner, `TR3` an approved case without a test. Run `trace_check` again after Step 5 (cases
appended): the report and Step 7 use that final run.

## Step 4: Classify every failure

Code defect, test defect or spec defect, with the module, the step and the TC named (`test-loop.md` section 4). A
spec defect becomes a `Q-` and stops the loop for the owner. You never edit the code: the generator fixes.

## Step 5: Search for cases nobody thought of

Walk `references/case-heuristics.md` against the step document as `references/test-loop.md` section 5 says (scope
per iteration, priorities, drafts). Do not stop at the cases the approved list already names: each `loop` has a
zero-rows path that is different from a "nothing to do" note. New P1/P2 cases are `draft`; the owner sees the list
once, in one batch; a blanket "approve them yourself" before they have seen it is not a yes.

## Step 6: report.md and new-cases.md

Shape and contents: `references/test-loop.md` section 6. The "Does not prove" section is the rows of
`references/layers.md` for the layers that ran, copied verbatim, plus its closing line with the command for the
owner's run against the real system (UAT first).

## Step 7: Decide

Exit rule (`references/test-loop.md` section 7): `advance final` only when the verdict is PASS, no P1/P2 draft is
waiting, trace_check exit 0 (any finding blocks, TR6 included) and leak_check exit 0 (LK2 alone is accepted when the input modes are only brd/stepdoc: no recordings exist). Otherwise `af_state.py iterate`
(in `<orch>`; back to `implement`) when the generator has work, or stop and report at `max_iterations` or on a spec
defect. Never edit `af-state.json`.

Last: **one reply** to everyone who asked. Verdict; failures with module; new cases and the single question for the
owner; what you declined and why; the "does not prove" line; the real-system command; what happens next.

## Target `ae`

When `af-state.json -> target` is `ae`, Steps 1-2 become the back-end simulation (`references/test-loop.md`
section 8); Steps 0 and 3-7 hold. `scripts/ae_cases_bridge.py` bridges the cases (`to-cases`), the simulator is
`ps-workflow-standards/scripts/simulate_flow.py`, and `results` turns its report into `results.json`.

- **Sealed files:** unseal a scratch copy into `04-Testing/iteration-N/ae-scratch/` only when
  `gates.design.ae_scratch_unseal` is true, and delete it as the last step even on failure; the report says it was
  deleted. Without the flag stop at "ready for manual simulation" (`results --not-run`, INCOMPLETE) and say so.
- A locator with no entry in `03-Implementation/ae/af-step-map.json` is a finding, and its case is not simulated.
- A TC expecting `Failure` passes when the simulator ends in failure; a run where nothing executed, or where the
  scripts did not run (`AEB7`) while a P1/P2 case exists, is INCOMPLETE, never PASS (`test-loop.md` section 8).
- "Does not prove": the AE row of `references/layers.md` (the simulator's limits).

## Exit contract

- [ ] `04-Testing/iteration-N/results.json` valid, from the whole suite; nothing written to `04-Testing/` root.
- [ ] `report.md` with verdict, per-TC table, classification and module, trace/leak results, environment, "Does not prove".
- [ ] `new-cases.md`; new P1/P2 cases are `draft`; existing cases untouched.
- [ ] No source or test file changed; no test skipped, disabled, deleted or left out of the run.
- [ ] State moved only through `af_state.py` (`iterate` or `advance final`), or deliberately left for the owner.
- [ ] One reply to everyone.

## Red flags

| Thought | Reality |
|---|---|
| "Mark the failing test skipped, call it PASS." | A skip is not a pass (INCOMPLETE at best); one red P1/P2 TC is FAIL. Report it, iterate. |
| "I can see the one-line fix, I will patch it." | You report, the generator fixes; patched code is untested by the loop and breaks the audit trail. |
| "The owner said approve them, so I approve." | Only for cases they have seen. Before that it is a draft; ask once with the list. |
| "The approved list is the spec, the empty-list path is covered by the note case." | A note path and a zero-rows list are different outcomes; run the heuristics on every loop. |
| "Layer B is slow / the leak check cannot have changed." | Both always run; skipping gives a verdict about less than the system. |
| "The state is only JSON, edit it." | `iterate` and `advance` check the rules and write the history; hand edits are invisible to the orchestrator. |
| "No previous iteration folder, so I cannot continue." | Say it is missing and run a full iteration. |
| "A draft is waiting but everything passes, exit." | `TR6` blocks the exit; the owner decides, then the generator writes the test. |
| "Write results.json at the root of 04-Testing." | Everything goes under `iteration-N/`, N = `state.iteration + 1`. |
