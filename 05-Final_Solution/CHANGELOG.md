# Changelog

## 0.1.0

First release of the `automation-factory` plugin (marketplace `af-local`). It contains:

- Nine skills: `af-orchestrator`, `af-standards-core`, `af-intake`, `af-stepdoc-from-workflow`, `af-requirements`,
  `af-design`, `af-gen-java-selenium`, `af-gen-playwright`, `af-test`.
- The phased workflow: intake, requirements, design, generation, simulated test, final package, with two human
  gates (requirements, design) and a test loop of 3 fix rounds (up to 4 test rounds).
- Input modes: recorder journeys (`.json`), captured HTML, BRD (`.md`, `.docx`, `.pdf`) and Step Document, all
  converging on `step-document.json`; `af-stepdoc-from-workflow` converts existing `.psw`/`.psp` files into one.
- Three targets: Java + Selenium (default), Playwright for Java (installed Chrome, no browser download) and the
  AutomationEdge handoff to `ae-automation-designer` and `ae-workflow-gen`.
- Shared checks in `af-standards-core`: contract validators, the leak check (no recorded value in any output), the
  trace check, the technology-score rubric.
- Generated Maven projects use the Maven Wrapper (no Maven install, no admin rights); simulated tests (Layer A flow logic, Layer B
  fixture pages; a back-end simulation for AE), `results.json` and report; final package with `final-report.md`, `traceability.md` and `kb-proposals.md`.
- Tests: `04-Testing/run_all_tests.py` (unittest, standard library only), plugin layout checks including
  "no real input in the plugin", and the golden runs.
- Known limits: AE needs Process Studio; the AE bridge and simulator are untested against a real install; the
  Playwright shaded jar is about 238 MB; a test pass proves fixtures, not the real portal.
- Known limits (generator and leak check):
  - Decisions converted from a `.psw` (`always`, `failed:<id>`) have no generator support yet.
  - `leak_check` does not collect recorded values from `.psw` inputs, so a project built from `af-stepdoc-from-workflow`
    gives LK2 (nothing checked).
  - `leak_check` does not search values shorter than 4 characters, nor decode a quoted-printable or base64 `.mhtml`
    body, nor read a binary file.
- Honest verdicts: a run where Layer B (or, for AE, the scripts) did not run is INCOMPLETE, never PASS; the final report
  shows the test environment and only the layers that ran.
