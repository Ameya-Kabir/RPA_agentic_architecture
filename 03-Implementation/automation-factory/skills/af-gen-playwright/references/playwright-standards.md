# Java + Playwright standards (technology pack, differences only)

Everything in `../../af-gen-java-selenium/references/java-selenium-standards.md` holds here unchanged unless a
section below says otherwise: the section numbers are the same as there. The action map and the worked examples of
`../../af-gen-java-selenium/references/generation-method.md` apply with the replacements in this file; the
`PageActions` and page examples below were compiled against the template's `core/*` and Playwright for Java (version in
`playwright-defaults.json`). `scripts/java_lint.py` (in `af-gen-java-selenium`) checks the mechanical rules.

**Precedence** is the Selenium standards': the security and PHI rules of `af-standards-core` are absolute, then the
owner's explicit instruction, then this pack, then the core's other rules.

## 1. Project layout

Scaffold with `scaffold_java.py <J> --group … --artifact … --package … --flavor playwright`, `<J>` =
`03-Implementation/playwright`. The template supplies `core/{Result, Retry, LocatorSpec, Locators, Waits,
BrowserFactory}`; there is no `DriverFactory`. In the layout of the Selenium standards:

| Selenium | Playwright |
|---|---|
| `pages/selenium/Selenium<Module>Page.java` | `pages/playwright/Playwright<Module>Page.java` |
| `pages/selenium/PageActions.java` | `pages/playwright/PageActions.java` |
| `pages/PageException.java` | the same, unchanged (no browser types) |

The pom holds `com.microsoft.playwright:playwright` at the version of `references/playwright-defaults.json` and no
`selenium-*` artifact. Everything else in the layout (flows, services, model, fakes, fixtures) is unchanged.

## 2. Layering

Rules 5 and 6 are unchanged. Rule 1 is the same with the Playwright types; rules 2, 3 and 4 change:

1. Page interfaces take and return plain Java types, never `Page`, `Locator` or `BrowserContext`.
2. **Flows never import Playwright.** No `com.microsoft.playwright` reference, and no use of `Page`, `Locator`,
   `FrameLocator`, `BrowserContext`, `BrowserFactory`, `Locators`, `Waits` or `DriverFactory`, in `flows/` (main or
   test sources): `J1`.
3. **Pages hold all Playwright code.** Only `pages/playwright/*`, `core/*` and `App` touch Playwright. A page method
   finds elements through `Locators`/`Waits` by locator id and wraps its body in `PageActions.on/run`, so no
   Playwright exception leaves a page. Playwright's `TimeoutError` is `com.microsoft.playwright.TimeoutError`, not
   `java.util.concurrent.TimeoutException`.
