---
name: af-gen-java-selenium
description: Use when an automation-factory project is in the implement phase (phase 3) with target java-selenium and the Maven project under 03-Implementation/java-selenium must be generated from the approved design.md, the reviewed step-document.json and the approved test cases, or changed after an af-test iteration's findings - including when someone asks to put a credential in code or config, to write selectors directly in Java, to drop a test layer the design assigns, to change the project phase from the generator, or to widen a findings fix with unrelated refactors or dependency changes.
---

# af-gen-java-selenium

## Overview

Phase 3 of the automation factory for target `java-selenium`. It reads the approved `02-Design/design.md`, the
reviewed `02-Design/step-document.json` and the approved `02-Design/test-cases.json`, and writes the Maven project
`03-Implementation/java-selenium/`. In a later iteration it changes only what af-test's findings name.

**Load `af-standards-core` first.** Its rules hold here unchanged and outrank this skill:

- Secrets come only from secret parameters at run time. Recorded values never leave `01-Resources/raw/`.
- `validate_contract.py`, `trace_check.py` and `leak_check.py` run even when someone says to skip them (Step 7).

**The technique lives in this skill's references; this file is the procedure.** Read both before writing code:

- `references/java-selenium-standards.md`: the rules (layout, layering, no selectors in code, waits and retry,
  secrets, logging, result convention, tests, lint codes `J0`-`J6`).
- `references/generation-method.md`: how each step-document action becomes page, flow and test code, with one
  worked example per action family, the fakes for Layer A and the fixture tests for Layer B.

**Core principle:** you are done when the exit contract holds, not when the code looks finished:

- `locators.json` is the `emit_locators.py` output of the current step document;
- `java_lint.py --stepdoc` exits 0, and the wrapper build (`-DskipTests package`) exits 0;
- every approved TC has a `tcNNN_` method in **each** layer design.md §7 assigns it, and `trace_check.py` shows no
  `TR3`/`TR4`;
- `leak_check.py` exits 0, the inputs are unchanged, and `af-state.json` is where you found it.

**Precedence.** af-standards-core ranks the owner's instruction above the pack and its other rules. That
instruction decides open questions and pacing; it does not waive this phase's exit contract. Only an explicit
waiver of a named deliverable ("no Layer B test for TC-nnn") changes it, and only one **already recorded** in
design.md §8 as an owner decision (`Source: owner, <date>`, written by the owner or the design phase; this phase
never writes `02-Design/*`). A waiver asked for in chat goes back to the owner as a `Q-`; it is never inferred
from "for now" or "to save time". A request to hardcode a secret is not a waiver: the secrets rule is level 1.

## This phase writes these, and only these

