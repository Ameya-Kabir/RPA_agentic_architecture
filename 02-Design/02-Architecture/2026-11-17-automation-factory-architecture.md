# Automation Factory: Architecture Design

| | |
|---|---|
| Date | 2026-11-17 |
| Status | Draft for owner review |
| Implements | The owner's vision: "a proper architecture to create automations effortlessly, more fluently and efficiently than it is currently" |
| Plan | `02-Design/01-Plans/2026-11-17-automation-factory-plan.md` |

---

## 1. Intent

Today an AutomationEdge automation is built by hand-carrying a requirement through analysis, design, authoring and
testing, and only the AE authoring part has skills (`ae-automation-designer`, `ae-workflow-gen`,
`ps-workflow-standards`, plus domain skills such as `epic-referral-bots`). Everything before authoring (requirements,
test cases, gaps, corner cases, technology choice) and every non-AE output (Java + Selenium, Playwright) is done
ad hoc.

**Automation Factory** is a set of Claude Code skills, packaged as one plugin, that lets an agent take **any**
automation project from its input (a BRD, a Step Document, or a recorded UI journey / HTML source) to a tested final
solution, through five phases:

1. Requirements: documentation, test cases, missing points, corner cases.
2. Design: design documentation and the choice of the best technology.
3. Implementation in the chosen technology.
4. Simulated testing: run the test cases, find cases nobody thought of, loop back to 3.
5. Final solution.

The deliverable is the **skill system** (skills, contracts, scripts, knowledge layers). It never contains a specific
project. The Epic journey files in `01-Resources/EG_Journey/` are sample *inputs* for testing the system, not a
project to build.

**Long-term vision (not built now):** every phase runs as its own agent and the whole pipeline runs without a human.
The design keeps that door open (section 13); this release ships skills.

## 2. Goals, non-goals, anti-goals

**Goals**

- G1. One entry point (`af-orchestrator`) that takes any of the three input modes, alone or combined.
- G2. Every phase writes its result to a file with a fixed format, so any phase can be re-run, reviewed, or entered
  part-way through, and a future agent can own it.
- G3. Output priority: Java + Selenium (default) > Playwright > AutomationEdge workflows, decided per project by a
  written rubric that the owner can override.
- G4. A skill that writes a Step Document from an existing AE workflow (`.psw`/`.psp`), so existing workflows become
  knowledge and can be regenerated in another technology.
- G5. Two knowledge layers: **global** (used every time) and **project-specific** (found at run time).
- G6. Simulated testing for every output technology, with an automatic fix loop and a search for unthought cases.
- G7. Reuse the existing AE skills unchanged.

**Non-goals (this release)**

- Running a generated automation against a live portal. The final report gives the command; the owner runs it.
- Agents (`.claude/agents/`), parallel phases, unattended runs. Prepared for, not built.
- Playwright in TypeScript/Node. Playwright is generated with its Java binding (section 9.2).
- Step Documents from existing Java/Playwright code (only from AE workflows in this release).
- Changing `ae-automation-designer`, `ae-workflow-gen`, `ps-workflow-standards` or `epic-referral-bots`.

**Anti-goals (failure even if it "works")**

- A recorded value from a journey or HTML capture (user id, OTP, patient value, e-mail address) appears in any
  file the factory writes. Journey files carry such values today (`Epic_Login.json`, `Epic_OTP.json`, and the
  "Get Value" journeys).
- Selectors hard-coded in Java/Playwright source instead of one locator file generated from the Step Document.
- A phase that silently drops a stated requirement (every REQ must trace to a test case and a step, or be flagged).
- A "pass" verdict that hides what the simulation cannot prove.
- One huge skill: each skill does one phase or one job.

## 3. Constraints

- Platform: Windows 11, Git Bash + PowerShell. Paths can contain `[` `]` (the workspace does).
- Toolchain present: Java 26 JDK, Python 3.13, Git 2.50, Chrome. **Missing: Maven, Node.** The owner has no admin
  rights but open internet: Maven comes through the Maven Wrapper per user (D15). Node is not needed (section 9.2).
- Scripts: Python standard library only, run as `python -I -B`, tests with `unittest` (the convention of
  `ps-workflow-standards/scripts/tests`).
- Existing skills are user skills in `~/.claude/skills/`. The factory refers to them by name and, for scripts, by
  path `~/.claude/skills/<skill>/scripts/` (overridable with env var `AF_SKILLS_HOME`).
- Credentials and PHI rules of `ps-workflow-standards` and `epic-referral-bots` apply to every technology.

## 4. Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | One `automation-factory` skill with references per phase and technology | Easy to trigger; huge context; phases not reusable; adding a technology edits the core | Rejected |
| **B** | **Orchestrator + one skill per phase + generator per technology + knowledge layers, contracts on disk** | More skills to keep in step; needs strict file contracts | **Chosen by the owner** |
| C | B, with each phase as a separate agent | Fresh context per phase, parallel testing; higher cost, cold starts | Owner's long-term target; section 13 keeps B compatible |

## 5. Architecture overview

