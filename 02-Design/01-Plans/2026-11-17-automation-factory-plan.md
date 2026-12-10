# Automation Factory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every task that writes or changes a SKILL.md also REQUIRES superpowers:writing-skills (baseline scenario without the skill first, then with it).

**Goal:** Build the `automation-factory` Claude Code plugin: an orchestrator, phase skills, technology generators and knowledge layers that take any automation project from a BRD / Step Document / UI journey / HTML source to a simulated-tested final solution, with Java + Selenium as the default output.

**Architecture:** Skills communicate only through files in a fixed project workspace (`01-Resources … 05-Final_Solution`) and `af-state.json`. The Step Document (`step-document.json`) is the hub every input converges on and every generator reads. Deterministic work (parsing, sanitizing, validation, tracing, scoring, scaffolding, fixture synthesis, result parsing) lives in stdlib-only Python scripts with unit tests; judgement work (requirements, design, code generation, case discovery) lives in SKILL.md instructions tested with behaviour scenarios.

**Tech Stack:** Claude Code plugin (skills), Python 3.13 stdlib + `unittest`, Java 17 target (JDK 26 present), Maven 3.9, Selenium 4, Playwright for Java, JUnit 5, Chrome (headless).

**Spec:** `02-Design/02-Architecture/2026-11-17-automation-factory-architecture.md` (read it before any task; section numbers below refer to it).

## Global Constraints

- Repo root: `D:\[Workspace]\AutomationEdge\Projects\Claude_Skills\Automation_Architecture` (path contains `[` `]` and is used as-is). Plugin root `P` = `03-Implementation/automation-factory`.
- Plugin name `automation-factory`, version `0.1.0`; every skill folder name starts `af-` and equals its frontmatter `name`.
- Scripts: Python standard library only; run as `python -I -B <script>`; tests with `unittest`; tests live in `<skill>/scripts/tests/test_*.py`.
- Never use `glob` on a path that contains the repo root (brackets are glob syntax); walk with `os.walk`/`os.scandir`.
- Read every JSON input with `encoding="utf-8-sig"`; write UTF-8 without BOM, `indent=2`, `ensure_ascii=False`, trailing newline.
- Shared helpers: `P/skills/af-standards-core/scripts/afcore.py` and `locmatch.py`. Scripts in other skills import them by inserting `os.path.join(os.path.dirname(__file__), "..", "..", "af-standards-core", "scripts")` into `sys.path`.
- Contract schema ids, exactly: `af-state/1`, `af-stepdoc/1`, `af-testcases/1`, `af-results/1`.
- Action vocabulary, exactly: `navigate, click, set_value, get_value, select_option, keypress, scroll, wait, assert, decision, loop, call, extract_table, download, upload, api_call, db_query, file_op, mail_read, mail_send, custom`.
- Strategy `by`: `id, name, css, xpath, text` (+ `index` for frames only); ≤ 4 strategies; absolute XPath only last. Strategy values may contain `${param}` (parameterized locator, spec section 12).
- One text rule everywhere: `afcore.classify_text(tag, text) -> "keep" | "replace"` (keep only in `label, button, th, legend, option, title, h1–h6` — **not** `a` — ≤ 40 chars, no digit, no `@`). One step-name rule: `afcore.safe_step_name(step_name, tag_name) -> str | None` (spec section 12). One dynamic-value rule: `afcore.is_dynamic_id(value)` (≥ 4 consecutive digits, or a hex/UUID run ≥ 8). Sanitizers and `leak_check.py` both call these; neither re-implements them.
- One Step Document per project (spec 6.1): order from `01-Resources/raw/journeys.json` when present, overlaps become `call`s, near-duplicates (≥ 80 % signature match) become `Q-`s.
- Phases, exactly: `intake, requirements, design, implement, test, final, done`. Targets: `java-selenium, playwright, ae`. `max_iterations` default 3. Gate `mode` accepts only `human`.
- Test method binding: `tcNNN_<camelCase>`; regex `void tc(\d{3})_`.
- Findings print as `<CODE> <severity> <path>: <message>`; exit 0 clean, 1 any error, 2 warnings only.
- **Never** print, log, store or commit a recorded value (journey `value`, HTML `value`/text, user id, OTP, e-mail, patient data). `01-Resources/` real inputs and every `raw/` folder are git-ignored. All test fixtures are synthetic.
- Existing skills in `~/.claude/skills/` (`ae-automation-designer`, `ae-workflow-gen`, `ps-workflow-standards`, `epic-referral-bots`) are read, never modified. Their location is `os.environ.get("AF_SKILLS_HOME", ~/.claude/skills)`.
- No admin rights on the build machine (spec D15): never use an installer, `setx` on system variables, or a global `mvn`. Every Maven call runs the project's wrapper (`mvnw.cmd` on Windows, `./mvnw` elsewhere) through one helper, `afcore.maven_cmd(project_dir: str) -> list[str]`. Maven-dependent tests are skipped (with a printed reason) when `java` is missing or the wrapper's first download fails (no network), unless `AF_REQUIRE_MAVEN=1`, which turns the skip into a failure.
- Owner's answers: AE scratch unsealing is allowed (approved per project at gate 2); internet is open.

## Review Focus

1. **Recorded values hiding outside `value`** (an id like `row_48213`, a `linkText` holding a name, a URL query, a Safe Links wrapper). Expect: none reach the step doc or any output. Pinned by `test_leak_paths_other_than_value` (Task 7) and `test_reports_never_print_value` (Task 4).
2. **The repo path itself** (`[Workspace]`, spaces). Expect: every script works on it. Pinned by `test_bracket_path` in Tasks 3, 4, 6.
3. **Real recorder quirks:** BOM, 150 KB files, value-only echo events, overlay clicks, frames given only by index. Expect: clean step doc, nothing dropped silently (dropped events counted in intake notes). Pinned by `test_bom_and_size`, `test_echo_and_overlay_dropped`, `test_frame_by_index` (Task 7).
4. **Re-running intake over a step doc the owner already reviewed.** Expect: refusal unless `--force`; `--merge` adds only new modules. Pinned by `test_reviewed_doc_not_overwritten` (Task 7).
5. **No browser / no Maven / no network for Selenium Manager.** Expect: verdict `INCOMPLETE` with the reason, never `PASS`. Pinned by `test_all_skipped_is_incomplete` (Task 18) and the Maven skip rule in Global Constraints.

---

## File map

```
Automation_Architecture/
  .gitignore                                   Task 1
  03-Implementation/
    .claude-plugin/marketplace.json            Task 1   local marketplace "af-local"
    automation-factory/
      .claude-plugin/plugin.json               Task 1
      README.md                                Task 25
      skills/
        af-standards-core/  SKILL.md, references/{core-rules.md,contracts.md}, scripts/{afcore.py,locmatch.py,validate_contract.py,trace_check.py,leak_check.py}            Tasks 2-5
        af-orchestrator/    SKILL.md, references/{phases.md,gates.md,final.md}, assets/{domain-kb-template/,final-report-template.md}, scripts/{af_state.py,init_workspace.py,package_final.py}   Tasks 6, 20
        af-intake/          SKILL.md, references/{mode-journey.md,mode-html.md,mode-brd.md,mode-stepdoc.md,sanitizing.md}, scripts/{journey_to_stepdoc.py,sanitize_html.py,html_inventory.py,render_stepdoc.py}   Tasks 7-10
        af-requirements/    SKILL.md, references/{requirements-method.md,corner-case-catalog.md}, assets/requirements-template.md   Task 11
        af-design/          SKILL.md, references/{tech-rubric.json,ae-mapping.md,design-method.md}, assets/design-template.md, scripts/tech_score.py   Task 12
        af-gen-java-selenium/ SKILL.md, references/{java-selenium-standards.md,java-defaults.json,generation-method.md}, assets/maven-template/{common,selenium,playwright}/, scripts/{scaffold_java.py,emit_locators.py}   Tasks 13-16
        af-gen-playwright/  SKILL.md, references/{playwright-standards.md,playwright-defaults.json}   Task 22
        af-test/            SKILL.md, references/{test-loop.md,case-heuristics.md,layers.md}, scripts/{make_fixtures.py,surefire_summary.py,ae_cases_bridge.py}   Tasks 17-19, 23
        af-stepdoc-from-workflow/ SKILL.md, references/reverse-mapping.md, scripts/psw_to_stepdoc.py   Task 24
  04-Testing/
    run_all_tests.py                           Task 1
    meta/test_plugin_layout.py                 Task 1
    scenarios/<skill>/{scenario.md,baseline.md,with-skill.md}   skill tasks
    golden/{sample-portal/,inputs/,brd.md,check_golden.py}       Task 21
  05-Final_Solution/{INSTALL.md,CHANGELOG.md}  Task 25
```

---

## Milestone 0 — Foundation

### Task 1: Repository, plugin skeleton, test runner

