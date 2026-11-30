package __BASE_PACKAGE__.core;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.openqa.selenium.By;
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.NoSuchFrameException;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.support.ui.ExpectedConditions;
import org.openqa.selenium.support.ui.WebDriverWait;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The locators of locators.json. A lookup starts at the top document, switches into each frame in order, then
 * tries the strategies in order, each with a short wait. The driver is left in the element's frame. Logs name the
 * locator id and the strategy index only, never a substituted value.
 */
public final class Locators {

    private static final Logger LOG = LoggerFactory.getLogger(Locators.class);
    private static final Pattern PARAM = Pattern.compile("\\$\\{([A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z0-9_]+)?)}");
    private static final Duration DEFAULT_STRATEGY_WAIT = Duration.ofSeconds(2);
    private static final Duration POLL = Duration.ofMillis(100);

    private final Map<String, LocatorSpec> specs;
    private final Duration strategyWait;

    private Locators(Map<String, LocatorSpec> specs, Duration strategyWait) {
        this.specs = specs;
        this.strategyWait = strategyWait;
    }

    /** Reads locators.json: {"LOC_x": {"frames": [{by, value}], "strategies": [{by, value}]}, ...}. */
    public static Locators load(InputStream json) {
        JsonNode root;
        try {
            root = new ObjectMapper().readTree(json);
        } catch (IOException e) {
            throw new UncheckedIOException("locators.json is not valid JSON", e);
        }
        if (root == null || !root.isObject()) {
            throw new IllegalArgumentException("locators.json must hold a JSON object");
        }
        Map<String, LocatorSpec> specs = new LinkedHashMap<>();
        for (Map.Entry<String, JsonNode> e : root.properties()) {
            String id = e.getKey();
            List<LocatorSpec.Strategy> strategies = strategies(id, e.getValue().get("strategies"));
            if (strategies.isEmpty()) {
                throw new IllegalArgumentException("locator " + id + " has no strategies");
            }
            specs.put(id, new LocatorSpec(id, strategies(id, e.getValue().get("frames")), strategies));
        }
        return new Locators(Collections.unmodifiableMap(specs), DEFAULT_STRATEGY_WAIT);
    }

    private static List<LocatorSpec.Strategy> strategies(String id, JsonNode array) {
        List<LocatorSpec.Strategy> out = new ArrayList<>();
        if (array == null || array.isNull()) {
            return out;
        }
        if (!array.isArray()) {
            throw new IllegalArgumentException("locator " + id + ": frames and strategies must be arrays");
        }
        for (JsonNode s : array) {
            if (!s.path("by").isTextual() || !s.path("value").isValueNode() || s.path("value").isNull()) {
                throw new IllegalArgumentException("locator " + id + ": every strategy needs by and value");
            }
            out.add(new LocatorSpec.Strategy(s.get("by").asText(), s.get("value").asText()));
        }
        return out;
    }

    /** The same locators with another wait per strategy and per frame (default 2 s). */
    public Locators withStrategyWait(Duration wait) {
        return new Locators(specs, wait);
    }

    public LocatorSpec spec(String id) {
        LocatorSpec s = specs.get(id);
        if (s == null) {
            throw new IllegalArgumentException("unknown locator id: " + id);
        }
        return s;
    }

    public WebElement find(WebDriver d, String id) {
        return find(d, id, Map.of());
    }

    /** The first element any strategy finds; NoSuchElementException names the id and every strategy template. */
    public WebElement find(WebDriver d, String id, Map<String, String> params) {
        LocatorSpec s = spec(id);
        List<WebElement> found = locate(d, s, params, strategyWait, true);
        if (found.isEmpty()) {
            throw new NoSuchElementException(notFound(s));
        }
        return found.get(0);
    }

    /** Every element of the first strategy that finds any; empty when none does. */
    public List<WebElement> findAll(WebDriver d, String id) {
        return locate(d, spec(id), Map.of(), strategyWait, false);
    }

    /** One attempt without waiting (for Waits): the element, or null when the frame path or element is missing. */
    WebElement probe(WebDriver d, String id) {
        List<WebElement> found = locate(d, spec(id), Map.of(), Duration.ZERO, true);
        return found.isEmpty() ? null : found.get(0);
    }