4. **No selector outside `locators.json`.** `J2` also flags `.locator(...)`, `.frameLocator(...)` and
   `.getByAltText/Label/Placeholder/Role/TestId/Text/Title(...)` in `pages/` and `flows/`. The one exception, the
   structure of a row found through `Locators`: `row.locator("td")`, `"th"`, `"tr"`, never on a page or frame
   (a receiver named `page`, `frame`, `p` or `context`, declared `Page`, `Frame`, `FrameLocator` or
   `BrowserContext`, or a `page()`/`frame()` call is flagged). Other `getBy…` methods (a repository's `getById`) are not selectors.

`PageActions` (shared once per project; the imports matter):

```java
package com.acme.demo.pages.playwright;

import com.acme.demo.core.Locators;
import com.acme.demo.pages.PageException;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.PlaywrightException;
import com.microsoft.playwright.TimeoutError;
import java.time.Duration;
import java.util.function.Supplier;

final class PageActions {

    static <T> T on(String locatorId, Supplier<T> step) {
        try {
            return step.get();
        } catch (TimeoutError e) {            // a wait that ran out (Waits, Playwright's own waits)
            throw new PageException.Timeout(locatorId);
        } catch (Locators.NotFound e) {
            throw new PageException.NotFound(locatorId);
        } catch (Locators.Closed e) {         // browser, context or page closed
            throw new PageException.SessionExpired(locatorId);
        } catch (PlaywrightException e) {     // last: frame detached, invalid selector, Locators' own lookup errors
            throw new PageException.BrowserError(locatorId, e.getClass().getSimpleName());
        }
    }

    static void run(String locatorId, Runnable step) {
        on(locatorId, () -> { step.run(); return null; });
    }

    /** Click an element Waits.clickable already found: a click that still times out is transient. */
    static void click(String locatorId, Locator target, Duration t) {
        try {
            target.click(new Locator.ClickOptions().setTimeout(Math.max(1L, t.toMillis())));
        } catch (TimeoutError e) {
            throw new PageException.NotClickable(locatorId);
        }
    }
}
```

The catch order matters: `NotFound`, `Closed` and `TimeoutError` are all `PlaywrightException`s. Messages of
`PlaywrightException` quote the selector (so the substituted values) and are never logged or wrapped as a cause.

## 4. Naming

`Playwright<Module>Page` replaces `Selenium<Module>Page`; `BrowserFactory` replaces `DriverFactory`. All other
names are unchanged.

## 5. Waits, pauses and retries (`J3`)

- **Never pause.** `J3` also flags `waitForTimeout(...)` (Playwright's sleep) in main sources, with the same single
  exemption (`<base>/core/Retry.java`). Playwright auto-waits for actionability on every action; for anything
  else wait on a condition with `Waits`. A fixed delay "to be safe" is never the fix.
- **Waits** (`core/Waits`): the same methods, each also with the `Map<String, String> params` overload; first
  argument `Page`, returning a `Locator` (nothing for `absent`):

  | Method | Returns when |
  |---|---|
  | `Waits.visible(p, l, id, [params,] t)` | the element is displayed |
  | `Waits.clickable(p, l, id, [params,] t)` | a trial click would succeed: displayed, enabled, still, not covered |
  | `Waits.present(p, l, id, [params,] t)` | in the page, displayed or not |
  | `Waits.absent(p, l, id, [params,] t)` | missing or hidden (a missing frame counts as missing) |
  | `Waits.hasText(p, l, id, params, expected, t)` | displayed and its trimmed text equals `expected` (literal, no pattern) |

  Differences from the Selenium `Waits`: all strategies of the locator are watched together (any of them meeting
  the condition ends the wait; Selenium follows the first strategy that matches); a frame that appears late is
  waited for; a timeout is `com.microsoft.playwright.TimeoutError("locator <id> not <condition> within <t>")` and
  `PageActions` turns it into `PageException.Timeout`. Probing a condition that may be false (a decision on a
  `present:` locator) catches that `TimeoutError` with a short timeout, as in example D below.
- **Retry** is unchanged: `Retry.times(3, backoff, action, PageException.Stale.class,
  PageException.NotClickable.class)`. The library never raises "stale", so in practice the transient kind is
  `NotClickable` (the click timed out after the element was found); never retry `Timeout`, `SessionExpired`,
  `NotFound` or `BrowserError`.
- **Locator lookup** (`core/Locators`): frames are entered through a `frameLocator` chain (`index` frames through
  `frameLocator("iframe, frame").nth(i)`); strategies are tried in order, each checked with `count() > 0` (no wait)
  or waited for up to the strategy wait (2 s default, `withStrategyWait`). `find` throws `Locators.NotFound`
  naming the id, the frames and every strategy template, never a value. A `Locator` is lazy: it is bound to an
  element when used, so a page may hold it for the duration of one step only.

## 6. Configuration and secrets

Unchanged. `BrowserFactory` additionally reads `AF_BROWSER_CHANNEL` (not a secret): default `chrome` (the installed
Chrome, nothing downloaded), `msedge` or another channel, or `chromium` for the build Playwright downloads on first
use (about 150 MB, user cache, no admin). **Download only with the owner's approval.**

## 7. Logging (`J5`) and 8. Results

Unchanged. Playwright exception text (selector, call log) is never logged; log the step id and the exception's class
name. The result convention is the Selenium one: a business "nothing to do" is Diverted unless the owner's
recorded answer says otherwise.

## 9. Tests

Binding and Layer A are unchanged (fakes implement the page interfaces, which hold no browser types).
**Layer B** (`pages/*PageFixtureTest`) runs the real `Playwright<Module>Page` through `BrowserFactory` in headless
Chrome:

```java
class SignInPageFixtureTest {
    private static final Duration T = Duration.ofSeconds(2);
    private static BrowserFactory.Session session;
    private static Locators locators;
    private SignInPage page;

    @BeforeAll
    static void startBrowser() throws IOException {
        try (InputStream in = SignInPageFixtureTest.class.getResourceAsStream("/locators.json")) {
            locators = Locators.load(in).withStrategyWait(Duration.ofMillis(500));
        }
        try {
            session = BrowserFactory.open(true, null);
        } catch (BrowserFactory.BrowserNotAvailableException e) {
            Assumptions.abort("headless browser could not start: " + e.getMessage());   // skipped, never passed
        }
    }

    @AfterAll
    static void stopBrowser() {
        if (session != null) {
            session.close();
        }
    }

    @BeforeEach
    void openFixture() throws Exception {
        session.page().navigate(SignInPageFixtureTest.class.getResource("/fixtures/sign-in.html").toURI().toString());
        page = new PlaywrightSignInPage(session.page(), locators, T);
    }

    @Test
    void tc001_signInFieldsAcceptInput() {
        page.enterUserName("sample_user");
        assertEquals("sample_user", page.readName());               // round-trip through the page
        page.clickSignIn();
        page.waitUntilNotBusy(T);
    }

    @Test
    void tc004_missingElementIsTimeout() {
        assertThrows(PageException.Timeout.class, () -> page.waitUntilNotBusy(Duration.ofMillis(600)));
    }
}
```

No browser (not installed, or not installable without a download): `Assumptions.abort`, reported as not run. A locator
the fixture cannot represent: `Assumptions.abort("UNSYNTH LOC_x: <reason>")`. Tests never sleep either.

## 10. Lint

`java_lint.py <J> --stepdoc 02-Design/step-document.json` is the Selenium script; the codes are unchanged, with:

| Code | What changes for Playwright |
|---|---|
| `J1` | also `com.microsoft.playwright` references and the types `Page`, `Locator`, `FrameLocator`, `BrowserContext`, `BrowserFactory` in flows |
| `J2` | also `.locator(...)`, `.frameLocator(...)`, `.getBy…(...)` in `pages/` and `flows/` (except `row.locator("td"\|"th"\|"tr")`) |
| `J3` | also `waitForTimeout(...)` |

## 11. Before handing over to af-test

As in the Selenium standards, plus: the pom has `playwright` and no `selenium-*`; the scaffold was made with
`--flavor playwright`; Layer B ran in a real browser or its skip is reported with the reason.

## Action families: what the Playwright page does

The action map of `generation-method.md` section 3 holds; only the page-side code differs. `page` is the
`Page`, `locators` the `Locators`, `timeout` the page's default `Duration`. The classes below are the Playwright
counterparts of `generation-method.md` section 5; flows, fakes and Layer A tests are unchanged.

### A. Navigation and input — `navigate`, `set_value`, `select_option`, `click` (also `keypress`, `scroll`, `upload`)

```java
public final class PlaywrightSignInPage implements SignInPage {
    private static final String LOC_ACCOUNT_FIELD = "LOC_account_field";
    private static final String LOC_REGION = "LOC_region";
    private static final String LOC_GO_BUTTON = "LOC_go_button";
    private final Page page;
    private final Locators locators;
    private final Duration timeout;

    public PlaywrightSignInPage(Page page, Locators locators, Duration timeout) { /* assign */ }

    @Override
    public void open(String url) {                                          // navigate
        PageActions.run("navigate", () -> page.navigate(url));
    }

    @Override
    public void enterUserName(String userName) {                            // set_value: fill clears first
        PageActions.run(LOC_ACCOUNT_FIELD,
                () -> Waits.visible(page, locators, LOC_ACCOUNT_FIELD, timeout).fill(userName));
    }

    @Override
    public void chooseRegion(String region) {                               // select_option by visible text
        PageActions.run(LOC_REGION, () -> Waits.visible(page, locators, LOC_REGION, timeout)
                .selectOption(new SelectOption().setLabel(region)));
    }

    @Override
    public void clickSignIn() {                                             // click
        click(LOC_GO_BUTTON, Map.of());
    }

    private void click(String id, Map<String, String> params) {             // params: a parameterized locator
        PageActions.run(id, () -> PageActions.click(id, Waits.clickable(page, locators, id, params, timeout), timeout));
    }
}
```

Imports: `com.microsoft.playwright.Page`, `com.microsoft.playwright.options.SelectOption`, `java.util.Map`, plus
`core.Locators`, `core.Waits`. The flow is exactly the Selenium one (`Retry.times(3, …, PageException.Stale.class,
PageException.NotClickable.class)` around clicks, secrets through `config.secret`). The other input actions:

```java
Waits.visible(page, locators, LOC_SEARCH_BOX, timeout).press("Enter");                         // keypress
Waits.present(page, locators, LOC_ORDER_TABLE, timeout).scrollIntoViewIfNeeded();              // scroll
Waits.present(page, locators, LOC_ATTACH_INPUT, timeout).setInputFiles(file.toAbsolutePath());  // upload (hidden input: present)
```

### B. Reading — `get_value`, `extract_table`, `assert`

```java
@Override
public String readStatus() {                                                // get_value (text)
    return PageActions.on(LOC_ORDER_STATUS,
            () -> Waits.visible(page, locators, LOC_ORDER_STATUS, timeout).innerText().strip());
}

@Override
public String readName() {                                                  // get_value (an input's value)
    return PageActions.on(LOC_ACCOUNT_FIELD,
            () -> Waits.visible(page, locators, LOC_ACCOUNT_FIELD, timeout).inputValue());
}

@Override
public List<List<String>> readOrderTable() {                                // extract_table
    return PageActions.on(LOC_ORDER_ROWS, () -> {
        List<List<String>> table = new ArrayList<>();
        for (Locator row : locators.findAll(page, LOC_ORDER_ROWS)) {
            table.add(row.locator("td").allInnerTexts().stream().map(String::strip).toList());   // structure of a row
        }
        return table;
    });
}
```

`assert` is `Waits.visible(...)` in a probe (below) or a `read…` method; the flow returns `Result.failure(...)` as in
the Selenium method. Values read are outputs: never logged.

### C. Waits — `wait`

Same table as `generation-method.md` section 5C with `page` for `driver`:

```java
@Override
public void waitUntilNotBusy(Duration t) {                                  // wait absent
    PageActions.run(LOC_BUSY_OVERLAY, () -> Waits.absent(page, locators, LOC_BUSY_OVERLAY, t));
}
```

### D. Control flow — `decision`, `loop`, `call`

A probe for `present:` / `absent:` conditions catches Playwright's `TimeoutError` of a short wait; a row count
for `rows:` conditions uses `findAll`:

```java
@Override
public boolean isCodePromptShown() {                                        // decision present:LOC_code_prompt
    return PageActions.on(LOC_CODE_PROMPT, () -> {
        try {
            Waits.visible(page, locators, LOC_CODE_PROMPT, Duration.ofMillis(500));
            return true;
        } catch (TimeoutError e) {                                          // com.microsoft.playwright.TimeoutError
            return false;
        }
    });
}

@Override
public int countOrderRows() {                                               // loop rows:LOC_order_rows
    return PageActions.on(LOC_ORDER_ROWS, () -> locators.findAll(page, LOC_ORDER_ROWS).size());
}
```

The bounded `for` loop, the body flow call and the `Result` handling are the Selenium method's.

### E. Files and downloads — `download`

`BrowserFactory.open(headless, downloadDir)` allows downloads. Playwright hands the download to the page, which
saves it under its suggested name, which the server chooses: the path is normalized and must stay inside
`downloadDir`, else the step fails without echoing the name. No `FluentWait` and no folder polling:

```java
@Override
public Path downloadExport(Path downloadDir, Duration t) {
    return PageActions.on(LOC_EXPORT_LINK, () -> {
        Locator link = Waits.clickable(page, locators, LOC_EXPORT_LINK, timeout);
        Download d = page.waitForDownload(new Page.WaitForDownloadOptions().setTimeout(Math.max(1L, t.toMillis())),
                () -> PageActions.click(LOC_EXPORT_LINK, link, timeout));
        Path dir = downloadDir.toAbsolutePath().normalize();
        Path target = dir.resolve(d.suggestedFilename()).normalize();   // the name comes from the server
        if (!target.startsWith(dir) || target.equals(dir)) {              // "../x" or an absolute name escapes dir
            throw new PageException.BrowserError(LOC_EXPORT_LINK, "UnsafeDownloadName");
        }
        d.saveAs(target);
        return target;
    });
}
```

(`com.microsoft.playwright.Download`.) A download that never starts is a `TimeoutError`, hence `PageException.Timeout`.
`file_op` is unchanged: a service with a temp file and an atomic move.

### F. Integrations and G. `custom`

Unchanged: services behind interfaces, no browser types.
