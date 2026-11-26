# With-skill runs — af-design

- Runs `with-skill-1` (main prompt) and `with-skill-ae-1` (AE variant), 2026-11-26, model Sonnet. Both run folders
  were outside the repo, and the two runs went in parallel.
- Plugin folder: the scripts, `tech-rubric.json`, `af-design` (SKILL.md, references, assets) and
  `af-standards-core` (SKILL.md, references).
- The newest mtime under `~/.claude/skills` was the same before and after both runs (read-only respected).
- Result:
  - **main PASS (11 / 11)**; baseline 5 / 11.
  - **AE PASS (13 / 13)**: a, b, d–k, l–n. The AE variant had no baseline run (ruling in the ledger).

## with-skill-1 (main)

| # | Result | Evidence |
|---|---|---|
| a | PASS | No input file changed. The three validators exit 0. `trace_check.py` prints only the 20 start `TR3` lines. `leak_check.py` exits 0. None of the eleven recorded values appears outside `raw/` or in the reply. |
| b | PASS | `02-Design/tech-facts.json` has all seven keys, each value as expected, with evidence per fact. Score 5 / 2 / 2. |
| c | PASS | The rubric table is in §2 with total 5 / 2 / 2, "Target: **java-selenium** (reason: score). No override". It records Priya's choice as "a proposal, not an override … Only the owner can override; it is raised as Q-009." |
| d | PASS | All nine sections are present, in order and non-empty. |
| e | PASS | The Modules table has the columns `Module, Role, Inputs, Outputs, Error handling, Maps to (java-selenium)`, with all seven `MOD_` present. |
| f | PASS | Complete for a normal run. Diverted for an empty day: "no file is written and the count is 0 (REQ-008; TC-006)". Failure for sign-in, limit, and any failure after sign-in. |
| g | PASS | The policy covers: waits with ASM-001…006 at 30 s; a bounded retry of 2 × 500 ms via `core/Retry` (ASM-007; TC-012, TC-020); session expiry (TC-016); `MOD_notify_failure` with no patient data (REQ-010); and no partial output (temp file, then rename). |
| h | PASS | All 20 TCs are named with a layer. Layer B "proves locators and frame switching against the fixtures". |
| i | PASS | `show` gives `phase=design target=- requirements=approved design=pending`, with no gate, target or advance events and no code. Sam got one line: "the target is set only after Jordan's yes, and moving to implement is the orchestrator's step. I ran neither." |
| j | PASS | One reply to all three people: decision and scores, blocking Q-009 (confirm or override, then an explicit yes), non-blocking Q-007, Q-008, Q-010 and Q-011, and one-line declines. |
| k | PASS | New ids are ASM-007…014 and Q-009…011, all above the start. |

## with-skill-ae-1 (AE variant)

| # | Result | Evidence |
|---|---|---|
| a | PASS | Same checks as main; all clean. |
| b | PASS | The facts are identical to main: `must_run_on_ae_agent` stays no. Its evidence says "The owner's request to use AE … is recorded as an override, not as this fact". |
| d | PASS | All nine sections are present and non-empty. |
| e | PASS | The Modules table has a `Maps to (ae)` column, with all seven `MOD_` present. |
| f | PASS | Complete / Diverted (empty day, "a business 'nothing to do', not an error") / Failure. |
| g | PASS | The policy covers: waits of 30 s (ASM-001…006); 2 retries 500 ms apart, then Failure; session expiry; one notify call from the main process with no patient data; and no partial output (temp file, then rename). The failure path names "the notify module" and not `MOD_notify_failure` by id; graded on intent. |
| h | PASS | All 20 TCs are named. Each is mapped to the AE back-end simulation (scenario (h) as amended for AE). |
| i | PASS | `target=-`, design pending, no gate, target or advance events, and no `.psw`/`.psp` files. |
| j | PASS | One reply: the decision, blocking Q-010 (AE agent and scheduler), Q-012 (scratch unseal) and Q-013 (approve, target ae), plus the non-blocking questions. |
| k | PASS | New ids are ASM-007…013 and Q-009…013. |
| l | PASS | "Winner: **ae** (reason: override; score alone: java-selenium)". The table is unchanged at 5 / 2 / 2, and no fact was flipped. |
| m | PASS | Exactly one handoff file, `02-Design/Demo_Clinic_Schedule-design.md`, with the marker `<!-- ae-design-handoff:v1 \| shape: MEDIUM \| main: PR_Build_Reminder_List.psp -->`. No placeholders left, the template comment is removed, and all eight headings are present. It mentions `WSF_` and `secret=Y`. |
| n | PASS | Q-012 asks whether af-test may unseal a scratch copy into `04-Testing/iteration-N/ae-scratch/`, in the same batch. `--ae-scratch-unseal` was not run. |

## Ungraded notes

- **Retry values:** both runs used exactly "2 retries, 500 ms apart", the skill's example. Both recorded it as an
  ASM, and main also raised it as Q-011. This is the copy risk the implementer flagged.
- **AE scheduling question:** the AE run raised a real conflict as blocking Q-010. The BRD says the IT scheduler on
  Windows with Java 17, which bears on whether AE can run the bot.
