# Generation method: step document to Java/Selenium code

How af-gen-java-selenium turns a validated `step-document.json` (`af-stepdoc/1`) and `test-cases.json`
(`af-testcases/1`) into a Maven project that meets `java-selenium-standards.md`. The examples use one invented
order portal and the base package `com.acme.demo`; every class shown compiles and its tests pass against the
template (checked when this method was written). Never copy names or values from a real or scenario project into
generated code: they come from the project's own step document.

## 1. Order of work

1. `scaffold_java.py <project_root>/03-Implementation/java-selenium --group … --artifact … --package …`.
2. `emit_locators.py 02-Design/step-document.json <project>/src/main/resources/locators.json` (re-run after every
   step-document change; never edit `locators.json`).
3. Shared classes once per project: `pages/PageException`, `pages/selenium/PageActions` (section 4),
   `model/RunData`, test `config/TestConfig` and `fakes/PageStates` (section 7).
4. Per portal module: `pages/<Module>Page` → `pages/selenium/Selenium<Module>Page`. Per non-UI need:
   `services/<Name>` → `services/impl/<Impl>`.
5. Per module: `flows/<Module>Flow`; then `flows/MainFlow` in `flow` order and `App.execute` wiring.
6. Tests: `fakes/Fake<Module>Page` and `flows/<Module>FlowTest` (Layer A, one `tcNNN_` method per test case that
   touches the module), `pages/<Module>PageFixtureTest` with `fixtures/*.html` (Layer B).
7. `java_lint.py <project> --stepdoc 02-Design/step-document.json` until exit 0, then `mvnw -q -B test`.

## 2. Parameters: the one contract for `${...}`

The step document is authoritative (`afcore.PARAM_RE`): a placeholder is `${name}` or `${name.field}` with
`name` = `[a-z][a-z0-9_]*` and `field` = `[a-z0-9_]+`. Validation (`V13`) checks that `name` is a process
parameter or the output of an earlier `get_value`. Anything else inside `${...}` — capitals, a hyphen, two dots,
a leading digit, spaces — is **not** a placeholder: Python and Java both leave it as literal text.

In Java, `Locators` (`find`, `findAll`) and every `Waits` method take `Map<String, String> params` whose **key is
the whole text between the braces**: `Map.of("order_ref", ref)` for `${order_ref}`,
`Map.of("portal_credentials.username", u)` for `${portal_credentials.username}`. A quoted placeholder
(`'${x}'` or `"${x}"`) in an `xpath` becomes an XPath string literal of the value, in a `css` value a CSS string;
a bare one is pasted as is. A missing key is an `IllegalArgumentException` naming the locator and key, never the
value.

In step values (`set_value`, `select_option`, `navigate`), `${name}` means: `config.secret(name)` when the
parameter has `secret: true` (a `.field` goes with it: `config.secret("portal_credentials.password")`), else
`config.get(name)`, or the `RunData` field when `name` is a `get_value` output. A value marked `"literal": true` is
a Java constant in the flow.

## 3. Action map

Every action of the closed vocabulary, where its code goes and the family example that shows it (section 5).

| Action | Page / service method (implementation) | Flow code | Family |
|---|---|---|---|
| `navigate` | `void open(String url)` (`driver.get`) | `page.open(config.get("portal_url"))` | A |
| `click` | `void click<Thing>()` (`Waits.clickable(...).click()`) | `Retry.times(…, Stale, NotClickable)` around the call | A |
| `set_value` | `void enter<Thing>(String v)` (`Waits.visible`, `clear`, `sendKeys`) | value per section 2 | A |
| `select_option` | `void choose<Thing>(String text)` (`new Select(...).selectByVisibleText`) | value per section 2 | A |
| `keypress` | `void press<Key>In<Thing>()` (`sendKeys(Keys.ENTER)`) | call | A |
| `scroll` | `void scrollTo<Thing>()` (`new Actions(driver).scrollToElement(el).perform()`) | call | A |
| `upload` | `void attach<Thing>(Path file)` (`Waits.present(...).sendKeys(path)`) | `Path.of(config.get(...))` | A |
| `get_value` | `String read<Thing>()` (`getText().strip()` / `getDomProperty("value")`) | store in `RunData` | B |
| `extract_table` | `List<Row> read<Thing>Table()` (`findAll` rows, `By.tagName("td")` cells) | store in `RunData` | B |
| `assert` | `boolean is<Thing>Shown()` / a `read…` method | `if (!…) return Result.failure("<step>: …")` | B |
| `wait` | `void waitFor<Thing>(Duration t)` / `waitUntil…` (`Waits.*`, section 5C) | `Duration.ofSeconds(timeout_s)` | C |
| `decision` | `boolean is<Thing>Shown()` for `present:`/`absent:` conditions | `if`/`else` per branch, section 5D | D |
| `loop` | `int count<Things>()` for `rows:LOC_x` | bounded `for` calling the body flow | D |
| `call` | — | call the module's flow; return a non-`COMPLETE` result | D |
| `download` | `Path download<Thing>(Path dir, Duration t)` (click + `FluentWait` on the folder) | store the file name | E |
| `file_op` | `services/<Name>` method (temp file + atomic move) | call | E |
| `api_call` | `services/<Name>` (JDK `java.net.http`) | call, map refusal to a `Result` | F |
| `db_query` | `services/<Name>` (JDBC `PreparedStatement`, driver dependency is a design decision) | call | F |
| `mail_read`, `mail_send` | `services/Mailer`-style interface (library is a design decision) | call | F |
| `custom` | the `description` implemented as a small package-private helper | call; listed for review | G |