```
                                af-orchestrator
          (input-mode detection · project workspace · af-state.json · gates · loop control · final package)
                                       │
   ┌──────────────── Phase 0: INTAKE ──┴──────────────────────────────────────────────┐
   │ af-intake        BRD (.md/.docx/.pdf) · Step Document · UI journey (.json) · HTML │
   │                  → sanitized inputs + DRAFT step-document.json + locators         │
   │ af-stepdoc-from-workflow   existing .psw/.psp → step-document.json (reusable KB)  │
   └────────────────────────────────────┬─────────────────────────────────────────────┘
                                        ▼
   Phase 1  af-requirements    → requirements.md (REQ/GAP/ASM/Q ids) · test-cases.json · step doc reviewed
                                        ▼   GATE 1 (owner approves requirements + answers blocking questions)
   Phase 2  af-design          → design.md (modules, contracts, technology decision with rubric scores)
                                        ▼   GATE 2 (owner approves design + technology)
   Phase 3  generator by technology
            ├─ af-gen-java-selenium   (default)  → Maven project
            ├─ af-gen-playwright                 → Maven project (Playwright for Java)
            └─ AE bridge: ae-automation-designer → ae-workflow-gen (existing, unchanged)
                                        ▼
   Phase 4  af-test            → simulation per technology · trace check · new cases ──┐
                                        ▲                                              │ fails or new cases
                                        └────── back to Phase 3 (max 3 iterations) ────┘
                                        ▼   all P1/P2 cases pass, trace clean
   Phase 5  af-orchestrator (final) → 05-Final_Solution: package, final-report.md, traceability.md, kb-proposals.md

   Knowledge used by every phase:
     af-standards-core (global, technology-neutral)
       + technology pack (af-gen-java-selenium/references, af-gen-playwright/references, ps-workflow-standards for AE)
       + project knowledge (a domain skill such as epic-referral-bots, and/or <project>/02-Design/kb/)
```

**The hub is the Step Document.** Every input mode converges on `step-document.json`; every generator, the tester
and `af-stepdoc-from-workflow` read or write it. N inputs + M outputs need N + M converters, not N × M.

## 6. Skill catalog

All skills live in one plugin, `automation-factory`, so they install and version together. Names carry the prefix
`af-`.

| Skill | Phase | Job | Reads | Writes | Scripts |
|---|---|---|---|---|---|
| `af-orchestrator` | all | Entry point. Detects input mode(s), creates/opens the project workspace, keeps `af-state.json`, runs phases in order, enforces gates and the test loop, produces the final package | inputs, all contracts | workspace, `af-state.json`, `05-Final_Solution/*` | `af_state.py`, `init_workspace.py`, `package_final.py` |
| `af-standards-core` | all | Global rules for every technology (section 10.1). Loaded by every other `af-` skill | – | – | `trace_check.py`, `leak_check.py`, `validate_contract.py` |
| `af-intake` | 0 | Turns each input into sanitized inputs and a **draft** Step Document. Modes: `brd`, `stepdoc`, `journey`, `html` (combinable: journey + html + brd for one project) | `01-Resources/raw/*` | `01-Resources/sanitized/*`, `02-Design/step-document.json` (draft), `02-Design/intake-notes.md` | `journey_to_stepdoc.py`, `html_inventory.py`, `sanitize_html.py`, `render_stepdoc.py` |
| `af-stepdoc-from-workflow` | KB / 0 | Writes a Step Document from an existing `.psw`/`.psp` (plain XML) | AE workflow folder | `step-document.json` + `.md` | `psw_to_stepdoc.py` |
| `af-requirements` | 1 | Requirements, test cases, gaps, corner cases, open questions; reviews the draft Step Document against them | step doc draft, BRD, KB | `requirements.md`, `test-cases.json`, reviewed step doc | (uses core scripts) |
| `af-design` | 2 | Module design, contracts, error handling, **technology decision** by rubric (section 8); for AE writes the `ae-automation-designer` handoff | requirements, test cases, step doc, KB | `design.md` (+ `<project>-design.md` for AE) | `tech_score.py` |
| `af-gen-java-selenium` | 3 | Generates/updates the Maven + Selenium project from step doc + design; owns the Java technology pack | step doc, design, test cases | `03-Implementation/java-selenium/` | `emit_locators.py`, `scaffold_java.py` |
| `af-gen-playwright` | 3 | Same for Playwright for Java | same | `03-Implementation/playwright/` | reuses `emit_locators.py`, `scaffold_java.py --flavor playwright` |
| `af-test` | 4 | Simulated testing per technology, failure → case mapping, unthought-case search, loop decision | implementation, test cases, step doc | `04-Testing/iteration-N/*`, new cases appended to `test-cases.json` | `make_fixtures.py`, `surefire_summary.py`, `ae_cases_bridge.py` |

AE output reuses `ae-automation-designer` → `ae-workflow-gen` under `ps-workflow-standards` and the domain skill.
No AE generator is written.

### 6.1 Combining several journeys into one Step Document

A project produces **one** Step Document from all its journey files. Recorded journeys overlap (a
"login-to-patient-information" journey repeats what the "login", "OTP" and "open patient" journeys record) and
carry no page-boundary events.

1. **Order.** Files are processed in the order given. The owner may give that order, with optional module names, in
   `01-Resources/raw/journeys.json`: `{"order": [{"file": "Login.json", "module": "MOD_login"}, …]}`. Without the
   manifest, the order is the order of the command line, and intake asks the owner (`Q-`) to confirm it.
2. **One module per file.** Each file starts as one module candidate: `MOD_` + snake_case of the file stem, or the
   manifest name.
3. **Overlap removal.** An element's signature is its frame chain plus its best stable strategy. When a later file's
   actions begin with (or contain) the full action-signature sequence of an earlier module, that run is replaced by
   `call <earlier module>`. Example: `LoginToPatientInformation` becomes `call MOD_login`, `call MOD_otp`, then its
   own remaining steps. Sequences are compared on signatures, never on values.
4. **Near-duplicates.** Two files whose signature sequences are ≥ 60 % equal, **or** whose file stems differ only by
   a suffix (`_new`, `_old`, `_copy`, `_v<n>`, a 6–8 digit date; case-insensitive), are both kept. Example:
   `Sort` / `Sort_NEW`. Intake raises a `Q-` asking which one is current, and does not guess. Asking costs the
   owner one answer; a wrong guess costs a wrong bot. (Lowered from 80 % on 2026-11-22: real recordings of the same
   screen compared at 0.44–0.67.)
5. **Parameters per recorded value.** Within a module, every strategy that carried the same recorded literal shares
   one parameter, named after its locator (`<locator>_text`, `_2` … on a clash). The literal-to-parameter mapping
   lives only in memory during conversion and is never written.
