# Phases: owner skill, contract, next

Phases in order: `intake, requirements, design, implement, test, final, done`. The state records where the project
is; `af_state.py advance <next>` is the only move forward (it refuses a skip, and refuses past a gate that is not
approved). Each phase skill owns its files; the orchestrator checks the exit and moves the state.

| Phase | Owner skill | Reads | Writes | Exit contract (you check) | Next |
|---|---|---|---|---|---|
| `intake` | `af-intake` | `01-Resources/raw/` (never printed) | `01-Resources/sanitized/`, `02-Design/step-document.json` and `.md`, `intake-notes.md` | `validate_contract.py` exit 0 on the step document; `leak_check.py` exit 0 | you `advance requirements` |
| `requirements` | `af-requirements` | step document, BRD, domain skills the owner named | `02-Design/requirements.md`, `test-cases.json` (drafts), open `Q-` | `validate_contract.py` on both; `trace_check` has no TR0/TR1/TR2/TR4 (TR6 drafts wait for the owner); `leak_check` 0 | **gate 1** (af-requirements runs `approve requirements`, you `domain-skills`), then you `advance design` |
| `design` | `af-design` | approved requirements, `tech-facts` | `02-Design/design.md`, `tech-facts.json`; target `ae`: `<project>-design.md` | the tech rubric table present, result convention, error policy, test strategy per TC; `leak_check` 0 | **gate 2** (af-design runs `target`, then `approve design`), then you `advance implement` |
| `implement` | `af-gen-java-selenium` / `af-gen-playwright` / `ae-automation-designer` then `ae-workflow-gen` | approved design, step document, approved cases | `03-Implementation/<target>/`; target `ae`: also `ae/af-step-map.json`, written by the orchestrator | generator lint clean; the project builds; every approved case has a `tcNNN_` method (or a tc-map for AE, which needs the step map) | you `advance test` |
| `test` | `af-test` | the built project, cases | `04-Testing/iteration-N/{results.json,report.md,new-cases.md}`, new draft cases | af-test's exit rule: PASS, no P1/P2 draft, trace 0, leak 0 | af-test runs `advance final`, or `iterate` (back to `implement`) |
| `final` | `package_final.py` | everything above | `05-Final_Solution/*` | PF1-PF5 clean (`final.md`) | `package_final.py` runs `advance done` |
| `done` | - | - | - | - | only an owner-requested move back |

## AE notes (target `ae`)

- **Step map.** The orchestrator owns it (the AE authoring skills are external and do not write it). During `implement`,
  once `ae-workflow-gen` has named the AE steps, you write `03-Implementation/ae/af-step-map.json`: step document step id -> `WF_<Name>::<StepName>`, for example
  `{"MOD_x.S010": "WF_Login::WC_Login"}`. Map every step that touches a page locator, the click and set_value steps
  too (an `error:<type>` or `absent` state is forced on the step that uses the locator). For a read, a table
  extraction or a value, name the UI/outside step that fetches it (a web, database, REST, mail or file step): the
  simulator takes stub rows only there. Never name a Filter Rows, Switch Case, loop, Detect Empty Stream or script
  step for it: those are modelled natively and ignore a stub, so the case would run on default rows and could pass
  without its page state applied. `af-test`'s bridge (`ae_cases_bridge.py`) turns a case's page states into stubs and
  forced errors on exactly these steps; a locator with no mapped step is reported there and its case is not
  simulated. Check that the file exists before `advance test`.
- **Sealed files.** `ae-workflow-gen` seals every `.psw`/`.psp` it writes. `af-test` may simulate them only through an
  unsealed scratch copy, and only when gate 2 recorded `gates.design.ae_scratch_unseal: true`; without it the AE
  test loop stops at "ready for manual simulation" and the verdict is INCOMPLETE.

## Rules that hold in every phase

- **Resume:** `af_state.py <root> show` first; continue at the recorded phase; never redo an approved phase.
- **Ownership:** a phase skill edits only its own files. `02-Design/test-cases.json` also gets appended draft cases
  from `af-test`; existing entries are never changed by anyone but the phase that owns them.
- **Moving back** (owner request only): `advance <earlier> --reason "<why>"`; gates passed on the way reset to
  `pending`, and the owner approves again. `test` goes back to `implement` only through `iterate`.
- **Iteration budget:** `state.iteration` counts fixes already used (`iterate` calls), not test rounds. A test round
  writes `04-Testing/iteration-(state.iteration+1)/`; never compare that folder number with `max_iterations`. After a
  failed round, `iterate` is allowed iff `af_state.py show` reports `iteration < max_iterations`; fixes left =
  `max_iterations - iteration`. Example (max 3): show says 2/3, so this round writes iteration-3; if it fails,
  `iterate` is still allowed (to 3/3), and the round after the fix writes iteration-4, the last; if that fails, stop
  and report.
- **Targets:** `java-selenium`, `playwright`, `ae`; set once, at gate 2, by `af_state.py target`.
- **Gate writes are phase-bound:** `af_state.py` accepts `approve requirements` only in phase `requirements`, and
  `approve design` and `target` only in phase `design`. Anywhere else it refuses and writes nothing.
- **Domain skills:** `kb.domain_skills` lists the ones the owner named (set only by `af_state.py domain-skills`); `02-Design/kb/*.md` holds project notes.
  Both feed intake (locator hints), requirements (known corner cases) and design (reuse). Read only the named ones.
- **Secrets and recordings:** nothing recorded in any file the phases write; `raw/` stays until the final package.
