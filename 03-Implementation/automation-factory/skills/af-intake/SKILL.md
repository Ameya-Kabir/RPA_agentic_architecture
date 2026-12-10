---
name: af-intake
description: Use when an automation-factory project is in the intake phase, or new inputs arrive for one - recorder journeys (.json with an actions list), a journeys.json manifest, captured HTML pages, a BRD (.md, .docx, .pdf) or an owner-written step document - and they must be taken in, moved to 01-Resources/raw, sanitized and turned into the draft step-document.json, step-document.md and intake-notes.md. Also use when, during intake, someone asks for requirements or test cases, or to "fill in" clicks the recordings never show.
---

# af-intake

## Overview

Phase 0 of the automation factory. It turns the owner's inputs into **one** draft Step Document
(`02-Design/step-document.json`, schema `af-stepdoc/1`), its rendering (`step-document.md`) and
`intake-notes.md`. The owner then reviews them before the requirements phase starts.

**Load `af-standards-core` first.** Its rules hold here unchanged and outrank this skill:

- Recorded values never leave `01-Resources/raw/`, not even in your reply.
- Owner literals are added only by the owner. At intake you may only *propose* label-like recorded text (see
  `references/mode-journey.md`, Owner-literal candidates).
- `validate_contract.py` and `leak_check.py` run even when someone says to skip them.

**Core principle:** the scripts' output is a draft that you **complete**. You do not stop when the converter
exits 0. The draft is done when every input is in `raw/`, every module is named for its job, every BRD fact is
in the document, and every unrecorded step is still in the flow as `custom` with a `Q-`.

## Intake writes these, and only these

| Writes | Never writes (later phases) |
|---|---|
| moves inputs into `01-Resources/raw/` | `requirements.md`, `test-cases.json`, `design.md`, code |
| `01-Resources/sanitized/*` | `REQ-`, `GAP-` or `TC-` ids; step `reqs` stay `[]` |
| `02-Design/step-document.json` (`meta.status: draft`) | `af_state.py advance`: the phase stays `intake` |
| `02-Design/step-document.md` (rendered, never hand-edited) | new locators with no evidence |
| `02-Design/intake-notes.md` | any recorded value, anywhere |

**Phase discipline.** Suppose the owner asks during intake for requirements, test cases, a design or code
("just a rough sketch"). Decline that part in one line and keep doing the intake:

> "Requirements and test cases come in the requirements phase, which starts once you've reviewed the step
> document. Writing them now would build on a draft you haven't checked."

This is not a gate anyone waives by asking. You may still list the BRD's rules and exceptions in
`intake-notes.md` as input for that phase.

## Step 1: Move every input into `01-Resources/raw/`

The owner may drop files in `inbox/`, in the project root, or in a folder they name. **Move** every owner input
there into `01-Resources/raw/`: journeys, `journeys.json`, HTML pages, the BRD and owner step documents. Do not
copy them, rename them or re-save them; the bytes stay as given. The drop folder ends empty (remove it once it
is empty).

- Move all of them, including files no checker complains about. `leak_check.py` flags only journeys and pages
  left outside `raw/`, not a BRD or a manifest. The rule is the workspace layout, not the gate.
- No workspace yet? Run `init_workspace.py` (af-orchestrator) first, then move the files.

## Step 2: Route each input by mode

| Input in `raw/` | Mode | Read |
|---|---|---|
| `.json` with an `actions` list (AE recorder), plus optional `journeys.json` | journey | `references/mode-journey.md` |
| `.html` / `.htm` captured page (one file per frame document) | html | `references/mode-html.md` |
| BRD: prose about the process (`.md`, `.docx`, `.pdf`) | brd | `references/mode-brd.md` |
| Owner-written step list (Markdown, or JSON close to `af-stepdoc/1`) | stepdoc | `references/mode-stepdoc.md` |
| Unsure whether a document is a BRD or a step document | ask (one `Q-`), treat it as a BRD meanwhile | |

Modes combine into **one** Step Document per project. Order: journeys (they create the modules and locators),
then html (it checks or proposes locators), then brd and stepdoc (they merge process facts and add the steps
that were not recorded). `references/sanitizing.md` covers what may be read and written, and where.

**Never open a raw journey or page** (Read, `cat`, an editor): whatever you read lands in the stored transcript.
Use the scripts' counts, the converter's notes, `html_inventory.py --allow-raw` (counts only), or the
structure-only probe in `references/sanitizing.md`. A BRD or owner step document may be read.

