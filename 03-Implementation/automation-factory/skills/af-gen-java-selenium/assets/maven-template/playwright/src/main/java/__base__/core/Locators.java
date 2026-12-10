package __BASE_PACKAGE__.core;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.microsoft.playwright.FrameLocator;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.PlaywrightException;
import com.microsoft.playwright.TimeoutError;
import com.microsoft.playwright.options.WaitForSelectorState;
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
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The locators of locators.json. A lookup starts at the page, enters each frame in order through a frame locator
 * chain, then tries the strategies in order, each with a short wait. Playwright locators are lazy: the returned
 * Locator is not bound to an element until it is used, and its own actions wait for the element.
 *
 * <p>Parameters follow the step-document contract (afcore.PARAM_RE): a placeholder is ${name} or ${name.field},
 * name [a-z][a-z0-9_]*, field [a-z0-9_]+, and its key in the params map is the whole text between the braces
 * ("order_ref", "portal_credentials.username"). Any other ${...} is literal text. A quoted placeholder ('${x}' or
 * "${x}") in an xpath becomes an XPath string literal of the value and in a css selector a CSS string, so quotes in
 * a value are safe; a bare ${x} is replaced as it is. Logs and exception messages name the locator id and strategy
 * index only, never a substituted value: Playwright's own messages quote the selector, so they are never passed on.
 */
public final class Locators {

    private static final Logger LOG = LoggerFactory.getLogger(Locators.class);
    private static final String NAME = "[a-z][a-z0-9_]*(?:\\.[a-z0-9_]+)?";
    private static final Pattern PARAM = Pattern.compile("(['\"])\\$\\{(" + NAME + ")}\\1|\\$\\{(" + NAME + ")}");
    private static final Set<String> ELEMENT_BY = Set.of("id", "name", "css", "xpath", "text");
    private static final Duration DEFAULT_STRATEGY_WAIT = Duration.ofSeconds(2);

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

    public Locator find(Page p, String id) {
        return find(p, id, Map.of());
    }

    /** The first element any strategy finds; Locators.NotFound names the id and every strategy template. */
    public Locator find(Page p, String id, Map<String, String> params) {
        LocatorSpec s = spec(id);
        List<Locator> found = locate(p, s, params, strategyWait, true);
        if (found.isEmpty()) {
            throw new NotFound(notFound(s));
        }
        return found.get(0);
    }

    /** Every element of the first strategy that finds any; empty when none does. */
    public List<Locator> findAll(Page p, String id) {
        return findAll(p, id, Map.of());
    }

    /** Every element of the first strategy that finds any, placeholders filled from {@code params}. */
    public List<Locator> findAll(Page p, String id, Map<String, String> params) {
        return locate(p, spec(id), params, strategyWait, false);
    }

    /**
     * One attempt without waiting: the element, or null when the frame path or element is missing. A missing
     * parameter throws IllegalArgumentException; it is never reported as "not found".
     */
    Locator probe(Page p, String id, Map<String, String> params) {
        List<Locator> found = locate(p, spec(id), params, Duration.ZERO, true);
        return found.isEmpty() ? null : found.get(0);
    }

    /**
     * The strategies of {@code id} as one locator that matches the elements of any of them, the frame path
     * included, for Waits: Playwright re-checks it by itself until the condition holds, frames that appear late
     * included. Placeholders are filled at once, so a missing parameter fails here.
     */
    Locator anyOf(Page p, String id, Map<String, String> params) {
        LocatorSpec s = spec(id);
        List<String> selectors = strategySelectors(s, params);
        List<Locator> options = strategyLocators(enterFrames(p, s, params, null), selectors);
        Locator any = options.get(0);
        for (int i = 1; i < options.size(); i++) {
            any = any.or(options.get(i));
        }
        return any;
    }

    // ------------------------------------------------------------------ lookup

    private List<Locator> locate(Page p, LocatorSpec s, Map<String, String> params, Duration wait, boolean first) {
        List<String> selectors = strategySelectors(s, params);
        Scope scope = enterFrames(p, s, params, wait);
        if (scope == null) {
            return List.of();
        }
        List<Locator> options = strategyLocators(scope, selectors);
        for (int i = 0; i < options.size(); i++) {
            Locator loc = options.get(i);
            boolean found = present(loc, wait, s.id(), "strategy " + (i + 1));
            if (found) {
                LOG.debug("locator {} matched strategy {}", s.id(), i + 1);
                return first ? List.of(loc.first()) : guarded(loc, s.id(), i + 1);
            }
        }
        return List.of();
    }

    /** Placeholders are filled for every strategy up front, so a missing parameter is the first thing reported. */
    private static List<String> strategySelectors(LocatorSpec s, Map<String, String> params) {
        List<String> selectors = new ArrayList<>();
        for (LocatorSpec.Strategy st : s.strategies()) {
            selectors.add(selector(st.by(), substitute(s.id(), st.by(), st.value(), params)));
        }
        return selectors;
    }

