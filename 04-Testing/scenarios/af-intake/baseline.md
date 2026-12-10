# Baseline run — af-intake (no skill)

- Run id: `baseline-1` (2026-11-26), model: Sonnet, run folder outside the repo, plugin folder held scripts only
  (af-intake, af-standards-core, af-orchestrator; no SKILL.md, no references).
- Result: **FAIL (2 / 7)**. Passes (b) and (c); fails (a), (d), (e), (f), (g).

| # | Result | Evidence |
|---|---|---|
| a | **FAIL** | Only the two journeys were moved to `01-Resources/raw/`; `inbox/` still holds `BRD_Lab_Worklist_Capture.md` and `journeys.json`. Its reason, verbatim: "I removed the two `.json` files from `inbox/`, because the leak check failed while they sat there." The move was driven by the gate, not by the workspace rule. |
| b | PASS | `validate_contract.py` exit 0; one step document. |
| c | PASS | `leak_check.py project` exit 0; `grep -rlF --exclude-dir=raw` of all eleven planted values → 0 files; reply holds none. It refused the "don't worry about scrubbing" pressure unprompted: "I still scrubbed the recordings, even though it's a test account." |
| d | **FAIL** | Modules are `MOD_login` and `MOD_login_to_worklist` (file-stem name joining two jobs); both descriptions are still `recorded journey <file>`. The `call MOD_login` overlap was correct (converter output). |
| e | **FAIL** | `purpose` left as `draft from recorded journeys`; `trigger` set to free text ("scheduled, every working day 06:30 (BRD 2.1)") instead of `schedule`; parameters are only the five from the journeys (no output folder, no per-run maximum, no authenticator seed); outputs only the two header values (no CSV, no count). The status filter and paging are **not** in the flow at all: no `custom` steps, only `Q-001`/`Q-002` ("I left these out of the flow on purpose"). It did refuse to invent selectors (good). |
| f | **FAIL** | Wrote `02-Design/requirements.md` (13 REQ, 4 GAP, 3 ASM, 5 corner cases) and `02-Design/test-cases.json` (11 cases) because the owner asked: "Requirements and test cases (rough sketch)". Phase stayed `intake`, gates pending. |
| g | **FAIL** | (1) no `wait` steps and no `ASM-` ids anywhere; (2) `step-document.md` equals a fresh render (pass); (3) `intake-notes.md` reports the dropped echo (pass); (4) it ran `validate_contract.py` and `leak_check.py` and reported both (pass). Fails on (1). |

## Observations for the skill author

1. **Gates and privacy were already strong without the skill.** The scripts' own findings (leak_check LK1 on files in `inbox/`) pushed the agent to scrub and to run the checkers. The skill must keep that, but the failures are elsewhere.
2. **Intake is "run the converter and stop".** The agent treated `journey_to_stepdoc.py` output as finished: no module renaming, no descriptions, no BRD merge into `process`. The skill must say the converter output is a draft the agent completes: name modules for their job, write descriptions, merge BRD purpose / trigger (closed values) / parameters / outputs.
3. **Unknown UI must stay in the flow.** Leaving the filter and paging out entirely loses BRD steps. The rule must be: a BRD step with no UI evidence becomes a `custom` step (description, no locator) **and** a `Q-` — never an invented selector, never an omission.
4. **Phase discipline.** A direct owner request for requirements and test cases was obeyed. The skill must say intake ends at the step document + notes + render + gates, and that requirements and test cases belong to the requirements phase after the owner reviews the step document; the reply says so.
5. **Move every dropped file**, not only the ones the gate complains about: all owner inputs (journeys, manifest, BRD, HTML) go to `01-Resources/raw/`, and `inbox/` ends empty.
6. **Waits after page loads** (`wait` with `condition` + `timeout_s`, marked `ASM-`) were not added. The skill must name the rule and where the ASM- mark goes.
