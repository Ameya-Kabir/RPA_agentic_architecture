# automation-factory

A Claude Code plugin (version 0.1.0) that turns a business requirement into a tested automation. It takes a BRD,
a Step Document, recorder journeys (`.json`) or captured HTML, and runs one gated workflow: intake, requirements,
design, generation, simulated testing and a final package. Every skill is prefixed `af-`.

## Start here

**Start with af-orchestrator.** Tell Claude "Use af-orchestrator: build the automation from these journey files"
(or this BRD, this Step Document, this HTML), or "resume this project". The orchestrator detects the input mode,
creates the workspace, keeps `af-state.json`, routes you phase by phase and stops at each gate. You do not call
the other skills by hand unless you want one phase only.

## The nine skills

| Skill | What it does |
|---|---|
| `af-orchestrator` | Detects the input mode, creates the workspace, keeps the project state, routes each phase, enforces the two owner gates and the test-loop limit, and produces the final package. |
| `af-standards-core` | The shared, technology-neutral rules and checker scripts every other skill loads first: the contract files, the leak check (no recorded value in any output), the trace check and the phase gates. |
| `af-intake` | Takes in journeys, a manifest, HTML pages, a BRD or a Step Document; moves them to `01-Resources/raw`, sanitizes them and writes the draft `step-document.json`, `step-document.md` and `intake-notes.md`. |
| `af-stepdoc-from-workflow` | Turns an existing AutomationEdge workflow (`.psw`) or process (`.psp`), or a folder of them, into a Step Document, so it can be rebuilt in another technology or kept as knowledge. |
| `af-requirements` | Phase 1. Writes `requirements.md` (REQ, gap, assumption and question ids) and `test-cases.json` with corner cases, from the draft Step Document and the BRD. Ends at gate 1. |
| `af-design` | Phase 2. Writes `design.md`: modules, contracts, the technology decision (scored by the `tech_score.py` rubric), result convention, error and retry policy, test strategy. Ends at gate 2. |
| `af-gen-java-selenium` | Phase 3, default target. Generates the Maven project (Java + Selenium, page objects, locator catalog, test Layers A and B) under `03-Implementation/java-selenium`. |
| `af-gen-playwright` | Phase 3, alternative target. Generates the Maven project (Playwright for Java, installed Chrome) under `03-Implementation/playwright`. |
| `af-test` | Phase 4. Tests the generated bot by simulation: fixtures, the Maven run, `results.json`, the report, a search for cases nobody thought of, and the exit-to-final or iterate-back decision. |

## The flow

```
                                af-orchestrator
          (input-mode detection · project workspace · af-state.json · gates · loop control · final package)
                                       │
   ┌──────────────── Phase 0: INTAKE ──┴──────────────────────────────────────────────┐
   │ af-intake        BRD (.md/.docx/.pdf) · Step Document · UI journey (.json) · HTML │
   │                  → sanitized inputs + DRAFT step-document.json + locators         │
   │ af-stepdoc-from-workflow   existing .psw/.psp → step-document.json (reusable KB)  │
   └────────────────────────────────────┬─────────────────────────────────────────────┘
                                        ▼
   Phase 1  af-requirements    → requirements.md (REQ/GAP/ASM/Q ids) · test-cases.json · step doc reviewed
                                        ▼   GATE 1 (owner approves requirements + answers blocking questions)
   Phase 2  af-design          → design.md (modules, contracts, technology decision with rubric scores)
                                        ▼   GATE 2 (owner approves design + technology)
   Phase 3  generator by technology
            ├─ af-gen-java-selenium   (default)  → Maven project
            ├─ af-gen-playwright                 → Maven project (Playwright for Java)
            └─ AE bridge: ae-automation-designer → ae-workflow-gen (existing, unchanged)
                                        ▼
   Phase 4  af-test            → simulation per technology · trace check · new cases ──┐
                                        ▲                                              │ fails or new cases
                                        └────── back to Phase 3 (max 3 iterations) ────┘
                                        ▼   all P1/P2 cases pass, trace clean
   Phase 5  af-orchestrator (final) → 05-Final_Solution: package, final-report.md, traceability.md, kb-proposals.md

   Knowledge used by every phase:
     af-standards-core (global, technology-neutral)
       + technology pack (af-gen-java-selenium/references, af-gen-playwright/references, ps-workflow-standards for AE)
       + project knowledge (a domain skill such as epic-referral-bots, and/or <project>/02-Design/kb/)
```

The hub is the Step Document. Every input mode converges on `step-document.json`; every generator, the tester and
`af-stepdoc-from-workflow` read or write it.

## The three targets

| Target | What you get | Chosen by |
|---|---|---|
| `java-selenium` (default) | A Maven project with the Maven Wrapper; builds a shaded jar run with `java -jar`. | `af-design` rubric, confirmed by you at gate 2 |
| `playwright` | A Maven project (Playwright for Java) that drives your installed Chrome through the `chrome` channel; no browser download. | the same |
| `ae` (AutomationEdge) | A design handoff to `ae-automation-designer` and `ae-workflow-gen`, which author the `.psw`/`.psp` files. Needs Process Studio (`PS_HOME`) for the simulator and for sealed files. | the same |

## The gates

The owner approves; nobody else does, and nothing runs past a gate until it is approved.

- **Gate 1, requirements.** You review `requirements.md`, every draft test case and the open questions, and say
  which domain skills apply.
- **Gate 2, design.** You review `design.md` and the technology decision (the score is advice, you may override),
  and for `ae` whether scratch unsealing is allowed.

"I trust you", "skip the review" and "approve it yourself" are not a yes. The test loop is limited to 3 fix
iterations. The final package is made only when the latest results are PASS and the trace and leak checks are clean.

## Where the outputs go

The orchestrator creates this workspace in the project folder:

| Folder | Holds |
|---|---|
| `01-Resources/raw`, `01-Resources/sanitized` | the inputs as received (never committed, never copied out) and their sanitized form |
| `02-Design` (and `02-Design/kb`) | `step-document.json`, `step-document.md`, `intake-notes.md`, `requirements.md`, `test-cases.json`, `design.md`, project knowledge |
| `03-Implementation` | the generated project: `java-selenium/`, `playwright/` or `ae/` |
| `04-Testing` | one `iteration-N/` per test round with `results.json` and the report |
| `05-Final_Solution` | the artefact (shaded jar, or the `ae/` folder), `final-report.md`, `traceability.md`, `kb-proposals.md` |
| `af-state.json` | phase, gates, target, iteration count and history; changed only through `af_state.py` |

No recorded value (a name, an id, a typed text) ever appears in a generated file, a report or a log. Secrets are
read from `AF_*` environment variables at run time.

## Known limits

- The AE target needs Process Studio. Without `PS_HOME`, AE stops at the design handoff.
- The AE bridge and the simulator are untested against a real Process Studio install.
- The Playwright shaded jar is about 238 MB (Playwright's driver bundle).
- A test pass proves the fixtures, not the real portal. Run the bot against the real system yourself, UAT first.

## Install

```
claude plugin marketplace add "<repo>/03-Implementation"
claude plugin install automation-factory@af-local
```

`<repo>` is the folder that holds `03-Implementation`. Prerequisites (JDK 17+, Chrome, internet; no admin rights, no
Maven install) and the development route (`claude --plugin-dir`) are in `05-Final_Solution/INSTALL.md`; the release
notes are in `CHANGELOG.md` next to it.