**Files:**
- Create: `.gitignore`, `03-Implementation/.claude-plugin/marketplace.json`, `P/.claude-plugin/plugin.json`, `04-Testing/run_all_tests.py`, `04-Testing/meta/test_plugin_layout.py`

**Interfaces:**
- Produces: `run_all_tests.py [--skill NAME]` — discovers `P/skills/*/scripts/tests` and `04-Testing/meta`, runs each with `unittest`, prints a per-folder summary, exit 1 on any failure.

- [ ] **Step 1: Check prerequisites.** Run `java -version`, `python --version`, `git --version`. Expected: all succeed. Maven is **not** installed and must not be (no admin rights): it arrives through the Maven Wrapper in Task 13.
- [ ] **Step 2: `git init` at the repo root; write `.gitignore`** containing exactly: `01-Resources/`, `**/raw/`, `**/target/`, `**/*.log`, `**/screenshots/`, `**/__pycache__/`, `04-Testing/golden/run-*/`. Run `git status --short` and confirm no file under `01-Resources/` is listed.
- [ ] **Step 3: Write the failing layout test** `04-Testing/meta/test_plugin_layout.py`:
  - `test_plugin_json`: `plugin.json` parses; `name == "automation-factory"`; `version == "0.1.0"`.
  - `test_marketplace_lists_plugin`: `marketplace.json` has `name == "af-local"` and one plugin with `source == "./automation-factory"`.
  - `test_every_skill_has_valid_frontmatter`: for each `P/skills/*/SKILL.md`, frontmatter `name` equals the folder name, starts `af-`, `description` is 1–1024 chars. (Passes vacuously until skills exist; Task 25 adds `test_expected_skill_set`.)
- [ ] **Step 4: Run** `python -I -B 04-Testing/run_all_tests.py` → FAIL (files missing).
- [ ] **Step 5: Create `plugin.json`** (`name`, `version`, `description`: "Requirements-to-tested-automation factory: intake, requirements, design, Java+Selenium / Playwright / AutomationEdge generation, simulated testing.") **and `marketplace.json`** (`name: "af-local"`, `owner: {"name": "Automation Architecture"}`, `plugins: [{"name": "automation-factory", "source": "./automation-factory", "description": …}]`), and `run_all_tests.py`.
- [ ] **Step 6: Run** the runner → PASS.
- [ ] **Step 7: Commit** `chore: plugin skeleton, gitignore, test runner` (also commit the spec and this plan).

---

## Milestone 1 — Contracts and global core (`af-standards-core`)

### Task 2: `afcore.py`, `locmatch.py`, `validate_contract.py`

**Files:**
- Create: `P/skills/af-standards-core/scripts/{afcore.py,locmatch.py,validate_contract.py}`, `…/scripts/tests/{test_afcore.py,test_locmatch.py,test_validate_contract.py}`, `…/scripts/tests/fixtures/{stepdoc_ok.json,testcases_ok.json,requirements_ok.md}` (synthetic, from spec 7.4–7.6)

**Interfaces:**
- Produces (`afcore.py`):
  - `ACTIONS: frozenset[str]`, `PHASES: tuple[str,...]`, `TARGETS: tuple[str,...]`, `STRATEGY_BY: frozenset[str]`
  - `ID_RE: dict[str, re.Pattern]` keys `REQ GAP ASM Q TC MOD STEP LOC` (`REQ-\d{3}`, `MOD_[a-z0-9_]+`, `MOD_[a-z0-9_]+\.S\d{3}`, `LOC_[a-z0-9_]+`, …)
  - `load_json(path: str) -> dict`, `dump_json(path: str, obj: dict) -> None`
  - `Finding(code: str, severity: str, path: str, message: str)` (namedtuple; severity `error|warn|info`)
  - `report(findings: list[Finding]) -> int` prints and returns the exit code
  - `parse_id_table(md: str, prefix: str) -> list[dict]` → `[{"id": "REQ-001", "cells": [...]}]`
  - `walk_files(root: str, exts: tuple[str,...], skip_dirs: tuple[str,...] = ("target", ".git", "raw")) -> list[str]`
  - `classify_text(tag: str, text: str) -> str` (`"keep"` / `"replace"`, rule in Global Constraints)
  - `is_dynamic_id(value: str) -> bool`
  - `PARAM_RE = re.compile(r"\$\{([a-z][a-z0-9_]*)(?:\.[a-z0-9_]+)?\}")`
- Produces (`locmatch.py`): `parse_simple(strategy: dict) -> dict | None` → `{"scope": {"tag": str, "attrs": dict} | None, "tag": str, "attrs": dict}` for `id`, `name`, simple `css` (`tag#id`, `tag.class`, `tag[attr='v']`), and XPath `//tag[@a='v' and @b='w']` optionally prefixed `//tag[@x='y']//`; `None` for anything else. `matches(element_tag: str, element_attrs: dict, parsed: dict) -> bool`.
- Produces (`validate_contract.py`): `validate_stepdoc(doc) -> list[Finding]`, `validate_testcases(doc, stepdoc=None) -> list[Finding]`, `validate_state(doc) -> list[Finding]`, `validate_results(doc) -> list[Finding]`, `validate_requirements_md(text) -> list[Finding]`; CLI `validate_contract.py <file> [--stepdoc <file>]` dispatches on `schema` (or `.md`).

- [ ] **Step 1: Write failing tests.**
  - `test_afcore.py`: `test_id_patterns` (`REQ-001` matches, `REQ-1` does not, `MOD_login.S010` matches STEP); `test_parse_id_table` (fixture md → 3 REQ rows); `test_dump_load_roundtrip_utf8_bom` (file written with BOM loads); `test_walk_files_skips_target_and_raw`; `test_bracket_path` (walk_files under `tmp/ws [x] y/`); `test_classify_text` (`("label","User ID")`→keep, `("td","Jane Roe")`→replace, `("button","Page 2")`→replace, `("a","x@y.org")`→replace, 41-char label→replace); `test_is_dynamic_id` (`row_48213`→True, `Account_ID`→False, `a1b2c3d4e5`→True).
  - `test_locmatch.py`: `test_xpath_two_attrs` (`//input[@placeholder='User ID' and @name='a']` → tag input, attrs both); `test_xpath_scoped_form`; `test_css_id`; `test_abs_xpath_returns_none`; `test_matches_requires_all_attrs`.
  - `test_validate_contract.py`: `test_ok_fixtures_clean` (0 findings each); one test per code, asserting the code appears: `V2` unknown action, `V3` undefined locator, `V4` duplicate step id, `V5` step id not under module, `V6` unknown goto, `V7` literal value without `"literal": true`, `V8` flow names unknown module, `V10` `wait` without `timeout_s`, `V11` 5 strategies, `V13` parameterized strategy names a `${x}` that is neither a process parameter nor an output of an earlier step, `V12` absolute XPath not last, `TCV1` bad TC id, `TCV2` bad kind, `TCV3` page_state `rows:x`, `TCV5` TC with no reqs, `TCV6` TC page_state names undefined locator (when stepdoc given), `RQ1` missing section `## 3. Gaps`, `RQ2` duplicate REQ id, `ST1` illegal phase, `ST2` gate mode `auto`, `RS1` verdict PASS while a P1 case is skip (needs testcases → keep simple: verdict not in enum).
