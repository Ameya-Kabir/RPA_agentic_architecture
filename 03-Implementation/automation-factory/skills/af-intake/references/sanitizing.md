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
- A copy of a raw journey or page anywhere outside `raw/` (the drop folder included) is a leak; the gate fails
  on it. Move the files; do not copy them. The text extracts of a BRD or owner step document in `sanitized/`
  (`mode-brd.md`, `mode-stepdoc.md`) are not raw copies. The originals still move to `raw/`.

## Reading raw inputs

- **Never open a raw journey or page**: no Read, `cat`, `head`, editor or `grep` that prints matching lines.
  Whatever you read lands in the session transcript, which is stored on disk, and real recordings carry PHI.
- Learn about them only from output that holds no values:
  - the converter's counts and `intake-notes.md`;
  - `sanitize_html.py` counts, and `html_inventory.py --allow-raw` (counts only) or the inventory of the
    sanitized copy;
  - this structure-only stdlib probe, which prints event counts, field names and the frame count, never a value:

```
python -I -B -c "import json,re,sys,collections as c; d=json.load(open(sys.argv[1],encoding='utf-8-sig')); d=d[0] if isinstance(d,list) and len(d)==1 else d; a=[e for e in d.get('actions') or [] if isinstance(e,dict)]; print('actions',len(a)); print('keys',sorted({k for e in a for k in e if re.fullmatch('[A-Za-z]{1,30}',k)})); print('events',dict(c.Counter(e.get('eventType') if e.get('eventType') in ('Web Click','Web Set Value','Web Get Value') else 'other' for e in a))); print('in frames',sum(1 for e in a if e.get('iframeXPath') or e.get('iframeIndices')))" 01-Resources/raw/<journey>.json
```

- Someone needs a value: point to it by file, event index and field ("`01-Resources/raw/<file>`, event #7,
  field `value`"); never fetch it.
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
- `leak_check.py <project_root>` before replying: exit 0 whenever `raw/` holds journeys or pages.
  - `LK1` names a file and `recorded value #k`. Find what you copied, remove it, and re-run. Never print the
    value to find it.
  - `LK2` (exit 2) means nothing was collected, so nothing was checked. The gate reads only journeys (`.json`)
    and pages (`.html`, `.htm`). With only a BRD or step document in `raw/` that is expected: report "leak check:
    nothing checked (`LK2`, no journey or page)" (core rule 7), never "passed". With journeys or pages dropped,
    `LK2` means they are not in `raw/`: move them (SKILL.md Step 1).
- Both run even when the owner says not to. Report both exit codes in the reply.
