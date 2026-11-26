# Mode: stepdoc (owner-written Step Document)

The owner wrote the steps themselves: a Markdown list or table ("1. open the portal, 2. type the user id …"),
or JSON close to `af-stepdoc/1`. Intake **normalizes** it to a valid `af-stepdoc/1` and lists every line it
could not map as a `Q-`.

## 1. Read and route

- JSON with `"schema": "af-stepdoc/1"`: validate it as it is (`validate_contract.py`), then fix only what the
  findings name. Keep the owner's ids where they are legal.
- Other JSON, or Markdown: build the document by hand from the owner's lines.
- `.docx` / `.pdf`: extract the text first (`anthropic-skills:docx`, `anthropic-skills:pdf`).
- Write the normalized text (or a copy, when it holds no recorded data) to `01-Resources/sanitized/`.
- `meta.sources` gets `{"kind": "stepdoc", "file": "<file name>"}`.

## 2. Map each line

| Owner line | Becomes |
|---|---|
| open / go to <page> | `navigate` with `value: "${portal_url}"` (or another parameter) |
| type / enter <thing> | `set_value`, `value: "${<thing>}"`, a parameter for it (secret for passwords and codes) |
| click / press <control> | `click` on a locator, or `custom` when there is no evidence for the control |
| read / copy / capture <thing> | `get_value` with `output: "<thing>"` and an output entry |
| wait for <page> | `wait` (`condition`, `timeout_s`; `ASM-` in the description when the timeout is yours) |
| if / when <condition> | `decision` with `branches`; `custom` plus a `Q-` when the condition has no locator |
| for each / repeat | `loop` (`over`, `body`, `max`) |
| save / send / query | `file_op`, `mail_send`, `db_query`, `api_call` |
| a group of lines under a heading | one `MOD_<job>` module |

- Number steps in tens per module (`MOD_x.S010`).
- A typed value the owner wrote out (a real user id, a code, a name) is a recorded value. Make it a
  `${parameter}` and never copy it. Only the owner, at a gate, can approve a fixed UI word as a literal
  (af-standards-core).
- Locators: only from evidence, meaning a journey of the same project, a captured page, or a selector the owner
  wrote in the document (`source: "stepdoc:<file>#<line>"`). An owner selector must still follow the locator
  rules: no data literals, no dynamic ids, at most 4 strategies.

## 3. Unmappable lines become `Q-`

Every line that fits no row above, is ambiguous, or names a control with no evidence becomes:

- a `custom` step with a description that quotes the owner's wording (paraphrased if it holds data); and
- a `Q-` that cites the line (`"Step document line 12 is unclear: <paraphrase>. What should the bot do?"`).

Nothing is dropped silently. The notes list `| line | mapped to |` for every owner line, so the owner can see
each one landed.

## 4. Finish

Complete the draft as SKILL.md Step 3 says: names, process facts, waits, questions. Then render,
`validate_contract.py` and `leak_check.py`. With only a step document in `raw/` (no journey or page),
`leak_check.py` exits 2 (`LK2`): report it as "nothing checked", never as a pass (`sanitizing.md`, Gates).
