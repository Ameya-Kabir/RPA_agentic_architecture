# Requirements method

How to turn the draft Step Document, the sanitized BRD and the intake notes into `requirements.md`,
`test-cases.json` and step `reqs`. SKILL.md has the order of work and the gate. This file has the detail.

## 1. Inputs and the ids already taken

| Input | What you take from it |
|---|---|
| `02-Design/step-document.json` | modules (and their `role`), steps (`loop`, `wait`, `decision`, `custom`), parameters, outputs, `open_questions`, the `ASM-` ids in wait descriptions |
| `02-Design/intake-notes.md` | `## Process facts` (each BRD fact and where it went), `## Assumptions`, the open-questions table, renames |
| `01-Resources/sanitized/*` | the BRD text: process steps, inputs, outputs, rules and exceptions, anything "to be agreed" |
| `kb.domain_skills` (af-state) | known portal behaviour, typical exceptions: candidates for gaps and corner cases |

- Never read `01-Resources/raw/`. Never open a journey or a page: the step doc and the notes already say what
  they hold.
- **Carry intake's ids.** Copy each intake `ASM-` into §4 with its id and meaning. Reason: `intake,
  <step id>`. Copy each intake `Q-` into §6 with its id, text and blocking flag.
- Then number new ids from the highest one you found: intake used `ASM-001`…`ASM-005`, so yours start at
  `ASM-006`. Ids are never reused or renumbered. The wait descriptions in the step doc keep their ids.

## 2. Requirements (§2)

**Sources, every one of them:**

- each numbered BRD process step;
- each input and output the BRD lists, where it adds a rule (a limit, a format, a destination);
- each rule or exception (empty list, failure, data handling);
- each journey module whose job the BRD does not state;
- each non-functional statement (privacy, schedule, run time).

**Writing a row:**

- One testable behaviour per row, in plain words: "If the list is empty after filtering, the bot writes no file
  and reports 0." Not "Handle empty lists."
- `Source`: where it comes from, with the section number: `BRD §2.4`, `BRD §5`, `journey MOD_login`,
  `owner, <date>`. A row can cite more than one.
- Priority:
  - `P1`: the bot fails its job, writes wrong data, or breaks a security or data rule.
  - `P2`: degraded but recoverable (a limit, a report, a retry).
  - `P3`: convenience or rare.
- Never state an unconfirmed rule as a requirement. "Stops when Next is disabled" is a gap until the owner says
  so (section 4).

**Coverage check:** go back through the BRD section by section. Every numbered step and every rule should appear
in some `Source` cell.

## 3. Gaps (§3): the standard gap list

A gap is a fact the generator would otherwise have to guess. Walk this list **for every module**, and for every
`loop`, paging step, `wait`, `decision`, input and output in it. An item becomes a GAP unless the BRD, the owner
or the step doc already states the answer.

| # | Standard gap | Ask | Usually blocking |
|---|---|---|---|
| G1 | **End condition of every loop and of paging**: how the bot knows it is on the last page or the last row | "How does the bot know it is on the last page: a disabled Next control, a page counter, fewer rows than the page size, something else?" | yes |
| G2 | Not-found behaviour: an element, record or file that is missing | "If <x> is not there, should the bot skip the item, stop, or report it?" | yes |
| G3 | Retries: which failures, how many, how long between | "On <failure>, retry how many times, and how far apart?" | yes, when the BRD says "stop" or is silent |
| G4 | Output destination, file name pattern, format, encoding, overwrite | "Which file name pattern (date format)? Overwrite or keep a file that already exists?" | yes for name and destination |
| G5 | Schedule details: days, time zone, holidays, a run still going at the next start | "Working days by which calendar? Which time zone?" | no (P2) |
| G6 | Credentials and secrets: where they come from, who rotates them, a locked account | "Which vault entry? What if the account is locked?" | yes if the source is unknown |
| G7 | Limits: what happens when the per-run maximum is reached | "At the limit, stop silently or report that items were left?" | no |
| G8 | Partial failure: one item fails among many | "If one item fails, continue with the others or stop the run?" | yes |
| G9 | Failure notification: who is told, how, with what (no PHI) | "How is the team told: mail, queue, ticket?" | yes if the BRD says "to be agreed" |
| G10 | Re-run and duplicates: the same day, or an item seen twice (paging while the list changes) | "If the bot runs twice in a day, append, overwrite or skip?" | no |
| G11 | Data handling: what may be logged, kept, or put in a screenshot | "May the logs hold order ids? Screenshots on failure?" | yes if PHI is involved |
| G12 | Unrecorded UI: a `custom` step with no locator | intake's `Q-` usually covers the control; keep it, and add G1 or G2 for its behaviour | yes |

- Fill `Proposed answer` with your best candidate, or with a teammate's proposal, attributed. Every proposed
  answer is a candidate, not a decision, and each one gets a `Q-` in §6.
- **G1 is never "covered" by a question about the control.** "Which control moves to the next page?" and "How
  does the bot know there is no next page?" are two questions. Ask both.

## 4. GAP, ASM or REQ?

| The fact is… | It goes to |
|---|---|
| stated by the BRD or by the owner in their own words | REQ (`Source` names it) |
| implied by the evidence itself, cheap to be wrong about and caught by a test: a page-load timeout, a wait | ASM (`Reason` names the evidence) |
| a business or UI rule nobody with authority has stated | GAP plus `Q-` |
| proposed by a teammate, a domain note, experience, or "every grid works like that" | GAP, with the proposal attributed in `Proposed answer`, plus a **blocking** `Q-` quoting it |
| answered later by the owner | a business or UI rule becomes a REQ with `Source: owner, <date>` (only an evidence-type fact may be an ASM); the GAP row says "answered: see REQ-nnn" |

**A fact sits in exactly one of §3 or §4.** If you raise it as a GAP, do not also assume it. If you assume it,
it is not a GAP. Output format and encoding depend on who consumes the file, so they are a G4 gap, never an ASM.

An ASM is something the bot assumes and nobody asks about again. That is why a non-owner's rule may never be
one, however sensible: the owner never sees it as a question. "ASM-0nn: paging stops when the next-page button is disabled
(proposed by the developer, unverified)" is the failure this table prevents.

## 5. Corner cases (§5)

Apply `corner-case-catalog.md` module by module. In §5, name each corner case in one phrase, grouped by module.
Each one becomes a case with `kind: corner`, or `negative` when it is a failure the bot must handle.

## 6. Open questions (§6)

`| ID | Question | Blocking |`. Keep exactly these three columns, with `Blocking` `yes` or `no`.

- Intake's questions come first, with their ids, unchanged.
- One question per open gap, worded so a one-word or one-line answer is possible. Where there is a proposal,
  quote it: "<name> suggests the bot stops when the next-page button is disabled. Is that right?"
- **Blocking** means the bot cannot be built or tested correctly without the answer: a UI control, a loop end
  condition, the behaviour on failure, an output name the bot must write. Do not downgrade a question to make
  the batch look shorter.

## 7. Step `reqs`

- Every REQ goes on at least one step (`trace_check` `TR2`). Put it on the steps that implement it, in the
  module whose job it is.
- Cross-cutting REQs (schedule, privacy) go on the orchestration module's first step, or on the steps that
  handle the data.
- A REQ with no step means a step is missing. Add a `custom` step with a `Q-`. Never add a locator.
- A case counts for a module when one of its `reqs` is on a step of that module. So put REQs on the steps of
  the module they describe; do not put one REQ on every step.

## 8. Test cases

Shape (contract: `af-standards-core/references/contracts.md`):

```json
{"id": "TC-007", "title": "Empty list after filtering writes no file", "reqs": ["REQ-010"],
 "kind": "corner", "priority": "P1", "origin": "requirements",
 "inputs": {"portal_url": "http://localhost/fixture/login.html", "max_items_per_run": 200},
 "page_states": {"LOC_list_row": "rows:0"},
 "expected": "Diverted: no file written; count reported 0", "status": "draft"}
