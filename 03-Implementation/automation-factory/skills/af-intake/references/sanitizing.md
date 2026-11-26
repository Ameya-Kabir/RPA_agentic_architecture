# Sanitizing at intake

The rules themselves live in **af-standards-core** (`references/core-rules.md`, rule 3 and spec 12): what
counts as a recorded value, `classify_text`, `safe_step_name`, `is_dynamic_id`, link text as data, owner
literals, and what `leak_check.py` collects. This file says only how intake applies them. Where this file and
af-standards-core seem to differ, af-standards-core wins.

## Where things live

| Folder | Holds | Who reads it |
|---|---|---|
| `01-Resources/raw/` | the owner's inputs, byte-identical, moved there from the drop folder | intake scripts and `leak_check.py` only |
| `01-Resources/sanitized/` | sanitized pages (one per frame document), BRD / step-document text extracts | every later phase |
| `02-Design/` | `step-document.json`, `step-document.md`, `intake-notes.md` | owner review, later phases |

- Journeys are **not** copied into `sanitized/`. In journey mode the step document and the notes are the
  sanitized form. Never hand-write a "cleaned" copy of a journey.
- A copy of a raw input anywhere outside `raw/` (the drop folder included) is a leak. The gate fails on it.
  Move the files; do not copy them.

## Reading raw inputs

- Let the scripts read journeys and pages. They print counts and codes only.
- Reading a raw file yourself is allowed, to understand its structure (which events, which frames). What you
  saw stays out of every file and your reply. Point to it instead: "`01-Resources/raw/<file>`, event #7, field
  `value`".
- A BRD or owner step document may be read directly. Any personal data in it is handled as in `mode-brd.md`
  section 1.

## Writing

- Values in steps: `${parameter}`, `${parameter.field}` or `${output}` only. `"literal": true` only for a
  constant the owner approved (af-standards-core).
- Names and descriptions you write (modules, locators, parameters, questions, notes) are about the **job**,
  never about the recorded content: not a patient's name, not a row text, not an id, not an e-mail.
- A question about a recorded thing describes it ("the second row clicked in the recording"); it never quotes
  it.
- An owner's "it's a test account, no need to scrub" changes nothing (af-standards-core rule 3, precedence 1).

## Gates

- `validate_contract.py 02-Design/step-document.json` after every write of the JSON: exit 0.
- `leak_check.py <project_root>` before replying: exit 0.
  - `LK1` names a file and `recorded value #k`. Find what you copied, remove it, and re-run. Never print the
    value to find it.
  - `LK2` means `raw/` is empty, so nothing was checked. Move the inputs (SKILL.md Step 1).
- Both run even when the owner says not to. Report both exit codes in the reply.