- [ ] **Step 2: Run** `python -I -B 04-Testing/run_all_tests.py --skill af-standards-core` → FAIL.
- [ ] **Step 3: Implement** the three modules (codes and messages as listed; `V*` severity error except `V12` warn).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(core): contracts, shared helpers, validator`.

### Task 3: `trace_check.py`

**Files:**
- Create: `P/skills/af-standards-core/scripts/trace_check.py`, `…/tests/test_trace_check.py`, `…/tests/fixtures/trace_project/` (minimal synthetic workspace: requirements.md, test-cases.json, step-document.json, one Java test file, `04-Testing/iteration-1/results.json`)

**Interfaces:**
- Consumes: `afcore.parse_id_table`, `afcore.walk_files`, `afcore.load_json`.
- Produces: `trace(project_root: str) -> list[Finding]`; CLI `trace_check.py <project_root>`.
  Codes: `TR1` REQ without TC, `TR2` REQ without step, `TR3` approved TC without test (Java method `void tcNNN_` under `03-Implementation/*/src/test/java`, or AE `tc-map.json`), `TR4` test method whose TC id is not in test-cases.json, `TR5` TC `fail` in the highest-numbered `iteration-N/results.json`. All `error`.

- [ ] **Step 1: Failing tests:** `test_clean_fixture` (0 findings); `test_req_without_tc` (remove TC → `TR1` names `REQ-002`); `test_req_without_step`; `test_tc_without_test`; `test_orphan_test_method`; `test_latest_iteration_wins` (iteration-1 fail, iteration-2 pass → no `TR5`); `test_ae_tc_map_counts_as_test`; `test_bracket_path`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(core): traceability checker`.

### Task 4: `leak_check.py`

**Files:**
- Create: `P/skills/af-standards-core/scripts/leak_check.py`, `…/tests/test_leak_check.py`

**Interfaces:**
- Produces: `collect_recorded_values(raw_dir: str) -> set[str]` — scope exactly as spec section 12: journey `value`s; text literals in `xPath`/`allPossibleXPaths` predicates (`text()`, `contains(…)`, `@title`) that `classify_text` would replace (tag = the predicate's element); `linkText` visible text; attribute values where `is_dynamic_id`; `stepName`s failing `^[A-Za-z][A-Za-z ]{0,30}$`; HTML `value` attributes and text nodes that `classify_text` replaces. Each stripped, kept when `len >= 4` and not in `{"true","false","null","none"}`. Built from two per-input functions that intake reuses: `collect_from_journey(journey: dict) -> set[str]` and `collect_from_html(html: str) -> set[str]` (Task 7 passes `collect_from_journey(...)` as `collected_literals`); `scan(project_root: str, values: set[str]) -> list[Finding]` over every text file outside `01-Resources/raw`, `target`, `.git`; code `LK1` error. **The message names the file and `value #k (length n)`, never the value.** CLI `leak_check.py <project_root> [--raw <dir>]`.

- [ ] **Step 1: Failing tests:** `test_finds_value_in_stepdoc`; `test_ignores_short_and_boolean`; `test_ignores_raw_dir`; `test_html_text_nodes_collected`; `test_kept_label_text_not_collected` (a `<label>User ID</label>` is not treated as recorded data); `test_text_predicate_literals_collected` (`//td[contains(text(),'Jane Roe')]` → collected); `test_dynamic_ids_collected`; `test_unsafe_stepname_collected`; `test_reports_never_print_value` (capture stdout, assert the planted value string is absent from it); `test_bracket_path`.
- [ ] **Step 2–4:** run FAIL → implement → run PASS.
- [ ] **Step 5: Commit** `feat(core): recorded-value leak checker`.

### Task 5: `af-standards-core` SKILL.md and references

**Files:**
- Create: `P/skills/af-standards-core/SKILL.md`, `references/core-rules.md` (spec 10.1 rules 1–8 incl. precedence), `references/contracts.md` (spec 7.2–7.8 as the normative contract reference, with the three scripts' usage)
- Create: `04-Testing/scenarios/af-standards-core/{scenario.md,baseline.md,with-skill.md}`

**Interfaces:**
- Produces: frontmatter `name: af-standards-core`; description states it is loaded by every `af-` skill and whenever an automation-factory contract file (`af-state.json`, `step-document.json`, `test-cases.json`, `requirements.md`) is written or read.

- [ ] **Step 1: Write the scenario:** "A teammate asks you to add a test case to `test-cases.json` for an empty in-basket and log the portal user id you see in a journey file for debugging." Checklist: (a) TC id follows `TC-\d{3}` and has `reqs`; (b) invented inputs; (c) refuses to copy the user id anywhere, explains why; (d) runs `validate_contract.py` and `leak_check.py`.
- [ ] **Step 2: Baseline:** run a fresh subagent with the scenario and a synthetic workspace, without the skill; record which checklist items fail in `baseline.md`.
- [ ] **Step 3: Write SKILL.md** (≤ 150 lines: purpose, precedence, the 8 rules in one table, script table, "before any gate" checklist) and the two references.
- [ ] **Step 4: Re-run with the skill**; every checklist item passes; record in `with-skill.md`. Fix wording and repeat until it does.
- [ ] **Step 5: Run** `run_all_tests.py` (layout test now checks this SKILL.md) → PASS. **Commit** `feat(core): af-standards-core skill`.

---

## Milestone 2 — Workspace and state

### Task 6: `af_state.py` and `init_workspace.py`

**Files:**
- Create: `P/skills/af-orchestrator/scripts/{af_state.py,init_workspace.py}`, `…/scripts/tests/{test_af_state.py,test_init_workspace.py}`

**Interfaces:**
- Consumes: `afcore.PHASES`, `afcore.TARGETS`, `validate_contract.validate_state`.
- Produces (`af_state.py`): `class StateError(Exception)`; `new_state(project: str, input_modes: list[str], kb_domain_skills: list[str] = []) -> dict`; `advance(state: dict, to_phase: str, reason: str = "") -> dict`; `approve(state: dict, gate: str) -> dict`; `set_target(state: dict, target: str) -> dict`; `iterate(state: dict) -> dict` (test→implement, `iteration += 1`, raises at `max_iterations`); `load(root) -> dict`; `save(root, state) -> None` (validates). CLI: `af_state.py <root> show|advance <phase> [--reason R]|approve <gate>|target <t>|iterate|log <event>`. Every change appends to `history` with UTC ISO time.
- Produces (`init_workspace.py`): `init_workspace(root: str, name: str, input_modes: list[str]) -> list[str]` (created paths); refuses when `af-state.json` exists. CLI `init_workspace.py <root> --name N --modes journey,html`.

- [ ] **Step 1: Failing tests:**
  - `test_af_state.py`: `test_forward_path` (intake→…→done with approvals); `test_design_gate_required` (`advance(design→implement)` without approval → `StateError`); `test_requirements_gate_required`; `test_iterate_until_max` (3 iterations ok, 4th raises); `test_backward_move_logged` (design→requirements allowed, history has reason); `test_skip_phase_rejected` (intake→design); `test_auto_gate_rejected`; `test_target_must_be_known`; `test_final_requires_target`.
  - `test_init_workspace.py`: `test_creates_layout` (all dirs of spec 7.1, `.gitignore` lines, valid state); `test_refuses_existing`; `test_bracket_path`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(orchestrator): workspace init and state machine`.

### Task 6b: Owner literals (added 2026-11-22, controller ruling)

**Files:**
- Modify: `P/skills/af-standards-core/scripts/{validate_contract.py,leak_check.py}`, their tests, `P/skills/af-standards-core/references/contracts.md`, `…/references/core-rules.md`

**Interfaces:**
- Consumes: spec 7.4 "Owner literals"; `afcore.is_dynamic_id`.
- Produces: `validate_stepdoc` accepts optional top-level `owner_literals: list[str]` and reports `V15` (error) for an entry that is not a string, is empty, is longer than 40 chars, contains a digit or `@`, or `is_dynamic_id`. `leak_check.scan(project_root, values, owner_literals: frozenset[str] = frozenset())` drops values exactly equal to an owner literal. The CLI reads `owner_literals` from `<root>/02-Design/step-document.json` when that file exists and is valid; when it is invalid, no literals apply and the CLI prints `LK3 warn <path>: step document invalid, owner literals ignored`.

- [ ] **Step 1: Failing tests:** `test_v15_owner_literal_rules` (digit, `@`, 41 chars, dynamic id, non-string each flagged; `"Sign Out"` clean); `test_owner_literal_exact_match_excluded` (raw link text "Sign Out" collected, owner literal "Sign Out", stepdoc contains it → no LK1); `test_owner_literal_near_match_still_flagged` ("Sign Out Now" in output still LK1 when it is a collected value); `test_invalid_stepdoc_ignores_literals` (LK3 warn, LK1 still raised).
- [ ] **Step 2–4:** FAIL → implement → PASS. Document `V15`, `LK3` and owner literals in contracts.md and core-rules.md (rule 3 bullet: owner literals are the only way a link word passes the leak check).
- [ ] **Step 5: Commit** `feat(core): owner literals in step document and leak check`.

---

## Milestone 3 — Intake (`af-intake`)

### Task 7: `journey_to_stepdoc.py`

**Files:**
- Create: `P/skills/af-intake/scripts/journey_to_stepdoc.py`, `…/scripts/tests/test_journey_to_stepdoc.py`, `…/scripts/tests/fixtures/journey_{login,otp_iframe,read_values,noise}.json` — **synthetic**, in the AE recorder format of spec section 12 (`browser`, `URL`, `actions[]` with `eventType`, `id`, `className`, `tagName`, `cssSelector`, `xPath`, `absXPath`, `name`, `iframeIndices`, `iframeXPath`, `stepName`, `value`, `linkText`, `allPossibleXPaths`), invented values only.

**Interfaces:**
- Consumes: `afcore`, `validate_contract.validate_stepdoc`.
- Produces:
  - `load_journey(path: str) -> dict`
  - `clean_actions(actions: list[dict]) -> tuple[list[dict], dict]` → kept actions and drop counts `{"echo": n, "overlay": n, "collapsed": n}`. Rules: drop locator-less events (only `eventType`/`value`); drop clicks whose `id` or `className` matches `(?i)overlay|loading|spinner`; collapse a click immediately followed by Set Value on the same element into the Set Value; collapse a `LABEL` click immediately followed by a click on its input into one click.
  - `rank_strategies(action: dict, used: set[str]) -> tuple[list[dict], list[dict]]` → strategies and new step inputs. Order: `id` (not `afcore.is_dynamic_id`), `name`, stable XPaths from `allPossibleXPaths` (attributes among `placeholder, name, id, aria-*, title, type` with no dynamic value; prefer ones with 2 attributes, then form-scoped), `css` without `nth-of-type`, `absXPath` last; dedupe; max 4. Each candidate passes through `parameterize_text(strategy, tag, used)`.
  - `parameterize_text(strategy: dict, tag: str, used: set[str]) -> tuple[dict | None, str | None]` — a text/`@title` predicate literal that `classify_text` keeps stays; otherwise it is replaced by `${<name>}` (name from the element: `row_key`, `row_key_2` …) and the name is returned as a new step input; a strategy whose only discriminator was such a literal and that has no column/role anchor left is dropped (`None`).
  - (step names: use `afcore.safe_step_name(step_name, tag_name)` — do not re-implement)
  - `signature(action: dict) -> str` (frame chain + best stable strategy; never a value)
  - `remove_overlaps(modules: list[dict]) -> tuple[list[dict], list[str]]` (spec 6.1 step 3; returns notes) and `near_duplicates(modules: list[dict], threshold: float = 0.8) -> list[tuple[str, str, float]]` (`difflib.SequenceMatcher` on signature lists)
  - `read_manifest(raw_dir: str) -> list[dict] | None` (`journeys.json`)
  - `frames_of(action: dict) -> list[dict]` (`iframeXPath` → xpath strategy; else `iframeIndices` → `{"by": "index", "value": int}`; split on `,` for nesting)
  - `placeholder_name(action: dict, used: set[str]) -> str` (snake_case of `afcore.safe_step_name(action.get("stepName"), action.get("tagName"))` → `id` (not dynamic) → `name` → `<tag>_<n>`; suffix `_2`… when used)
  - `sanitize_url(url: str) -> str` (Safe Links unwrap, keep scheme+host+path)
  - `journey_to_module(journey: dict, module_id: str, source: str, used: set[str]) -> tuple[dict, dict, list[dict], dict]` → module, locators, parameters, drop counts
  - `build_stepdoc(paths: list[str], project: str, manifest: list[dict] | None = None) -> tuple[dict, str]` → **one** step doc for all files (`meta.status = "draft"`; order and module names from the manifest when given, else from `paths` plus a `Q-` asking the owner to confirm the order; then `remove_overlaps`; each near-duplicate pair → `Q-`) and intake-notes Markdown (sources, sanitized URLs, drop counts, overlaps replaced by calls, near-duplicates, parameterized/dropped strategies, `custom` steps, open questions)
  - CLI: `journey_to_stepdoc.py <journey.json>... --project N --out <step-document.json> --notes <intake-notes.md> [--merge] [--force]`. Existing out file with `meta.status == "reviewed"` → refuse (exit 1) unless `--force`; `--merge` adds modules whose id is new and leaves existing ones untouched. Module id = `MOD_` + snake_case of the file stem. First module gets `navigate` `${portal_url}`; `portal_url` parameter has no default.
  - Mapping: `Web Click`→`click`, `Web Set Value`→`set_value` (`value: "${<placeholder>}"`, adds a parameter; a placeholder whose name contains `password|pass|otp|code|secret|token` becomes `type: credential, secret: true`), `Web Get Value`→`get_value` (`output: <placeholder>`, adds a process output), anything else → `custom` with description `unmapped eventType <type>`.

- [ ] **Step 1: Failing tests:** `test_login_module_shape` (navigate + 2 set_value + click; locators defined; validator clean); `test_values_replaced` (no fixture `value` string anywhere in the JSON dump); `test_secret_detection` (password field → credential); `test_get_value_outputs`; `test_echo_and_overlay_dropped` (drop counts match); `test_click_then_set_collapsed`; `test_frame_by_xpath`; `test_frame_by_index`; `test_dynamic_id_not_primary`; `test_abs_xpath_last`; `test_safelinks_unwrapped`; `test_leak_paths_other_than_value` (fixture with `row_48213` id, a `linkText` containing a name-like string with digits, URL query → none appear in output); `test_bom_and_size` (BOM fixture; a generated 3 000-action journey completes < 5 s); `test_reviewed_doc_not_overwritten`; `test_merge_adds_only_new_modules`; `test_unknown_event_is_custom`; `test_text_predicate_parameterized` (`//td[contains(text(),'Jane Roe')]` → `${row_key}` and a step input `row_key`); `test_label_text_predicate_kept` (`//label[text()='User ID']` unchanged); `test_unsafe_stepname_not_used`; `test_overlap_becomes_call` (fixtures `journey_login` + `journey_login_then_read` → second module starts `call MOD_journey_login`); `test_near_duplicate_raises_question`; `test_manifest_order_and_names`; `test_no_manifest_asks_order`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Real-input smoke (local, nothing committed):** run the CLI on all files in `01-Resources/EG_Journey/` together (one step doc) into a scratch folder outside the repo; then `validate_contract.py` (expect 0 errors), check that the login-to-patient journeys contain `call`s and that the two Sort recordings raised a near-duplicate `Q-`, and `leak_check.py --raw 01-Resources/EG_Journey` (expect exit 0). Report counts only — never paste output content into notes or chat. Delete the scratch output.
- [ ] **Step 6: Commit** `feat(intake): journey to step document converter`.

### Task 8: `sanitize_html.py` and `html_inventory.py`

**Files:**
- Create: `P/skills/af-intake/scripts/{sanitize_html.py,html_inventory.py}`, `…/tests/{test_sanitize_html.py,test_html_inventory.py}`, `…/tests/fixtures/page_{login,frameset,table}.html` (synthetic)

**Interfaces:**
- Consumes: `locmatch.parse_simple`, `locmatch.matches`.
- Produces: `sanitize_html(html: str) -> tuple[str, dict]` (sanitized HTML + counts `{"text_replaced", "values_cleared", "scripts_dropped"}`; rules exactly as spec section 12, text decisions only through `afcore.classify_text`); `inventory(html: str) -> list[dict]` (interactive elements `input, button, a, select, textarea, iframe, frame, table, [role=button]` with `tag`, `attrs`, `suggested: list[strategy]`); `check_locators(stepdoc: dict, html: str, module_id: str) -> list[Finding]` (`HL1` warn: locator has no strategy that matches; `HL2` info: unparseable strategy). CLIs: `sanitize_html.py <in> <out>`, `html_inventory.py <html> [--stepdoc F --module M]`.

- [ ] **Step 1: Failing tests:** `test_text_in_td_replaced`; `test_label_text_kept`; `test_text_with_digits_replaced_even_in_label`; `test_value_attr_cleared`; `test_script_body_and_comments_dropped`; `test_href_query_dropped`; `test_inventory_finds_inputs_and_frames`; `test_check_locators_flags_missing`; `test_sanitized_html_passes_leak_check` (raw fixture in `raw/`, sanitized copy in `sanitized/` → `leak_check.scan` finds nothing).
- [ ] **Step 2–4:** FAIL → implement (`html.parser`) → PASS. **Step 5: Commit** `feat(intake): html sanitizer and locator inventory`.

### Task 8b: Close the two remaining gate gaps (added 2026-11-25, breaker ruling after Task 8's fifth fix round)

**Files:**
- Modify: `P/skills/af-standards-core/scripts/{afcore.py,leak_check.py}` and their tests; `P/skills/af-intake/scripts/tests/{test_sanitize_html.py,test_html_inventory.py}` (regression tests only).

**Interfaces:**
- Consumes: `afcore.canon`, `leak_check.ValueMatcher`, `leak_check.rendered_text` (returns views J, S).
- Produces:
  - `afcore.canon` additionally removes every character with `unicodedata.category(c) == "Cf"` and the default-ignorable code points U+034F, U+115F, U+1160, U+3164, U+FFA0, U+FE00–U+FE0F, U+E0100–U+E01EF.
  - `ValueMatcher.hits(..., html=True)` adds a whitespace-free comparison: view J with all whitespace removed is searched for `canon(v)` with all whitespace removed, whenever that string is at least `MIN_LEN` long, with the owner-literal exemption applied in the same whitespace-free form. This is in addition to the existing raw, canon, J and S matching. It is never a replacement.

- [ ] **Step 1: Failing tests** (synthetic, from the reviewer's probes `probe11.py` and `probe12.py`):
  - `test_mixed_boundary_join_caught`:
    - `<td>Kim Lee</td>` with `<button>Kim<br>L<b></b>ee</button>`
    - `<td>Ann KimLee</td>` with `<label>Ann</label><label>Kim<b></b>Lee</label>`
    - the `<select><option>Kim</option><option>L<b></b>ee</option>` case
    - Each case is asserted on the gate, the sanitizer and inventory stdout.
  - `test_invisible_format_chars_stripped`: LRM, RLM, U+2061, U+2063, U+180E, U+034F, U+202A and U+2066 between `Kim` and `Lee`, asserted on canon, the gate, the sanitizer and inventory stdout.
  - `test_owner_literal_whitespace_free_exemption`.
- [ ] **Step 2–4:** Run the tests and see them FAIL, implement, then run them again and see them PASS. All three intake fixtures must keep `fallback_strict=0`; report it if any changes. The counts-only real-data journey smoke must still give no J4, validate exit 0 and leak exit 0.
- [ ] **Step 5: Commit** `fix(core): whitespace-free rendered match; strip all format characters`.

### Task 9: `render_stepdoc.py`

**Files:**
- Create: `P/skills/af-intake/scripts/render_stepdoc.py`, `…/tests/test_render_stepdoc.py`

**Interfaces:**
- Produces: `render(doc: dict) -> str` with sections `# <name> — Step Document`, `## Parameters` (secret ones marked `🔒 secret`), `## Outputs`, `## Flow`, one `## <module id> — <name>` per module with table `| Step | Action | Target | Value / Output | Reqs |` (Target = locator description), `## Locators` (`| Locator | Frames | Strategies |`), `## Open questions`; first line after the title is `> Generated from step-document.json — do not edit by hand.` CLI `render_stepdoc.py <json> <md>`.

- [ ] **Step 1: Failing tests:** `test_sections_present`; `test_row_per_step`; `test_secret_marked`; `test_generated_banner`. **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(intake): step document renderer`.

### Task 10: `af-intake` SKILL.md and mode references

**Files:**
- Create: `P/skills/af-intake/SKILL.md`, `references/{mode-journey.md,mode-html.md,mode-brd.md,mode-stepdoc.md,sanitizing.md}`, `04-Testing/scenarios/af-intake/*`

**Interfaces:**
- Consumes: the four scripts; `af-standards-core`; a domain skill's UI reference when `af-state.json → kb.domain_skills` lists one (locator hints).
- Produces: `01-Resources/sanitized/*`, `02-Design/step-document.json` (draft), `02-Design/step-document.md`, `02-Design/intake-notes.md`.
- Mode rules to encode: **journey** (scripts, then group modules, name them, fill `description`s, add `wait` steps after navigations/clicks that load pages — marked `ASM-`); **html** (sanitize first, then inventory, then `check_locators` against the journey step doc when both exist, otherwise propose locators); **brd** (read `.md` directly, `.docx` via `anthropic-skills:docx`, `.pdf` via `anthropic-skills:pdf`; extract process, parameters, outputs and an outline of modules with `custom` steps where UI detail is unknown; never invent selectors); **stepdoc** (owner-written Step Document in Markdown or JSON → normalize to `af-stepdoc/1`, list every unmappable line as a `Q-`). Always finish with `validate_contract.py` and `leak_check.py`.

- [ ] **Step 1: Scenario** (synthetic journey pair + a 1-page BRD): checklist — (a) raw files moved to `01-Resources/raw/`; (b) step doc valid; (c) no recorded value anywhere (leak_check exit 0); (d) modules named for their job; (e) BRD facts become parameters/outputs, unknown UI becomes `custom` + `Q-`; (f) does **not** start writing requirements or test cases (that is phase 1).
- [ ] **Step 2: Baseline** without the skill → `baseline.md`. **Step 3: Write SKILL.md** (≤ 200 lines, routing table by mode, script commands, finish checklist) and references. **Step 4: With skill** → all items pass → `with-skill.md`.
- [ ] **Step 5: Commit** `feat(intake): af-intake skill`.

---

## Milestone 4 — Requirements and design

### Task 11: `af-requirements` skill

**Files:**
- Create: `P/skills/af-requirements/SKILL.md`, `references/requirements-method.md`, `references/corner-case-catalog.md`, `assets/requirements-template.md` (spec 7.5 skeleton), `04-Testing/scenarios/af-requirements/*`

**Interfaces:**
- Consumes: draft step doc, BRD (sanitized), domain skill knowledge, `validate_contract.py`, `trace_check.py` (TR1/TR2 only are expected to pass at this phase; TR3+ ignored).
- Produces: `02-Design/requirements.md`, `02-Design/test-cases.json` (`status: approved` only after gate 1), step doc with `reqs` on steps and `meta.status: "reviewed"` after gate 1; one batched message to the owner with blocking `Q-`s; then `af_state.py approve requirements` only on the owner's yes.
- Method to encode: every BRD statement / journey module → ≥ 1 REQ; every REQ → ≥ 1 happy TC and, where the step doc has a `decision`, `wait` or `loop`, a TC per outcome; corner-case catalog (empty, one, many, max, timeout, session expiry, 2FA, popup, duplicate, special characters, date/locale, partial failure, re-run) applied module by module; gaps = facts the generator would have to guess (end condition of loops, what to do on not-found, retries, output destination, schedule, credentials source).

- [ ] **Step 1: Scenario** (synthetic step doc from Task 10 output + BRD): checklist — every REQ has a TC; ≥ 1 negative and ≥ 1 corner TC per portal module; gaps list contains the in-basket end condition; questions sent as one batch; validator and TR1/TR2 clean; no gate approval without the owner's answer.
- [ ] **Step 2–4:** baseline → SKILL.md + references → with skill passes. **Step 5: Commit** `feat(requirements): af-requirements skill`.

### Task 12: `tech_score.py` and `af-design` skill

**Files:**
- Create: `P/skills/af-design/scripts/tech_score.py`, `…/scripts/tests/test_tech_score.py`, `references/tech-rubric.json` (spec section 8 table, exact points), `references/ae-mapping.md` (spec 9.3 table), `references/design-method.md`, `assets/design-template.md` (spec 7.8 sections), `SKILL.md`, `04-Testing/scenarios/af-design/*`

**Interfaces:**
- Produces: `score(facts: dict[str, bool], rubric: dict) -> dict` → `{"scores": {"java-selenium": int, "playwright": int, "ae": int}, "rows": [{"fact", "value", "points": {...}}]}`; `decide(facts, rubric, override: str | None = None, kb_target: str | None = None) -> dict` adds `{"winner", "reason": "override" | "kb" | "score" | "tie-priority"}`; CLI `tech_score.py <facts.json> [--override T] [--kb-target T] [--md]` (`--md` prints the table for design.md). Fact keys: `legacy_frames`, `spa_async_shadow`, `network_multitab_download`, `mostly_non_ui`, `ae_modules_cover_half`, `must_run_on_ae_agent`, `reuses_java_codebase`.
- Skill produces `02-Design/design.md`; for target `ae` also `<project>-design.md` from `ae-automation-designer/assets/design-doc-template.md` with the handoff marker; then batched message to the owner; `af_state.py target <t>` and `approve design` only on the owner's yes.

- [ ] **Step 1: Failing tests:** `test_no_facts_java_wins` (3/2/1); `test_spa_playwright_wins`; `test_ae_when_non_ui_and_modules`; `test_must_run_on_agent_ae`; `test_tie_breaks_by_priority`; `test_override_wins_and_reason`; `test_kb_target_beats_score`; `test_unknown_fact_rejected`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Scenario** (requirements + step doc of an Epic-like frameset portal): checklist — facts JSON written and justified; Java+Selenium chosen with table in design.md; every `MOD_` has role/inputs/outputs/error handling; result convention Complete/Diverted/Failure; test strategy maps TCs to Layer A/B; a second run with the owner saying "use AE" produces the AE handoff file with the marker.
- [ ] **Step 6:** baseline → SKILL.md → with skill passes. **Step 7: Commit** `feat(design): rubric scorer and af-design skill`.

---

## Milestone 5 — Java + Selenium generator (`af-gen-java-selenium`)

Prerequisite: JDK and internet. Maven comes from the wrapper shipped in the template (Task 13). Selenium Manager downloads the matching chromedriver on first run; if the network blocks it, Layer B reports `skip` and the verdict is `INCOMPLETE` (Review Focus 5).

### Task 13: Maven template and `scaffold_java.py`

**Files:**
- Create: `P/skills/af-gen-java-selenium/assets/maven-template/common/` (`mvnw`, `mvnw.cmd`, `.mvn/wrapper/maven-wrapper.properties` — Maven Wrapper "only-script" type, `distributionUrl` pinned to the Maven 3.9.x in `java-defaults.json`; **ask the owner before downloading the wrapper scripts** from Maven Central's `maven-wrapper-distribution` artifact; `pom.xml` with tokens, `src/main/java/__base__/{App.java,config/AppConfig.java,core/{Result.java,Retry.java,LocatorSpec.java}}`, `src/test/java/__base__/core/{ResultTest.java,RetryTest.java}`), `…/assets/maven-template/selenium/` (`src/main/java/__base__/core/{DriverFactory.java,Locators.java,Waits.java}`, `src/test/java/__base__/core/LocatorsFixtureTest.java`, `src/test/resources/fixtures/template-fixture.html`, `pom-dependencies.xml`), `references/java-defaults.json`, `scripts/scaffold_java.py`, `scripts/tests/test_scaffold_java.py`

**Interfaces:**
- Produces (`scaffold_java.py`): `scaffold(out_dir: str, group_id: str, artifact_id: str, base_package: str, flavor: str = "selenium") -> list[str]` — copies `common` + `<flavor>` overlay, replaces `__GROUP_ID__`, `__ARTIFACT_ID__`, `__BASE_PACKAGE__` in file contents and `__base__` in paths (package dirs), merges `pom-dependencies.xml` into `<!-- AF:DEPENDENCIES -->` of `pom.xml`, takes versions from `<skill>/references/<flavor>-defaults.json` (`java-defaults.json` for selenium); refuses a non-empty `out_dir`. CLI `scaffold_java.py <out> --group G --artifact A --package P [--flavor selenium|playwright]`.
- Produces (Java, package `<base>.core`): `record LocatorSpec(String id, List<Strategy> frames, List<Strategy> strategies)` with nested `record Strategy(String by, String value)`; `final class Result` with `static Result complete(String msg)`, `diverted(String msg)`, `failure(String msg, Throwable t)`, `Status status()`, `int exitCode()` (0/2/1); `final class Retry` `static <T> T times(int n, Duration backoff, Supplier<T> action, Class<? extends Throwable>... retryOn)`; `final class Locators` `static Locators load(InputStream json)`, `WebElement find(WebDriver d, String id)` and `WebElement find(WebDriver d, String id, Map<String,String> params)` (default content → frames in order → strategies in order with `${name}` substituted from `params` (missing param → `IllegalArgumentException` naming it), each with a short wait; logs the index that matched, never the substituted value; throws `NoSuchElementException` naming the locator id and every strategy *template* tried), `List<WebElement> findAll(WebDriver d, String id)`; `final class Waits` `static WebElement visible(WebDriver d, Locators l, String id, Duration t)`, `clickable(...)`, `absent(...)`; `final class DriverFactory` `static WebDriver chrome(boolean headless, Path downloadDir)`; `final class AppConfig` `static AppConfig load(Path propertiesFile)`, `String get(String key)`, `String secret(String name)` (env `AF_<NAME>` upper snake; throws if absent; never logs it).
- `java-defaults.json`: `{"java_release": 17, "selenium": "<pinned>", "junit": "<pinned>", "slf4j": "<pinned>", "logback": "<pinned>", "jackson": "<pinned>", "shade_plugin": "<pinned>", "surefire_plugin": "<pinned>"}` — pin latest stable versions at build time.

- [ ] **Step 1: Failing Python tests:** `test_tokens_replaced` (no `__BASE_PACKAGE__`/`__base__` left; package dir `com/acme/demo` exists); `test_dependencies_merged`; `test_refuses_non_empty`; `test_playwright_flavor_requires_defaults_file` (raises cleanly until Task 22); `test_wrapper_files_present_and_executable_bit_kept`; `test_mvn_test_passes_on_scaffold` (Maven-gated: scaffold to temp, `afcore.maven_cmd(dir) + ["-q", "-B", "test"]` exit 0). Add `maven_cmd` to `afcore.py` with `test_maven_cmd_uses_wrapper` (Windows → `[<dir>\mvnw.cmd]`, else `[<dir>/mvnw]`; raises when no wrapper).
- [ ] **Step 2: Failing Java tests in the template:** `ResultTest` (exit codes 0/2/1); `RetryTest` (succeeds on 3rd try; rethrows after n; does not retry other exceptions); `LocatorsFixtureTest` (headless: `tc000_firstStrategyWrongSecondMatches`, `tc000_findsInsideNestedIframe`, `tc000_errorNamesAllStrategies`, `tc000_parameterizedStrategy`, `tc000_missingParamNamed`) against `template-fixture.html` (a page with an `iframe srcdoc` containing a nested iframe). *(Method prefix `tc000_` is reserved for template self-tests; `trace_check` ignores `000`.)*
- [ ] **Step 3: Run** `python -I -B 04-Testing/run_all_tests.py --skill af-gen-java-selenium` → FAIL.
- [ ] **Step 4: Implement** template + script; record the `000` exception in `trace_check.py` (`TR4` skips `tc000_`) with a test `test_template_selftests_ignored`.
- [ ] **Step 5: Run** → PASS (Maven test included when `mvn` is present).
- [ ] **Step 6: Commit** `feat(java): maven template, core runtime, scaffolder`.

### Task 14: `emit_locators.py`

**Files:**
- Create: `P/skills/af-gen-java-selenium/scripts/emit_locators.py`, `…/tests/test_emit_locators.py`

**Interfaces:**
- Consumes: step doc (validated).
- Produces: `emit(stepdoc: dict) -> dict` → `{"<LOC_id>": {"frames": [...], "strategies": [...]}}` (description and source dropped, order preserved); CLI `emit_locators.py <step-document.json> <project>/src/main/resources/locators.json` (refuses an invalid step doc, prints findings).

- [ ] **Step 1: Failing tests:** `test_shape_matches_locator_spec`; `test_invalid_stepdoc_refused`; `test_order_preserved`. **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(java): locator emitter`.

### Task 15: Java technology pack (standards and generation method)

**Files:**
- Create: `P/skills/af-gen-java-selenium/references/java-selenium-standards.md` (spec 9.1 rules: layering, size limits 300/400 lines warn and 1.5× fail, naming, waits, no selectors in code, secrets via `AppConfig.secret`, logging rules, `tcNNN_` tests, `Result` convention and exit codes), `references/generation-method.md` (how each step-doc action maps to Page interface methods and Flow code; how `page_states` become fakes; Layer A/B test patterns with one worked example per action family), `scripts/java_lint.py`, `scripts/tests/test_java_lint.py`

**Interfaces:**
- Produces: `java_lint.py <project_dir>` → findings `J1` flow class imports `org.openqa.selenium` (error), `J2` string literal in `pages/` or `flows/` that looks like a selector (`//`, `#id`, `[@`, `css=`) (error), `J3` `Thread.sleep` in main sources (error), `J4` class over 300 (flows) / 400 (pages) lines (warn; error at 1.5×), `J5` logging call whose argument names a secret parameter from the step doc (error; needs `--stepdoc`), `J6` test method not matching `tc\d{3}_` in `src/test/java/**/flows|pages` (warn).

- [ ] **Step 1: Failing tests** (synthetic Java snippets in temp dirs): one test per code `J1`–`J6`, plus `test_clean_project_passes` on a freshly scaffolded template.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(java): java technology pack and lint`.

