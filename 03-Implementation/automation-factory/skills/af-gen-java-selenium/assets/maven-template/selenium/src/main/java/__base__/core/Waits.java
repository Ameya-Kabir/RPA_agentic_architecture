package __BASE_PACKAGE__.core;

import java.time.Duration;
import org.openqa.selenium.StaleElementReferenceException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.support.ui.WebDriverWait;

/** Explicit waits on locators (frame path included). Flows never sleep; they wait here. */
public final class Waits {

    private static final Duration POLL = Duration.ofMillis(100);

    private Waits() {
    }

    /** The element once it is displayed; TimeoutException naming the locator id otherwise. */
    public static WebElement visible(WebDriver d, Locators l, String id, Duration t) {
        return waiter(d, id, "visible", t).until(drv -> {
            WebElement e = l.probe(drv, id);
            return e != null && e.isDisplayed() ? e : null;
        });
    }

    /** The element once it is displayed and enabled. */
    public static WebElement clickable(WebDriver d, Locators l, String id, Duration t) {
        return waiter(d, id, "clickable", t).until(drv -> {
            WebElement e = l.probe(drv, id);
            return e != null && e.isDisplayed() && e.isEnabled() ? e : null;
        });
    }

    /** Returns once the element is missing or hidden. */
    public static void absent(WebDriver d, Locators l, String id, Duration t) {
        waiter(d, id, "absent", t).until(drv -> {
            WebElement e = l.probe(drv, id);
            return e == null || !e.isDisplayed();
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
