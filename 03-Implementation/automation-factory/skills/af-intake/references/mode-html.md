# Mode: html (captured pages)

A captured page is the owner's saved HTML of one portal screen. Raw pages hold recorded data: text nodes,
`value` attributes, free-form `data-*`, URL queries. Rule one: **sanitize first, then read only the sanitized
copy.**

## 1. Sanitize (always first)

```
python -I -B "<intake>/scripts/sanitize_html.py" 01-Resources/raw/<page>.html 01-Resources/sanitized/<page>.html
```

- What it keeps:
  - tags
  - the locator attributes (`id, name, class, type, role, aria-*, title, placeholder, for`, test-hook `data-*`)
    when their values are not data
  - label-like text
- What it changes: other text becomes `[text]`; `href`/`src`/`value` are cleared. Its self-check refuses to
  write anything that still matches the gate.
- Output is counts only. Exit 1 means nothing was written; report it, never hand-edit a page instead.
- Never open the raw page (Read, `cat`, an editor): what you read lands in the stored transcript. Use the
  sanitizer's counts, `html_inventory.py --allow-raw` (counts only), and the inventory of the sanitized copy.

## 2. One document per frame

Pages with frames arrive as several documents: the top page plus one captured document per `iframe`/`frame`.

- Sanitize **each frame document separately** into `sanitized/`. Name them so the frame is clear
  (`<page>__<frame id or index>.html`), and record in the notes which file is which frame chain.
- `html_inventory.py` and its `check_locators` **do not follow frames**: they check only the one document they
  are given. Check each locator against the document of **its own frame**, which is the document its `frames`
  chain points to (`frames: []` → the top page).
- `check_locators` (`--stepdoc … --module MOD_x`) checks every locator the module uses against the one page.
  When a module spans frames, run it once per frame document, and count only the findings for locators whose
  frame chain is that document. An `HL1` for a locator of another frame is expected and means nothing.
- In proposed locators, `iframe`/`frame` elements of the inventory supply the `frames` strategies (`xpath` or
  `index`).

## 3. Inventory

```
python -I -B "<intake>/scripts/html_inventory.py" 01-Resources/sanitized/<page>.html
```

It prints JSON listing `input, button, a, select, textarea, iframe, frame, table` and `[role=button]`
elements, with sanitized attributes and up to 4 suggested strategies. They follow the locator rules: link text
is always `${link_text}`, and no recorded data is proposed. The CLI refuses a page outside `sanitized/`
(`--allow-raw` gives counts only).

## 4. With journeys: check, don't replace

When a journey step document exists, the pages **check** its locators:

```
python -I -B "<intake>/scripts/html_inventory.py" 01-Resources/sanitized/<frame doc>.html \
    --stepdoc 02-Design/step-document.json --module <MOD_id>
```

| Code | Meaning | Do |
|---|---|---|
| `HL0` error | unknown module, or undefined locator | fix the module id or the step document |
| `HL1` warn | no strategy of the locator matches an element of this document | right frame document? If yes, add a strategy from the inventory (the recorded one may be stale), or raise a `Q-` |
| `HL2` info | strategy too complex to check | nothing; note it |

You may add an inventory strategy to a journey locator. Keep at most 4, most stable first, and an absolute
XPath only last. You may also add a locator for an element a `custom` step needs, when the page clearly shows
it. Then the `custom` step can become a real action and its `Q-` can be answered, but say so in the notes and
keep the `Q-` if the step's meaning is still open.

## 5. Without journeys: propose

With pages but no journeys, intake **proposes** locators from the inventory:

- Each proposal sets `source: "html:<sanitized file>"`.
- Steps can only be inferred from the BRD or step document: `click`/`set_value` on a proposed locator, with
  values as `${parameters}`.
- What the page cannot settle (order of steps, which button submits) stays `custom` plus a `Q-`.
- Add the page-load waits as in `mode-journey.md` section 4.

## 6. Finish

`meta.sources` gets `{"kind": "html", "file": "<sanitized file>"}` per document. Render, then
`validate_contract.py` and `leak_check.py` (the gate also collects values from raw pages). Both exit 0.