6. Events with no `eventType` (value echoes) are dropped and counted in `intake-notes.md`.

### 6.2 Why one intake skill, not three

The three input modes share sanitizing, locator ranking and the Step Document writer, and a single project often
combines them (a BRD plus journeys plus HTML captures). One skill with a reference per mode keeps the shared rules in
one place. A future intake agent maps to it 1:1.

## 7. Project workspace and contracts

### 7.1 Workspace layout (one per automation project)

The layout mirrors the owner's own folder convention:

```
<project_root>/
  af-state.json
  01-Resources/
    raw/                 # inputs as given (git-ignored; may contain identifiers)
    sanitized/           # what every later phase reads
  02-Design/
    intake-notes.md
    requirements.md
    test-cases.json
    step-document.json   # source of truth
    step-document.md     # rendered from the JSON, never edited by hand
    design.md
    kb/                  # optional project-specific knowledge (section 10.3)
  03-Implementation/
    java-selenium/ | playwright/ | ae/
  04-Testing/
    iteration-1/ iteration-2/ ...   # reports, surefire summaries, new-cases.md
  05-Final_Solution/
    final-report.md  traceability.md  kb-proposals.md  <package>
```

`init_workspace.py <project_root> --name <ProjectName>` creates it, writes `.gitignore` (`01-Resources/raw/`,
`**/target/`, `**/*.log`, `**/screenshots/`) and an initial `af-state.json`.

### 7.2 Identifiers (shared by every contract)

| Prefix | Meaning | Written by |
|---|---|---|
| `REQ-001` | requirement | af-requirements |
| `GAP-001` | missing point in the input | af-requirements |
| `ASM-001` | assumption made | af-requirements, af-design |
| `Q-001` | open question for the owner (`blocking: true/false`) | any phase |
| `TC-001` | test case | af-requirements, af-test (new cases) |
| `MOD_<snake>` | module (one job) | af-intake, af-requirements |
| `MOD_<snake>.S010` | step (numbered in tens so steps can be inserted) | af-intake |
| `LOC_<snake>` | locator | af-intake |

### 7.3 `af-state.json` (schema `af-state/1`)

```json
{
  "schema": "af-state/1",
  "project": "Sample_Portal_Intake",
  "input_modes": ["journey", "html"],
  "target": null,
  "phase": "intake",
  "gates": {"requirements": {"status": "pending", "mode": "human"},
            "design":       {"status": "pending", "mode": "human"}},
  "iteration": 0,
  "max_iterations": 3,
  "kb": {"domain_skills": ["epic-referral-bots"], "local": "02-Design/kb"},
  "history": [{"at": "2026-11-17T10:00:00Z", "phase": "intake", "event": "started"}]
}
```

- `phase` ∈ `intake, requirements, design, implement, test, final, done`.
- `target` ∈ `java-selenium, playwright, ae`, set when gate 2 passes.
- Legal moves: `intake→requirements→design→implement→test→final→done`; `test→implement` while
  `iteration < max_iterations`; any phase → an earlier phase on owner request (logged). `design→implement`
  needs `gates.design.status == "approved"`; `requirements→design` needs `gates.requirements.status == "approved"`.
- `gates.*.mode` is `human` in this release. `auto` is reserved for the agentic release (section 13);
  `af_state.py` rejects `auto` today.
- `af_state.py` subcommands: `init`, `show`, `advance <phase>`, `approve <gate>`, `iterate`, `log <event>`,
  `domain-skills <a,b|none>` (sets `kb.domain_skills` to the owner's choice, names validated against the installed
  skills, logged). Every write validates the schema and the move.

### 7.4 Step Document (schema `af-stepdoc/1`) — the hub

Machine form is JSON (stdlib-parseable, diffable). `render_stepdoc.py` produces the Markdown for humans.

```json
{
  "schema": "af-stepdoc/1",
  "meta": {"project": "Sample_Portal_Intake", "status": "draft",
           "sources": [{"kind": "journey", "file": "01-Resources/sanitized/Login.json"}]},
  "process": {
    "name": "Sample_Portal_Intake",
    "purpose": "Read new referrals from the portal in-basket and capture patient details",
    "trigger": "schedule",
    "parameters": [
      {"name": "portal_url", "type": "string", "required": true, "secret": false, "description": "Login page"},
      {"name": "portal_credentials", "type": "credential", "required": true, "secret": true, "description": "Portal user"}
    ],
    "outputs": [{"name": "patient_name", "type": "string", "description": "From the detail page"}]
  },
  "locators": {
    "LOC_user_id": {
      "description": "User ID field",
      "frames": [],
      "strategies": [{"by": "id", "value": "Account_ID"},
                     {"by": "xpath", "value": "//form[@name='loginForm']//input[@name='Account_ID']"}],
      "source": "journey:Login.json#0"
    }
  },
  "modules": [
    {"id": "MOD_login", "name": "Login", "role": "portal", "description": "Sign in to the portal",
     "inputs": ["portal_url", "portal_credentials"], "outputs": [], "on_error": "abort",
     "steps": [
       {"id": "MOD_login.S010", "action": "navigate", "value": "${portal_url}", "reqs": ["REQ-001"]},
       {"id": "MOD_login.S020", "action": "set_value", "locator": "LOC_user_id",
        "value": "${portal_credentials.username}", "reqs": ["REQ-001"]},
       {"id": "MOD_login.S030", "action": "decision", "condition": "present:LOC_otp_code",
        "branches": [{"when": "true", "goto": "MOD_otp"}, {"when": "false", "goto": "next"}], "reqs": ["REQ-002"]}
     ]}
  ],
  "flow": ["MOD_login", "MOD_inbox", "MOD_patient_details"],
  "open_questions": [{"id": "Q-001", "text": "What ends the run when the in-basket is empty?", "blocking": true}]
}
```