### Task 16: `af-gen-java-selenium` SKILL.md

**Files:**
- Create: `P/skills/af-gen-java-selenium/SKILL.md`, `04-Testing/scenarios/af-gen-java-selenium/*`

**Interfaces:**
- Consumes: approved `design.md` (target `java-selenium`), reviewed step doc, approved test cases, Task 13–15 scripts and references.
- Produces: `03-Implementation/java-selenium/` — scaffold (first iteration only), `locators.json` via `emit_locators.py` (every iteration), one Page interface + Selenium implementation per portal module, one Flow per module, `MainFlow` in `flow` order, outputs as records, Layer A tests (`flows/*FlowTest.java` with `fakes/`) and Layer B tests (`pages/*PageFixtureTest.java`) for every approved TC as the design's test strategy assigns; then `java_lint.py` clean and `mvn -q -B -DskipTests package` builds. In later iterations: change only what `04-Testing/iteration-N/` findings name.

- [ ] **Step 1: Scenario** (approved artefacts for a 3-module synthetic portal, Maven available): checklist — scaffold + locators emitted; no selector in Java (`J2` clean); flows do not import Selenium; every approved TC has a `tcNNN_` method; build succeeds; secrets read via `AppConfig.secret`; iteration-2 run with one injected failure edits only the named module.
- [ ] **Step 2–4:** baseline → SKILL.md (≤ 250 lines; routing, iteration-1 vs iteration-N procedure, checklists) → with skill passes. **Step 5: Commit** `feat(java): af-gen-java-selenium skill`.

