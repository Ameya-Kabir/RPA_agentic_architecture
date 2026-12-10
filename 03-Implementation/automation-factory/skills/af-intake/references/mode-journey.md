# Mode: journey (AE recorder journeys)

A journey is the recorder's JSON: an object (or a one-element list holding one) with an `actions` list. Each
event has `eventType` (`Web Click`, `Web Set Value`, `Web Get Value`, …), locator fields (`id`, `name`,
`cssSelector`, `xPath`, `absXPath`, `allPossibleXPaths`), frame fields (`iframeXPath`, `iframeIndices`) and
recorded data (`value`, `stepName`, `linkText`, `URL`). Treat the whole file as recorded data and **never open
it** (Read, `cat`, an editor): what you read lands in the stored transcript. The converter reads it for you;
its notes and counts, and the structure-only probe in `sanitizing.md`, tell you what is in it.

## 1. Order and manifest (spec 6.1)

- At the first intake, all journeys of a project go into **one** run of `journey_to_stepdoc.py`: one Step
  Document per project, with overlaps found across all of them.
- The run order comes from `01-Resources/raw/journeys.json` (`{"order": [{"file": "A.json", "module":
  "MOD_x"}, …]}`, module names optional). Without a manifest it is the order of the command line, and the
  converter adds a non-blocking `Q-` asking the owner to confirm it. Keep that question.
- Pass the manifest with `--manifest`, or leave it next to the journeys, where it is read automatically. A
  `journeys.json` passed as a journey is ignored.
- A run without `--merge` replaces the document, your hand edits included. `--force` is needed only for a
  `reviewed` document, and only with the owner's OK.
- **New journeys for an existing draft.** The converter builds only from the journeys on its command line, so
  `--merge` finds no overlap with the modules already in the document. Passing all journeys again does not
  help either: your renamed modules come back under their file-stem ids as "new". So:
  1. Run with `--merge` and **only the new journeys**.
  2. Compare each added module with every existing module, step by step (action plus locator `frames` and
     `strategies`, `${…}` names ignored).
  3. Replace every run of steps an added module shares with an existing module by one
     `{"action": "call", "module": "MOD_<existing>"}`.
  4. Drop the extra leading `navigate ${portal_url}` the converter inserted into the first added module.
  5. Where the converter made a duplicate locator or parameter (a `_2` name, the same strategies), point every
     reference at the existing one and delete the duplicate.
  6. Rename, describe and add waits as for a first intake (sections 2–4), and renumber.
  7. Append `## Merged` to the notes (journey, modules added, steps replaced by calls), then the SKILL.md
     finish checklist.

## 2. What the converter does (and what it leaves to you)

It does:

- Drops echo events (no `eventType`) and overlay or spinner clicks, and collapses click-then-type on the same
  element. All are counted in the notes.
- Turns every typed value into a `${parameter}`, named after the element. Names that look like
  `password|pass|pwd|otp|code|secret|token`, or a password-type field, become `credential` and `secret: true`.
- Turns every Get Value into an `output`.
- Ranks up to 4 strategies per locator, drops dynamic ids, and parameterizes text predicates that carry data
  (`${<locator>_text}`).
- Puts frames into the locator; leaves an unresolvable frame as `custom` plus a blocking `Q-`.
- **Overlap removal.** When a later journey contains an earlier module's whole action sequence (compared on
  element signatures, never on values), that run becomes `call <earlier module>`.
- **Near-duplicates.** Journeys ≥ 60 % equal, or whose file names differ only by a suffix (`_new`, `_v2`, a
  date…), are both kept, with a blocking `Q-` asking which is current. Do not pick one yourself.
- Inserts `navigate ${portal_url}` as the first step and writes the page URLs (scheme, host, path only) into
  the notes.

It leaves these placeholders, which you replace (SKILL.md Step 3):

| Placeholder | Replace with |
|---|---|
| module id `MOD_<file stem>` | `MOD_<job>`: what the module does after its `call`s, e.g. `MOD_login`, `MOD_open_list`, `MOD_capture_row` |
| module id `MOD_journey_<n>` (the file stem was data or empty) | `MOD_<job>` |
| module id `<id>_part_<n>`, `description: continues MOD_x` (a module over 99 steps, chained by `call`) | split by job instead: each part a `MOD_<job>` with its own description |
| module `name` (`login to x`) | a readable title |
| `description: recorded journey <file>` | one sentence: the job |
| `process.purpose: draft from recorded journeys` | the purpose, from the BRD or the owner |
| `process.trigger: to confirm` | `schedule`, `manual` or `event` when an input says so; else keep `to confirm` and ask |
| `"read from the page"`, `"typed input; recorded value removed"` | what the value means, when an input says so |
| no waits | `wait` steps after page loads (section 4) |

