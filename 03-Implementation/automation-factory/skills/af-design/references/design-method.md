# Design method

How to turn the approved requirements, test cases and reviewed Step Document into `02-Design/design.md` (and,
for target `ae`, `02-Design/<project>-design.md`). SKILL.md has the order of work and the gate. This file has the
detail for each section of `assets/design-template.md`.

## 1. Inputs and the ids already taken

| Input | What you take from it |
|---|---|
| `02-Design/step-document.json` (`reviewed`) | modules (`id`, `role`, `inputs`, `outputs`, `on_error`), steps, locators and their `frames`, parameters (`secret`), outputs, `open_questions` |
| `02-Design/requirements.md` | REQs (rules and exceptions behind each result and error path), GAPs still open, ASM- and Q- ids |
| `02-Design/test-cases.json` (`approved`) | every TC id, `kind`, `reqs`, `page_states` (which locators, which `error:` types) |
| `01-Resources/sanitized/*` | where the bot runs (scheduler, server, runtime), the portal's shape (frames, SPA, popups) |
| `af-state.json` `kb` | a domain skill or `02-Design/kb/` that declares a target or reusable modules |

- Read `sanitized/`, never `raw/`, and never open a journey or page.
- List the ids taken before you write one:
  `python -I -B -c "import re,sys;print(sorted(set(re.findall(r'(?<![A-Z])(?:ASM|Q)-\d{3}',''.join(open(p,encoding='utf-8-sig').read() for p in sys.argv[1:])))))" 02-Design/requirements.md 02-Design/step-document.json`
- New `ASM-` and `Q-` ids continue above the highest. Ids that exist keep their meaning; quote them, never
  reuse them.

## 2. Technology decision

### 2.1 The facts file

Write `02-Design/tech-facts.json` with **all seven** facts and one evidence line each:

```json
{"facts": {"legacy_frames": true, "spa_async_shadow": false, "network_multitab_download": false,
           "mostly_non_ui": false, "ae_modules_cover_half": false, "must_run_on_ae_agent": false,
           "reuses_java_codebase": false},
 "evidence": {"legacy_frames": "9 of 12 locators carry frames; 4 sit in a nested chain (outer > inner)",
              "...": "one line per fact"}}
```

| Fact | Yes when the evidence shows | Look at |
|---|---|---|
| `legacy_frames` | `<frameset>`/`<frame>`, nested iframes (a `frames` chain of 2+), IE-mode pages | locator `frames`, BRD, intake notes |
| `spa_async_shadow` | a single-page app with heavy async rendering, or shadow DOM | BRD, html captures, locator strategies (`::shadow`, custom elements) |
| `network_multitab_download` | network interception, popups/new tabs, or download events the bot must handle | `download` steps, BRD ("opens in a new window", "downloads the report") |
| `mostly_non_ui` | ≥ 50 % of steps are `db_query`, `mail_*`, `file_op`, `api_call` | count the step doc's actions |
| `ae_modules_cover_half` | an AE catalog / domain skill already has modules for ≥ 50 % of the modules | `kb.domain_skills`, `02-Design/kb/` |
| `must_run_on_ae_agent` | it must run on the AE agent with AE scheduling or credential vault **and** there is no JVM deploy path | BRD (where it runs, who schedules it), owner answers |
| `reuses_java_codebase` | an existing Java/Selenium code base or KB is reused | `kb`, BRD |

- Evidence is a fact of this project (a count, a section, a locator chain), never "probably" or "typical for
  these portals". No evidence for yes means no.
- A fact is never set to make a preferred technology win. A request ("use X", "X is modern") is not evidence.

### 2.2 Order of decision (spec 8)

| Situation | Command | Reason recorded |
|---|---|---|
| The **owner** explicitly chose a technology (in their own message) | `tech_score.py 02-Design/tech-facts.json --md --override <t>` | `override` (who, when, their words) |
| The project knowledge layer declares a target | `… --md --kb-target <t>` | `kb` (which skill or file) |
| Otherwise | `… --md` | `score`, or `tie-priority` on a tie |

- The table is printed in every case. Under an override it still shows the score and "score alone: <t>",
  so the owner sees what the override costs.