Frames are never steps: a locator's `frames` are handled inside `Locators`, so the page code is the same with or
without frames.

## 4. Shared page classes

`pages/PageException.java` — why a page step failed, without Selenium types:

```java
package com.acme.demo.pages;

public class PageException extends RuntimeException {

    private final String locatorId;

    protected PageException(String locatorId, String why) {
        super("locator " + locatorId + ": " + why);
        this.locatorId = locatorId;
    }

    public String locatorId() {
        return locatorId;
    }

    public static final class Timeout extends PageException {          // not retried
        public Timeout(String locatorId) { super(locatorId, "timed out"); }
    }
    public static final class Stale extends PageException {            // transient: retried
        public Stale(String locatorId) { super(locatorId, "stale element"); }
    }
    public static final class NotClickable extends PageException {     // transient: retried
        public NotClickable(String locatorId) { super(locatorId, "not clickable"); }
    }
    public static final class SessionExpired extends PageException {   // not retried
        public SessionExpired(String locatorId) { super(locatorId, "session expired"); }
    }
    public static final class NotFound extends PageException {         // not retried
        public NotFound(String locatorId) { super(locatorId, "not found"); }
    }
    public static final class BrowserError extends PageException {     // any other Selenium error; not retried
        public BrowserError(String locatorId, String errorType) { super(locatorId, "browser error " + errorType); }
    }
}
```

`pages/selenium/PageActions.java` — every page method body runs through it, so no Selenium exception leaves a page.
Selenium messages (which can quote page HTML) are dropped; `BrowserError` keeps only the exception's class name.
The imports matter: `TimeoutException` and `NoSuchElementException` also exist in `java.util(.concurrent)`.

```java
package com.acme.demo.pages.selenium;

import com.acme.demo.pages.PageException;
import java.util.function.Supplier;
import org.openqa.selenium.ElementNotInteractableException;
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.NoSuchSessionException;
import org.openqa.selenium.StaleElementReferenceException;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriverException;

final class PageActions {

    static <T> T on(String locatorId, Supplier<T> step) {
        try {
            return step.get();
        } catch (TimeoutException e) {
            throw new PageException.Timeout(locatorId);
        } catch (StaleElementReferenceException e) {
            throw new PageException.Stale(locatorId);
        } catch (ElementNotInteractableException e) {      // includes ElementClickInterceptedException
            throw new PageException.NotClickable(locatorId);
        } catch (NoSuchSessionException e) {
            throw new PageException.SessionExpired(locatorId);
        } catch (NoSuchElementException e) {
            throw new PageException.NotFound(locatorId);
        } catch (WebDriverException e) {   // last: NoSuchFrame, UnhandledAlert, InvalidSelector, Locators' own errors
            throw new PageException.BrowserError(locatorId, e.getClass().getSimpleName());
        }
    }

    static void run(String locatorId, Runnable step) {
        on(locatorId, () -> { step.run(); return null; });
    }
}
```

A Selenium page holds `WebDriver driver`, `Locators locators` and a default `Duration timeout`, all from its
constructor, plus one `private static final String LOC_… = "LOC_…";` per locator it uses.

`model/RunData.java` holds the outputs: one field per `process.outputs` entry and per `get_value` /
`extract_table` output, named after it in lowerCamel (`order_status` → `orderStatus()`); an output written inside
a loop body is a `List` with one entry per pass. It also has an `endRun()` / `ended()` flag for `goto end`, and a
`toString` that gives counts only.

## 5. Worked examples, one per action family

