package com.example.seedbank.core;

import java.time.Duration;
import java.util.Map;
import org.openqa.selenium.StaleElementReferenceException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.support.ui.WebDriverWait;

/**
 * Explicit waits on locators (frame path included). Flows never sleep; pages wait here. Every wait has an overload
 * taking the ${name} parameters of a parameterized locator. A timeout is a TimeoutException naming the locator id
 * and the condition only, never a parameter value or an expected text; a missing parameter is an
 * IllegalArgumentException at once.
 */
public final class Waits {

    private static final Duration POLL = Duration.ofMillis(100);

    private Waits() {
    }

    /** The element once it is displayed. */
    public static WebElement visible(WebDriver d, Locators l, String id, Duration t) {
        return visible(d, l, id, Map.of(), t);
    }

    /** The element once it is displayed, placeholders filled from {@code params}. */
    public static WebElement visible(WebDriver d, Locators l, String id, Map<String, String> params, Duration t) {
        return waiter(d, id, "visible", t).until(drv -> {
            WebElement e = l.probe(drv, id, params);
            return e != null && e.isDisplayed() ? e : null;
        });
    }

    /** The element once it is in the page, displayed or not. */
    public static WebElement present(WebDriver d, Locators l, String id, Duration t) {
        return present(d, l, id, Map.of(), t);
    }

    /** The element once it is in the page, displayed or not, placeholders filled from {@code params}. */
    public static WebElement present(WebDriver d, Locators l, String id, Map<String, String> params, Duration t) {
        return waiter(d, id, "present", t).until(drv -> l.probe(drv, id, params));
    }

    /** The element once it is displayed and enabled. */
    public static WebElement clickable(WebDriver d, Locators l, String id, Duration t) {
        return clickable(d, l, id, Map.of(), t);
    }

    /** The element once it is displayed and enabled, placeholders filled from {@code params}. */
    public static WebElement clickable(WebDriver d, Locators l, String id, Map<String, String> params, Duration t) {
        return waiter(d, id, "clickable", t).until(drv -> {
            WebElement e = l.probe(drv, id, params);
            return e != null && e.isDisplayed() && e.isEnabled() ? e : null;
        });
    }

    /** Returns once the element is missing or hidden. */
    public static void absent(WebDriver d, Locators l, String id, Duration t) {
        absent(d, l, id, Map.of(), t);
    }

    /** Returns once the element is missing or hidden, placeholders filled from {@code params}. */
    public static void absent(WebDriver d, Locators l, String id, Map<String, String> params, Duration t) {
        waiter(d, id, "absent", t).until(drv -> {
            WebElement e = l.probe(drv, id, params);
            return e == null || !e.isDisplayed();
        });
    }

    /** The element once it is displayed and its text, trimmed, equals {@code expected} trimmed. */
    public static WebElement hasText(WebDriver d, Locators l, String id, Map<String, String> params, String expected,
                                     Duration t) {
        String want = expected.strip();
        return waiter(d, id, "showing the expected text", t).until(drv -> {
            WebElement e = l.probe(drv, id, params);
            return e != null && e.isDisplayed() && want.equals(e.getText().strip()) ? e : null;
        });
    }

    private static WebDriverWait waiter(WebDriver d, String id, String what, Duration t) {
        WebDriverWait w = new WebDriverWait(d, t);
        w.pollingEvery(POLL);
        w.ignoring(StaleElementReferenceException.class);
        w.withMessage(() -> "locator " + id + " not " + what + " within " + t);
        return w;
    }
}