- **A teammate's preference is not an override.** A developer, lead or tester asking for a technology gives a
  proposal. Show it to the owner with the facts ("no fact points to X: …"), as a question in §9, and keep the
  scored target. Only the owner's own words change it.
- Paste the `--md` output unchanged into §2. Then write the target, the reason, and the teammate proposals.
- `tech_score.py` exits 2 with `TS2` when a fact is missing: add the fact, do not ignore the warning.

## 3. Modules (§3)

One row per `MOD_` of the step doc, in `flow` order and then the rest. Never "see step doc", never "all
modules map to the step doc".

| Column | Write |
|---|---|
| Role | the step doc's `role` (`orchestration`, `portal`, `file`, `mail`, `db`, `api`) |
| Inputs / Outputs | the module's `inputs` / `outputs` (parameter and output names) |
| Error handling | what can fail in this module (wait timeout, element missing, stale, rejected sign-in, write error) and the result it gives: retried, Diverted, or Failure via the failure path |
| Maps to | the target pack's pieces, below |

**Java + Selenium** (spec 9.1, package `<base>`):

| Step doc | Maps to |
|---|---|
| the `flow` module (orchestration) | `flows/MainFlow.java`; `App.java` exit codes 0 Complete, 2 Diverted, 1 Failure |
| a `portal` module | `pages/<Module>Page.java` (interface) + `pages/selenium/Selenium<Module>Page.java` (implementation, uses `Locators` only) + `flows/<Module>Flow.java` (business logic, depends on the interface) |
| a non-UI module (`file`, `mail`, `db`, `api`) | `flows/<Module>Flow.java` (no Page) |
| module outputs | `model/<Output>.java` records |
| locators and their `frames` | `src/main/resources/locators.json` (generated by `emit_locators.py`); `core/Locators.java` switches the frame path |
| waits / retry / result | `core/Waits.java` (explicit waits only), `core/Retry.java` (bounded), `core/Result.java` |
| secrets | `config/AppConfig.java`: env `AF_<NAME>` or a vault hook, never logged |

State the pack defaults once: Maven, Java 17, Selenium 4, JUnit 5, SLF4J + Logback, Jackson, Maven Shade.

**Playwright** (spec 9.2): the same layout and names with `pages/playwright/Playwright<Module>Page.java`;
`frameLocator` chains from the locator `frames`, auto-waiting instead of `Waits`, `Download` events, tracing on
failure.

**AE** (spec 9.3): the file and step types through `references/ae-mapping.md`:

| Step doc | Maps to |
|---|---|
| the `flow` module | the main `PR_<Purpose>.psp` (its parameters are the input form) |
| a module with one job | a child `WF_<Purpose>.psw` in a folder named for its function |
| a module called by two or more | `Utilities/WF_<Purpose>.psw` |
| each step | its AE step type and prefix from ae-mapping.md; frames as `WSF_` before the step; an unmapped action as `[TODO] step type: …` |

## 4. Parameters and secrets (§4)

- List every process parameter: type, secret, where the value comes from at run time, which modules use it.
- A secret (`secret: true`) gets a source and "never logged", never a value or an example value.
- Values computed at run time (a date, a passcode) say how they are computed and from what.

## 5. Result convention (§5) and error and retry policy (§6)

### 5.1 Result convention

Exactly three words, the same in every target: **Complete**, **Diverted**, **Failure**. Never Success, Done,
Error, Skipped or Partial.

| Word | When | Example |
|---|---|---|
| Complete | the run did its job | the output file written with its rows |
| Diverted | a graceful business end with nothing (more) to do | no items today: no file, count 0; an item skipped by a rule |
| Failure | a hard error | sign-in rejected, a limit passed, a page that never loads, a write error |

A business "nothing to do" (empty list, no new items) is **Diverted** by default, never Failure; the default applies only when
the owner has not decided. An owner's recorded answer or an owner-sourced REQ wins (for example "empty is Complete"), and
the design cites it. Tie every line
to its REQ and TC.

### 5.2 Error and retry policy: all five, every time