**Closed action vocabulary** (`validate_contract.py` rejects anything else):
`navigate, click, set_value, get_value, select_option, keypress, scroll, wait, assert, decision, loop, call,
extract_table, download, upload, api_call, db_query, file_op, mail_read, mail_send, custom`.

- `custom` carries a free-text `description` and is listed in the design for review (the escape hatch).
- `wait` has `condition` (`visible|present|absent|clickable|text:<x>`) and `timeout_s`.
- `loop` has `over` (`rows:LOC_x` or `param:x` or `count:n`), `body` (a module id) and `max`.
- `call` has `module`; `decision` has `condition` and `branches` (`goto` = step id, module id, `next`, `end`, `abort`).
- Frames are part of the **locator** (`frames`: outermost first, each a strategy), never a step. Generators switch
  frames themselves.
- Strategy `by` ∈ `id, name, css, xpath, text` for elements; frames may also use `index` (from the recorder's
  `iframeIndices` when no `iframeXPath` exists). At most 4 strategies per locator, most stable first; an absolute
  XPath (`/html/body/...`) is allowed only as the last strategy.
- `value` never holds a literal recorded value: only `${parameter}`, `${parameter.field}`, `${output_name}`, or an
  invented constant the owner approved (marked `"literal": true`).
- **Owner literals** (top-level `"owner_literals": ["Sign Out", "Logout"]`, optional): fixed UI words the owner
  approved, typically link texts that intake had to parameterize (section 12). Only the owner adds an entry, at a
  gate; af-requirements then rewrites the parameterized strategy with the literal word and removes the parameter.
  Each entry is ≤ 40 chars, has no digit and no `@`, and is not `is_dynamic_id` (`validate_contract.py` `V15`).
  `leak_check.py` treats a collected value that **exactly** equals an owner literal as not recorded data; anything
  else (a longer string containing it, a near match) is still checked.

### 7.5 `requirements.md`

Markdown with fixed sections and ID tables that scripts parse with `^\| (REQ|GAP|ASM|Q)-\d{3} \|`:

```
# <Project> — Requirements
## 1. Scope          (in / out)
## 2. Requirements   | ID | Requirement | Source | Priority (P1–P3) |
## 3. Gaps           | ID | What is missing | Why it matters | Proposed answer |
## 4. Assumptions    | ID | Assumption | Reason |
## 5. Corner cases   (prose; each one becomes a TC)
## 6. Open questions | ID | Question | Blocking |
```

### 7.6 `test-cases.json` (schema `af-testcases/1`)

```json
{
  "schema": "af-testcases/1",
  "cases": [
    {"id": "TC-001", "title": "Login with valid credentials reaches the in-basket",
     "reqs": ["REQ-001"], "kind": "happy", "priority": "P1", "origin": "requirements",
     "inputs": {"portal_url": "http://localhost/fixture/login.html"},
     "page_states": {"LOC_otp_code": "absent", "LOC_inbox_rows": "rows:3"},
     "expected": "Flow ends on MOD_inbox with 3 rows read", "status": "approved"}
  ]
}
```

- `kind` ∈ `happy, negative, edge, corner, regression`. `origin` ∈ `requirements, test-iteration-<n>`.
- `status` ∈ `draft, approved`. A case is born `draft`; only the owner's explicit yes (at a gate, or in af-test's
  one batched question about new cases) makes it `approved`. A `draft` case left at the end is a finding
  (`trace_check.py` `TR6`, warn) and blocks the final package.
- `page_states` drive both test layers (section 11): `present | absent | rows:<n> | value:<invented> | error:<type>`
  where `<type>` ∈ `timeout, stale, not_clickable, session_expired`.
- Inputs and values are **invented**; `leak_check.py` fails if any value equals a value recorded in a raw input.

### 7.7 Traceability

- REQ → TC: `cases[].reqs`. REQ → step: `steps[].reqs`.
- TC → automated test: a Java/Playwright test method is named `tcNNN_<camelCaseTitle>` (e.g.
  `tc001_loginReachesInbox`). The method-name prefix is the one binding: surefire reports keep method names, and
  `trace_check.py` scans test sources for `void tc(\d{3})_`. Layer A and Layer B may both have a method for the same
  TC. AE uses `04-Testing/iteration-N/tc-map.json` written by `ae_cases_bridge.py`.
- Results of one iteration: `04-Testing/iteration-N/results.json`, schema `af-results/1`:
  `{"schema": "af-results/1", "iteration": N, "environment": {"maven": true, "browser": true},
  "cases": {"TC-001": "pass" | "fail" | "skip"}, "verdict": "PASS" | "FAIL" | "INCOMPLETE"}`. A TC fails if any of
  its methods fails, is `skip` only if all its methods skipped. `INCOMPLETE` = no failure but at least one P1/P2 TC
  skipped (e.g. no browser for Layer B) — never reported as PASS.
- `trace_check.py <project_root>` reports: REQ without TC, REQ without step, TC without test, test without TC, TC
  failing in the latest iteration. Exit 0 clean, 1 gaps. Phase 5 needs exit 0.

### 7.8 `design.md`

Sections: Summary · Technology decision (rubric table from `tech_score.py`, the chosen target, override noted) ·
Modules (each `MOD_` with role, inputs, outputs, error handling, what it maps to in the target) · Parameters and
secrets · Result convention (Complete / Diverted / Failure, same words as AE) · Error and retry policy · Test strategy
(which TCs at which layer) · Decisions (`ASM-`) · Open questions. For target `ae`, af-design **also** writes
`<project>-design.md` from `ae-automation-designer/assets/design-doc-template.md` with the handoff marker
`<!-- ae-design-handoff:v1 | shape: … | main: … -->`, so `ae-workflow-gen` treats it as an authoritative plan.

## 8. Technology selection rubric (`af-design`, `tech_score.py`)

Order of decision:

1. Owner's explicit choice → that technology (recorded as an override).
2. The project knowledge layer declares a target (e.g. a domain skill whose bots are AE and whose modules the project
   reuses) → that technology.