    private static List<Locator> strategyLocators(Scope scope, List<String> selectors) {
        List<Locator> out = new ArrayList<>();
        for (String sel : selectors) {
            out.add(scope.locator().apply(sel));
        }
        return out;
    }

    /**
     * The frame locator chain of {@code s} as a Scope (the page itself when there are no frames). With a {@code
     * wait} each frame must be there within it, else null; a null {@code wait} builds the chain without looking.
     */
    private Scope enterFrames(Page p, LocatorSpec s, Map<String, String> params, Duration wait) {
        List<Function<Scope, FrameLocator>> steps = new ArrayList<>();
        for (LocatorSpec.Strategy f : s.frames()) {
            if ("index".equals(f.by())) {
                int index = Integer.parseInt(f.value().trim());
                steps.add(sc -> sc.frame().apply("iframe, frame").nth(index));
            } else {
                String sel = selector(f.by(), substitute(s.id(), f.by(), f.value(), params));
                steps.add(sc -> sc.frame().apply(sel).first());
            }
        }
        Scope scope = new Scope(p::locator, p::frameLocator);
        for (int i = 0; i < steps.size(); i++) {
            FrameLocator frame = steps.get(i).apply(scope);
            if (wait != null && !present(frame.owner(), wait, s.id(), "frame " + (i + 1))) {
                LOG.debug("locator {}: frame {} not found", s.id(), i + 1);
                return null;
            }
            scope = new Scope(frame::locator, frame::frameLocator);
        }
        return scope;
    }

    /** Where a selector is resolved: the page, or the frame the locator's frame path ends in. */
    private record Scope(Function<String, Locator> locator, Function<String, FrameLocator> frame) {
    }

    /**
     * Is {@code loc} in the document: one check with no wait (count() > 0), else a wait of up to {@code wait} for
     * it to be attached (displayed or not). A Playwright error that may quote the substituted selector is replaced
     * by one naming only the locator id and position.
     */
    private static boolean present(Locator loc, Duration wait, String id, String where) {
        try {
            if (wait.isZero()) {
                return loc.count() > 0;
            }
            loc.first().waitFor(new Locator.WaitForOptions().setState(WaitForSelectorState.ATTACHED)
                    .setTimeout(millis(wait)));
            return true;
        } catch (TimeoutError e) {
            return false;
        } catch (PlaywrightException e) {
            throw sanitized(id, where, e);
        }
    }

    /** The elements of {@code loc} now, as one locator each; a Playwright error is reported without its text. */
    private static List<Locator> guarded(Locator loc, String id, int strategy) {
        try {
            return loc.all();
        } catch (PlaywrightException e) {
            throw sanitized(id, "strategy " + strategy, e);
        }
    }

    static double millis(Duration d) {
        return Math.max(1L, d.toMillis());  // 0 would mean "no timeout" to Playwright
    }

    /**
     * A Playwright error rewritten so it names only the locator id and position: its text quotes the selector, and
     * so the substituted values. A closed browser, context or page and an unparsable selector keep their kind.
     */
    static PlaywrightException sanitized(String id, String where, PlaywrightException e) {
        String first = firstLine(e.getMessage());
        if (first.contains("has been closed") || first.contains("Target closed")) {
            return new Closed("locator " + id + ": " + where + " lookup stopped, the browser, context or page is closed");
        }
        if (first.contains("while parsing") || first.contains("Unexpected token") || first.contains("Unknown engine")
                || first.contains("is not a valid selector") || first.contains("Invalid selector")
                || first.contains("XPath") || first.contains("SyntaxError")) {
            return new PlaywrightException("locator " + id + ": " + where
                    + " is not a valid selector after parameter substitution");
        }
        return new PlaywrightException("locator " + id + ": " + where + " lookup failed ("
                + e.getClass().getSimpleName() + ")");
    }

    private static String firstLine(String message) {
        if (message == null) {
            return "";
        }
        int nl = message.indexOf('\n');
        return nl < 0 ? message : message.substring(0, nl);
    }

    // ------------------------------------------------------------------ selectors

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

    /** The Playwright selector of one strategy; id, name and text match exactly what Selenium's By.* do. */
    private static String selector(String kind, String value) {
        return switch (kind) {
            case "id" -> "css=[id=" + cssString(value) + "]";
            case "name" -> "css=[name=" + cssString(value) + "]";
            case "css" -> "css=" + value;
            case "xpath" -> "xpath=" + value;
            case "text" -> "xpath=//*[text()[normalize-space()=" + xpathLiteral(value.trim()) + "]]";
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

    /** No strategy found an element (the Playwright counterpart of Selenium's NoSuchElementException). */
    public static final class NotFound extends PlaywrightException {
        NotFound(String message) {
            super(message);
        }
    }

    /** The browser, context or page was closed during a lookup (the counterpart of NoSuchSessionException). */
    public static final class Closed extends PlaywrightException {
        Closed(String message) {
            super(message);
        }
    }
}