### A. Navigation and input — `navigate`, `set_value`, `select_option`, `click` (also `keypress`, `scroll`, `upload`)

Step document (excerpt):

```json
{"id": "MOD_sign_in.S010", "action": "navigate", "value": "${portal_url}"},
{"id": "MOD_sign_in.S020", "action": "set_value", "locator": "LOC_account_field", "value": "${portal_credentials.username}"},
{"id": "MOD_sign_in.S030", "action": "set_value", "locator": "LOC_pass_phrase", "value": "${portal_credentials.password}"},
{"id": "MOD_sign_in.S040", "action": "select_option", "locator": "LOC_region", "value": "${region}"},
{"id": "MOD_sign_in.S050", "action": "click", "locator": "LOC_go_button"}
```

Page interface and implementation:

```java
public interface SignInPage {
    void open(String url);                 // S010 navigate
    void enterUserName(String userName);   // S020 set_value LOC_account_field
    void enterPassword(String password);   // S030 set_value LOC_pass_phrase
    void chooseRegion(String region);      // S040 select_option LOC_region
    void clickSignIn();                    // S050 click LOC_go_button
    // ...
}

// pages/selenium/SeleniumSignInPage.java
import com.acme.demo.core.Locators;
import com.acme.demo.core.Waits;
import com.acme.demo.pages.SignInPage;
import java.time.Duration;
import org.openqa.selenium.TimeoutException;        // for probes; never java.util.concurrent.TimeoutException
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.support.ui.Select;

public final class SeleniumSignInPage implements SignInPage {
    private static final String LOC_ACCOUNT_FIELD = "LOC_account_field";
    private static final String LOC_REGION = "LOC_region";
    private static final String LOC_GO_BUTTON = "LOC_go_button";
    // ...
    @Override
    public void open(String url) {
        PageActions.run("navigate", () -> driver.get(url));
    }

    @Override
    public void enterUserName(String userName) {
        PageActions.run(LOC_ACCOUNT_FIELD, () -> type(LOC_ACCOUNT_FIELD, userName));
    }

    @Override
    public void chooseRegion(String region) {
        PageActions.run(LOC_REGION,
                () -> new Select(Waits.visible(driver, locators, LOC_REGION, timeout)).selectByVisibleText(region));
    }

    @Override
    public void clickSignIn() {
        PageActions.run(LOC_GO_BUTTON, () -> Waits.clickable(driver, locators, LOC_GO_BUTTON, timeout).click());
    }

    private void type(String id, String value) {
        WebElement field = Waits.visible(driver, locators, id, timeout);
        field.clear();
        field.sendKeys(value);
    }
}
```

Flow (secrets fetched at the point of use, transient click failures retried):

```java
page.open(config.get("portal_url"));                                      // S010 navigate
page.enterUserName(config.secret("portal_credentials.username"));        // S020 set_value (secret)
page.enterPassword(config.secret("portal_credentials.password"));        // S030 set_value (secret)
page.chooseRegion(config.get("region"));                                  // S040 select_option
Retry.times(3, Duration.ofMillis(300), () -> {                            // S050 click
    page.clickSignIn();
    return null;
}, PageException.Stale.class, PageException.NotClickable.class);
```

The other input actions follow the same shape: `keypress` →
`Waits.visible(driver, locators, LOC_SEARCH_BOX, timeout).sendKeys(Keys.ENTER)`; `scroll` →
`new Actions(driver).scrollToElement(Waits.present(driver, locators, LOC_ORDER_TABLE, timeout)).perform()`;
`upload` → `Waits.present(driver, locators, LOC_ATTACH_INPUT, timeout).sendKeys(file.toAbsolutePath().toString())`
(file inputs are often hidden, so `present`, not `visible`). A click on a parameterized locator passes its params:
`Waits.clickable(driver, locators, LOC_ORDER_LINK, Map.of("order_ref", orderRef), timeout).click()`.

### B. Reading — `get_value`, `extract_table`, `assert`

```json
{"id": "MOD_read_order.S010", "action": "get_value", "locator": "LOC_order_rows", "output": "order_status",
 "description": "status cell of the current row"},
{"id": "MOD_find_orders.S060", "action": "extract_table", "locator": "LOC_order_rows", "output": "orders"},
{"id": "MOD_find_orders.S080", "action": "assert", "condition": "visible", "locator": "LOC_order_heading"}
```