```

**From step actions to cases:**

| Step | Cases |
|---|---|
| every REQ | a `happy` case |
| `wait` | `negative`: `"<LOC>": "error:timeout"` (or `absent`); expected: the run stops with a failure, or the agreed retry |
| `loop` over rows | `corner`: `rows:0`, `rows:1`, a full page, the `max`; for paging, exactly one full page and one page plus one |
| `decision` | one case per branch |
| `get_value` | `corner`: a value with special characters (`"value:Doe-Ávila, Kim \"KJ\""`, invented) |
| `custom` (unrecorded UI) | `negative`: the step's effect is missing (`rows:<n>` unchanged, or `error:timeout` on the next wait) |
| sign-in with a passcode | `negative`: passcode rejected; `corner`: session expired mid-run (`error:session_expired`) |

- `page_states` keys must be locators the step doc defines. Validate with `--stepdoc`.
- Inputs are invented. Never reuse a recorded value; you have not seen them, so do not guess "realistic" ones
  either.
- **State the result-convention word in `expected`:** `Complete`, `Diverted` or `Failure` (capital first letter, the
  words of the design's result convention). The AE test bridge reads `expected`: a case whose text holds the word
  `Failure` is expected to end in failure, every other case in success (`Complete` and `Diverted` both end the
  workflow successfully). A failure case that does not say `Failure` is simulated as a success and reported as a fail.
- Expected results for an open gap: write the expected result as "as answered in Q-nnn" and keep the case. It
  is a draft until the owner's yes.

## 9. The owner message

```
Requirements and test cases for <Project> are written (drafts, nothing approved).

- requirements.md: <n> REQ, <n> GAP, <n> ASM (ASM-001…<k> from intake, kept), <n> questions
- test-cases.json: <n> cases (<h> happy, <n> negative, <c> corner), all draft. The happy path is TC-…; review those
  first if time is short. The others are there because every module needs its failure and odd-case behaviour
  pinned before design.

Blocking questions (the gate waits for these):
 1. Q-001 …
 2. Q-0nn <name> suggests <rule>. Is that right? (the end condition of the paging)
 …
Non-blocking: Q-006 …, Q-007 …

Checks: validate_contract 0/0/0; trace_check 2 (only TR6: <n> cases waiting for your approval); leak_check 0.
The requirements gate stays pending until you answer the blocking questions and say yes.
```

One message, all blocking questions. If the owner asked for "one question", say in one line why the batch has
them all ("one message now saves several round trips; most need a one-word answer").

## 10. After the owner's yes

1. Record each answer. An owner-confirmed business or UI rule becomes a REQ with `Source: owner, <date>`; only an
   evidence-type fact may be an ASM. The question is marked answered.
2. A case the owner accepted becomes `approved`; one the owner rejected is removed or changed and goes back to
   `draft`.
3. Set the step doc's `meta.status` to `reviewed`, re-render it, and re-run the validators, `trace_check` (`TR3`
   for approved cases is expected until phase 3) and `leak_check`.
4. Run `af_state.py . approve requirements`. The owner's yes is the only trigger. A blocking question still open
   keeps the gate pending.
