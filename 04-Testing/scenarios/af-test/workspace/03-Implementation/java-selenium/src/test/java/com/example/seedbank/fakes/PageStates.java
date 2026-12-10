package com.example.seedbank.fakes;

import com.example.seedbank.pages.PageException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * The page_states of one test case over the module's happy-path defaults:
 * LOC_x -> present | absent | rows:n | value:v | error:timeout|stale|not_clickable|session_expired.
 * On actions and waits error:stale and error:not_clickable fail the first touch only, then behave as present
 * (the retry path); error:timeout and error:session_expired fail every touch. Probes behave like the real page's
 * probe, which catches the timeout. A locator in neither map is a test bug.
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

    /** A probe (decision present:LOC_x): answers like the real page's is...Shown(). */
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

    /** wait visible / present / clickable, and every action on the element. */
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

    /** loop over rows:LOC_x. */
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