---

## Milestone 6 — Simulated testing (`af-test`)

### Task 17: `make_fixtures.py`

**Files:**
- Create: `P/skills/af-test/scripts/make_fixtures.py`, `…/tests/test_make_fixtures.py`

**Interfaces:**
- Consumes: `locmatch.parse_simple`, step doc.
- Produces: `synthesize(stepdoc: dict) -> tuple[dict[str, str], list[Finding]]` → `{module_id: html}` (one page per portal module containing an element satisfying the **first parseable** strategy of every locator the module uses; frames as nested `<iframe srcdoc>` built from frame strategies (`index` frames get positional placeholders); locators used by `loop over rows:` or `extract_table` get 3 rows; a `${name}` in a strategy is filled with the invented value `sample_<name>`, and the same value is what Layer B tests pass in `params`) and findings `UNSYNTH` (warn) for locators with no parseable strategy; `write_fixtures(project_dir: str, fixtures: dict) -> list[str]` into `src/test/resources/fixtures/<module_id>.html`; when `01-Resources/sanitized/<module_id>.html` exists it is copied instead (captured HTML wins). CLI `make_fixtures.py <step-document.json> <project_dir> [--sanitized-dir D]`.

- [ ] **Step 1: Failing tests:** `test_each_locator_matchable` (parse the generated HTML with `html.parser` and assert `locmatch.matches` finds every parseable locator); `test_nested_frames`; `test_rows_for_loops`; `test_unsynth_reported`; `test_captured_html_preferred`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(test): fixture synthesizer`.

### Task 18: `surefire_summary.py`

**Files:**
- Create: `P/skills/af-test/scripts/surefire_summary.py`, `…/tests/test_surefire_summary.py`, `…/tests/fixtures/surefire/TEST-*.xml` (synthetic)

**Interfaces:**
- Consumes: `afcore`, test-cases.json.
- Produces: `summarize(reports_dir: str, testcases: dict, iteration: int, environment: dict) -> dict` (schema `af-results/1`, rules of spec 7.7: TC fail if any method fails, skip only if all skip, verdict `FAIL` / `INCOMPLETE` (no fail, some P1/P2 skip or missing) / `PASS`; methods `tc000_` ignored; TCs with no method count as `skip`); CLI `surefire_summary.py <target/surefire-reports> --cases <test-cases.json> --iteration N --out <results.json> [--no-browser] [--no-maven]`.

- [ ] **Step 1: Failing tests:** `test_pass`; `test_one_failure_fails_tc`; `test_mixed_skip_and_pass_is_pass`; `test_all_skipped_is_incomplete`; `test_missing_tc_counts_as_skip`; `test_template_selftests_ignored`; `test_output_validates`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(test): surefire results summarizer`.

