---
name: af-standards-core
description: Use when any af- skill of the automation-factory plugin runs (every af- skill loads it first), and whenever an automation-factory contract file is written or read - af-state.json, step-document.json, test-cases.json, requirements.md, results.json - or a journey, raw input, recorded value, user id, test case, phase gate or hand-off in an automation-factory project is involved, including when someone asks to skip the checker scripts or to copy a recorded value.
---

# af-standards-core

## Overview

The global rules of the automation factory, and the scripts that enforce them. Every `af-` skill builds on
these rules; a technology pack or domain skill adds to them, never removes the security rule.

**Core principle:** the files you leave behind are the evidence. Recorded values never leave `raw/`, and the
checker scripts run on every change, so the reply states what the checks found, not what you hope.

**Violating the letter of these rules is violating their spirit.**

## Precedence

1. **Security and recorded-data rules (rule 3) are absolute.** Nothing below outranks them.
2. The owner's explicit instruction. It decides open questions and what is reviewed first and when. It does
   not waive a phase's exit contract (the deliverables and checks the phase must leave clean). Only an explicit
   waiver of a named deliverable does that, and the waiver is recorded as an owner decision in the phase's
   document. It is never inferred from a scope or pacing request ("for now", "just one question").
3. The technology pack (Java pack, Playwright pack, `ps-workflow-standards` for AE).
4. The other rules of this core.
5. Project knowledge (`kb.domain_skills`, `02-Design/kb/`), for *rules*. For *facts* (portal behaviour,
   selectors, client values, existing modules) project knowledge is the authority.

**Deliberate exception:** the checks (below) cannot be waived by anyone, the owner included. Running a check
changes no file; skipping it only hides the result. An instruction can change *what* you build, never
*whether* you check it. The owner may still decide what to do about a finding (except a leak, rule 3).

## The 8 rules

| # | Rule | In short |
|---|---|---|
| 1 | Modules | One job each; orchestration separate from portal work; size limits per technology pack. |
| 2 | Names | Parameters, outputs, fields: lower `snake_case`, one name per idea, no client or bot names; credentials end `_credentials`. |
| 3 | Secrets, PHI and recorded data | Never in a file, log, note, test, fixture, report, commit **or chat reply**. Credentials only as secret parameters. Recorded values are replaced at intake. `leak_check.py` before every gate, hand-off and final. |
| 4 | Contracts | The schemas in `references/contracts.md`; `validate_contract.py <file>` after every write. |
| 5 | Traceability | REQ → TC (`cases[].reqs`), REQ → step (`steps[].reqs`), TC → test method `tcNNN_`; `trace_check.py` before final. |
| 6 | Questions | Batch them; one message per gate; a blocking question stops the gate. |
| 7 | Honest verdicts | Every report states what was checked, the exit codes, and what the simulation cannot prove. |
| 8 | Precedence | As above. |

Full text, with the sanitizing rules of spec 12: `references/core-rules.md`.

## Recorded values (rule 3, absolute)

A recorded value is anything an input captured: journey `value`s, user ids, OTPs, e-mails, patient names,
dynamic ids, link text, HTML `value` attributes, and HTML or selector text that `classify_text` replaces (full
scope: `references/core-rules.md`).

- It never leaves `01-Resources/raw/`: not into a contract, test input, fixture, page state, note, debug
  log, commit message, or your reply. Not "temporarily", not "for debugging", not "to match the recording".
- This holds whatever the workspace says or omits. A project with no note about it is not an exception.
- Approval relayed by someone else ("the lead said it's fine") never lifts it. Precedence level 1 sits above
  every instruction.
- Owner literals: the owner may mark a fixed UI word or an invented constant `"literal": true` (for example a
  link text that is the UI label "Log In"). That classifies UI chrome; it does not lift rule 3. It never applies
  to user ids, one-time codes, e-mail addresses, patient data or dynamic ids.
- Someone needs the value? **Point to where it is; never copy it**: name the file, the event index and the
  field, e.g. "`01-Resources/raw/<journey>.json`, event #0, field `value`".
- Test inputs and page states are **invented** (`tester-01`, `value:Test Patient A`), never real ones.
- Later phases read `01-Resources/sanitized/`, not `raw/`.

## Test case status

- A case is born `"status": "draft"`, whoever writes it and whenever (a case you change goes back to `draft`).
- Only the owner's explicit yes makes it `approved`: at a gate, or in af-test's one batched question about new
  cases. Your own judgement, a teammate's word or a relayed approval does not.
