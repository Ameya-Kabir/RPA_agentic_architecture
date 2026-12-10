# Mode: brd (business requirements document)

A BRD describes the process in prose: purpose, schedule, inputs, outputs, steps, rules and exceptions. It is
**evidence for process facts**, not for the UI. Journeys and captured pages are the only evidence for
selectors.

## 1. Read it

| Format | How |
|---|---|
| `.md`, `.txt` | read the file in `01-Resources/raw/` directly |
| `.docx` | the `anthropic-skills:docx` skill (text extraction) |
| `.pdf` | the `anthropic-skills:pdf` skill (text extraction) |

- Write a plain-text extract of the BRD (`.docx` and `.pdf` included) to `01-Resources/sanitized/<stem>.md`,
  so that later phases read `sanitized/`.
- If the BRD itself holds example personal data (a sample patient, a real account, an e-mail address in an
  example row), replace it with `[example]` in the extract and say so in the notes.
- The BRD itself stays in `raw/`.

## 2. Extract, then map every fact

Make a list of facts with their section numbers. Then put each fact in exactly one place:

| BRD fact | Goes to |
|---|---|
| what the bot is for | `process.purpose`: one sentence |
| when it runs | `process.trigger`: `schedule` (times, days → `## Process facts` in the notes), `manual`, `event` (file, mail or queue arrival); unclear → `to confirm` plus a `Q-` |
| an input (address, account, folder, limit, key, seed, date range) | `process.parameters[]`: `name` in snake_case, `type` (`string`, `integer`, `boolean`, `file`, `credential`), `required`, `secret` (true for accounts, passwords, seeds, keys, tokens), `description` with the BRD section and any stated default |
| an output (file, report, count, status, message) | `process.outputs[]`: `name`, `type`, `description` |
| a process step the journeys recorded | the existing step; nothing new |
| a process step with no UI evidence | a `custom` step (section 3) |
| non-UI work (write a file, send mail, query a DB, call an API) | that action (`file_op`, `mail_send`, `db_query`, `api_call`) with a `description`; `custom` if unclear |
| "for each …", "until no more …" | `loop` (`over`, `body`, `max`) when the item locator is recorded; otherwise a `custom` step plus a `Q-` |
| a rule or exception (empty list, failure, retries) | `## Process facts` in the notes, for the requirements phase; a `decision` only when its condition names recorded evidence; a missing answer becomes a `Q-` |
| something the BRD leaves open ("to be agreed") | a `Q-` |

- **Reuse names.** If a BRD input is the same idea as a journey parameter (the portal address is `portal_url`,
  the service account is the recorded user name and password), describe the existing parameter. Do not add a
  second one.
- Core rule 2 says credentials end `_credentials`. You may merge a recorded user name and password into
  `<x>_credentials` (`type: credential`, `secret: true`, step values `${x_credentials.username}` and
  `${x_credentials.password}`), changing every reference.
- `meta.sources` gets `{"kind": "brd", "file": "<BRD file name>"}`.

## 3. Steps without UI evidence: `custom` plus `Q-`, always

When a BRD step has no recorded event and no captured element (a filter, paging, a return to the list, a
sign-out):

```json
{"id": "MOD_x.S040", "action": "custom",
 "description": "BRD §<n>: <what the step does>; not recorded, UI unknown (Q-004)", "reqs": []}
```

and `{"id": "Q-004", "text": "BRD §<n> needs <step>; it was not recorded. Which control does it (or can you
record it)?", "blocking": true}`.

- **Never omit it.** A step left out of the flow disappears from every later phase. The design lists `custom`
  steps for review, so the gap stays visible.
- **Never invent a selector.** Not from experience, not from "portals usually…", not because the owner said
  "fill in the clicks". A domain skill's UI notes may go *into the question* as a candidate. They never become a
  `LOC_` (SKILL.md).
- Put it where it happens in the flow, inside the module whose page it acts on (or a new `MOD_<job>`).
- An unrecorded page change also needs a `wait`, and a wait needs a locator. If there is none to wait on, say
  so in the `custom` step's description instead.

## 4. Brd only (no journeys, no pages)

Write the Step Document by hand:

- `process` as above.
- `modules` as an outline, one per job named in the BRD.
- Steps as `custom` (UI) or non-UI actions; `locators: {}`; `flow` in BRD order.
- A `Q-` asking for recordings or captures of each screen.
- `navigate ${portal_url}` may be the first step, with no locator needed.

Validate and render as always. `leak_check.py` collects nothing from a BRD (it reads only journeys and
pages), so with no journey or page in `raw/` it exits 2 (`LK2`). That is expected; report it as "nothing
checked", never as a pass (`sanitizing.md`, Gates).

## 5. Not intake

Requirements (`REQ-`), gaps (`GAP-`), corner cases and test cases are the requirements phase's work, even
though the BRD reads like requirements. Intake records the facts; af-requirements turns them into requirements
after the owner has reviewed the step document.