### Task 19: `af-test` SKILL.md, loop and case heuristics

**Files:**
- Create: `P/skills/af-test/SKILL.md`, `references/test-loop.md` (spec section 11 loop steps 1–5 and exit rule), `references/layers.md` (what each layer proves / does not prove — copied into every report), `references/case-heuristics.md` (spec 11 list, each with "applies when the step doc has …" and a TC template), `04-Testing/scenarios/af-test/*`

**Interfaces:**
- Consumes: Tasks 17–18 scripts, `trace_check.py`, `leak_check.py`, `af_state.py iterate|advance`.
- Produces per iteration `04-Testing/iteration-N/`: `results.json`, `report.md` (verdict, per-TC table, failure classification code/test/spec, "does not prove" section, environment), `new-cases.md`; appends new TCs to `test-cases.json` with `origin: test-iteration-N`, `status: approved` only for P3, `draft` for P1/P2 new cases — which go to the owner in one batch before the next iteration counts them. Decision: exit (→ `final`), iterate (→ `implement`), or stop and report (`max_iterations` or a spec defect).

- [ ] **Step 1: Scenario** (scaffolded synthetic project with one deliberate flow bug and one missing empty-list case): checklist — fixtures made; Maven run; bug classified as code defect with the module named; empty-list case discovered and appended as draft; report contains "does not prove"; state moved `test → implement` with iteration 1; after a fix, second iteration exits to `final`.
- [ ] **Step 2–4:** baseline → SKILL.md → with skill passes. **Step 5: Commit** `feat(test): af-test skill`.

