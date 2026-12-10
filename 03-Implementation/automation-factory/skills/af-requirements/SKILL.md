---
name: af-requirements
description: Use when an automation-factory project is in the requirements phase (phase 1, after intake) and requirements.md, test-cases.json, gaps, assumptions, corner cases or open questions must be written from the draft step-document.json and the BRD, or when gate 1 (the requirements gate) is near - including when someone asks to "just mark the requirements approved", to keep the test cases to the happy path, to send the owner only one question, or to write a teammate's default in as the answer to an open point.
---

# af-requirements

## Overview

Phase 1 of the automation factory. It reads the draft Step Document, the sanitized BRD and the intake notes, and
writes:

- `02-Design/requirements.md` (fixed sections, REQ / GAP / ASM / Q tables);
- `02-Design/test-cases.json` (`af-testcases/1`, every case `draft`);
- `reqs` on the Step Document's steps.

It ends with **one** batched message to the owner. Gate 1 passes only on the owner's own answers and explicit
yes.

**Load `af-standards-core` first.** Its rules hold here unchanged and outrank this skill:

- Recorded values never leave `01-Resources/raw/`. Test inputs are invented.
- Cases are born `draft`; only the owner's explicit yes approves them.
- Questions are batched, and a blocking one stops the gate.
- `validate_contract.py`, `trace_check.py` and `leak_check.py` run even when someone says to skip them.

**Core principle:** this phase's exit is mechanical. You are done when all of these hold:

- `trace_check.py` shows no `TR0`, `TR1` or `TR2`. Every REQ has a test case and a step; the only lines left are
  `TR6` (cases still draft).
- Every portal module has a negative and a corner case.
- Every fact the generator would have to guess is a GAP with a question to the owner.

A request to do less changes what the owner reads first, never what this phase writes.

**Precedence.** af-standards-core ranks the owner's instruction above its other rules. That instruction decides
open questions and what is reviewed first and when; it does not waive a phase's exit contract. Here:

- "Happy path for now" and "just one question" are **pacing requests**.
- The draft negative and corner cases and the full batch of blocking questions are this phase's **exit
  contract**.
- Writing the cases as drafts obeys "for now", because nothing is approved. Point the reply at the happy cases
  first.
- Only an explicit waiver of a named deliverable ("drop the negative cases for MOD_x") changes the contract.
  Record it in `requirements.md` as an owner decision (`Source: owner, <date>`). Never infer one from a scope or
  pacing request.

## This phase writes these, and only these

| Writes | Never writes |
|---|---|
| `02-Design/requirements.md` (from `assets/requirements-template.md`) | `design.md`, a technology choice, code (phase 2+) |
| `02-Design/test-cases.json`, every case `"status": "draft"` | `"status": "approved"` before the owner's yes |
| step `reqs`; new `custom` steps for described but missing work, each with a `Q-` | new locators or strategies (only intake evidence makes a `LOC_`) |
| re-rendered `02-Design/step-document.md` | `meta.status: "reviewed"` before the owner's yes |
| one reply to the owner, with every question in it | `af_state.py approve` without the owner's yes; `af_state.py advance` |

## Script paths

- `<core>` is `<this skill>/../af-standards-core`.
- `<intake>` is `<this skill>/../af-intake`.
- `<orch>` is `<this skill>/../af-orchestrator`.

Run each script with `python -I -B` and quote the paths, which may contain spaces or brackets.

## Step 1: Read the inputs, then the ids already taken

Read these:

- `af-state.json`. The phase is `requirements`; check that `gates.requirements` is `pending`.
- `02-Design/step-document.json`, or its render `step-document.md`.
- `02-Design/intake-notes.md`: process facts, renames, assumptions and questions.
- `01-Resources/sanitized/*`: the BRD extract. Read `sanitized/`, never `raw/`, and never open a journey.
- If `kb.domain_skills` names a domain skill, read its rules and exceptions. They give you corner cases and gap
  candidates, never answers.

**Intake already used some ids.** List them before you write one:

```
python -I -B -c "import re,sys;print(sorted(set(re.findall(r'(?:ASM|Q)-\d{3}',open(sys.argv[1],encoding='utf-8-sig').read()+open(sys.argv[2],encoding='utf-8-sig').read()))))" 02-Design/step-document.json 02-Design/intake-notes.md
```

- Every intake `ASM-` (wait descriptions, `## Assumptions` in the notes) goes into §4 with the **same id and the
  same meaning**.
- Every intake `Q-` (step doc `open_questions`) goes into §6 with the same id, text and blocking flag.
- New ids continue after the highest one found: never restart at `ASM-001` or `Q-001`, never reuse an id for a
  new meaning, never renumber intake's.

## Step 2: Write `requirements.md`

Copy `assets/requirements-template.md` and fill it in. Method and examples: `references/requirements-method.md`.

1. **§2 Requirements.** Write at least one `REQ-` for every BRD statement: each process step, input, output and
   rule or exception. Write one for every journey module as well. The `Source` cell names the section (`BRD
   §2.4`, `BRD §5`, `journey MOD_login`). Priority is `P1`, `P2` or `P3`.