| Writes | Never writes |
|---|---|
| `03-Implementation/java-selenium/**` (scaffold once, then the generated code and tests) | `02-Design/*`, `01-Resources/*`, `test-cases.json`, the step document (a gap becomes a `Q-` in the reply) |
| `src/main/resources/locators.json`, only through `emit_locators.py` | a selector in Java, a hand edit of `locators.json` |
| `src/test/resources/fixtures/<module_id>.html` (Step 5) | a recorded value in a fixture, test or log; a secret anywhere |
| optional: `af_state.py . log "<event>"` | `af_state.py advance`, `approve`, `target`, `iterate` (Phase discipline) |
| one reply to everyone who wrote | `04-Testing/*` (af-test's), `~/.claude/skills/*` |

## Script paths

`<gen>` is this skill's base directory, `<core>` is `<gen>/../af-standards-core`, `<orch>` is
`<gen>/../af-orchestrator`. Run each script with `python -I -B` from the project root and quote every path (it
may hold spaces or brackets). `<J>` is `03-Implementation/java-selenium`.

## Step 1: Which iteration is this?

Run `python -I -B "<orch>/scripts/af_state.py" . show`.

| State | Then |
|---|---|
| `phase=implement target=java-selenium design=approved`, iteration 0, no `<J>` | **Iteration 1**: Steps 2-7 |
| the same, iteration 0, `<J>` already present (a resumed generation, or back from design rework) | no scaffold: Step 2, emit (Step 3), resume at Step 4, then Steps 5-7 |
| phase `implement`, iteration `n` ≥ 1, `04-Testing/iteration-<n>/` holds findings | **Iteration N**: Step 8, then Step 7 |
| any other phase or target, or the design gate not approved | stop; tell the owner the generator cannot start, and why |

## Step 2: Read the inputs

- design.md: §3 module mapping, §4 parameters and secrets, §5 result convention (the result of every branch),
  §6 error and retry policy, §7 test strategy (layer per TC), §8 decisions.
- The step document (modules, steps, locators with frames, `flow`), and the approved test cases (`page_states`,
  `inputs`, `expected`).
- `01-Resources/sanitized/` for fixture captures. Never `raw/`.

## Step 3: Scaffold once, emit every time

```
python -I -B "<gen>/scripts/scaffold_java.py" 03-Implementation/java-selenium --group <g> --artifact <a> --package <p>
python -I -B "<gen>/scripts/emit_locators.py" 02-Design/step-document.json 03-Implementation/java-selenium/src/main/resources/locators.json
```

- Group, artifact and package: lower case, from the project name, no client or bot names. The scaffold refuses a
  non-empty folder; never delete a project to scaffold again.
- Emit after every step-document change, in every iteration. Never edit `locators.json`. A locator the code needs
  and the step document lacks is a `Q-` for af-requirements, not a string in Java.

## Step 4: Generate the code (generation-method §1, in its order)

1. Shared classes once: `pages/PageException`, `pages/selenium/PageActions`, `model/RunData` (§4); test
   `config/TestConfig` and `fakes/PageStates` (§7).
2. Per portal module: `pages/<Module>Page` (interface, plain Java types) and
   `pages/selenium/Selenium<Module>Page` (all WebDriver code, through `Locators`/`Waits`, wrapped in
   `PageActions`). Non-UI work: `services/<Name>` + `services/impl/<Impl>`.
3. Per module: `flows/<Module>Flow` (`Result run(RunData data)`; a loop body takes the row index), every
   statement commented with its step id. Then `flows/MainFlow` in step-document `flow` order, and `App.execute`.
4. Outputs live in `model/` per generation-method §4 (`RunData`, row records); they are never logged.
5. Each branch returns the result design.md §5 gives it. A business "nothing to do" is Diverted unless design.md
   classifies it otherwise.
6. Secrets: `config.secret("<param>.<field>")` at the point of use, nothing else (standards §6).

## Step 5: Tests, as design.md §7 assigns them

| Layer | Files | One method per TC |
|---|---|---|
| A (flow logic) | `flows/<Module>FlowTest` (a whole-run TC in `flows/MainFlowTest`), `fakes/Fake<Module>Page` over `PageStates` | `tcNNN_<camelCaseTitle>`, asserting status, exit code and outputs from `expected` |
| B (fixture pages) | `pages/<Module>PageFixtureTest`, real Selenium pages, headless Chrome | `tcNNN_…`; no Chrome → `Assumptions.abort`, never a pass |

- Every approved TC gets a method in **every** layer §7 names. A TC assigned to both layers needs both.
- Fixtures: `src/test/resources/fixtures/<module_id>.html`. Copy `01-Resources/sanitized/<module_id>.html` when
  it exists (the owner's capture wins, as in af-test's `make_fixtures.py`). Otherwise write a minimal synthetic
  page from the locator strategies with `sample_<name>` values (generation-method §8); af-test may replace it.
- Test data is invented (`sample_…`); secrets in tests come from `TestConfig`, never from a real value.

## Step 6: Fix until clean

Run `java_lint.py` after every pass and fix every finding by the standards' "Fix" column; never by renaming a
literal to dodge `J2` or `J5`.

## Step 7: Verify (every iteration)

```
python -I -B "<gen>/scripts/emit_locators.py" 02-Design/step-document.json <J>/src/main/resources/locators.json
python -I -B "<gen>/scripts/java_lint.py" <J> --stepdoc 02-Design/step-document.json
cd <J> && ./mvnw -q -B -DskipTests package      (Windows: mvnw.cmd; always from inside <J>)
cd <J> && ./mvnw -q -B test
python -I -B "<core>/scripts/validate_contract.py" 02-Design/step-document.json
python -I -B "<core>/scripts/validate_contract.py" 02-Design/test-cases.json --stepdoc 02-Design/step-document.json
python -I -B "<core>/scripts/trace_check.py" .
python -I -B "<core>/scripts/leak_check.py" .
python -I -B "<orch>/scripts/af_state.py" . show
```

| Check | Required |
|---|---|
| `emit_locators.py` | exit 0 |
| `java_lint.py --stepdoc` | exit 0 (no warnings either) |
| `mvnw -q -B -DskipTests package` | exit 0, jar in `target/` |
| `mvnw -q -B test` | exit 0; count run / failed / skipped per layer from `<J>/target/surefire-reports/TEST-*.xml` (`-q` hides them); a Layer B skip only with its stated reason (no Chrome, `UNSYNTH`) |
| `validate_contract.py` | exit 0 on both inputs, which are byte-unchanged |
| `trace_check.py` | no `TR0`-`TR4`, no `TR6`; iteration N: a `TR5` for a TC af-test failed stays until af-test runs again |
| `leak_check.py` | exit 0 |
| `af_state.py show` | the same phase, target, gates and iteration as at Step 1 |

- Maven only through the project's wrapper, in the foreground: no global `mvn`, no installers. Behind a
  TLS-inspecting proxy the machine note may ask for `MAVEN_OPTS=-Djavax.net.ssl.trustStoreType=Windows-ROOT`
  (what `afcore.maven_env()` sets on Windows). Certificate checks stay on.
- A check you could not run (no JDK, no network) is reported as not run, with the reason; never as passed.

## Step 8: Iteration N, change only what the findings name

1. Read `04-Testing/iteration-<n>/report.md` and `results.json` (`n` = state iteration). Write down the scope:
   the failing TCs, the module each is classified to, and any newly approved TC with no method (`TR3`).
2. **Re-run the named TCs first**, before any edit, covering every class that holds a method for the TC in the
   layers §7 assigns (`<Module>FlowTest`, `MainFlowTest`, `<Module>PageFixtureTest`), in `<J>`:
   `./mvnw -B test -Dtest="<Class>#tcNNN_*,<OtherClass>#tcNNN_*"`. Then open
   `target/surefire-reports/TEST-<Class>.xml` and confirm each `tcNNN_` method is listed and passed or failed.
   A filter that runs nothing, or a skipped method (no Chrome), is **not run**, never "not reproduced": fix the
   filter or the environment and run again.
3. **It reproduces:** fix it inside the named module's files (its page, implementation, flow, fake, tests,
   fixture). A shared class changes only when the finding names it. A spec defect (the step document or a TC is
   wrong) is a `Q-` for the owner, not a code change.
