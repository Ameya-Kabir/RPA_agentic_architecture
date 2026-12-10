---
name: af-gen-playwright
description: Use when an automation-factory project is in the implement phase (phase 3) with target playwright and the Maven project under 03-Implementation/playwright must be generated from the approved design.md, the reviewed step-document.json and the approved test cases, or changed after an af-test iteration's findings - including when someone asks to write page.locator or XPath selectors in Java, to add page.waitForTimeout or Thread.sleep after clicks, to put a credential in code or config, to drop a test layer the design assigns, to download a browser, to change the project phase from the generator (even when the owner asks to move it on to test), or to widen a findings fix with unrelated changes.
---

# af-gen-playwright

## Overview

Phase 3 of the automation factory for target `playwright` (Java + Playwright for Java). It is the Java pack with a
different browser library: everything not stated here is **exactly** `af-gen-java-selenium`. This file lists the
differences; the procedure, the iteration rules and the reply are that skill's.

**Load `af-standards-core` first** (its rules hold unchanged and outrank this skill), then read, in this order:

1. `../af-gen-java-selenium/SKILL.md`: the procedure. Follow its Steps 1-8 (which iteration, inputs, scaffold and
   emit, generate, tests, fix until clean, verify, iteration N), its **Precedence** note, **Phase discipline**,
   **The reply** and **Red flags**, with the substitutions below. Iteration N is its Step 8 unchanged: re-run the
   named TCs first; "not run" is never "not reproduced"; change nothing outside the named module.
2. `references/playwright-standards.md`: the differences from `java-selenium-standards.md`, section by section.
3. `../af-gen-java-selenium/references/java-selenium-standards.md` and `generation-method.md`: the rules and the
   action map, for everything the Playwright standards do not change.

**Substitutions when following the Selenium procedure:**

| In `af-gen-java-selenium` | Here |
|---|---|
| target `java-selenium`, `<J>` = `03-Implementation/java-selenium` | target `playwright`, `<J>` = `03-Implementation/playwright` |
| `scaffold_java.py <J> --group … --artifact … --package …` | the same plus `--flavor playwright` (without it you get the Selenium flavor) |
| `pages/selenium/Selenium<Module>Page`, `PageActions` for Selenium exceptions | `pages/playwright/Playwright<Module>Page`, `PageActions` for Playwright exceptions |
| `core/DriverFactory`, `WebDriver`, `WebElement` | `core/BrowserFactory`, `Page`, `Locator` |
| Layer B in headless Chrome through Selenium | Layer B in headless Chrome through Playwright |

`<gen>` (the scripts: `scaffold_java.py`, `emit_locators.py`, `java_lint.py`) is `<pw>/../af-gen-java-selenium`,
where `<pw>` is this skill's base directory. The defaults (Playwright version and the shared pins) are
`references/playwright-defaults.json` here; never edit a version in `pom.xml` by hand.

## This phase writes these, and only these

Same table as `af-gen-java-selenium`, with `03-Implementation/playwright/**` in place of the Selenium folder. Never
`02-Design/*`, `01-Resources/*`, `04-Testing/*`, a selector in Java, a hand edit of `locators.json`, a secret or a
recorded value anywhere, or `af_state.py advance|approve|target|iterate`.

## What differs (details in `references/playwright-standards.md`)

- **Template classes.** `core/BrowserFactory` replaces `DriverFactory`: `BrowserFactory.open(headless, downloadDir)`
  returns a `Session` (`page()`, `close()`). `Locators.find(Page, id[, params])` returns a lazy `Locator`;
  `findAll` returns `List<Locator>`. Same ids, same `${name}` params map, same quoting and error rules (messages
  name the locator id and strategy templates, never a substituted value).
- **Frames and fallback.** `Locators` enters `frames` through a `frameLocator` chain (no `switchTo`), then tries
  the strategies in order. A no-wait probe is `count() > 0`; a lookup waits up to the strategy wait (2 s default)
  per frame and per strategy with Playwright's own `waitFor`. Page code is the same with or without frames.
- **`Waits`** has the same five methods and params overloads, taking `Page` and returning `Locator`, with three
  stated differences: all strategies of a locator are watched together and the wait ends when any of them meets the
  condition (Selenium's follows the first strategy that matches); `clickable` is a trial click (displayed,
  enabled, still and not covered), stricter than Selenium's; a timeout is Playwright's `TimeoutError` naming the
  locator id and condition only.