Renaming has to be complete. Change the module `id`, every step id prefix (`MOD_old.S010` → `MOD_new.S010`),
`call.module`, `loop.body`, decision `goto`s that name it or one of its step ids, `flow`, and question texts. `validate_contract.py`
catches most slips (`V5` step id, `V9` unknown module, `V8` flow); fix until it is clean. Never build a name
from a recorded value: a patient name, a row text or an id is not a job.

## 3. One job per module

- A shared prefix (sign-in, passcode) lives once, in its own module, and is reached by `call`. Never paste the
  steps twice.
- When a journey records one example of something the inputs say happens "for each" item, model the iteration:
  - a list module that `loop`s `over: rows:LOC_<row>` (the recorded row locator)
  - with `body` = a module holding the per-item steps
  - and `max` taken from an input (a per-run limit), or ask.
- The module in `flow` that only calls others is the orchestration. Portal modules hold the page work.

## 4. Waits after page loads (marked `ASM-`)

Recordings carry no page-boundary events, so the converter adds no waits. You add one `wait` directly after:

- every `navigate`;
- every click that loads a new page, view or frame content: submit / sign-in / verify buttons, tabs, menu
  entries, row or link clicks that open a record, paging. When the next step targets an element from a
  different form, page (per the notes' URLs) or frame, a load is in between.
- When unsure, add the wait. An extra wait costs a fraction of a second; a missing one is a flaky bot.

Shape:

```json
{"id": "MOD_x.S030", "action": "wait", "condition": "visible", "locator": "LOC_<element the next step needs>",
 "timeout_s": 30, "description": "ASM-003: <page> loads after <click>; 30 s timeout assumed", "reqs": []}
```

- The wait goes in the same module as the click, right after it. A click that ends a module is followed by a
  wait at the end of that module.
- `condition` is `visible`, `present`, `clickable`, `absent` or `text:<x>`. The locator must be defined (`V3`).
- **The `ASM-` id is the first thing in the wait's `description`** (`ASM-nnn: …`). The same id is listed in
  `intake-notes.md` under `## Assumptions` as `| ASM-003 | MOD_x.S030 | <page> loads after <click>; 30 s timeout
  assumed |`. Number from the next free `ASM-nnn`.
- Insert waits, then renumber the module's steps in tens (`S010`, `S020`, …), update every decision `goto` that
  names a renumbered step id, and stay within `S990` (99 steps). Split a longer module by job.
- Intake's `ASM-` ids are kept. af-requirements carries them into `requirements.md` §4 and continues the
  numbering.

## 5. Locators

- Keep the converter's strategies. You may rename a locator (`LOC_td_1` → `LOC_<job>_row`) or its parameter
  (`td_1_text` → `<job>_row_text`). Change every reference with it: the strategy `${…}`, the steps, the module
  `inputs`, `process.parameters` (`V13` checks the strategy names).
- Never add a strategy or a locator by hand from the raw journey. The converter already decided which literals
  are data. A captured page can add evidence (`references/mode-html.md`).
- Owner literals (`owner_literals`, spec 7.4) are added only by the owner at a gate. See af-standards-core.

## 6. Owner-literal candidates (propose at intake)

Some recorded text is a UI label, not data: a field label shown next to a value, a link label such as a back link,
a select option label. A plain label that the leak gate collects as a recorded value trips `LK1` later, when the
same word appears in requirements or tests. So decide it before the gate: in the batched intake questions, list
the candidates **by journey file, event index and field** (`ReadDetails.json event 5 stepName`), never by value, and
ask the owner to confirm each as an owner literal (or as data). Only the owner's yes adds an entry to
`owner_literals`. A label that is data (a patient name, a row text) is never proposed.

## 7. Notes

The converter writes `intake-notes.md`: sources, page URLs, dropped events, strategy counts, overlaps,
near-duplicates, custom steps, questions. Keep it, and append:

- `## Renamed`: `MOD_old → MOD_new` (the converter's tables still use the old ids);
- `## Assumptions`: the `ASM-` table (section 4);
- update the `## Open questions` table when you add a `Q-`.
