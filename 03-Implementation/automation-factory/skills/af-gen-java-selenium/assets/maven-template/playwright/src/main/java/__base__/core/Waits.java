package __BASE_PACKAGE__.core;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.PlaywrightException;
import com.microsoft.playwright.TimeoutError;
import com.microsoft.playwright.options.WaitForSelectorState;
import java.time.Duration;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Explicit waits on locators (frame path included), the same vocabulary as the Selenium pack. Flows never sleep;
 * pages wait here, on Playwright's own waiting, so nothing in this class pauses. Every wait has an overload taking
 * the ${name} parameters of a parameterized locator. A timeout is a Playwright TimeoutError naming the locator id
 * and the condition only, never a parameter value or an expected text; a missing parameter is an
 * IllegalArgumentException at once.
 *
 * <p>One difference from the Selenium pack: all strategies of a locator are watched together, and the wait ends
 * when the element of any of them meets the condition (Selenium's Waits follow the first strategy that matches).
 */
public final class Waits {

    private Waits() {
    }

    /** The element once it is displayed. */
    public static Locator visible(Page p, Locators l, String id, Duration t) {
        return visible(p, l, id, Map.of(), t);
    }

    /** The element once it is displayed, placeholders filled from {@code params}. */
    public static Locator visible(Page p, Locators l, String id, Map<String, String> params, Duration t) {
        Locator any = l.anyOf(p, id, params).first();
        until(id, "visible", t, () -> any.waitFor(state(WaitForSelectorState.VISIBLE, t)));
        return any;
    }

    /** The element once it is in the page, displayed or not. */
    public static Locator present(Page p, Locators l, String id, Duration t) {
        return present(p, l, id, Map.of(), t);
    }

    /** The element once it is in the page, displayed or not, placeholders filled from {@code params}. */
    public static Locator present(Page p, Locators l, String id, Map<String, String> params, Duration t) {
        Locator any = l.anyOf(p, id, params).first();
        until(id, "present", t, () -> any.waitFor(state(WaitForSelectorState.ATTACHED, t)));
        return any;
    }

    /** The element once it can be clicked: displayed, enabled, still and not covered (a trial click). */
    public static Locator clickable(Page p, Locators l, String id, Duration t) {
        return clickable(p, l, id, Map.of(), t);
    }

    /** The element once it can be clicked, placeholders filled from {@code params}. */
    public static Locator clickable(Page p, Locators l, String id, Map<String, String> params, Duration t) {
        Locator any = l.anyOf(p, id, params).first();
        until(id, "clickable", t, () -> any.click(new Locator.ClickOptions().setTrial(true).setTimeout(Locators.millis(t))));
        return any;
    }

    /** Returns once the element is missing or hidden. */
    public static void absent(Page p, Locators l, String id, Duration t) {
        absent(p, l, id, Map.of(), t);
    }

    /** Returns once the element is missing or hidden, placeholders filled from {@code params}. */
    public static void absent(Page p, Locators l, String id, Map<String, String> params, Duration t) {
        Locator any = l.anyOf(p, id, params).first();
        until(id, "absent", t, () -> any.waitFor(state(WaitForSelectorState.HIDDEN, t)));
    }

    /** The element once it is displayed and its text, trimmed, equals {@code expected} trimmed. */
    public static Locator hasText(Page p, Locators l, String id, Map<String, String> params, String expected,
                                  Duration t) {
        Pattern exact = Pattern.compile("^\\s*" + literal(expected.strip()) + "\\s*$");
        Locator any = l.anyOf(p, id, params).filter(new Locator.FilterOptions().setHasText(exact)).first();
        until(id, "showing the expected text", t, () -> any.waitFor(state(WaitForSelectorState.VISIBLE, t)));
        return any;
    }

    /** {@code s} as a regular-expression literal that Java and the browser's JavaScript read the same way. */
    private static String literal(String s) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if ("\\^$.*+?()[]{}|/".indexOf(c) >= 0) {
                b.append('\\');
            }
            b.append(c);
        }
        return b.toString();
    }

    private static Locator.WaitForOptions state(WaitForSelectorState state, Duration t) {
        return new Locator.WaitForOptions().setState(state).setTimeout(Locators.millis(t));
    }

    /** Runs the wait; Playwright's messages quote the selector, so only the id and the condition are reported. */
    private static void until(String id, String what, Duration t, Runnable wait) {
        try {
            wait.run();
        } catch (TimeoutError e) {
            throw new TimeoutError("locator " + id + " not " + what + " within " + t);
        } catch (PlaywrightException e) {
            throw Locators.sanitized(id, "wait for " + what, e);
        }
    }
}