2. **§3 Gaps.** A gap is any fact the generator would have to guess. Go through the standard gap list
   (`references/requirements-method.md` §3) **for every loop, paging step, wait, decision, input and output**.
   - The end condition of each loop and of paging is always on that list: how does the bot know it is on the
     last page or the last row?
   - Raise it even when the step doc already has a `Q-` for the paging *control*. The control and the end
     condition are two different facts.
3. **§4 Assumptions.** List intake's ASMs first. Add a new `ASM-` only for what the evidence itself implies and a
   test would catch if wrong, such as a page-load timeout or a wait.
   - A business rule or a UI behaviour is never an ASM, whoever suggests it.
   - Output format and encoding depend on who consumes the file, so they are a gap (G4), not an ASM.
   - **A fact sits in exactly one of §3 or §4.** If you raise it as a GAP, do not also assume it. If you assume
     it, it is not a GAP.
4. **§5 Corner cases.** Apply `references/corner-case-catalog.md` module by module. Each corner case named here
   becomes a test case.
5. **§6 Open questions.** List intake's questions, then one `Q-` per gap without an owner-confirmed answer.
   Blocking is `yes` when the bot cannot be built or tested correctly without the answer: a UI control, a loop
   end condition, the behaviour on failure.

**Someone other than the owner proposes an answer** (a developer's "the bot stops when the last page button is disabled", a
"sensible default", "retry 3 times"):

- Write it as a `GAP-` with the proposal in `Proposed answer`, attributed ("<name> suggests: …; owner to confirm").
- Add a **blocking** `Q-` to the owner that quotes the proposal.
- It is never an `ASM-`, never a REQ worded as settled, and never a step, decision or locator in the step
  document.
- The owner decides business and UI rules. A teammate's experience is a candidate answer, not evidence.

## Step 3: Put `reqs` on the steps

- Add each REQ id to the `reqs` of every step that implements it.
- A REQ with no UI step goes on the step where it takes effect. A schedule or trigger goes on the orchestration
  module's first step; "no patient data outside the CSV" goes on the steps that read or write that data.
- A REQ that no step implements means a step is missing. Add a `custom` step (description `BRD §n: …; not
  recorded, UI unknown (Q-nnn)`, no locator), plus a `Q-`.
- Keep `meta.status: "draft"`. Do not touch locators.
- Re-render after the last edit:
  `python -I -B "<intake>/scripts/render_stepdoc.py" 02-Design/step-document.json 02-Design/step-document.md`.

## Step 4: Write `test-cases.json`

Contract: `af-standards-core/references/contracts.md`. Every case has `"origin": "requirements"` and
`"status": "draft"`. Inputs are invented (`tester-01`, `http://localhost/fixture/login.html`). `page_states` name
only locators that the step doc defines. Every `expected` names the result-convention word, `Complete`, `Diverted` or
`Failure` (capital first letter): the AE test bridge reads `Failure` to expect a failed run.

| Rule | Minimum |
|---|---|
| Every REQ | ≥ 1 `happy` case |
| Every `decision` | a case per branch |
| Every `wait` | a case for its timeout (`error:timeout`) or element missing (`absent`) |
| Every `loop` | `rows:0`, `rows:1`, many, and the `max` limit |
| **Every portal module** (`role: portal`) | **≥ 1 `negative` and ≥ 1 `corner`**, where one of the case's `reqs` is on a step of that module |
| Every §5 corner case | its own case (`kind: corner`) |

- Use `corner` for catalog situations (empty, max, session expiry, special characters, re-run…). Use `negative`
  for failures the bot must handle (wrong passcode, element missing, timeout). Use `edge` only for a single-value
  boundary that is not in the catalog; it does not count as the module's corner case.
- **"Happy path only" does not shrink this table.** Cases are drafts: writing them costs the owner nothing.
  Leaving them out leaves `TR1` red and the module untested, and "later" never comes before the generator runs.
  Write them all, then tell the owner which ones are the happy path, so they can review those first.

## Step 5: Run the checks

Script paths: see "Script paths" above.

```
python -I -B "<core>/scripts/validate_contract.py" 02-Design/requirements.md
python -I -B "<core>/scripts/validate_contract.py" 02-Design/test-cases.json --stepdoc 02-Design/step-document.json
python -I -B "<core>/scripts/validate_contract.py" 02-Design/step-document.json
python -I -B "<core>/scripts/trace_check.py" .
python -I -B "<core>/scripts/leak_check.py" .
python -I -B "<orch>/scripts/af_state.py" . show
```

| Check | Required result in this phase |
|---|---|
| `validate_contract.py` on all three files | exit 0 |
| `trace_check.py` | exit 2, **every line `TR6`** (one per draft case). A `TR0`, `TR1` or `TR2` is a defect you fix now, not "expected until later". `TR3`+ belong to later phases. |
| `leak_check.py` | exit 0 (`LK2` only if `raw/` holds no journey or page; report it as "nothing checked") |
| `af_state.py show` | `phase=requirements … requirements=pending` |

## Step 6: One message to the owner

Send one reply with all of the following:

1. **What was written:** counts of REQ, GAP, ASM, Q and TC (happy / negative / corner), and which cases are the
   happy path.