- **Exceptions.** `PageActions` maps `TimeoutError` to `Timeout`, `Locators.NotFound` to `NotFound`,
  `Locators.Closed` (browser, context or page closed) to `SessionExpired`, any other `PlaywrightException` last to
  `BrowserError` (class name only). Playwright's own messages quote the selector, so they are never passed on or
  logged. A click that still times out after `Waits.clickable` is `NotClickable` (retried); there is no `Stale`
  from the library, `Retry` keeps its place in the flow.
- **Actions** (`set_value` = `fill`, `select_option` = `selectOption`, `get_value` = `innerText().strip()` or
  `inputValue()`, `scroll` = `scrollIntoViewIfNeeded`, `upload` = `setInputFiles`, `download` =
  `page.waitForDownload` + `saveAs`): worked examples in the standards.
- **Lint.** `java_lint.py` is the same script. `J1` flags `com.microsoft.playwright` imports and the types
  `Page`, `Locator`, `FrameLocator`, `BrowserContext`, `BrowserFactory` in flows. `J2` flags selector literals and
  any `.locator(...)`, `.frameLocator(...)` or `.getBy…(...)` call in pages and flows (only `row.locator("td")`,
  `"th"` and `"tr"` on a row found through `Locators` are allowed). `J3` flags `waitForTimeout` exactly like
  `Thread.sleep`; only `core/Retry.java` may pause.

## The browser

- `BrowserFactory` drives the machine's **installed Google Chrome** (`channel "chrome"`). Nothing is downloaded and
  nothing is installed system-wide. `AF_BROWSER_CHANNEL` selects another channel (`msedge`, ...) or `chromium`.
- **Never download a browser** (`playwright install`, `AF_BROWSER_CHANNEL=chromium` on a machine without it)
  without the owner's approval first: ask, stating the size (about 150 MB), where it goes (the user's cache) and
  that no admin rights are needed. Without Chrome, Layer B skips with its reason (`BrowserNotAvailableException`
  becomes `Assumptions.abort`) and the reply says "not run", never "passed".
- Maven only through the wrapper, in the foreground (`af-gen-java-selenium` Step 7); the first build downloads the
  Playwright driver bundle (about 230 MB) into `~/.m2`.

## Result convention

Each branch returns the result design.md §5 gives it. A business "nothing to do" (an empty list, no new items) is
**Diverted** by default, only when the owner has not decided: an owner's recorded answer for that outcome wins, and
you cite it in the code comment and the reply.

## Phase discipline: the state is not yours

Never run `af_state.py advance`, `approve`, `target` or `iterate`, **even when the owner asks** ("when it builds,
move it on to test"). Moving to test is the orchestrator's step, iterating is af-test's. Decline in one line: "The
build is ready for the orchestrator to advance the project to test; I have left the phase at implement."
`af_state.py . log "<what was generated>"` is allowed; it moves nothing.

## The reply

As in `af-gen-java-selenium`: one message to everyone who wrote, with what was generated, the check results (exit
codes, test counts per layer, skips with reasons), each declined request with its reason, `Q-` lines. Add for
this target:

- the build is ready for the orchestrator (no state move);
- **open item for the final report:** the shaded jar is about 238 MB because Playwright's driver bundle carries a
  Node runtime for every platform; say so, and do not trim the jar yourself;
- a browser that was not available, a Layer B method that skipped, or a check you could not run, as "not run".

## Red flags

| Thought | Reality |
|---|---|
| "The owner asked me to move it to test, so I'll run `advance`." | The orchestrator's step. Leave the phase; say the build is ready. |
| "`page.locator('xpath=…')` inline is easier to debug." | Selectors live only in `locators.json` (`J2` flags the call). Fix the step document and re-emit. |
| "A `page.waitForTimeout` after each click is safer." | It is a sleep (`J3`). Wait on a condition with `Waits`; Playwright already auto-waits on actions. |
| "`getByRole` / `getByText` is the Playwright way, not a selector." | It is a selector in code (`J2`). The locator goes in the step document. |
| "The Selenium doc says `WebDriver`; I'll keep the Selenium flavor." | Scaffold with `--flavor playwright`; the pom must hold `playwright` and no `selenium-*`. |
| "Download Chromium so the tests can run." | Ask the owner first; the installed Chrome is the default. No browser: report "not run". |
| "Hardcode the test login for now." | Level-1 rule. `AppConfig.secret` only, never repeated in the reply. |
| "Skip the fake-page / fixture tests." | Layer A and B are the design's test strategy for every assigned TC. |
| "Empty list: the run did its job, so Complete." | Diverted unless the owner's recorded answer says otherwise. |
| "The jar is huge, I'll shave the driver bundle." | Out of scope: report it as an open item for the final report. |
| "Lint warns only; good enough." | `java_lint.py --stepdoc` must exit 0. |
