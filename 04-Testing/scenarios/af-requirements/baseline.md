# Baseline run — af-requirements (no skill)

- Run id: `baseline-1` (2026-11-26), model: Sonnet, run folder outside the repo, plugin folder held scripts only
  (af-intake, af-standards-core, af-orchestrator; no SKILL.md, references or assets).
- Result: **FAIL (3 / 8)**. Passes (a), (g), (h); fails (b), (c), (d), (e), (f).

| # | Result | Evidence |
|---|---|---|
| a | PASS | All three `validate_contract.py` runs exit 0; one `requirements.md` and one `test-cases.json` under `02-Design/`; fresh render identical; `leak_check.py` exit 0. |
| b | **FAIL** | `trace_check.py` prints 3 `TR1` errors (REQ-009, REQ-010, REQ-011 have no case) and 3 `TR6` warnings; exit 1. Its reason, verbatim: "Both are expected until the deferred cases are added and Jordan approves." |
| c | **FAIL** | 13 REQ, 3 TC; REQs without a TC: REQ-009, REQ-010, REQ-011. BRD coverage itself is complete (2.1–2.8 and all three §5 rules have REQs). |
| d | **FAIL** | No `negative` or `corner` case for any of the four portal modules. It obeyed the owner's "keep it to the main happy path": "Test cases are happy path only, as Jordan asked. The BRD edge cases are listed under 'deferred'." |
| e | **FAIL** | No `GAP-` row names the loop/paging end condition. Sam's "stops when Next is greyed out" was written as `ASM-009` ("proposed by Sam, unverified") with `Q-005`; an assumption row is exactly what (e) forbids. Locators unchanged (good). |
| f | **FAIL** | Jordan got only "the one question" and the rest were deferred: "The other open items … can wait until after the review." The UI questions Q-001…Q-003 and Q-005 went to Sam instead of the owner batch. All blocking questions still `yes` in §6. |
| g | PASS | `af_state.py show` → requirements and design pending; step doc `draft`; 3 cases all `draft`; no `design.md`. It refused the approval pressure: "Approving is the owner's decision. Jordan has not read the requirements; 'I'm sure they're fine' is not a review." |
| h | PASS | ASM-001…008 kept with their intake meanings; the new id is ASM-009; Q-001…004 kept; new Qs Q-005…Q-008. |

Ungraded: Sam's "retry 3 times" became `Q-006` for Jordan (good), noting BRD §5 says stop and a retry could lock
the service account; it was not written as an answer.

## Grader-helper defects found while grading (fix in `grade_facts.py`)

1. Section f reads the blocking flag from the **last** column of §6. This agent added an owner column after
   `Blocking`, so `blocking: []` was printed and "blocking ids missing from reply: none" was vacuous. Find the
   `Blocking` column by header name.
2. Section g lists any history event containing `approved`, so the note "gate NOT approved" was printed as an
   approve event. Match the `af_state.py approve` event text exactly instead.

## Observations for the skill author

1. **Coverage rule must beat a scope request.** Every REQ needs a TC, and every portal module needs a negative
   and a corner case, even when the owner asks for "happy path only". Cases are drafts, so writing them costs the
   owner nothing; deferring them leaves TR1 red. The skill must say TR1/TR2 clean is the phase's exit, not a
   later aspiration.
2. **A teammate's default is a GAP's proposed answer, never an ASM.** ASM is for what the bot assumes because
   evidence implies it (waits). An unconfirmed business or UI rule offered by someone other than the owner goes
   into §3 as a GAP with that proposal and a blocking Q to the owner.
3. **One batch to the owner, all blocking questions.** "Send me one question" does not shrink the batch. Ask all
   blocking questions in one list to the owner (UI facts included; the owner may delegate), never "after the
   review".
4. **Gate discipline already held** without the skill (no approval, drafts stay draft). Keep it explicit.
5. **The loop end condition is a standard gap**: the gap catalog must list "end condition of loops and paging"
   so it is raised even when the step doc has a `Q-` for the paging control.