```java
// page: rows come from Locators; cells by tag name (the one allowed By, see standards 2.4)
import com.acme.demo.core.Locators;
import com.acme.demo.core.Waits;
import com.acme.demo.model.OrderRow;
import java.util.ArrayList;
import java.util.List;
import org.openqa.selenium.By;
import org.openqa.selenium.TimeoutException;        // Selenium's, not java.util.concurrent's
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;

@Override
public String readStatusOfRow(int row) {
    return PageActions.on(LOC_ORDER_ROWS, () -> cells(row).get(STATUS_CELL).getText().strip());
}

@Override
public List<OrderRow> readOrderTable() {
    return PageActions.on(LOC_ORDER_ROWS, () -> {
        List<OrderRow> out = new ArrayList<>();
        for (WebElement tr : locators.findAll(driver, LOC_ORDER_ROWS)) {
            List<WebElement> td = tr.findElements(By.tagName("td"));
            out.add(new OrderRow(td.get(0).getText().strip(), td.get(STATUS_CELL).getText().strip()));
        }
        return out;
    });
}

@Override
public boolean isOrderHeadingShown() {
    return PageActions.on(LOC_ORDER_HEADING, () -> {
        try {
            Waits.visible(driver, locators, LOC_ORDER_HEADING, timeout);
            return true;
        } catch (TimeoutException e) {
            return false;
        }
    });
}
```

```java
// flow
data.orderStatus().add(page.readStatusOfRow(row));                        // S010 get_value -> RunData.orderStatus
data.orders(page.readOrderTable());                                       // S060 extract_table -> RunData
if (!page.isOrderHeadingShown()) {                                        // S080 assert
    return Result.failure("MOD_find_orders.S080: order page did not open", null);
}
```

Rows are a `model` record whose `toString` hides the values (`return "OrderRow[2 fields]";`). Outputs are never
logged; log counts (`LOG.info("MOD_find_orders read {} rows", rows)`).

### C. Waits — `wait`

`condition` → `Waits` method; `timeout_s` → `Duration.ofSeconds(timeout_s)` as a flow constant commented with the
step id.

| `condition` | Page implementation |
|---|---|
| `visible` | `Waits.visible(driver, locators, LOC, t)` |
| `present` | `Waits.present(driver, locators, LOC, t)` |
| `clickable` | `Waits.clickable(driver, locators, LOC, t)` |
| `absent` | `Waits.absent(driver, locators, LOC, t)` |
| `text:<x>` | `Waits.hasText(driver, locators, LOC, params, x, t)` (`x` per section 2 when it is `${…}`) |

```json
{"id": "MOD_find_orders.S030", "action": "wait", "condition": "absent", "locator": "LOC_busy_overlay", "timeout_s": 20}
```

```java
// page
@Override
public void waitUntilNotBusy(Duration t) {
    PageActions.run(LOC_BUSY_OVERLAY, () -> Waits.absent(driver, locators, LOC_BUSY_OVERLAY, t));
}
// flow
private static final Duration BUSY_TIMEOUT = Duration.ofSeconds(20);     // S030 timeout_s
page.waitUntilNotBusy(BUSY_TIMEOUT);                                       // S030 wait absent
```

A timeout surfaces as `PageException.Timeout`; the flow's `catch (PageException e)` turns it into
`Result.failure("MOD_…: " + e.getMessage(), e)`.

### D. Control flow — `decision`, `loop`, `call`