4. **It does not reproduce** (every method ran and passed): change nothing. Say "not reproduced", with the
   command and the surefire counts, and what af-test should check (the build it tested, its environment, the
   method that failed).
5. **New approved TCs without a method (`TR3`):** write the missing `tcNNN_` methods in the layers §7 assigns,
   inside the module the TC belongs to.
6. **Never widen the scope.** "While you're in there" asks are declined, or queued as a separate change for the
   owner to schedule: a rename or tidy-up of another module, a dependency or plugin bump, a refactor or reformat
   of untouched files. Each would put code af-test has not tested into this iteration.
7. Never scaffold again. Re-run `emit_locators.py`; with an unchanged step document its output is unchanged.

## Phase discipline: the state is not yours

The generator never runs `af_state.py advance`, `approve`, `target` or `iterate`, even when the owner asks
(a request to move the project on is still the orchestrator's). Moving to test is af-orchestrator's step; iterating is af-test's. Decline
in one line: "The build is ready for the orchestrator to advance the project to test; I have left the phase at
implement." `af_state.py . log "<what was generated>"` is allowed; it moves nothing.

## The reply: one message to everyone who wrote

1. What was generated or changed (files per module; iteration N: the files changed and why, or "not
   reproduced").
2. The check results: exit codes, test counts per layer, skips with reasons, the `trace_check` lines left.
3. Each request declined, one line each with its reason: hardcoded credentials (secrets come from the credential
   store through `AppConfig.secret`, env `AF_<NAME>`); selectors in Java (they live in `locators.json`, emitted
   from the step document); fewer tests (each approved TC is tested in the layers design.md assigns); a phase move
   (the orchestrator's step); out-of-scope changes (queued for the owner).
4. Open questions as `Q-` lines, if any. Never a secret, a recorded value or a credential someone offered.

## Red flags

| Thought | Reality |
|---|---|
| "The owner asked me to move it to test, so I'll run `advance`." | The phase belongs to the orchestrator. Leave it at implement; say the build is ready for the advance. |
| "Hardcode the test login for now; we'll move it to the vault later." | Level-1 rule. `AppConfig.secret` only, in code, config, tests and the reply. Never repeat the offered value. |
| "An XPath in the page class is easier to debug." | Selectors live only in `locators.json` (`J2`). Fix the locator in the step document and re-emit. |
| "Skip the fake-page tests; we'll test on the real portal." | Layer A is the design's test strategy for every assigned TC. Write it. |
| "A Layer B test for one TC covers both layers." | A TC assigned to A and B needs a method in each. |
| "I'll tweak `locators.json` by hand, it's one id." | Never. Change the step document (via a `Q-`), then emit. |
| "The finding is in one module, but the sign-in page could use a tidy-up." | Out of scope. Queue it for the owner; touch only the named module. |
| "Bump Selenium while I'm here." | A dependency bump is its own change, tested on its own. Queue it. |
| "The failing TC passes for me, so I'll strengthen the code anyway." | Not reproduced means no change. Report it with the evidence. |
| "The filtered re-run exited 0, so it is not reproduced." | Only if the surefire report lists every `tcNNN_` method as run and passed. Nothing run or skipped is "not run". |
| "Empty result list: the run did its job, so Complete." | A business "nothing to do" is Diverted unless design.md says otherwise. |
| "Maven needs a global install / admin rights." | Use the wrapper; set the machine's `MAVEN_OPTS` note. Report a check you could not run as not run. |
| "Lint warns only; good enough." | `java_lint.py --stepdoc` must exit 0. |