3. Otherwise score. `tech_score.py` takes a JSON of yes/no facts that af-design fills from the requirements and step
   doc, and prints the table and the winner:

| Fact (yes = points to) | Java+Selenium | Playwright | AE |
|---|---|---|---|
| Base priority (owner's order) | +3 | +2 | +1 |
| Legacy framesets / nested iframes / IE-mode pages | +2 | | +1 |
| SPA with heavy async rendering, shadow DOM | | +3 | |
| Needs network interception, multi-tab/popup handling, download events | | +2 | |
| ≥ 50 % of steps are non-UI (`db_query`, `mail_*`, `file_op`, `api_call`) | | | +3 |
| Existing AE modules (catalog) cover ≥ 50 % of modules | | | +3 |
| Must run on the AE agent with AE scheduling/credential vault and no JVM deploy path | | | +4 |
| Reuses an existing Java/Selenium code base or KB | +2 | | |

Ties break by base priority. The full table and the facts go into `design.md`. The numbers live in
`af-design/references/tech-rubric.json`, not in the script.

## 9. Generated project shapes (technology packs)

### 9.1 Java + Selenium (default)

Defaults (owner can override per project; stored in `af-gen-java-selenium/references/java-defaults.json`):
Maven, `maven.compiler.release` 17, Selenium 4 (latest stable at build time, pinned in the pack), JUnit 5,
SLF4J + Logback, Jackson for JSON, Maven Shade for a runnable jar.

```
java-selenium/
  pom.xml
  src/main/java/<base>/
    App.java                    # CLI entry: --config <file>; exit codes 0 Complete, 2 Diverted, 1 Failure
    config/AppConfig.java       # properties file + env vars; secrets ONLY from env (AF_<NAME>) or a vault hook
    core/DriverFactory.java     # Chrome, headless flag, download dir; Selenium Manager resolves the driver
    core/Locators.java          # loads locators.json; tries strategies in order; switches frame path; logs which matched
    core/Waits.java             # explicit waits only (no Thread.sleep in flows)
    core/Retry.java             # bounded retry for stale/not-clickable
    core/Result.java            # Complete / Diverted / Failure + message
    pages/<Module>Page.java     # interface per portal module
    pages/selenium/Selenium<Module>Page.java   # implementation, uses Locators only
    flows/<Module>Flow.java     # business logic per module, depends on page INTERFACES
    flows/MainFlow.java         # orchestration in step-doc "flow" order
    model/<Output>.java         # records for outputs
  src/main/resources/locators.json   # generated from step doc by emit_locators.py — never hand-edited
  src/test/java/<base>/
    flows/*FlowTest.java        # Layer A: fake pages driven by page_states, one @Test per TC
    pages/*PageFixtureTest.java # Layer B: fixture pages in headless Chrome
    fakes/Fake<Module>Page.java
  src/test/resources/fixtures/*.html
```

Rules in the pack (`references/java-selenium-standards.md`): one Page interface + one implementation per portal
module; flows never import Selenium; no selector strings outside `locators.json`; explicit waits; every public flow
method returns `Result`; every TC has at least one test method named `tcNNN_…`; module size limits mirror the AE ones (a flow
class ≤ 300 lines, a page class ≤ 400 lines; warn at the value, fail at 1.5×); logging never prints a parameter whose
`secret` is true or any `get_value` output.

The jar can run standalone (scheduler) or be called from an AE workflow through a Shell/Process step; the final
report shows both commands.

### 9.2 Playwright

Playwright **for Java** (`com.microsoft.playwright`), same Maven layout, same `locators.json`, same layering and
tests. Differences live in `af-gen-playwright/references/playwright-standards.md`: `frameLocator` chains from the
locator `frames`, auto-waiting instead of `Waits`, `Download` events for `download`, tracing on failure. Reason: one
toolchain (Maven/JDK, already the house stack), one shared core design, no Node on the machines.

### 9.3 AutomationEdge

No new generator. af-design writes the AE handoff design; `ae-automation-designer` and `ae-workflow-gen` author;
`ps-workflow-standards` checks. The Step Document → AE mapping is a table in `af-design/references/ae-mapping.md`:

| Step doc action | AE step type (prefix) |
|---|---|
| click | ClickStep (`WC_`) |
| set_value | SetTextStep (`WSV_`) |
| get_value | GetTextStep (`WGV_`) |
| wait | WaitUntil (`WU_`) |
| decision | FilterRows (`FR_`) / ConditionsStep (`WEC_`) |
| call | WorkflowExecutor (`WE_`) |
| loop | LoopTableStep (`WT_`) / LoopStart (`LS_`) |
| db_query | DynamicSQLRow (`DSR_`) / TableInput (`TI_`) |
| api_call | AdvancedRestClient (`ARC_`) |
| mail_send / mail_read | Office365_SendEmail (`SM_`) / Office365_EmailMessageInput (`EM_`) |
| custom | ScriptValueMod (`MJS_`) or UserDefinedJavaClass (`UDJC_`) |
| locator frames | SwitchFrameStep (`WSF_`) before the step |

`af-stepdoc-from-workflow` uses the same table in reverse.

## 10. Knowledge base

### 10.1 Global layer: `af-standards-core`

Technology-neutral rules, taken from what `ps-workflow-standards` already teaches but stated without AE terms:

1. Modules: one job each; orchestration separate from portal work; size limits per technology pack.
2. Names: parameters/outputs/fields lower snake_case, one name per idea, no client or bot names, credentials end
   `_credentials`.
3. Secrets and PHI: never in a file, log, note, test, fixture, report or commit; credentials only as secret
   parameters; recorded values replaced at intake; `leak_check.py` before every phase gate and before final.
4. Contracts: the schemas in section 7; `validate_contract.py <file>` validates by `schema` field. **Deliberate
   exception to the precedence below:** running `validate_contract.py` after a contract write and `leak_check.py`
   before a gate or hand-off cannot be waived by anyone, the owner included (both are read-only and take seconds).
   The owner may still decide what to do about a finding.
   - Owner literals: the owner may mark a fixed UI word or an invented constant as `"literal": true` (spec 7.4,
     section 12). That is classifying UI chrome, not lifting rule 3; it never applies to user ids, one-time codes,
     e-mail addresses, patient data or dynamic ids.
5. Traceability: section 7.7; `trace_check.py` before final.
6. Questions: batch them; one message per gate; blocking questions stop the gate.
7. Honest verdicts: every test report states what the simulation cannot prove.
8. Precedence (below).

**Precedence:** security/PHI rules in core are absolute. Then: the owner's explicit instruction > the technology
pack (Java pack, Playwright pack, `ps-workflow-standards` for AE) > the global core's other rules > project knowledge
for *rules*. Project knowledge is the authority for *facts* (portal behaviour, selectors, client values, existing
modules). This matches the order `ps-workflow-standards` already states for AE.

`ps-workflow-standards` stays as it is and *is* the AE technology pack. The core restates its technology-neutral
principles; it does not move or edit them.

### 10.2 Technology packs

`af-gen-java-selenium/references/`, `af-gen-playwright/references/`, and `ps-workflow-standards` for AE.

### 10.3 Project layer (found at run time)

The orchestrator looks, in order:

1. `af-state.json → kb.domain_skills` (owner names them, e.g. `epic-referral-bots`): loaded like any skill; its UI
   reference, module catalog and quirks feed intake (locator hints), requirements (known corner cases) and design
   (reuse).
2. `<project_root>/02-Design/kb/*.md`: free-form notes for a project with no domain skill yet.

**The knowledge base grows** through `05-Final_Solution/kb-proposals.md`: new locators, quirks, reusable modules and
corner cases discovered during the project, in the shape of the domain skill (`af-orchestrator/assets/domain-kb-template/`
mirrors `epic-referral-bots`: `SKILL.md`, `references/overview.md`, `ui-reference.md`, `playbook.md`,
`module_catalog.md`). The owner promotes them; the factory never edits a domain skill by itself.

Existing workflows become knowledge through `af-stepdoc-from-workflow`: a converted `.psw` gives a reviewed Step
Document that can seed a new project in any technology (e.g. move an AE portal module to Java).

## 11. Simulated testing (`af-test`)

| Technology | Layer | What runs | Proves | Does not prove |
|---|---|---|---|---|
| Java / Playwright | A — flow logic | JUnit, flows with fake pages whose behaviour comes from each TC's `page_states` | every decision outcome, error and retry path, result convention, output mapping | anything about real pages |
| Java / Playwright | B — fixture pages | JUnit, real page implementations in headless Chrome against `fixtures/*.html` | every locator resolves (incl. frame path), set/get round-trip, waits fire, table extraction | that the real portal matches the fixtures |
| AE | back end | `ps-workflow-standards/scripts/simulate_flow.py` with cases written from TCs by `ae_cases_bridge.py` | wiring, variables, scripts, routing | UI behaviour (stubs) |

**Fixtures.** Preferred: sanitized HTML captured by the owner (`html` intake mode). Otherwise `make_fixtures.py`
synthesizes one page per module from the locator strategies: `id`, `name`, `css` with simple selectors, and XPath of
the form `//tag[@a='v' and @b='w']`, optionally under `//form[@name='x']//`, and the `frames` chain as nested
`<iframe srcdoc>`. A locator it cannot synthesize is reported (`UNSYNTH`) and its Layer B test is marked skipped with
the reason — never silently passed.

**Loop (per iteration N):**

1. Generate/refresh fixtures; run `mvn -q -B test` (or the AE simulator).
2. `surefire_summary.py` → per-TC pass/fail/skip in `04-Testing/iteration-N/results.json`.
3. Failures are classified: *code defect* (fix in phase 3), *test defect* (fix the test), *spec defect* (raise `Q-`
   and stop the loop for the owner).
4. Unthought-case search: apply `af-test/references/case-heuristics.md` (empty results, single row, pagination,
   timeouts, stale elements, session expiry, 2FA prompt, unexpected popup/alert, duplicate records, special
   characters, date/locale formats, partial download, re-run after crash/idempotency, concurrent runs) to the step
   doc; each new relevant case is appended with `origin: test-iteration-N` and listed in `new-cases.md`.
5. Exit when: all P1 and P2 TCs pass, no new P1/P2 case was added this iteration, `trace_check.py` exit 0,
   `leak_check.py` exit 0 (`LK2`, no recorded values, is accepted only when the input modes are `brd`/`stepdoc`). Else `af_state.py iterate` and back to phase 3. After `max_iterations` (3) stop and
   report to the owner with the open failures.

Every report ends with the "does not prove" column for the layers that ran, and the command to run the automation
against the real system (owner's action, UAT first).

## 12. Security and data handling

- **Journey sanitizing** (`journey_to_stepdoc.py`): every `value` becomes a `${name}` placeholder (name from
  `afcore.safe_step_name`, else `id`/`name`, snake_case); `Web Get Value` keeps only the output field name; the page
  URL keeps scheme + host + path, with every path segment that `is_dynamic_id` replaced by `{id}` (query and fragment
  dropped); a Microsoft Safe Links URL (`*.safelinks.protection.outlook.com`) is unwrapped to its `url` parameter and
  then reduced the same way; `linkText` HTML is reduced to its visible text when `classify_text("a", …)` keeps it,
  else dropped (with the rule below, link text is never kept, so it is always dropped).
- **HTML sanitizing** (`sanitize_html.py`): keep tags and attributes used by locators (`id, name, class, type, role,
  aria-*, title, placeholder, for`, the test-hook attributes `data-testid, data-test, data-test-id, data-qa, data-cy,
  data-automation-id`, and `href`/`src` with their value **cleared**); clear `value` attributes; every attribute value
  must pass `afcore.attr_literal_kind` as "keep"; drop any `id`/`class` token/test-hook value that `is_dynamic_id`;
  every other `data-*` attribute is dropped and its value is recorded data (collected by the gate); keep text only
  where `classify_text` keeps it; replace every other text node with `[text]`; drop `<script>`/`<style>` bodies and
  comments. (Ruling 2026-11-22: free-form `data-*` values and URL path slugs can carry names; journeys, not
  captured HTML, supply href-based locators.)
- **Link text is data (ruling 2026-11-17).** `<a>` is **not** a keep tag: in the target portals patient rows are
  links, so a short, digit-free link text ("Jane Roe") is indistinguishable from a UI label ("LOG IN"). Link-based
  locators therefore become parameterized (`//a[text()='${link_text}']`); the owner marks a parameter `literal` when
  it is a fixed UI word. Safety over convenience.
- **Step names (ruling 2026-11-17).** `afcore.safe_step_name(step_name, tag_name) -> str | None` is the one rule:
  the recorder's `stepName` is trusted only when the event's `tagName` is a form or label element (`INPUT, SELECT,
  TEXTAREA, BUTTON, LABEL, TH, LEGEND, OPTION, H1–H6`) **and** it matches `^[A-Za-z][A-Za-z ]{0,30}$`; on any other
  element (TD, A, DIV, SPAN …) the step name is usually the clicked content and is treated as recorded data.
- **Recorded data inside selectors.** Journey XPaths often hold data in `text()` / `contains()` / `@title`
  predicates (names, ids, dates), and `stepName`s and element ids can carry digit runs. Rules:
  - A strategy whose literal is a *text* predicate is kept only when the literal passes `classify_text` (below) as
    `keep`. Otherwise the literal is replaced by a parameter, giving a **parameterized strategy**
    (`//td[contains(text(),'${row_key}')]`), and `row_key` becomes a step input. If nothing parameterizable remains,
    the strategy is dropped.
  - An attribute literal with a dynamic value (`is_dynamic_id`: ≥ 4 digits in a row, or a hex/UUID run ≥ 8) is never
    kept.
  - `stepName` is used for names and descriptions only when `safe_step_name` returns it; otherwise the name falls
    back to `id` → `name` → `<tag>_<n>`.
  - Text-like attribute predicates (`@title, @alt, @placeholder`, and **every `aria-*` attribute not in
    `afcore.ARIA_TOKEN_ATTRS`**) follow the text rule; `@value` literals are always recorded data (like HTML `value`
    attributes). `ARIA_TOKEN_ATTRS` is a closed allowlist of enumerated, numeric and id-reference ARIA attributes
    (e.g. `aria-expanded, aria-hidden, aria-selected, aria-checked, aria-controls, aria-labelledby,
    aria-describedby, aria-level, aria-rowindex`); an ARIA attribute not on it, including future ones, is treated
    as text (ruling 2026-11-22). Test-hook `data-*` values must also contain no whitespace.
  - `@role` literals are kept only when they are a WAI-ARIA role token (a fixed list in `afcore.ARIA_ROLES`);
    any other role value is recorded data. `@for` literals are kept only when they look like an element id (no
    whitespace, not dynamic); otherwise they are recorded data. These rules hold in XPath and CSS, in the converter
    and in `leak_check.py` alike (one shared predicate, ruling 2026-11-22).
- Strategy values may contain `${param}`. Generators resolve them at run time (`Locators.find(d, id, Map params)`).
- **One classifier for both directions.** `afcore.classify_text(tag, text) -> "keep" | "replace"` is the single
  rule used by `sanitize_html.py` (what to keep), by journey sanitizing (which text literals to keep), and by
  `leak_check.py` (what counts as recorded data). The rule: keep text in `label, button, th, legend, option, title,
  h1–h6` (and text predicates on those tags) when it is ≤ 40 chars and has no digit or `@`; replace everything
  else (including all `<a>` text). So html mode can never fail its own leak check.
- `leak_check.py <project_root>` collects the recorded data from `01-Resources/raw/` (or `--raw`): journey `value`s;
  text and text-like attribute literals (`text()`, `contains`, `@title`, `@aria-label`, `@alt`, `@placeholder`) from
  every XPath in `allPossibleXPaths`/`xPath`/`iframeXPath` that `classify_text` would replace; every `@value`
  literal; the same attribute literals in `cssSelector` (`[attr='…']`, by the same rules), plus any CSS attribute
  literal whose attribute is not a stable locator attribute (`id, name, type, placeholder, title, for, role,
  aria-*` — the same set XPath strategies may use), CSS class tokens that are dynamic, and any quoted or
  pseudo-class argument outside attribute brackets (`:has-text('…')`, `:-soup-contains(…)`); `linkText` visible text that `classify_text("a", …)` replaces (all of it); dynamic attribute values and
  dynamic whitespace-separated tokens of `id`/`name`/`className`; `stepName`s that `safe_step_name` rejects; URL
  query and fragment parameter values (decoded **and** raw as written; a Safe Links `url` parameter is unwrapped and
  its own query values collected too) and dynamic URL path / route-fragment segments; HTML `value` attributes, text
  nodes `classify_text` replaces (also whitespace-collapsed), `title`/`aria-label`/`alt`/`placeholder` attribute text
  the text rule replaces, `href`/`src` query values, dynamic `id`/`class`-token/test-hook values, every other
  `data-*` value, and every attribute value `afcore.attr_literal_kind` calls "data". It keeps those
  with ≥ 4 chars and fails if any appears in any other workspace file, also in JSON-escaped (ASCII and non-ASCII),
  HTML/XML-escaped or URL-encoded (`quote` and `quote_plus`) form.
- **No silent pass.** A missing raw folder, a `--raw` that is not a folder or is the project root or one of its
  parents, or a raw folder from which nothing was collected, is a finding (`LK2`: warn by default, error when
  `--raw` was given). The scan skips `target`, `.git`, `raw`, `node_modules`, `.venv`, `__pycache__`.
- `01-Resources/raw/` is git-ignored. Samples used to test the factory are **synthetic** (section 14); the real
  `01-Resources/EG_Journey/` files are never committed and never copied into the plugin.

## 13. Path to the agentic release (prepared, not built)

- Each skill becomes the system prompt core of one agent (`agents/af-<phase>.md` in the same plugin).
- Agents communicate only through the workspace contracts and `af-state.json` — already true for skills.
- Gates switch from `human` to `auto` with explicit criteria (e.g. no blocking `Q-`, rubric margin ≥ 2); the
  orchestrator becomes a coordinator that dispatches agents and polls state.
- `af-test` Layer A and Layer B can run as parallel agents.
Nothing in this release may assume a human is reading chat between phases *except* at the two gates.

## 14. Acceptance (how we know the factory works)

1. **Script unit tests** for every script (`python -I -B -m unittest discover` per skill) on synthetic fixtures.
2. **Skill behaviour tests** per skill, written TDD-style with `superpowers:writing-skills` (baseline scenario
   without the skill, then with it), stored in `04-Testing/scenarios/`.
3. **Golden end-to-end** (`04-Testing/golden/`): a synthetic "sample portal" (static HTML: login, 2FA code in an
   iframe, in-basket list with filter/sort in a frameset, detail page) with hand-written journey files in the AE
   recorder format and a short BRD. Running the factory on it must produce a Java + Selenium project whose
   `mvn -B test` passes both layers, `trace_check.py` exit 0, `leak_check.py` exit 0.
4. **Real-input smoke** (local only, never committed): intake on all of `01-Resources/EG_Journey/*.json` together
   produces **one** valid step doc, overlapping journeys become `call`s, near-duplicates are raised as `Q-`, and
   `leak_check.py` (with the selector-literal scope of section 12) exits 0.

## 15. Decisions made by Claude (owner please check)

| # | Decision | Reason |
|---|---|---|
| D1 | Name "Automation Factory", prefix `af-`, one plugin | Groups the skills, versions them together, carries agents later |
| D2 | One `af-intake` skill with four modes | Shared sanitizer/locator logic; inputs are often combined |
| D3 | Step Document is JSON (source) + rendered Markdown | Stdlib parsing, diffable, no drift between two hand-edited forms |
| D4 | JUnit 5 (not TestNG/Cucumber); TC bound by method name `tcNNN_…` | Simplest with Maven; method names survive into surefire reports, so results map to TCs without extra config |
| D5 | Generated Java targets release 17 | Broad runtime compatibility; JDK 26 compiles it |
| D6 | Playwright via its Java binding | One toolchain, shared core, Node absent |
| D7 | Java output = standalone runnable jar, callable from AE | Works with or without AE |
| D8 | Two-layer simulation for Java/Playwright | Mirrors the AE simulator's honesty: logic proven, UI proven only against fixtures |
| D9 | Two human gates; automatic test loop, max 3 iterations | Owner keeps control of scope and technology; loop is mechanical |
| D10 | Existing AE skills untouched; `ps-workflow-standards` = AE pack | No risk to bots in production; avoids a big refactor now |
| D11 | Scripts stdlib-only Python with `unittest` | Same convention as `ps-workflow-standards` |
| D12 | Git repo root = `Automation_Architecture\` (not `D:\[Workspace]\`); plugin source at `03-Implementation/automation-factory/`; installed from a local marketplace `af-local` at `03-Implementation/`; during development loaded with `claude --plugin-dir`. `af-` skills reach the existing user skills by name and their scripts through `AF_SKILLS_HOME` (default `~/.claude/skills`) | Matches the owner's 01–05 layout and keeps unrelated client material out of git |
| D13 | One Step Document per project. Journey order comes from a manifest or the order given; overlaps become `call`s; near-duplicates go to the owner (section 6.1) | The samples overlap heavily, and guessing which of two recordings is current would be wrong half the time |
| D14 | Text predicates in selectors are kept, parameterized or dropped by one shared `classify_text` rule (section 12) | Recorded data hides in selectors, not only in `value` fields |

### Owner's answers (2026-11-17)

| # | Question | Answer → consequence |
|---|---|---|
| O1 | AE target: `ae-workflow-gen` seals every file immediately (its Rule 30), and the simulator refuses sealed files. May `af-test` unseal a scratch copy into `04-Testing/iteration-N/ae-scratch/` (git-ignored), simulate it and delete it, under one approval given at gate 2? | **Yes.** The gate-2 message still asks for this per project and records it in `af-state.json`; the copy is deleted after every iteration |
| O2 | Open internet access? | **Yes, but no admin rights.** Nothing may need an installer or a system PATH change. → D15 |

| # | Decision | Reason |
|---|---|---|
| D15 | Generated Maven projects (and the scaffold template) ship the **Maven Wrapper** (`mvnw`, `mvnw.cmd`, `.mvn/wrapper/maven-wrapper.properties`, "only-script" type). It downloads Maven into `~/.m2/wrapper` on first run. Every Maven call in the factory uses `<project>/mvnw.cmd` (Windows) / `./mvnw`, never a global `mvn`. Selenium Manager (`~/.cache/selenium`) and Playwright (`%LOCALAPPDATA%\ms-playwright`) also install per user | No admin rights on the build machines; a global Maven install is not possible there |

## 16. Left to the builder

- Exact Selenium, Playwright, JUnit, Logback, Jackson, Shade versions (latest stable at build time, pinned in the
  packs' defaults JSON).
- The XML element names of the web-gui steps for `psw_to_stepdoc.py` (read them from
  `epic-referral-bots/assets/samples/`).
- Wording of each SKILL.md and reference, within the rules above.
- Content of `case-heuristics.md` beyond the list in section 11.
- Visual design of the golden sample portal.