Branch targets: `next` → carry on; `end` → `data.endRun()` and return the result `design.md` gives that branch
(MainFlow stops): `Result.diverted(...)` (exit 2) for a business "nothing to do" unless `design.md` classifies it
otherwise, `Result.complete(...)` (exit 0) when the run's job is done; `abort` → `Result.failure(...)`, or `Result.diverted(...)` when `design.md` classifies that branch as a
business divert; a step id → structured `if`/`else` inside the flow (a backward jump becomes a bounded loop with the
step's `max`); a module id → run that module's flow and return its result (control does not come back; MainFlow
continues in `flow` order only if it was `COMPLETE` and the run was not ended). A `present:LOC_x` / `absent:LOC_x`
condition becomes a page `boolean is…Shown()` probe with a short wait; any other condition (on parameters or
outputs) is plain Java on `config` / `RunData`.

```json
{"id": "MOD_find_orders.S035", "action": "decision", "condition": "present:LOC_no_results",
 "branches": [{"when": "true", "goto": "MOD_notify_no_orders"}, {"when": "false", "goto": "next"}]},
{"id": "MOD_find_orders.S050", "action": "loop", "over": "rows:LOC_order_rows", "body": "MOD_read_order",
 "max": "${max_orders}"}
```

```java
// page probe for a decision (imports as in B: org.openqa.selenium.TimeoutException, java.time.Duration)
// A probe answers false when its wait times out; Layer A fakes answer the same way (section 7).
@Override
public boolean isNoResultsShown() {
    return PageActions.on(LOC_NO_RESULTS, () -> {
        try {
            Waits.present(driver, locators, LOC_NO_RESULTS, Duration.ofSeconds(2));
            return true;
        } catch (TimeoutException e) {
            return false;
        }
    });
}

// flow
if (page.isNoResultsShown()) {                                            // S035 decision
    return notifyNoOrders.run(data);                                      //   true -> MOD_notify_no_orders
}
int rows = page.countOrderRows();                                         // S050 loop rows
int max = Integer.parseInt(config.get("max_orders"));
if (rows > max) {
    return Result.diverted("MOD_find_orders.S050: " + rows + " rows, more than max_orders " + max);
}
for (int row = 0; row < rows; row++) {
    Result r = readOrder.run(data, row);                                  //   body MOD_read_order
    if (r.status() != Result.Status.COMPLETE) {
        return r;
    }
}
```

`loop` never runs more than `max` passes; what happens when there are more items is the step's `description` (default:
Diverted, as above). `over: param:x` iterates a list parameter, `count:n` a fixed count — the same bounded `for`.
The body module's flow takes the 0-based index (`run(RunData data, int row)`); its page methods take `int row` and
work inside `locators.findAll(driver, LOC_ROWS).get(row)`. A body step whose locator is parameterized by an earlier
`get_value` output passes that output in `params` instead.

`call` and the `flow` list are plain flow calls. `MainFlow` (constructor-injected flows):

```java
public Result run(RunData data) {
    for (Function<RunData, Result> module : List.<Function<RunData, Result>>of(
            signIn::run, findOrders::run, finishOrders::run)) {
        Result r = module.apply(data);
        if (r.status() != Result.Status.COMPLETE) {
            return r;
        }
        if (data.ended()) {
            return r;
        }
    }
    return Result.complete("all modules done; " + data);
}
```

`App.execute(AppConfig config)` replaces the template's placeholder: it loads `/locators.json` with
`Locators.load`, starts `DriverFactory.chrome(Boolean.parseBoolean(config.get("headless")),
Path.of(config.get("download_dir")))`, builds the Selenium pages and service implementations, runs `MainFlow`,
and quits the driver in `finally`.

### E. Files and downloads — `download`, `file_op`

`DriverFactory.chrome(headless, downloadDir)` already makes Chrome save into `downloadDir` without a prompt. The page
clicks, then waits for a new complete file with `FluentWait` (no sleep):

```java
import com.acme.demo.pages.PageException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Set;
import org.openqa.selenium.TimeoutException;        // FluentWait throws Selenium's TimeoutException
import org.openqa.selenium.support.ui.FluentWait;

@Override
public Path downloadExport(Path downloadDir, Duration t) {
    Set<Path> before = files(downloadDir);
    PageActions.run(LOC_EXPORT_LINK, () -> Waits.clickable(driver, locators, LOC_EXPORT_LINK, timeout).click());
    try {
        return new FluentWait<>(downloadDir).withTimeout(t).pollingEvery(Duration.ofMillis(250))
                .until(dir -> newCompleteFile(dir, before).orElse(null));   // ignores *.crdownload / *.tmp
    } catch (TimeoutException e) {
        throw new PageException.Timeout(LOC_EXPORT_LINK);
    }
}
```

`file_op` is a service (`services/OrderFiles` → `services/impl/LocalOrderFiles`): write a temp file in the target
folder, then `Files.move(tmp, target, REPLACE_EXISTING, ATOMIC_MOVE)`, deleting the temp file on error — never a
partial file. Error messages name the file, not its contents.

### F. Integrations — `api_call` (same pattern for `db_query`, `mail_read`, `mail_send`)

```java
public interface OrderApi {
    boolean confirm(String orderRef);                                     // MOD_finish_orders.S010 api_call
}

public final class HttpOrderApi implements OrderApi {
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).build();
    private final AppConfig config;
    // ...
    @Override
    public boolean confirm(String orderRef) {
        URI uri = URI.create(config.get("order_api_url") + "/orders/"
                + URLEncoder.encode(orderRef, StandardCharsets.UTF_8) + "/confirm");
        HttpRequest request = HttpRequest.newBuilder(uri)
                .timeout(Duration.ofSeconds(30))
                .header("Authorization", "Bearer " + config.secret("order_api_token"))
                .POST(HttpRequest.BodyPublishers.noBody())
                .build();
        try {
            int status = http.send(request, HttpResponse.BodyHandlers.discarding()).statusCode();
            return status >= 200 && status < 300;
        } catch (IOException e) {
            throw new UncheckedIOException("order API call failed (" + e.getClass().getSimpleName() + ")", e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("order API call interrupted");
        }
    }
}
```