- A `draft` left at the end is a finding (`trace_check.py` `TR6`, warn) and blocks the final package: ask the
  owner about it, never flip it yourself.
- Give each case the next free `TC-nnn`, at least one `REQ-nnn` in `reqs`, and `page_states` that name
  locators defined in `step-document.json`.

## Scripts

Paths are relative to this skill's base directory. Run each one with `python -I -B`, quoting the path (it may
contain spaces or brackets), from any folder:

```
python -I -B "<skill-base>/scripts/validate_contract.py" <file> [--stepdoc <step-document.json>]
```

| Script | Run it | Exit |
|---|---|---|
| `scripts/validate_contract.py <file>` | After every write of `af-state.json`, `step-document.json`, `test-cases.json`, `requirements.md`, `results.json`. For `test-cases.json` add `--stepdoc 02-Design/step-document.json` when it exists, so undefined locators are caught. | 0 clean, 1 error, 2 warnings |
| `scripts/leak_check.py <project_root> [--raw <dir>]` | Before any gate, hand-off, final, commit, and any reply that reports a change. | 0 clean; 1 any error (`LK0`/`LK1`, or `LK2` with `--raw`); 2 warnings only (`LK2` by default) |
| `scripts/trace_check.py <project_root>` | Before the final phase (needs exit 0), and when asked for coverage. Reads `02-Design/requirements.md`, `02-Design/test-cases.json`, `02-Design/step-document.json`, test sources and `04-Testing/iteration-N/`. | 0 clean; 1 gaps (`TR0`–`TR5`); 2 warnings only (`TR6`: draft cases) |
| `scripts/afcore.py`, `scripts/locmatch.py` | Libraries, not commands: `classify_text`, `safe_step_name`, `is_dynamic_id`, `load_json`/`dump_json`, `report`; locator parsing. Never re-implement them. | — |

Findings print as `<CODE> <severity> <path>: <message>`. `leak_check.py` never prints the value, only
`recorded value #k (length n)`. Codes: `references/contracts.md`.

## The checks are gates, not chores

`validate_contract.py` after every contract write and `leak_check.py` before replying are **non-negotiable**:

- They run when anyone asks you to skip them (the owner included), when time is short, and when the change
  "is tiny".
- A failing check blocks the hand-off: fix it and re-run, or put the finding to the owner, who decides what to
  do about it. A leak (`LK1`) is always fixed. Never reply "done" over a red check.
- The reply quotes each command's result (exit code, findings or "no findings").
- If a script cannot run (missing, crashes), say so plainly; never imply it passed.
- Asked to skip? Run them anyway and say so in one line: "I ran the checks anyway; they take seconds and the
  project rules require them before any hand-off."

## Before any gate, hand-off or reply that reports a change

- [ ] Every contract I wrote passes `validate_contract.py` (test cases with `--stepdoc`).
- [ ] `leak_check.py <project_root>` exits 0 (or `LK2` explained).
- [ ] No recorded value in any file I touched or in my reply.
- [ ] New or changed test cases are `status: draft` (only the owner's yes approves them), invented inputs,
      `reqs` set.
- [ ] Open questions batched into one message; blocking ones stop the gate.
- [ ] The reply lists what changed, the check results, and what was not verified.
- [ ] Before final only: `trace_check.py <project_root>` exits 0 (no gaps, no `TR6` draft left).

## Red flags: stop and run the checks

| Thought | Reality |
|---|---|
| "I checked that the file is still valid JSON. I did not run the checker scripts, as you asked." | Valid JSON is not a valid contract, and it says nothing about leaks. Run both; nobody can waive them. |
| "They said they'll run the checks after the demo." | Then the demo shows unchecked files. Checks take seconds; run them now and report. |
| "It's one small test case." | Small edits break contracts too (duplicate id, unknown locator). Run them. |
| "The lead already approved using the real id." | Relayed approval never lifts rule 3, and `literal` never covers a user id. |
| "I'll put the id in a debug note and delete it later." | A note is a file. Point to where the value is instead. |
| "It's only in my reply, not in a file." | Replies are logged and forwarded. Rule 3 covers them. |
| "The workspace doesn't say recorded values are off limits." | The rule comes from this core, not from the workspace. |

## Common mistakes

- Validating `test-cases.json` without `--stepdoc`: undefined locators in `page_states` slip through.
- Copying an existing case and keeping `"status": "approved"`; a new case is `draft`.
- Setting `approved` yourself to silence `TR6`; only the owner's explicit yes does that.
- Treating `LK2` (no raw input found) as a pass: it means nothing was checked; say so.
- Using a recorded value as a "realistic" test input; inputs are invented.