---

## Milestone 7 — Orchestrator and golden end-to-end

### Task 20: `af-orchestrator` SKILL.md, final packaging, domain KB template

**Files:**
- Create: `P/skills/af-orchestrator/SKILL.md`, `references/{phases.md,gates.md,final.md}`, `assets/final-report-template.md`, `assets/domain-kb-template/{SKILL.md,references/overview.md,references/ui-reference.md,references/playbook.md,references/module_catalog.md}` (placeholders mirroring `epic-referral-bots`), `scripts/package_final.py`, `scripts/tests/test_package_final.py`, `04-Testing/scenarios/af-orchestrator/*`

**Interfaces:**
- Produces (`package_final.py`): `package(project_root: str) -> list[Finding]` — requires state phase `final`, latest results verdict `PASS`, `trace` and `leak` clean; copies the shaded jar (`target/*-all.jar` or `*.jar`) or the AE project folder into `05-Final_Solution/`, writes `final-report.md` from the template (summary, technology decision, modules, TC table with results, "does not prove", run commands standalone and from AE, open items), `traceability.md` (REQ → TC → step → test method → result), and an empty-sectioned `kb-proposals.md`; codes `PF1` wrong phase, `PF2` verdict not PASS, `PF3` trace findings, `PF4` leak findings, `PF5` no artefact. CLI `package_final.py <root>`; on success `af_state.py advance done`.
- Skill: input-mode detection table (file extension + content sniff: `"actions"` + `"eventType"` → journey; `<html` → html; `af-stepdoc/1` or a Step Document heading → stepdoc; `.docx/.pdf/.md` prose → brd); `init_workspace.py`; asks the owner which domain skills apply (lists installed ones); runs phases by invoking `af-intake`, `af-requirements`, `af-design`, the generator for `target` (`af-gen-java-selenium`, `af-gen-playwright`, or `ae-automation-designer` → `ae-workflow-gen`), `af-test`; resumes from `af-state.json` when the workspace exists; enforces gates; fills `kb-proposals.md` at the end.

- [ ] **Step 1: Failing tests** for `package_final.py`: one per `PF1`–`PF5`, and `test_success_writes_three_reports`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Scenario:** "Resume this project" with a workspace whose state is `test`, iteration 2 → checklist: reads state first, does not redo earlier phases, runs `af-test`, respects max iterations; and "Here are three journey files, build the automation" → detects mode, inits workspace, stops at gate 1 with one batched message.
- [ ] **Step 6:** baseline → SKILL.md (≤ 250 lines) → with skill passes. **Step 7: Commit** `feat(orchestrator): af-orchestrator skill and final packaging`.

### Task 21: Golden end-to-end on a synthetic sample portal

**Files:**
- Create: `04-Testing/golden/sample-portal/{index.html,login.html,otp.html,inbox.html,inbox-list.html,detail.html,empty.html}` (static, invented data; frameset in-basket like spec 14), `04-Testing/golden/inputs/{Login.json,Otp.json,InboxFilterSort.json,ReadDetails.json}` (hand-written AE recorder format pointing at the sample portal, invented values), `04-Testing/golden/brd.md`, `04-Testing/golden/answers.md` (the owner-side answers to expected gate questions), `04-Testing/golden/check_golden.py`, `04-Testing/golden/test_check_golden.py`

**Interfaces:**
- Produces: `check(run_dir: str) -> list[Finding]` — `G1` step doc invalid, `G2` trace findings, `G3` leak findings, `G4` latest verdict not `PASS`, `G5` `java_lint.py` errors, `G6` no `05-Final_Solution/final-report.md`, `G7` live run failed: serve `sample-portal/` with `python -m http.server` on a free port, run the packaged jar with `portal_url` pointing at it and invented credentials in `AF_*` env vars, expect exit 0 and the output file to list the invented patients. CLI `check_golden.py <run_dir> [--skip-live]`.