    private List<WebElement> locate(WebDriver d, LocatorSpec s, Map<String, String> params, Duration wait,
                                    boolean first) {
        List<Frame> frames = new ArrayList<>();
        for (LocatorSpec.Strategy f : s.frames()) {
            String v = substitute(s.id(), f.value(), params);
            frames.add("index".equals(f.by())
                    ? new Frame(null, Integer.parseInt(v.trim()))
                    : new Frame(by(s.id(), f.by(), v), -1));
        }
        List<By> elements = new ArrayList<>();
        for (LocatorSpec.Strategy st : s.strategies()) {
            elements.add(by(s.id(), st.by(), substitute(s.id(), st.value(), params)));
        }
        d.switchTo().defaultContent();
        for (int i = 0; i < frames.size(); i++) {
            if (!enterFrame(d, frames.get(i), wait)) {
                LOG.debug("locator {}: frame {} not found", s.id(), i + 1);
                return List.of();
            }
        }
        for (int i = 0; i < elements.size(); i++) {
            List<WebElement> found = await(d, elements.get(i), wait);
            if (!found.isEmpty()) {
                LOG.debug("locator {} matched strategy {}", s.id(), i + 1);
                return first ? List.of(found.get(0)) : found;
            }
        }
        return List.of();
    }

    private static boolean enterFrame(WebDriver d, Frame f, Duration wait) {
        try {
            if (wait.isZero()) {
                if (f.by() == null) {
                    d.switchTo().frame(f.index());
                    return true;
                }
                List<WebElement> el = d.findElements(f.by());
                if (el.isEmpty()) {
                    return false;
                }
                d.switchTo().frame(el.get(0));
            } else {
                waiter(d, wait).until(f.by() == null
                        ? ExpectedConditions.frameToBeAvailableAndSwitchToIt(f.index())
                        : ExpectedConditions.frameToBeAvailableAndSwitchToIt(f.by()));
            }
            return true;
        } catch (TimeoutException | NoSuchFrameException e) {
            return false;
        }
    }

    private static List<WebElement> await(WebDriver d, By by, Duration wait) {
        if (wait.isZero()) {
            return d.findElements(by);
        }
        try {
            return waiter(d, wait).until(drv -> {
                List<WebElement> el = drv.findElements(by);
                return el.isEmpty() ? null : el;
            });
        } catch (TimeoutException e) {
            return List.of();
        }
    }

    private static WebDriverWait waiter(WebDriver d, Duration wait) {
        WebDriverWait w = new WebDriverWait(d, wait);
        w.pollingEvery(POLL);
        return w;
    }

    private static String substitute(String id, String template, Map<String, String> params) {
        Matcher m = PARAM.matcher(template);
        StringBuilder out = new StringBuilder();
        while (m.find()) {
            String v = params.get(m.group(1));
            if (v == null) {
                throw new IllegalArgumentException("locator " + id + ": missing parameter " + m.group(1));
            }
            m.appendReplacement(out, Matcher.quoteReplacement(v));
        }
        m.appendTail(out);
        return out.toString();
    }

    private static By by(String id, String kind, String value) {
        return switch (kind) {
            case "id" -> By.id(value);
            case "name" -> By.name(value);
            case "css" -> By.cssSelector(value);
            case "xpath" -> By.xpath(value);
            case "text" -> By.xpath("//*[text()[normalize-space()=" + xpathLiteral(value.trim()) + "]]");
            default -> throw new IllegalArgumentException("locator " + id + ": unsupported strategy " + kind);
        };
    }

    static String xpathLiteral(String s) {
        if (!s.contains("'")) {
            return "'" + s + "'";
        }
        if (!s.contains("\"")) {
            return "\"" + s + "\"";
        }
        return "concat('" + s.replace("'", "',\"'\",'") + "')";
    }

    private static String notFound(LocatorSpec s) {
        StringBuilder msg = new StringBuilder("no element for locator ").append(s.id());
        if (!s.frames().isEmpty()) {
            msg.append("; frames ").append(s.frames());
        }
        msg.append("; tried ");
        for (int i = 0; i < s.strategies().size(); i++) {
            msg.append(i == 0 ? "" : ", ").append(i + 1).append(") ").append(s.strategies().get(i));
        }
        return msg.toString();
    }

    /** One step of a frame path: an element locator, or a position when {@code by} is null. */
    private record Frame(By by, int index) {
    }
}
