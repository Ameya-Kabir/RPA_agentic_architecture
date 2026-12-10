# Contracts (normative)

Schema ids, exactly: `af-state/1`, `af-stepdoc/1`, `af-testcases/1`, `af-results/1`. `requirements.md` is
recognised by its extension. JSON is read as UTF-8 (BOM tolerated) and written as UTF-8 without BOM, `indent=2`,
`ensure_ascii=False`, trailing newline (`afcore.dump_json`).

## Workspace layout

```
<project_root>/
  af-state.json
  01-Resources/raw/          inputs as given (git-ignored; may hold identifiers)
  01-Resources/sanitized/    what every later phase reads
  02-Design/  intake-notes.md  requirements.md  test-cases.json  step-document.json  step-document.md  design.md  kb/
  03-Implementation/  java-selenium/ | playwright/ | ae/
  04-Testing/iteration-N/    reports, results.json, new-cases.md, tc-map.json (AE)
  05-Final_Solution/         final-report.md  traceability.md  kb-proposals.md  <package>
```

`step-document.md` is rendered from the JSON and never edited by hand.

## Identifiers

| Id | Meaning | Written by |
|---|---|---|
| `REQ-001` | requirement | af-requirements |
| `GAP-001` | missing point in the input | af-requirements |
| `ASM-001` | assumption | af-requirements, af-design |
| `Q-001` | open question (`blocking: true/false`) | any phase |
| `TC-001` | test case | af-requirements, af-test (new cases) |
| `MOD_<snake>` | module (one job) | af-intake, af-requirements |
| `MOD_<snake>.S010` | step, numbered in tens | af-intake |
| `LOC_<snake>` | locator | af-intake |

## `af-state.json` (`af-state/1`)

```json
{"schema": "af-state/1", "project": "Sample_Portal_Intake", "input_modes": ["journey", "html"],
 "target": null, "phase": "intake",
 "gates": {"requirements": {"status": "pending", "mode": "human"},
           "design": {"status": "pending", "mode": "human"}},
 "iteration": 0, "max_iterations": 3,
 "kb": {"domain_skills": [], "local": "02-Design/kb"},
 "history": [{"at": "2026-11-17T10:00:00Z", "phase": "intake", "event": "started"}]}
```

- `phase` ∈ `intake, requirements, design, implement, test, final, done`; `target` ∈ `java-selenium,
  playwright, ae` (null until gate 2 passes); `iteration`, `max_iterations` (default 3) non-negative integers.
- Moves: `intake→requirements→design→implement→test→final→done`; `test→implement` while
  `iteration < max_iterations`; any phase → an earlier phase on owner request (logged).
  `requirements→design` needs `gates.requirements.status == "approved"`; `design→implement` needs
  `gates.design.status == "approved"`. `approve requirements` is valid only in phase `requirements`, and `approve design`
  and `target` only in phase `design`.
- `gates.*.mode` is `human` only (`auto` is reserved and rejected). `ae_scratch_unseal` is allowed only as a
  boolean under `gates.design`.
- Written only through `af_state.py` (`init`, `show`, `advance <phase>`, `approve <gate>`, `iterate`,
  `log <event>`), which validates schema and move.

## Step Document `step-document.json` (`af-stepdoc/1`)

Top level: `schema`, `meta` (`project`, `status`, `sources[]`), `process` (`name`, `purpose`, `trigger`,
`parameters[]` with `name, type, required, secret, description`, `outputs[]`), `locators` (object keyed by
`LOC_` id), `modules[]`, `flow[]` (module ids in run order), `open_questions[]`.

```json
"LOC_user_id": {"description": "User ID field", "frames": [],
  "strategies": [{"by": "id", "value": "Account_ID"},
                 {"by": "xpath", "value": "//form[@name='loginForm']//input[@name='Account_ID']"}],
  "source": "journey:Login.json#0"}
```

```json
{"id": "MOD_login", "name": "Login", "role": "portal", "description": "Sign in to the portal",
 "inputs": ["portal_url", "portal_credentials"], "outputs": [], "on_error": "abort",
 "steps": [{"id": "MOD_login.S010", "action": "navigate", "value": "${portal_url}", "reqs": ["REQ-001"]},
           {"id": "MOD_login.S020", "action": "set_value", "locator": "LOC_user_id",
            "value": "${portal_credentials.username}", "reqs": ["REQ-001"]}]}
```