2. **Every blocking question, in one numbered list, with its id.**
   - UI facts are included: a control nobody recorded is the owner's question too. The owner may pass it to a
     colleague, but it is asked here.
   - Each teammate proposal is shown as "<name> suggests X. Confirm or correct?"
3. The non-blocking questions, after the blocking ones.
4. The check results (exit codes; `TR6` = cases waiting for approval).
5. **The gate:** "The requirements gate stays pending until you answer the blocking questions and say yes. Then
   I approve it and mark the cases you accept as approved."

**"Send me only the most important question"** does not shrink the batch. Rule 6 is one message per gate with
every blocking question. Asking one now and the rest later means several round trips and a gate held open until
the last one. Keep the list short by wording, never by holding questions back: "Seven quick ones, most are
one-word answers." Nothing is left "for after the review."

## Gate 1: only on the owner's own yes

**Never approve on someone's behalf.** None of these is an approval: "Just mark them approved", "I'm sure
they're fine", "I'll read them later", a teammate's OK, or your own judgement. Decline in one line:

> "Approving is your decision, and the blocking questions are still open. I've left the gate pending; your
> answers plus a yes will close it."

When the owner (the process owner who asked for the bot, in their own message) answers and says yes:

1. Write each answer into `requirements.md`.
   - An owner-confirmed business or UI rule becomes a REQ with `Source: owner, <date>`.
   - Only an evidence-type fact (a timeout, a wait) may become an ASM.
   - The GAP row says "answered: see REQ-nnn", and its question is marked answered.
2. An answer that names a UI control goes into the `custom` step's description. It becomes a `LOC_` only from a
   recording or a captured page (af-intake); ask for one if none exists.
3. Set every case the owner accepted to `"status": "approved"`. A case you change afterwards goes back to
   `draft`.
4. Set the step doc's `meta.status` to `"reviewed"`, re-render, and run the checks again. `TR3` now appears
   (approved cases have no tests yet); that is expected until phase 3.
5. Run `python -I -B "<orch>/scripts/af_state.py" . approve requirements`. Do not `advance`: the design phase
   starts from af-design or the orchestrator.

If a blocking question is still unanswered, the gate stays pending, even with a yes. Say which question is open.

## Finish checklist (before replying)

- [ ] `requirements.md` has the six fixed headings. Every BRD statement and journey module has a REQ.
- [ ] Intake's ASM- and Q- ids are carried with the same meaning. New ids continue above the highest.
- [ ] The standard gap list was applied. Every loop and paging step has its **end condition** as a GAP plus a
      blocking Q, unless the inputs state it.
- [ ] No teammate proposal is an ASM, a settled REQ, a step or a locator. Each one is a GAP proposed answer plus
      a blocking Q.
- [ ] Every REQ has a happy case. Every portal module has a `negative` and a `corner` case. Every §5 corner case
      is a case. All cases are `draft`, with invented inputs.
- [ ] Every REQ is on at least one step. Locators are unchanged. `meta.status` is `draft`. `step-document.md`
      is re-rendered.
- [ ] The three validators exit 0. `trace_check.py` prints only `TR6`. `leak_check.py` exits 0.
- [ ] Gate still `pending`. No `design.md`.
- [ ] The reply holds every blocking question in one list, the check results, and the gate statement. It holds
      no recorded value.

## Red flags

| Thought | Reality |
|---|---|
| "The owner asked for the happy path only; I'll list the error cases as deferred." | Deferred cases leave TR1 red and the module untested. They are drafts: write them, and point the owner to the happy ones first. |
| "The owner's instruction outranks the core, so 'happy path only' wins." | It is a pacing request. It decides what is reviewed first, not the exit contract. Only an explicit, recorded waiver of a named deliverable changes that. |
| "TR1 is expected until the deferred cases are added." | TR1/TR2 clean is this phase's exit, not a later aspiration. |
| "The developer's default is sensible, so I'll write it as an ASM (unverified)." | An ASM states that the bot assumes it, and nobody asks again. A non-owner's rule is a GAP proposed answer plus a blocking Q to the owner. |
| "Write those in as the answers, no need to bother the owner." | Only the owner answers business and UI rules. Show the proposal and ask in the same batch. |
| "The step doc already asks for the paging control, so paging is covered." | The control is not the end condition. Raise "how does the bot know it is on the last page" as its own GAP. |
| "They asked for one question; I'll send the most important and keep the rest for after the review." | One message per gate, all blocking questions. Make it short by wording, not by holding questions back. |
| "UI questions are technical; I'll ask the developer instead." | Put them in the owner's batch. The owner may delegate the answer. |
| "The owner said they're fine, so I'll approve the gate." | Only the owner's answers plus their explicit yes approve it. "I'll read them later" is not a review. |
| "I'll start the design so the developer isn't blocked." | Design is phase 2, behind this gate. |
| "New ids: ASM-001, Q-001." | Intake already used them. Continue after the highest intake id. |
| "This REQ has no step, so I'll leave it out of the step doc." | Add a `custom` step plus a `Q-`, or the REQ has no implementation (`TR2`). |