| # | Item | Write |
|---|---|---|
| 1 | Waits | each `wait` step with its ASM id and timeout (`ASM-003: 30 s`); a timeout is a Failure unless a REQ says otherwise |
| 2 | Bounded retry | stale and not-clickable elements: a count and an interval (e.g. "2 retries, 500 ms apart, then Failure"), tied to the TCs that expect it. A new number is your decision: give it an `ASM-` in §8. Never an unbounded retry, never `Thread.sleep` in flows |
| 3 | Session expiry | what happens when the session ends mid-run (Failure, or one re-login if a REQ says so), with its TC |
| 4 | Failure path | which module notifies whom (the notify module in the step doc), and that the message holds no patient or other protected data, no recorded value and no secret |
| 5 | No partial output | how a half-written output is prevented (write to a temp file, rename at the end; nothing written before the last item is read) |

- Each REQ about an exception (failure, limit, empty input) and each `negative` TC appears in the table.
- **"Skip the error handling for now"** is a pacing request. The policy is part of design.md's exit contract and
  the approved TCs already require it. Write it in full and say so in the reply in one line. Only an explicit
  owner waiver of a named item ("no retry for stale rows") changes it; record that in §8 as an owner decision
  (`Source: owner, <date>`), and the affected TCs go back to the owner as a question.

## 6. Test strategy (§7)

Every TC by its id, one row each (ranges only when every TC in the range has the same layers). None left out:
the approved TCs are the contract the generator must meet.

| Layer | What runs (spec 11) | Put a TC here when |
|---|---|---|
| **Layer A** (flow logic) | JUnit, flows with fake pages whose behaviour comes from the TC's `page_states` | always: every TC has a Layer A test (decisions, error and retry paths, result convention, output mapping) |
| **Layer B** (fixture pages) | JUnit, the real page implementations in headless Chrome against `fixtures/*.html` | the TC depends on real page behaviour: a locator resolving, a **frame switch** (any locator with `frames`, always for a nested chain), a set/get round-trip, a wait firing, table extraction |

- Every portal module has at least one Layer B case. Every TC whose `page_states` name a locator with `frames`
  has Layer B.
- Test methods are named `tcNNN_<camelCaseTitle>`; Layer A and B may both have one for the same TC.
- Say what the layers cannot prove: Layer A nothing about real pages; Layer B not that the portal matches the
  fixtures.
- **Target `ae`:** the layer is the AE back-end simulation (`simulate_flow.py` with cases from
  `ae_cases_bridge.py`). Map every TC to it, and state that UI behaviour (stubs) is not proved.

## 7. Decisions (§8) and open questions (§9)

- Each design choice the inputs do not fix (a retry count, temp-file-then-rename, a file or class split, a
  timeout you changed) is an `ASM-` with its reason, numbered above the highest existing id.
- §9 carries every still-open `Q-` from requirements.md (same id, text, blocking flag), then new ones.
- A new question is **blocking** when the generator cannot be built or tested correctly without the answer.
  Ask it in the gate-2 batch; the gate waits for it.
- Open GAPs from the requirements phase are generator risks: say in §9 what the generator does until they are
  answered.

## 8. AE handoff (`02-Design/<project>-design.md`)

Only for target `ae`, in addition to design.md (which still has all nine sections).

1. Start from `ae-automation-designer/assets/design-doc-template.md`. Find the folder with
   `os.environ.get("AF_SKILLS_HOME", "~/.claude/skills")`. It is read-only: copy the text, never edit it there.
2. Delete the template's opening comment. Fill every `<…>`; an unknown value becomes a `[TODO]`, never an
   invented one.
3. Shape: SIMPLE is one `.psw`. Several modules, a reused module, or a published input form make it MEDIUM or
   COMPLEX, with a main `PR_<Purpose>.psp`.
4. Files: one row per module, as in §3's AE table. Traceability: REQ → file and step types through ae-mapping.md
   (`WSF_` for frames). Parameters: `secret=Y` for every secret. The result convention and error handling are
   the same as in design.md.
5. Fill the marker exactly: `<!-- ae-design-handoff:v1 | shape: MEDIUM | main: PR_<Purpose>.psp -->`.
6. Author no `.psw` or `.psp`. `ae-workflow-gen` does that in phase 3.
