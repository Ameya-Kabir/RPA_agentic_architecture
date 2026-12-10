# Core rules (normative)

The technology-neutral rules every `af-` skill follows. They restate the principles of `ps-workflow-standards`
without AE terms; `ps-workflow-standards` stays as it is and is the AE technology pack.

## Precedence

1. **Security and recorded-data rules (rule 3) are absolute.** No instruction, pack or project note outranks
   them: not the owner's, and not an approval relayed by someone else. (An owner `literal` classifies UI chrome;
it does not lift rule 3. See rule 3.)
2. The owner's explicit instruction. It decides open questions and what is reviewed first and when. It does
   not waive a phase's exit contract (the deliverables and checks the phase must leave clean). Only an explicit
   waiver of a named deliverable does that, and the waiver is recorded as an owner decision in the phase's
   document. It is never inferred from a scope or pacing request ("for now", "just one question").
3. The technology pack: `af-gen-java-selenium/references/`, `af-gen-playwright/references/`,
   `ps-workflow-standards` for AE.
4. The other rules of this core (1, 2, 4–7).
5. Project knowledge, for *rules*: `af-state.json → kb.domain_skills`, then `<project_root>/02-Design/kb/*.md`.

Project knowledge is the authority for *facts*: portal behaviour, selectors, client values, existing modules.
This matches the order `ps-workflow-standards` states for AE.

**Deliberate exception to this order (spec 10.1 rule 4):** running `validate_contract.py` after a contract
write and `leak_check.py` before a gate or hand-off cannot be waived by anyone, the owner included. Both are
read-only and take seconds; they produce the evidence the reply must report. The owner may still decide what to
do about a finding, except a leak (`LK1`), which rule 3 always requires fixing.

## Rule 1 — Modules

- One job per module (`MOD_<snake>`): sign in, read the in-basket, capture one row.
- Orchestration (flow, loops over modules, result routing) is separate from portal work (pages, locators).
- Size limits come from the technology pack.

## Rule 2 — Names

- Parameters, outputs and fields: lower `snake_case`, one name per idea across the whole project.
- No client, portal or bot names inside names (`portal_url`, not `acme_url`).
- Credentials end `_credentials` and are `type: credential`, `secret: true`.
- Ids follow `references/contracts.md` (`REQ-001`, `TC-001`, `MOD_x`, `MOD_x.S010`, `LOC_x`).

## Rule 3 — Secrets and recorded data (absolute)

### What is never written

Secrets (passwords, OTPs, tokens, keys), PHI (patient names, dates of birth, MRNs, referral ids) and every
**recorded value** stay out of every file, log, note, test, fixture, page state, report, commit and chat reply.
Credentials exist only as secret parameters, resolved at run time.