The flow maps the outcome: `if (!api.confirm(ref)) return Result.failure("MOD_finish_orders.S010: confirmation
refused", null);`. Request and response bodies are never logged. `db_query`: a `services/` interface over JDBC with
`PreparedStatement` parameters only (never string-built SQL), the driver dependency and URL a design decision, the
password from `config.secret`. `mail_send` / `mail_read`: a `Mailer`-style interface; the library (Jakarta Mail,
Graph over `java.net.http`) is chosen in `design.md`; mail bodies hold no portal data or secrets unless the
requirements say so.

### G. `custom`

The `description` is the specification. Implement it as a small, pure, package-private helper next to the flow and
list it in `design.md` for review; if it cannot be implemented from the description, raise a `Q-` instead of
guessing.

```json
{"id": "MOD_find_orders.S005", "action": "custom",
 "description": "search with the order reference in upper case, spaces removed"}
```

```java
final class OrderRefs {
    static String normalise(String raw) {
        return raw.replaceAll("\\s+", "").toUpperCase(Locale.ROOT);
    }
}
// flow
String orderRef = OrderRefs.normalise(config.get("order_ref"));            // S005 custom
```

## 6. Flow skeleton

```java
public final class SignInFlow {
    private static final Logger LOG = LoggerFactory.getLogger(SignInFlow.class);
    private final AppConfig config;
    private final SignInPage page;

    public SignInFlow(AppConfig config, SignInPage page) { /* assign */ }

    public Result run(RunData data) {
        LOG.info("MOD_sign_in start");
        try {
            // steps in order, each commented with its step id
            return Result.complete("MOD_sign_in done");
        } catch (PageException e) {
            LOG.warn("MOD_sign_in stopped: {}", e.getClass().getSimpleName());
            return Result.failure("MOD_sign_in: " + e.getMessage(), e);
        }
    }
}
```

## 7. Layer A: `page_states` become fakes

Each test case's `page_states` (`present | absent | rows:n | value:<v> | error:<type>`) is copied into its test
method as a `Map`, over the module's **happy defaults** — the state of every locator the module touches on its
happy path (every decision on its `next` branch). `fakes/PageStates` gives the behaviour; a locator in neither map
throws, so a test never passes by accident.

| State | Fake behaviour |
|---|---|
| `present` | waits and actions succeed; `is…Shown()` true; `rows` 1 |
| `absent` | `awaitPresent` throws `PageException.Timeout`; `awaitAbsent` succeeds; `is…Shown()` false; `rows` 0 |
| `rows:n` | `count…()` returns n; tables give n invented rows (`sample_ref_1`, …); `rows:0` counts as absent |
| `value:<v>` | `read…()` returns `<v>` (invented by af-requirements) |
| `error:timeout` | actions and waits throw `PageException.Timeout` on every touch; a probe `is…Shown()` answers false (the real probe catches its timeout) |
| `error:session_expired` | every touch, probes included, throws `PageException.SessionExpired` |
| `error:stale` / `error:not_clickable` | actions and waits: the first touch throws `Stale` / `NotClickable`, later touches act as `present` (proves the retry path); a probe answers true (waits ignore stale elements) |
| `error:<other>` | `IllegalArgumentException` (not in the contract) |