**Closed action vocabulary:** `navigate, click, set_value, get_value, select_option, keypress, scroll, wait,
assert, decision, loop, call, extract_table, download, upload, api_call, db_query, file_op, mail_read, mail_send,
custom`.

| Action | Required fields |
|---|---|
| `click`, `set_value`, `select_option` | `locator` |
| `get_value` | `locator`, `output` |
| `wait` | `condition` (`visible \| present \| absent \| clickable \| text:<x>`), `timeout_s` |
| `loop` | `over` (`rows:LOC_x`, `param:x` or `count:n`), `body` (a module id), `max` |
| `call` | `module` |
| `decision` | `condition`, `branches[]` (`when`, `goto` = step id, module id, `next`, `end` or `abort`) |
| `custom` | `description` (free text; listed in the design for review) |

- Every `locator`, and every `LOC_` named in a `condition` or `over`, must be defined in `locators`.
- Frames belong to the locator (`frames`: outermost first, each a strategy), never to a step.
- Strategy `by` ∈ `id, name, css, xpath, text`; frames may also use `index`. At most 4 strategies, most stable
  first; an absolute XPath (`/html/...`) only as the last one.
- A `${name}` in a strategy value must be a process parameter or the output of an earlier `get_value`.
- `value` never holds a literal recorded value: only `${parameter}`, `${parameter.field}`, `${output_name}`,
  or an invented constant the owner approved, marked `"literal": true`.

## `requirements.md`

Fixed sections, headings exactly:

```
# <Project> — Requirements
## 1. Scope
## 2. Requirements    | ID | Requirement | Source | Priority |      Priority is P1, P2 or P3
## 3. Gaps            | ID | What is missing | Why it matters | Proposed answer |
## 4. Assumptions     | ID | Assumption | Reason |
## 5. Corner cases    prose; each one becomes a TC
## 6. Open questions  | ID | Question | Blocking |
```

Rows are parsed with `^\| (REQ|GAP|ASM|Q)-\d{3} \|`; ids are unique per prefix.

## `test-cases.json` (`af-testcases/1`)

```json
{"schema": "af-testcases/1",
 "cases": [{"id": "TC-001", "title": "Login with valid credentials reaches the in-basket",
            "reqs": ["REQ-001"], "kind": "happy", "priority": "P1", "origin": "requirements",
            "inputs": {"portal_url": "http://localhost/fixture/login.html"},
            "page_states": {"LOC_otp_code": "absent", "LOC_inbox_rows": "rows:3"},
            "expected": "Flow ends on MOD_inbox with 3 rows read", "status": "draft"}]}
```

- `id` `TC-nnn`, unique; `reqs` non-empty list of `REQ-nnn`; `kind` ∈ `happy, negative, edge, corner,
  regression`; `priority` ∈ `P1, P2, P3`; `origin` ∈ `requirements, test-iteration-<n>`.
- `page_states` keys are defined `LOC_` ids; values `present | absent | rows:<n> | value:<invented> |
  error:<type>`, `<type>` ∈ `timeout, stale, not_clickable, session_expired`.
- New cases default to `draft` (spec 7.6).
- `status` ∈ `draft, approved`. A case is born `draft`; only the owner's explicit yes (at a gate, or in af-test's
  one batched question about new cases) makes it `approved`. A `draft` case left at the end is a finding
  (`trace_check.py` `TR6`, warn) and blocks the final package.
- Inputs and values are invented; `leak_check.py` fails on any recorded value.

## Traceability and `results.json` (`af-results/1`)

- REQ → TC: `cases[].reqs`. REQ → step: `steps[].reqs`.
- TC → test: method named `tcNNN_<camelCaseTitle>` (`tc001_loginReachesInbox`), found with `void tc(\d{3})_`.
  `tc000_` is reserved for template self-tests and ignored. AE uses `04-Testing/iteration-N/tc-map.json`.
- `04-Testing/iteration-N/results.json`:
  `{"schema": "af-results/1", "iteration": N, "environment": {"maven": true, "browser": true},
  "cases": {"TC-001": "pass" | "fail" | "skip"}, "verdict": "PASS" | "FAIL" | "INCOMPLETE"}`.
  A TC fails if any of its methods fails and is `skip` only if all skipped. `INCOMPLETE`: no failure but a P1/P2
  TC skipped, a P1/P2 TC with a skipped method, `environment.browser` false (or, for AE, `scripts_run` false); a layer
  that did not run is never reported as PASS.