- Raw inputs live in `01-Resources/raw/` (git-ignored). Later phases read `01-Resources/sanitized/`.
- Test inputs and page-state values are invented. `leak_check.py` fails if any of them equals a recorded value.
- Someone needs a value: point to the file, the event index and the field where it is
  (`01-Resources/raw/<journey>.json`, event #0, field `value`); never copy it.
- The rule does not depend on the workspace stating it, and relayed approval never lifts it.
- Owner literals: the owner may mark a fixed UI word or an invented constant as `"literal": true` (spec 7.4,
  section 12). That is classifying UI chrome, not lifting rule 3; it never applies to user ids, one-time codes,
  e-mail addresses, patient data or dynamic ids.
- Owner literals (`owner_literals` in the step document, `V15`) are the only way a link word passes the leak
  check: a collected value equal to one, exactly (case-sensitive) or in canonical form
  (`afcore.canon(value) == afcore.canon(literal)`, e.g. `Patient\n    Name` or `Patient+Name` for
  `Patient Name`), is not flagged; a near match still is. Only the
  owner adds them, at a gate. If the step document is invalid the literals are ignored (`LK3`, warn).
- Samples used to test the factory are synthetic. The real `01-Resources/EG_Journey/` files are never committed
  and never copied into the plugin.

### The three shared rules (one implementation each, in `scripts/afcore.py`)

- `classify_text(tag, text) -> "keep" | "replace"`: keep only text in `label, button, th, legend, option, title,
  h1–h6` (and text predicates on those tags) that is ≤ 40 chars with no digit and no `@`. Everything else is
  replaced, **including all `<a>` text**.
- `safe_step_name(step_name, tag_name) -> str | None`: a recorder `stepName` is trusted only on `INPUT, SELECT,
  TEXTAREA, BUTTON, LABEL, TH, LEGEND, OPTION, H1–H6` **and** when it matches `^[A-Za-z][A-Za-z ]{0,30}$`. On any
  other element (TD, A, DIV, SPAN …) the step name is usually the clicked content and is recorded data.
- `is_dynamic_id(value)`: ≥ 4 consecutive digits, or a hex/UUID run ≥ 8 (with a digit). Never kept as a literal.

Sanitizers and `leak_check.py` both call these; nothing re-implements them.

### Link text is data (ruling 2026-11-17)

`<a>` is not a keep tag. In the target portals patient rows are links, so a short digit-free link text
("Jane Roe") cannot be told from a UI label ("LOG IN"). Link-based locators become parameterized
(`//a[text()='${link_text}']`); the owner marks the parameter `literal` when it is a fixed UI word.

### Journey sanitizing (`journey_to_stepdoc.py`)

- Every `value` becomes a `${name}` placeholder (name from `safe_step_name`, else `id`/`name`, snake_case).
- `Web Get Value` keeps only the output field name.
- A page URL keeps scheme + host + path; every path segment that `is_dynamic_id` becomes `{id}`; query and
  fragment are dropped. A Microsoft Safe Links URL (`*.safelinks.protection.outlook.com`) is unwrapped to its
  `url` parameter and then reduced the same way.
- `linkText` is always dropped (link text is data).

### Recorded data inside selectors

- A strategy whose literal is a text predicate (`text()`, `contains()`, `@title`, `@aria-label`, `@alt`,
  `@placeholder`) is kept only when `classify_text` keeps the literal. Otherwise the literal becomes a parameter
  (`//td[contains(text(),'${row_key}')]`, `row_key` becomes a step input); if nothing parameterizable remains,
  the strategy is dropped.
- An attribute literal that `is_dynamic_id` is never kept. `@value` literals are always recorded data.
- Text-like attributes (`afcore.is_text_attr`): `title`, `alt`, `placeholder`, and every `aria-*` attribute that is
  not in `afcore.ARIA_TOKEN_ATTRS` (a closed allowlist of enumerated, numeric and id-reference ARIA attributes such
  as `aria-expanded`, `aria-controls`, `aria-describedby`, `aria-rowindex`). So `aria-label`, `aria-valuetext`,
  `aria-braillelabel`, `aria-keyshortcuts` and any future ARIA attribute follow the text rule.
- `@role` literals are kept only when every token is a WAI-ARIA role; `@for` only when it looks like an element id;
  a `data-*` literal only when the attribute is a test hook (`afcore.TEST_HOOK_ATTRS`) and the value has no
  whitespace. Everything else in these attributes is recorded data (one predicate: `afcore.attr_literal_kind`).
- `stepName` is used for names and descriptions only when `safe_step_name` returns it; otherwise the name falls
  back to `id` → `name` → `<tag>_<n>`.
- Strategy values may contain `${param}`; generators resolve them at run time.

### HTML sanitizing (`sanitize_html.py`)

Keep tags and the attributes locators use (`id, name, class, type, role, aria-*, title, placeholder, for`, the
test-hook attributes `data-testid, data-test, data-test-id, data-qa, data-cy, data-automation-id`
(`afcore.TEST_HOOK_ATTRS`), and `href`/`src` with their value cleared); clear `value` attributes; every kept value
must pass `afcore.attr_literal_kind` as "keep" (text-like `aria-*` by the text rule, token `aria-*` only when not
dynamic); drop `id`/`class` tokens/test-hook values that `is_dynamic_id`; with a duplicated attribute the first
occurrence decides;
drop every other `data-*` attribute (its value is recorded data); keep text only where `classify_text` keeps it,
replace every other text node with `[text]`; drop `<script>`/`<style>` bodies and comments. Free-form `data-*`
values and URL path slugs can carry names; journeys, not captured HTML, supply href-based locators. The same
test-hook names are locator attributes on the journey side (XPath/CSS allowlist, the gate's stable set); any other
`data-*` literal is data there too.

### What `leak_check.py` collects from `01-Resources/raw/` (or `--raw`)

- Journeys: every `value`; text and text-like attribute literals in `xPath`, `allPossibleXPaths` and
  `iframeXPath` that `classify_text` replaces; every `@value` literal; other attribute literals that
  `is_dynamic_id`; `linkText` visible text (all of it); dynamic `id`/`name`/`className` values and tokens;
  `stepName`s that `safe_step_name` rejects; URL query and fragment values (decoded and raw; Safe Links unwrapped
  and its own query values collected) and dynamic URL path / route-fragment segments.
- HTML: text nodes `classify_text` replaces (also whitespace-collapsed); every attribute value
  `afcore.attr_literal_kind` calls data (`value`, text-like attributes the text rule replaces, `role`/`for` values
  that fail their rule, every `data-*` that is not a test hook, any dynamic value); `href`/`src` query/fragment
  values and dynamic path segments; dynamic `id`/`name`/class/`data-*` tokens.
- `sanitize_html.py` uses the same parser and predicates, plus a parity safety net: a kept text, attribute value
  or class token is replaced or dropped (counted as `parity_dropped`) when it, or its URL-decoded or HTML-unescaped
  form, contains any form the scan searches for (`leak_check.search_forms`) of a value collected from the same raw
  page, or when `afcore.canon` of a collected value is a substring of `canon` of the kept string or of its written
  (HTML-escaped) form. A class value is checked token by token and as the whole written value; kept text is
  checked as the joined run up to the next written tag (a dropped comment, script, style or PI does not end it).
  A final self-check searches the output with the gate's own matching (`leak_check.ValueMatcher`, both rendered views included); on a hit the
  page is sanitized strictly (every text `[text]`, only `id/name/type/role` kept, `fallback_strict=1`), and if
  that still hits nothing is written (`SanitizeError`). So a sanitized page always passes the gate run on its raw
  page. `html_inventory.py` applies the same parity check to every strategy it proposes.
- `journey_to_stepdoc.py` uses a canon-aware taint (`locator_rules.Taint`) and, before writing, searches the step
  document and the notes for every value the gate collects from the journeys with `leak_check.ValueMatcher`; any
  hit is `J4` ("output failed self-check: N values", no value named) and nothing is written.
- Values of ≥ 4 chars (not `true/false/null/none`, nor the sanitizer's marker `[text]`) are searched in every other file of the project that decodes as text (any extension or none: no NUL in the first
  8 KB, or a UTF-16/32 byte-order mark), raw and
  JSON-escaped (ASCII and non-ASCII), HTML/XML-escaped and URL-encoded (`quote`, `quote_plus`), and in canonical
  form: `afcore.canon(value)` (`unquote_plus` and `html.unescape` alternated until stable, at most 6 passes,
  zero-width characters U+200B/U+200C/U+200D/U+2060/U+FEFF and the soft hyphen U+00AD removed, whitespace
  collapsed) is searched in `canon(file text)`, computed once per file. For `.html`/`.htm`/`.xhtml`/`.mhtml` files
  two rendered views are matched by the same rules too (`leak_check.rendered_text`): view J joins the text across
  every tag with no separator, view S puts one space at every tag boundary (`<br>` and `</br>` are tags);
  comments, script and style add nothing. No tag list is involved, so it over-matches on purpose (fails closed).
  Each (file, value) pair is reported once. Raw pages and scanned files are
  decoded by their byte-order mark (`leak_check.read_text`: UTF-32/UTF-16, else UTF-8); `sanitize_html.py` and
  `html_inventory.py` read their input the same way. The scan skips
  only `<root>/01-Resources/raw` (and an explicit `--raw` folder) and the build output `target/` of a Maven project
  under `<root>/03-Implementation` (a `target` folder beside a `pom.xml`), by path, never by bare folder name:
  `.git`, `node_modules`, a `raw` or `target` folder anywhere else are scanned. **Known limits:** values shorter than
  4 characters are not searched; a `.mhtml` body that is quoted-printable or base64 is searched as written, not
  decoded; a binary file (a NUL in its first 8 KB, no UTF-16/32 BOM) is not read.
- **No silent pass.** A missing raw folder, a `--raw` that is not a folder or is the project root or one of its
  parents, or a raw folder that yields nothing, is `LK2` (warn by default, error with `--raw`). `LK2` means
  nothing was checked; report it as such.

### When

`leak_check.py <project_root>` before every phase gate, every hand-off to another skill or person, every commit,
the final phase, and every reply that reports a change. Run it even when asked to skip it.

## Rule 4 — Contracts

The schemas in `references/contracts.md`. `validate_contract.py <file>` dispatches on the `schema` field (or the
`.md` extension) and runs after every write of a contract file; `test-cases.json` with `--stepdoc`. Run it even
when asked to skip it; a red result blocks the hand-off.

## Rule 5 — Traceability

REQ → TC through `cases[].reqs`; REQ → step through `steps[].reqs`; TC → automated test through the method name
prefix `tcNNN_` (AE: `tc-map.json`). `trace_check.py <project_root>` before final; phase 5 needs exit 0, so a
`draft` case left over (`TR6`, warn) blocks the final package too.

## Rule 6 — Questions

- Collect questions as `Q-nnn` (`blocking: true/false`); ask them in one batched message per gate.
- A blocking question stops the gate until the owner answers.
- Test case status (spec 7.6): a case is born `draft`; only the owner's explicit yes, at a gate or in af-test's
  one batched question about new cases, makes it `approved`. A changed case goes back to `draft`. A `draft` left
  at the end is a finding (`TR6`); ask the owner, never flip it yourself.

## Rule 7 — Honest verdicts

- Every report states which checks ran, their exit codes and findings, and what was not verified.
- Test reports end with the "does not prove" column for each layer that ran.
- `INCOMPLETE` (no failure, but a P1/P2 case skipped, a layer such as Layer B or the AE scripts not run) is never
  reported as PASS. A check that could not run is reported as not run, never as passed.

## Rule 8 — Precedence

As stated at the top of this file.
