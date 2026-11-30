package com.example.seedbank.core;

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
import java.util.Set;
import java.util.function.Function;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.openqa.selenium.By;
import org.openqa.selenium.InvalidSelectorException;
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.NoSuchFrameException;
import org.openqa.selenium.NoSuchSessionException;
import org.openqa.selenium.StaleElementReferenceException;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebDriverException;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.support.ui.FluentWait;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The locators of locators.json. A lookup starts at the top document, switches into each frame in order, then
 * tries the strategies in order, each with a short wait. The driver is left in the element's frame.
 *
 * <p>Parameters follow the step-document contract (afcore.PARAM_RE): a placeholder is ${name} or ${name.field},
 * name [a-z][a-z0-9_]*, field [a-z0-9_]+, and its key in the params map is the whole text between the braces
 * ("order_ref", "portal_credentials.username"). Any other ${...} is literal text. A quoted placeholder ('${x}' or
 * "${x}") in an xpath becomes an XPath string literal of the value and in a css selector a CSS string, so quotes in
 * a value are safe; a bare ${x} is replaced as it is. Logs and exception messages name the locator id and strategy
 * index only, never a substituted value.
 */
public final class Locators {

    private static final Logger LOG = LoggerFactory.getLogger(Locators.class);
    private static final String NAME = "[a-z][a-z0-9_]*(?:\\.[a-z0-9_]+)?";
    private static final Pattern PARAM = Pattern.compile("(['\"])\\$\\{(" + NAME + ")}\\1|\\$\\{(" + NAME + ")}");
    private static final Set<String> ELEMENT_BY = Set.of("id", "name", "css", "xpath", "text");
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
            List<LocatorSpec.Strategy> strategies = strategies(id, e.getValue().get("strategies"), false);
            if (strategies.isEmpty()) {
                throw new IllegalArgumentException("locator " + id + " has no strategies");
            }
            specs.put(id, new LocatorSpec(id, strategies(id, e.getValue().get("frames"), true), strategies));
        }
        return new Locators(Collections.unmodifiableMap(specs), DEFAULT_STRATEGY_WAIT);
    }

    private static List<LocatorSpec.Strategy> strategies(String id, JsonNode array, boolean frames) {
        List<LocatorSpec.Strategy> out = new ArrayList<>();
        if (array == null || array.isNull()) {
            return out;
        }
        if (!array.isArray()) {
            throw new IllegalArgumentException("locator " + id + ": frames and strategies must be arrays");
        }
        String what = frames ? "frame " : "strategy ";
        for (JsonNode s : array) {
            String where = "locator " + id + ": " + what + (out.size() + 1);
            if (!s.path("by").isTextual() || !s.path("value").isValueNode() || s.path("value").isNull()) {
                throw new IllegalArgumentException(where + " needs by and value");
            }
            String by = s.get("by").asText();
            String value = s.get("value").asText();
            if (frames && "index".equals(by)) {
                try {
                    Integer.parseInt(value.trim());
                } catch (NumberFormatException nfe) {
                    throw new IllegalArgumentException(where + ": index is not a whole number");
                }
            } else if (!ELEMENT_BY.contains(by)) {
                throw new IllegalArgumentException(where + ": unsupported by " + by);
            }
            out.add(new LocatorSpec.Strategy(by, value));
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
        return findAll(d, id, Map.of());
    }

    /** Every element of the first strategy that finds any, placeholders filled from {@code params}. */
    public List<WebElement> findAll(WebDriver d, String id, Map<String, String> params) {
        return locate(d, spec(id), params, strategyWait, false);
    }

    /**
     * One attempt without waiting (for Waits): the element, or null when the frame path or element is missing.
     * A missing parameter throws IllegalArgumentException; it is never reported as "not found".
     */
    WebElement probe(WebDriver d, String id, Map<String, String> params) {
        List<WebElement> found = locate(d, spec(id), params, Duration.ZERO, true);
        return found.isEmpty() ? null : found.get(0);
    }

    private List<WebElement> locate(WebDriver d, LocatorSpec s, Map<String, String> params, Duration wait,
                                    boolean first) {
        List<Function<WebDriver, Boolean>> frames = new ArrayList<>();
        for (LocatorSpec.Strategy f : s.frames()) {
            frames.add("index".equals(f.by())
                    ? enterIndex(Integer.parseInt(f.value().trim()))
                    : enterFrame(by(f.by(), substitute(s.id(), f.by(), f.value(), params))));
        }
        List<By> elements = new ArrayList<>();
        for (LocatorSpec.Strategy st : s.strategies()) {
            elements.add(by(st.by(), substitute(s.id(), st.by(), st.value(), params)));
        }
        d.switchTo().defaultContent();
        for (int i = 0; i < frames.size(); i++) {
            if (poll(d, wait, frames.get(i), s.id(), "frame " + (i + 1)) == null) {
                LOG.debug("locator {}: frame {} not found", s.id(), i + 1);
                return List.of();
            }
        }
        for (int i = 0; i < elements.size(); i++) {
            By by = elements.get(i);
            List<WebElement> found = poll(d, wait, drv -> {
                List<WebElement> el = drv.findElements(by);
                return el.isEmpty() ? null : el;
            }, s.id(), "strategy " + (i + 1));
            if (found != null) {
                LOG.debug("locator {} matched strategy {}", s.id(), i + 1);
                return first ? List.of(found.get(0)) : found;
            }
        }
        return List.of();
    }

    private static Function<WebDriver, Boolean> enterFrame(By by) {
        return drv -> {
            List<WebElement> el = drv.findElements(by);
            if (el.isEmpty()) {
                return null;
            }
            try {
                drv.switchTo().frame(el.get(0));
                return Boolean.TRUE;
            } catch (NoSuchFrameException | StaleElementReferenceException e) {
                return null;
            }
        };
    }

    private static Function<WebDriver, Boolean> enterIndex(int index) {
        return drv -> {
            try {
                drv.switchTo().frame(index);
                return Boolean.TRUE;
            } catch (NoSuchFrameException e) {
                return null;
            }
        };
    }

    /**
     * {@code condition} once (zero wait) or until it is non-null within {@code wait}; null on timeout. A driver
     * error that may quote the substituted selector is replaced by one naming only the locator id and position.
     */
    private static <T> T poll(WebDriver d, Duration wait, Function<WebDriver, T> condition, String id, String where) {
        try {
            if (wait.isZero()) {
                return condition.apply(d);
            }
            return new FluentWait<>(d).withTimeout(wait).pollingEvery(POLL).until(condition);
        } catch (TimeoutException e) {
            return null;
        } catch (StaleElementReferenceException | NoSuchSessionException e) {
            throw e;
        } catch (InvalidSelectorException e) {
            throw new InvalidSelectorException("locator " + id + ": " + where
                    + " is not a valid selector after parameter substitution");
        } catch (WebDriverException e) {
            throw new WebDriverException("locator " + id + ": " + where + " lookup failed ("
                    + e.getClass().getSimpleName() + ")");
        }
    }

    /** {@code template} with every placeholder replaced (package-private for the template self-tests). */
    static String substitute(String id, String kind, String template, Map<String, String> params) {
        Matcher m = PARAM.matcher(template);
        StringBuilder out = new StringBuilder();
        while (m.find()) {
            boolean quoted = m.group(2) != null;
            String name = quoted ? m.group(2) : m.group(3);
            String v = params.get(name);
            if (v == null) {
                throw new IllegalArgumentException("locator " + id + ": missing parameter " + name);
            }
            String replacement = v;
            if (quoted) {
                replacement = switch (kind) {
                    case "xpath" -> xpathLiteral(v);
                    case "css" -> cssString(v);
                    default -> m.group(1) + v + m.group(1);
                };
            }
            m.appendReplacement(out, Matcher.quoteReplacement(replacement));
        }
        m.appendTail(out);
        return out.toString();
    }

    private static By by(String kind, String value) {
        return switch (kind) {
            case "id" -> By.id(value);
            case "name" -> By.name(value);
            case "css" -> By.cssSelector(value);
            case "xpath" -> By.xpath(value);
            case "text" -> By.xpath("//*[text()[normalize-space()=" + xpathLiteral(value.trim()) + "]]");
            default -> throw new IllegalArgumentException("unsupported strategy " + kind);
        };
    }

    /** An XPath 1.0 string literal for {@code s}, whatever quotes it holds. */
    static String xpathLiteral(String s) {
        if (!s.contains("'")) {
            return "'" + s + "'";
        }
        if (!s.contains("\"")) {
            return "\"" + s + "\"";
        }
        return "concat('" + s.replace("'", "',\"'\",'") + "')";
    }

    /** A double-quoted CSS string for {@code s}: backslash, quote and control characters escaped. */
    static String cssString(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"' || c == '\\') {
                b.append('\\').append(c);
            } else if (c < 0x20 || c == 0x7f) {
                b.append('\\').append(Integer.toHexString(c)).append(' ');
            } else {
                b.append(c);
            }
        }
        return b.append('"').toString();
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
}