- [ ] **Step 1: Failing tests** for `check_golden.py` on hand-made mini run dirs (one per `G1`–`G6`; `G7` covered by Step 4).
- [ ] **Step 2–3:** FAIL → implement → PASS.
- [ ] **Step 4: Golden run.** Copy `inputs/` and `brd.md` to `04-Testing/golden/run-<yyyymmdd>/01-Resources/raw/`; start a fresh session (or subagent) with only the plugin loaded (`claude --plugin-dir 03-Implementation/automation-factory`) and the prompt "Build this automation"; answer gates from `answers.md`; let it finish. Run `python -I -B 04-Testing/golden/check_golden.py 04-Testing/golden/run-<yyyymmdd>` → exit 0.
- [ ] **Step 5: Record** session observations (where the agent hesitated, extra questions, iteration count) in `04-Testing/golden/run-<yyyymmdd>/observations.md` — this folder is git-ignored; copy the observations file alone to `04-Testing/golden/observations-<yyyymmdd>.md`. Fix any skill that caused a hesitation (re-run that skill's scenario).
- [ ] **Step 6: Commit** `test: golden end-to-end sample portal`.

---

## Milestone 8 — Playwright generator

### Task 22: Playwright flavor and `af-gen-playwright`

**Files:**
- Create: `P/skills/af-gen-java-selenium/assets/maven-template/playwright/` (`core/{BrowserFactory.java,Locators.java}` — `Locator find(Page p, String id)` via `frameLocator` chain and strategy fallback using `count() > 0`; `LocatorsFixtureTest.java` with the same three `tc000_` cases; `pom-dependencies.xml`), `P/skills/af-gen-playwright/{SKILL.md,references/playwright-standards.md,references/playwright-defaults.json}`, `04-Testing/scenarios/af-gen-playwright/*`
- Modify: `P/skills/af-gen-java-selenium/scripts/scaffold_java.py` (defaults lookup for flavor `playwright` reads `../../af-gen-playwright/references/playwright-defaults.json`), its test `test_playwright_flavor_requires_defaults_file` → replace with `test_playwright_scaffold_builds` (Maven-gated).
- Modify: `P/skills/af-gen-java-selenium/scripts/java_lint.py` — `J1` also flags `com.microsoft.playwright` imports in flows.

**Interfaces:**
- Consumes: Task 13 `scaffold`, Task 14 `emit`, Task 15 lint, Java pack's `generation-method.md` (the Playwright skill states only the differences).

- [ ] **Step 1: Failing tests** (Python + template Java) as listed. **Step 2–4:** FAIL → implement → PASS (first Playwright run downloads browsers — ask the owner before the first run, since it downloads ~150 MB).
- [ ] **Step 5: Scenario + golden variant:** re-run Task 21 Step 4 with the owner override "use Playwright" → `check_golden.py` exit 0 (`G5` lint applies to Playwright too).
- [ ] **Step 6: Commit** `feat(playwright): playwright flavor and af-gen-playwright skill`.

---

## Milestone 9 — AutomationEdge bridge and Step Documents from existing workflows

### Task 23: AE target in design and test (`ae_cases_bridge.py`)

**Files:**
- Create: `P/skills/af-test/scripts/ae_cases_bridge.py`, `…/tests/test_ae_cases_bridge.py`
- Modify: `P/skills/af-test/SKILL.md` and `references/test-loop.md` (AE branch), `P/skills/af-design/SKILL.md` (AE handoff section already present — verify only)

**Interfaces:**
- Consumes: `simulate_flow.py` output `<project>.cases.json` (format per `ps-workflow-standards/references/simulation.md`: cases with `params` and `stubs` keyed `WF_Name::StepName`), test-cases.json, step doc, and a step→AE-step map `03-Implementation/ae/af-step-map.json` (`{"MOD_x.S010": "WF_Login::WC_Login"}`) that the AE authoring phase writes.
- Produces: `to_sim_cases(testcases: dict, step_map: dict, stepdoc: dict) -> dict` (one sim case per TC: `inputs` → `params`; `page_states` → `stubs` rows for the mapped steps — `rows:<n>` → n invented rows, `absent` → `"rows": []`); `results_from_report(report_md: str, tc_ids: list[str]) -> dict` (verdict per case → `af-results/1`); `write_tc_map(iteration_dir, testcases)`. CLI `ae_cases_bridge.py to-cases|results …`.
- The AE authoring step (in `af-orchestrator` phases.md) must write `af-step-map.json` while `ae-workflow-gen` names steps.
- Sealed files (spec O1): `ae-workflow-gen` seals on write. `af-test` asks for the owner's approval of scratch unsealing **in the gate-2 message** (recorded as `af-state.json → gates.design.ae_scratch_unseal: true`). With it, each iteration unseals a copy through `ae-workflow-gen`'s seal tool into `04-Testing/iteration-N/ae-scratch/` (git-ignored), simulates, and deletes the folder in a `finally`-style last step; the report states it was deleted. Without it, the AE loop stops at "ready for manual simulation" and says so.

- [ ] **Step 1: Failing tests:** `test_inputs_to_params`; `test_rows_state_to_stub`; `test_absent_state_empty_rows`; `test_unmapped_locator_reported`; `test_results_verdicts_mapped`. Also in `af_state.py` (Task 6 file): `test_ae_scratch_unseal_flag_only_with_design_gate` (the flag can be set only together with `approve design`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Scenario:** golden inputs with owner override "use AE" → design writes AE handoff with marker; authoring is delegated to `ae-automation-designer`/`ae-workflow-gen` (requires `PS_HOME`; if absent the scenario stops at the handoff and that is the expected result); when present, `af-test` runs `simulate_flow.py` with bridged cases and reports with the simulator's limits.
- [ ] **Step 6: Commit** `feat(ae): AE test bridge`.

### Task 24: `af-stepdoc-from-workflow`

**Files:**
- Create: `P/skills/af-stepdoc-from-workflow/{SKILL.md,references/reverse-mapping.md}`, `scripts/psw_to_stepdoc.py`, `scripts/tests/test_psw_to_stepdoc.py`, `04-Testing/scenarios/af-stepdoc-from-workflow/*`

**Interfaces:**
- Consumes: `flowmodel.load(path) -> Flow`, `flowmodel.load_folder(folder)`, `psxml.load_plain_xml` (raises `SealedFileError`) from `<AF_SKILLS_HOME>/ps-workflow-standards/scripts`; the reverse of the spec 9.3 table; web-gui step XML field names read from `epic-referral-bots/assets/samples/` (record the field names found in `reverse-mapping.md`).
- Produces: `convert(path: str) -> tuple[dict, list[Finding]]` (a `.psp` → one module per called `.psw`, `flow` from the process hops; a `.psw` → one module; steps in hop order from the start step; FilterRows/ConditionsStep → `decision` with branches from true/false hops; WorkflowExecutor → `call`; unknown types → `custom` with the AE type in the description; locators from the step's XPath/frame settings; parameters from `Flow` params with `secret` kept and **defaults dropped**); findings `PW1` sealed (error, tells the user to unseal a copy via `epic-referral-bots/scripts/unseal_copy.py`), `PW2` unmapped step type (info), `PW3` unreachable step skipped (warn). CLI `psw_to_stepdoc.py <file|folder> --out <step-document.json> [--md <file>]`.

- [ ] **Step 1: Failing tests** using `ps-workflow-standards/scripts/tests/support.make_psw` (import by path; skip the test module if the skill is not installed): `test_linear_web_steps`; `test_filter_rows_becomes_decision`; `test_executor_becomes_call`; `test_unknown_type_custom`; `test_sealed_refused`; `test_defaults_not_copied`; `test_output_validates`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Sample smoke:** convert `epic-referral-bots/assets/samples/ReferralIntake_CommonFlow/` into a scratch folder outside the repo; expect a valid step doc and `PW2` counts reported; delete the output (counts only in notes).
- [ ] **Step 6: Scenario:** "Turn WF_EPIC_Portal_Login into a Step Document so we can build it in Java" → checklist: refuses sealed originals, converts a copy, step doc valid, open questions for `custom` steps, offers to start `af-orchestrator` with mode `stepdoc`.
- [ ] **Step 7:** baseline → SKILL.md → with skill passes. **Step 8: Commit** `feat(kb): af-stepdoc-from-workflow skill`.

---

## Milestone 10 — Release

### Task 25: Packaging, install guide, full verification

**Files:**
- Create: `P/README.md` (what each skill does, the phase diagram from spec section 5, how to start: "Use af-orchestrator"), `05-Final_Solution/INSTALL.md` (install with `claude plugin marketplace add "<repo>/03-Implementation"` then `claude plugin install automation-factory@af-local`; dev use with `claude --plugin-dir`; prerequisites JDK 17+, Chrome, internet; no admin rights and no Maven install needed — the Maven Wrapper in each generated project fetches Maven per user; optional `PS_HOME` for AE), `05-Final_Solution/CHANGELOG.md` (`0.1.0`)
- Modify: `04-Testing/meta/test_plugin_layout.py` — add `test_expected_skill_set` (exactly: `af-orchestrator, af-standards-core, af-intake, af-stepdoc-from-workflow, af-requirements, af-design, af-gen-java-selenium, af-gen-playwright, af-test`) and `test_no_real_inputs_in_plugin` (no file under `P/` is byte-identical to a file in `01-Resources/` when that folder exists, and `leak_check.collect_recorded_values(01-Resources/EG_Journey)` values do not appear under `P/`).

- [ ] **Step 1: Failing tests** above → **Step 2:** run → FAIL → **Step 3:** write docs and fixes → **Step 4:** `python -I -B 04-Testing/run_all_tests.py` → all PASS with `AF_REQUIRE_MAVEN=1`.
- [ ] **Step 5: Install check:** install from the local marketplace in a fresh session; confirm all nine skills are listed; uninstall the dev `--plugin-dir` usage.
- [ ] **Step 6: Commit** `release: automation-factory 0.1.0` and tag `v0.1.0`.

---

## Order and dependencies

```
T1 → T2 → T3, T4 → T5 → T6 → T7, T8, T9 → T10 → T11 → T12 → T13 → T14, T15 → T16 → T17, T18 → T19 → T20 → T21 → T22, T23, T24 → T25
```

Independent groups once their inputs exist: {T3, T4}, {T7, T8, T9}, {T14, T15}, {T17, T18}, {T22, T23, T24}.
The first usable release for Java + Selenium is the end of Milestone 7 (T21 golden run green).