```java
/**
 * The page_states of one test case over the module's happy-path defaults:
 * LOC_x -> present | absent | rows:n | value:v | error:timeout|stale|not_clickable|session_expired.
 * On actions and waits (awaitPresent, awaitAbsent, rows, value) error:stale and error:not_clickable fail the
 * first touch only, then behave as present (the retry path); error:timeout and error:session_expired fail every
 * touch. Probes (isPresent: decisions, asserts) behave like the real page's probe, which catches the timeout:
 * error:timeout answers false, error:session_expired throws, error:stale / error:not_clickable answer true.
 * A locator in neither map is a test bug.
 */
public final class PageStates {

    private static final Set<String> ERRORS = Set.of("timeout", "stale", "not_clickable", "session_expired");

    private final Map<String, String> states = new HashMap<>();
    private final Set<String> failedOnce = new HashSet<>();
    private final Map<String, Integer> touches = new HashMap<>();

    public PageStates(Map<String, String> happyDefaults, Map<String, String> caseStates) {
        states.putAll(happyDefaults);
        states.putAll(caseStates);
    }

    /** How often a fake method touched {@code loc} (retries included). */
    public int touches(String loc) {
        return touches.getOrDefault(loc, 0);
    }

    /** Every fake method calls this first for each locator it uses. */
    public void touch(String loc) {
        touches.merge(loc, 1, Integer::sum);
        String s = raw(loc);
        if (!s.startsWith("error:")) {
            return;
        }
        switch (s.substring("error:".length())) {
            case "timeout" -> throw new PageException.Timeout(loc);
            case "session_expired" -> throw new PageException.SessionExpired(loc);
            case "stale" -> {
                if (failedOnce.add(loc)) {
                    throw new PageException.Stale(loc);
                }
            }
            case "not_clickable" -> {
                if (failedOnce.add(loc)) {
                    throw new PageException.NotClickable(loc);
                }
            }
            default -> throw new IllegalArgumentException("unknown page_state " + s + " for " + loc);
        }
    }

    /** A probe (decision present:LOC_x, assert visible): answers like the real page's is...Shown(). */
    public boolean isPresent(String loc) {
        touches.merge(loc, 1, Integer::sum);
        switch (raw(loc)) {
            case "error:timeout" -> {
                return false;
            }
            case "error:session_expired" -> throw new PageException.SessionExpired(loc);
            case "error:stale", "error:not_clickable" -> {
                return true;
            }
            default -> {
                return shown(effective(loc));
            }
        }
    }

    /** wait visible / present / clickable, and every action on the element: Timeout when the case says absent. */
    public void awaitPresent(String loc) {
        touch(loc);
        if (!shown(effective(loc))) {
            throw new PageException.Timeout(loc);
        }
    }

    /** wait absent: Timeout when the element stays. */
    public void awaitAbsent(String loc) {
        touch(loc);
        if (shown(effective(loc))) {
            throw new PageException.Timeout(loc);
        }
    }

    /** loop over rows:LOC_x, extract_table. */
    public int rows(String loc) {
        touch(loc);
        String s = effective(loc);
        if (s.startsWith("rows:")) {
            return Integer.parseInt(s.substring("rows:".length()));
        }
        return s.equals("absent") ? 0 : 1;
    }

    /** get_value: the invented value of the case. */
    public String value(String loc) {
        awaitPresent(loc);
        String s = effective(loc);
        if (!s.startsWith("value:")) {
            throw new IllegalStateException("test case gives no value:<v> for " + loc);
        }
        return s.substring("value:".length());
    }

    private static boolean shown(String state) {
        return !state.equals("absent") && !state.equals("rows:0");
    }

    private String raw(String loc) {
        String s = states.get(loc);
        if (s == null) {
            throw new IllegalStateException("no page_state or happy default for " + loc);
        }
        return s;
    }

    private String effective(String loc) {
        String s = raw(loc);
        if (s.startsWith("error:") && !ERRORS.contains(s.substring("error:".length()))) {
            throw new IllegalArgumentException("unknown page_state " + s + " for " + loc);
        }
        return s.startsWith("error:") ? "present" : s;
    }
}
```

A fake page implements the interface with one `PageStates` call per locator the real method uses:

```java
public final class FakeSignInPage implements SignInPage {
    private final PageStates states;
    private final List<String> steps = new ArrayList<>();
    // ...
    @Override public void enterUserName(String userName) { states.awaitPresent("LOC_account_field"); steps.add("enterUserName"); }
    @Override public void clickSignIn() { states.awaitPresent("LOC_go_button"); steps.add("clickSignIn"); }
    @Override public boolean isCodePromptShown() { return states.isPresent("LOC_code_prompt"); }
    @Override public void waitForMainMenu(Duration timeout) { states.awaitPresent("LOC_main_menu"); steps.add("waitForMainMenu"); }
}
```

Services are faked with lambdas or tiny classes that record calls (`Mailer mailer = (to, subject, body) ->
mails.add(subject);`). Settings and secrets come from `config/TestConfig` (test sources, same package as
`AppConfig`, so it may use the package-private constructor):

```java
public static AppConfig of(Map<String, String> settings, Map<String, String> secrets) {
    Properties props = new Properties();
    props.putAll(settings);
    Map<String, String> env = new HashMap<>();
    secrets.forEach((name, value) -> env.put(AppConfig.envName(name), value));
    return new AppConfig(props, env::get);
}
```

The flow test — one method per test case, named `tcNNN_<camelCaseTitle>`, asserting status, exit code and outputs:

```java
class SignInFlowTest {
    private static final Map<String, String> HAPPY = Map.of(
            "LOC_account_field", "present", "LOC_pass_phrase", "present", "LOC_region", "present",
            "LOC_go_button", "present", "LOC_code_prompt", "absent", "LOC_main_menu", "present");
    private static final AppConfig CONFIG = TestConfig.of(
            Map.of("portal_url", "http://localhost/fixture/sign-in.html", "region", "North"),
            Map.of("portal_credentials.username", "sample_user", "portal_credentials.password", "sample_pw"));
    private PageStates states;

    private Result run(Map<String, String> pageStates) {
        states = new PageStates(HAPPY, pageStates);
        return new SignInFlow(CONFIG, new FakeSignInPage(states)).run(new RunData());
    }

    @Test
    void tc002_codePromptDivertsRun() {                       // page_states {"LOC_code_prompt": "present"}
        Result r = run(Map.of("LOC_code_prompt", "present"));
        assertEquals(Result.Status.DIVERTED, r.status());
        assertEquals(2, r.exitCode());
    }

    @Test
    void tc003_staleSignInButtonIsRetried() {                 // page_states {"LOC_go_button": "error:stale"}
        Result r = run(Map.of("LOC_go_button", "error:stale"));
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(2, states.touches("LOC_go_button"));
    }

    @Test
    void tc004_mainMenuTimeoutFailsWithoutSecrets() {         // page_states {"LOC_main_menu": "error:timeout"}
        Result r = run(Map.of("LOC_main_menu", "error:timeout"));
        assertEquals(Result.Status.FAILURE, r.status());
        assertFalse(r.message().contains("sample_user") || r.message().contains("sample_pw"), r.message());
    }
}
```

A case's `inputs` go into `TestConfig.of(...)` settings; its `expected` becomes the assertions (status, outputs in
`RunData`, calls made on service fakes).

## 8. Layer B: fixture-page tests

The real `Selenium<Module>Page` and the real `locators.json` (on the test classpath from `src/main/resources`)
against `src/test/resources/fixtures/<module>.html`: the owner's sanitized capture, or a page `make_fixtures.py`
synthesizes from the locator strategies (frames as nested `<iframe srcdoc>`). Small inline scripts in a fixture may
imitate behaviour (a button revealing the menu).

```java
class SignInPageFixtureTest {
    private static final Duration T = Duration.ofSeconds(2);
    private static WebDriver driver;
    private static Locators locators;
    private SignInPage page;

    @BeforeAll
    static void startChrome() throws IOException {
        try (InputStream in = SignInPageFixtureTest.class.getResourceAsStream("/locators.json")) {
            locators = Locators.load(in).withStrategyWait(Duration.ofMillis(500));
        }
        try {
            driver = DriverFactory.chrome(true, null);
        } catch (SessionNotCreatedException | NoSuchDriverException e) {
            Assumptions.abort("headless Chrome could not start: " + e.getClass().getSimpleName());
        }
    }

    @AfterAll
    static void stopChrome() {
        if (driver != null) {
            driver.quit();
        }
    }

    @BeforeEach
    void openFixture() throws Exception {
        driver.get(SignInPageFixtureTest.class.getResource("/fixtures/sign-in.html").toURI().toString());
        page = new SeleniumSignInPage(driver, locators, T);
    }

    @Test
    void tc001_signInFieldsAcceptInputAndMenuAppears() {
        page.enterUserName("sample_user");
        assertEquals("sample_user", locators.find(driver, "LOC_account_field").getDomProperty("value")); // round-trip
        page.chooseRegion("South");
        page.clickSignIn();
        page.waitForMainMenu(T);               // LOC_main_menu sits in an iframe: proves the frame path
        assertFalse(page.isCodePromptShown());
    }

    @Test
    void tc004_mainMenuMissingIsTimeout() {
        assertThrows(PageException.Timeout.class, () -> page.waitForMainMenu(Duration.ofMillis(600)));
    }
}
```

Every page method gets at least one Layer B call; set/get round-trips read back through `locators.find` (test code
may use `Locators`; only flows may not). A locator the fixture cannot represent is skipped with the reason —
`Assumptions.abort("UNSYNTH LOC_x: <reason>")` — never passed. Layer B proves locators, frames, waits and table
reading against the fixtures, not that the real portal matches them.

## 9. Finish

`java_lint.py <project> --stepdoc …` exit 0; `mvnw -q -B test` green; `trace_check.py <project_root>` shows every
approved TC with a `tcNNN_` method; `leak_check.py <project_root>` exit 0 before the gate.