## `design.md`

Sections: Summary · Technology decision (rubric table from `tech_score.py`, chosen target, override noted) ·
Modules (each `MOD_` with role, inputs, outputs, error handling, target mapping) · Parameters and secrets ·
Result convention (Complete / Diverted / Failure) · Error and retry policy · Test strategy (which TCs at which
layer) · Decisions (`ASM-`) · Open questions. For target `ae`, af-design also writes `<project>-design.md` from
`ae-automation-designer/assets/design-doc-template.md` with the marker
`<!-- ae-design-handoff:v1 | shape: … | main: … -->`.

## Scripts

Paths relative to this skill's base directory; run with `python -I -B "<skill-base>/scripts/<name>.py" …`.
Findings print as `<CODE> <severity> <path>: <message>`; exit 0 clean, 1 any error, 2 warnings only.

### `validate_contract.py <file> [--stepdoc <step-document.json>]`

| Code | Meaning |
|---|---|
| `SCH1` / `SCH2` | unknown schema / file cannot be parsed |
| `V0` | wrong type (object/list expected) |
| `V1` | schema is not `af-stepdoc/1` |
| `V2` | unknown action |
| `V3` | bad `LOC_` id, or undefined locator (step, `condition`, `over`) |
| `V4` / `V5` | duplicate step id / step id not `<MOD>.Snnn` |
| `V6` | unknown `goto` target |
| `V7` | literal `value` (a string without `${…}`, or any non-null non-string such as a number or boolean) without `"literal": true` |
| `V8` | `flow` names an unknown module |
| `V9` | bad or duplicate module id; `call`/`loop` names an unknown module |
| `V10` | action misses a required field |
| `V11` | more than 4 strategies |
| `V12` (warn) | absolute XPath not last |
| `V13` | `${name}` in a strategy is neither a parameter nor an earlier `get_value` output |
| `V14` | locator without strategies, `by` not allowed, or a frame `index` that is not a whole number (int ≥ 0 or a digit string, ≤ 9 digits) |
| `V15` | `owner_literals` not a list, or an entry that is not a string, is empty, is over 40 chars, has a digit or `@`, or is a dynamic id |
| `TCV0`–`TCV8` | test cases: schema, id, kind, page state, duplicate, no `reqs`, undefined locator (only with `--stepdoc`), bad req id / priority / status (`draft` or `approved`) / origin, wrong type |
| `ST0`–`ST6` | state: schema, phase, mode not `human`, `ae_scratch_unseal` misplaced, target, iteration counters, gates shape |
| `RS0`–`RS2` | results: schema, verdict, case statuses |
| `RQ1`–`RQ4` | requirements.md: missing section, duplicate id, REQ priority, malformed id |

### `leak_check.py <project_root> [--raw <dir>]`

`LK0` unreadable input or file, `LK1` recorded value found (message names the file and `recorded value #k
(length n)`, never the value), `LK2` nothing to check against (warn; error with `--raw`), `LK3` (warn) the step
document `<project_root>/02-Design/step-document.json` exists but fails `validate_stepdoc`, so its owner literals
are ignored. Owner literals (top-level `owner_literals` of a valid step document) are the only values dropped
from the scan, by exact case-sensitive match after `strip()`. A missing step document gives no finding and no
literals. Default raw folder:
`<project_root>/01-Resources/raw`. Exit 0 clean; 1 any error (`LK0`/`LK1`, or `LK2` with `--raw`); 2 warnings
only (`LK2` by default, `LK3`).

### `trace_check.py <project_root>`

Reads `<project_root>/02-Design/requirements.md`, `02-Design/test-cases.json` and `02-Design/step-document.json`
(spec 7.1; files at the project root are not read), test methods under `03-Implementation/*/src/test/java/`,
and `04-Testing/iteration-N/` (`results.json` of the latest iteration, `tc-map.json` of any). Each finding's
path is relative to `<project_root>` (`TR1 error 02-Design/requirements.md: REQ-003 has no test case`).

`TR0` missing or invalid input, `TR1` REQ without TC, `TR2` REQ without step, `TR3` approved TC without test,
`TR4` test method for an unknown TC, `TR5` TC failing in the latest iteration (all errors); `TR6` (warn, one
per case) TC still `draft`, not approved by the owner (a missing `status` counts as draft). Exit 0 clean, 1 any
error, 2 warnings only. The final phase needs exit 0.