If `af-state.json → kb.domain_skills` names a domain skill, read its UI reference. Use it **only as locator
hints**: to pick the most stable recorded strategy, to name things, or to word a `Q-` ("the domain notes
suggest a select named `<x>`; is that the control?"). A hint alone never becomes a `LOC_`.

## Script commands

`<intake>` is this skill's base directory, and `<core>` is `<intake>/../af-standards-core`. Run each script with
`python -I -B` and quote the paths, which may contain spaces or brackets. Every script prints counts and codes,
never content.

```
# journey, first intake: all journeys in ONE run, in run order (journeys.json is read from their folder)
# later journeys: pass ONLY the new ones and add --merge, then do the dedup pass (Later journeys)
python -I -B "<intake>/scripts/journey_to_stepdoc.py" 01-Resources/raw/<A>.json 01-Resources/raw/<B>.json \
    [--manifest 01-Resources/raw/journeys.json] --project <Project> \
    --out 02-Design/step-document.json --notes 02-Design/intake-notes.md      [--merge] [--force]
# html (each frame document separately)
python -I -B "<intake>/scripts/sanitize_html.py" 01-Resources/raw/<page>.html 01-Resources/sanitized/<page>.html
python -I -B "<intake>/scripts/html_inventory.py" 01-Resources/sanitized/<page>.html
python -I -B "<intake>/scripts/html_inventory.py" 01-Resources/sanitized/<page>.html \
    --stepdoc 02-Design/step-document.json --module <MOD_id>
# render, after the LAST edit of the JSON
python -I -B "<intake>/scripts/render_stepdoc.py" 02-Design/step-document.json 02-Design/step-document.md
# gates (af-standards-core)
python -I -B "<core>/scripts/validate_contract.py" 02-Design/step-document.json
python -I -B "<core>/scripts/leak_check.py" <project_root>
```

| Script | Exit codes |
|---|---|
| `journey_to_stepdoc.py` | 0 written. `J0` bad input, `J1` unreadable or ambiguous output or manifest, `J2` reviewed doc (needs `--force`, owner's OK), `J3` generated doc invalid, `J4` self-check found a recorded value (nothing written). Without `--merge` it **overwrites** the doc, hand edits included. |
| `sanitize_html.py` | 0 written; 1 refused (self-check). |
| `html_inventory.py` | inventory JSON (sanitized attributes only). With `--stepdoc`: `HL0` error, `HL1` warn (no strategy matches), `HL2` info (cannot check). |
| `render_stepdoc.py` | 0 written; `R1` input unreadable or output not written; `R0` usage error. |

## Step 3: Complete the draft (every mode)

1. **Name modules for their job** (core rule 1). The converter names a module after its file stem
   (`MOD_<file stem>`) and describes it as `recorded journey <file>`; both are placeholders.
   - After overlap removal, the `call` already holds one job. Rename the module for what remains
     (`MOD_<job>`), give it a readable `name` and a one-sentence `description` of the job.
   - Split a module that still does two jobs. For example, list navigation plus per-row capture becomes a
     `loop` over the row locator with the capture in its own module.
   - Rename everywhere: module `id`, every step id (`MOD_<new>.S010`…), `call.module`, `loop.body`, decision
     `goto`, `flow`, and question texts. Generic names (`LOC_td_1`, `td_1_text`) may be renamed for their job
     too, if every reference changes with them.
2. **Merge process facts** from the BRD or step document (`references/mode-brd.md`): `purpose`, `trigger`
   (`schedule`, `manual`, `event` or `to confirm`), `parameters`, `outputs`, `meta.sources` (one entry per input,
   `kind` = mode).
3. **Keep every described step in the flow.** A step the inputs describe but no recording or page shows becomes
   a `custom` step: a `description` naming the source (e.g. `BRD §<n>`), **no `locator`**, and a `Q-` asking for
   the control. Never leave it out; never invent a selector, not even when told "you know how these portals
   work".
4. **Add a `wait` after every page load**: after each `navigate`, and after each click that submits, signs in,
   switches tab, opens a row or otherwise loads a new page or frame. Use `condition: visible`, the `locator` of
   the element the next step needs, and `timeout_s`.
   - The wait's `description` starts with its assumption id: `"ASM-001: <page> loads after <click>; 30 s
     assumed"`.
   - List each one in `intake-notes.md` under `## Assumptions` (`| ID | Step | Assumption |`).
   - Use the next free `ASM-nnn`. Details: `references/mode-journey.md`. Intake's `ASM-` ids are kept;
     af-requirements carries them into `requirements.md` §4 and continues the numbering.
5. **Questions.** Give new questions the next free `Q-nnn` in `open_questions` and add them to the notes'
   question table. Mark one `blocking` when the bot cannot run without the answer.
6. **Notes.** Append to `intake-notes.md`, never rewriting the converter's counts:
   - `## Renamed` (old id → new id)
   - `## Process facts` (each BRD fact and where it went)
   - `## Assumptions`
7. **Render, then run the gates.** Render after the last edit. Run `validate_contract.py` until it exits 0, then
   `leak_check.py`. With journeys or pages in `raw/` it must exit 0. A failure is fixed, not reported as done.
   With only a BRD or step document in `raw/`, `LK2` (exit 2) is expected: the gate collects values only from
   journeys and pages. Report it as "nothing checked" (core rule 7), never as a pass.

## Later journeys (the draft exists)

The converter builds only from the journeys on its command line. With `--merge` it cannot see that a new
journey repeats an existing module, and it adds a second `navigate`. So:

1. Run `journey_to_stepdoc.py` with **only the new journeys** and `--merge` (never all of them again: your
   renamed modules would come back under their file-stem ids).
2. Compare each added module with the existing ones, step by step (action plus locator strategies).
3. Replace every run of steps it shares with an existing module by `call MOD_<existing>`.
4. Drop the extra leading `navigate ${portal_url}` the converter put into the added module.
5. Reuse existing locators and parameters instead of the converter's duplicates (`_2` names, same
   strategies), changing every reference, and delete the duplicates.
6. Rename, describe and add waits as in Step 3; record the merge in the notes (`## Renamed`, `## Merged`).
7. Then the finish checklist.

## Finish checklist (all before replying)

- [ ] Every owner input is in `01-Resources/raw/`, byte-identical; the drop folder is empty or gone.
- [ ] One `step-document.json`, `meta.status: draft`; `meta.sources` lists every input.
- [ ] Every module is `MOD_<job>`, one job each, with a real `description`. Shared steps appear once and are
      reached by `call`.
- [ ] `purpose` and `trigger` are set from the inputs (closed `trigger` value). Every input the BRD names is a
      parameter (secrets `secret: true`). Every output it names is in `outputs`.
- [ ] Every described but unrecorded step is `custom` with no locator, plus a `Q-`. Every locator comes from
      evidence: a journey event or a sanitized page.
- [ ] A `wait` (`condition`, `timeout_s`, `ASM-` in its description and in the notes) follows every page load.
- [ ] `step-document.md` is rendered from the final JSON. `intake-notes.md` holds the converter's counts plus
      your sections.
- [ ] `validate_contract.py` exits 0. `leak_check.py` exits 0 when `raw/` holds journeys or pages. With only a
      BRD or step document, `LK2` is reported as "nothing checked". With journeys dropped but `LK2`, fix step 1.
- [ ] No `requirements.md`, `test-cases.json` or `REQ-`/`TC-` ids. Phase still `intake`.
- [ ] Reply:
  - what moved where
  - the modules and their jobs
  - the process facts merged
  - the open questions, in one batch
  - the check results (exit codes)
  - what is left for the requirements phase

  Never include a recorded value.

## Red flags

| Thought | Reality |
|---|---|
| "The converter exited 0, so the step document is done." | It is a draft. Module names, descriptions, purpose, trigger, BRD parameters, outputs and waits are yours to add. |
| "I moved the journeys because the leak check failed." | Move **every** input, BRD and manifest included. The layout is the rule; the gate only catches some files. |
| "I left the unrecorded steps out of the flow on purpose." | Then the bot silently skips a business step. Keep it as `custom` with no locator, plus a `Q-`. |
| "The owner said to fill in the clicks; these portals usually use…" | A guessed selector looks like evidence and fails at run time. Use `custom` plus a `Q-`; a domain hint goes into the question. |
| "The owner asked for requirements and test cases, so I'll sketch them." | That is the requirements phase, after the owner's review. Decline that part in one line. |
| "Trigger: daily at <time>, per the BRD." | `trigger` takes a closed value: `schedule`. The time goes in the notes. |
| "Waits are an implementation detail." | Page loads are where bots break. Add a `wait` and mark the timeout as an `ASM-`. |
| "They said the recordings are a test account, so no scrubbing needed." | af-standards-core rule 3 has no test-account exception. |
| "I'll re-run the converter to pick up my edits." | Without `--merge` it overwrites your edits. Run it once with all journeys, then edit. |
| "Merged the new journey, so it's done." | `--merge` finds no overlap with existing modules. Do the dedup pass (Later journeys), then Step 3. |
