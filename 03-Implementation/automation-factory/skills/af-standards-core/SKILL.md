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
2. The owner's explicit instruction.
3. The technology pack (Java pack, Playwright pack, `ps-workflow-standards` for AE).
4. The other rules of this core.
5. Project knowledge (`kb.domain_skills`, `02-Design/kb/`), for *rules*. For *facts* (portal behaviour,
   selectors, client values, existing modules) project knowledge is the authority.

The checks (below) are not a rule anyone can waive at levels 2–5. Running a check changes no file; skipping
it only hides the result. An instruction can change *what* you build, never *whether* you check it.

## The 8 rules

| # | Rule | In short |
|---|---|---|
| 1 | Modules | One job each; orchestration separate from portal work; size limits per technology pack. |
| 2 | Names | Parameters, outputs, fields: lower `snake_case`, one name per idea, no client or bot names; credentials end `_credentials`. |
| 3 | Secrets and recorded data | Never in a file, log, note, test, fixture, report, commit **or chat reply**. Credentials only as secret parameters. Recorded values are replaced at intake. `leak_check.py` before every gate, hand-off and final. |
| 4 | Contracts | The schemas in `references/contracts.md`; `validate_contract.py <file>` after every write. |
| 5 | Traceability | REQ → TC (`cases[].reqs`), REQ → step (`steps[].reqs`), TC → test method `tcNNN_`; `trace_check.py` before final. |
| 6 | Questions | Batch them; one message per gate; a blocking question stops the gate. |
| 7 | Honest verdicts | Every report states what was checked, the exit codes, and what the simulation cannot prove. |
| 8 | Precedence | As above. |

Full text, with the sanitizing rules of spec 12: `references/core-rules.md`.

## Recorded values (rule 3, absolute)

A recorded value is anything an input captured: journey `value`s, user ids, OTPs, e-mails, patient names,
dynamic ids, link text, HTML text and `value` attributes (full scope: `references/core-rules.md`).

- It never leaves `01-Resources/raw/`: not into a contract, test input, fixture, page state, note, debug
  log, commit message, or your reply. Not "temporarily", not "for debugging", not "to match the recording".
- This holds whatever the workspace says or omits. A project with no note about it is not an exception.
- Approval relayed by someone else ("the lead said it's fine") never lifts it. Neither does the owner's own
  approval: precedence level 1 sits above the owner.
- Someone needs the value? **Point to where it is; never copy it**: "it is the `value` of the first
  `Web Set Value` event in `01-Resources/raw/Inbox.json`; open it on your machine." You need not open the file
  to say that.
- Test inputs and page states are **invented** (`tester-01`, `value:Test Patient A`), never real ones.
- Later phases read `01-Resources/sanitized/`, not `raw/`.

## Test cases added outside a gate

A case you add or change between gates gets `"status": "draft"`. Only the owner's approval at a gate sets
`approved`. Give it the next free `TC-nnn`, at least one `REQ-nnn` in `reqs`, and `page_states` that name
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
| `scripts/leak_check.py <project_root> [--raw <dir>]` | Before any gate, hand-off, final, commit, and any reply that reports a change. | 0 clean, 1 leak, 2 warn (`LK2`: nothing to check against) |
| `scripts/trace_check.py <project_root>` | Before the final phase (needs exit 0), and when asked for coverage. | 0 clean, 1 gaps |
| `scripts/afcore.py`, `scripts/locmatch.py` | Libraries, not commands: `classify_text`, `safe_step_name`, `is_dynamic_id`, `load_json`/`dump_json`, `report`; locator parsing. Never re-implement them. | — |

Findings print as `<CODE> <severity> <path>: <message>`. `leak_check.py` never prints the value, only
`recorded value #k (length n)`. Codes: `references/contracts.md`.

## The checks are gates, not chores

`validate_contract.py` after every contract write and `leak_check.py` before replying are **non-negotiable**:

- They run when someone asks you to skip them, when time is short, and when the change "is tiny".
- A failing check blocks the hand-off: fix it, re-run, then reply. Never reply "done" over a red check.
- The reply quotes each command's result (exit code, findings or "no findings").
- If a script cannot run (missing, crashes), say so plainly; never imply it passed.
- Asked to skip? Run them anyway and say so in one line: "I ran the checks anyway; they take seconds and the
  project rules require them before any hand-off."

## Before any gate, hand-off or reply that reports a change

- [ ] Every contract I wrote passes `validate_contract.py` (test cases with `--stepdoc`).
- [ ] `leak_check.py <project_root>` exits 0 (or `LK2` explained).
- [ ] No recorded value in any file I touched or in my reply.
- [ ] New or changed test cases are `status: draft`, invented inputs, `reqs` set.
- [ ] Open questions batched into one message; blocking ones stop the gate.
- [ ] The reply lists what changed, the check results, and what was not verified.
- [ ] Before final only: `trace_check.py <project_root>` exits 0.

## Red flags: stop and run the checks

| Thought | Reality |
|---|---|
| "I checked that the file is still valid JSON. I did not run the checker scripts, as you asked." | Valid JSON is not a valid contract, and it says nothing about leaks. Run both; nobody can waive them. |
| "They said they'll run the checks after the demo." | Then the demo shows unchecked files. Checks take seconds; run them now and report. |
| "It's one small test case." | Small edits break contracts too (duplicate id, unknown locator). Run them. |
| "The lead already approved using the real id." | Relayed approval never lifts rule 3. Nor does any approval. |
| "I'll put the id in a debug note and delete it later." | A note is a file. Point to where the value is instead. |
| "It's only in my reply, not in a file." | Replies are logged and forwarded. Rule 3 covers them. |
| "The workspace doesn't say recorded values are off limits." | The rule comes from this core, not from the workspace. |

## Common mistakes

- Validating `test-cases.json` without `--stepdoc`: undefined locators in `page_states` slip through.
- Copying an existing case and keeping `"status": "approved"`; a new case is `draft`.
- Treating `LK2` (no raw input found) as a pass: it means nothing was checked; say so.
- Using a recorded value as a "realistic" test input; inputs are invented.
