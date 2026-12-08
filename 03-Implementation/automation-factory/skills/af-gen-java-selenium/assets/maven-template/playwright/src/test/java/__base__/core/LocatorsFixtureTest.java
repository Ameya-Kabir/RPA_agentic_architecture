package __BASE_PACKAGE__.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.PlaywrightException;
import com.microsoft.playwright.TimeoutError;
import java.io.ByteArrayInputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** Template self-tests (tc000_): Locators and Waits against fixtures/template-fixture.html in headless Chrome. */
class LocatorsFixtureTest {

    private static final String LOCATORS = """
            {
              "LOC_user": {"frames": [], "strategies": [
                {"by": "id", "value": "no_such_id"},
                {"by": "name", "value": "user_name"}]},
              "LOC_deep": {"frames": [{"by": "id", "value": "outer"}, {"by": "index", "value": "0"}],
                "strategies": [{"by": "css", "value": "#missing"}, {"by": "id", "value": "deep"}]},
              "LOC_gone": {"frames": [], "strategies": [
                {"by": "id", "value": "gone"},
                {"by": "xpath", "value": "//form[@name='loginForm']//input[@name='${field}']"}]},
              "LOC_gone_plain": {"frames": [], "strategies": [{"by": "id", "value": "gone"}]},
              "LOC_row": {"frames": [], "strategies": [
                {"by": "xpath", "value": "//table[@id='rows']//td[text()='${row_name}']"}]},
              "LOC_row_text": {"frames": [], "strategies": [{"by": "text", "value": "${row_name}"}]},
              "LOC_input_css": {"frames": [], "strategies": [{"by": "css", "value": "input[name='${field}']"}]},
              "LOC_bad": {"frames": [], "strategies": [{"by": "xpath", "value": "//td[${predicate}]"}]},
              "LOC_cells": {"frames": [], "strategies": [
                {"by": "css", "value": "#nothing td"},
                {"by": "css", "value": "#rows td"}]},
              "LOC_hidden": {"frames": [], "strategies": [{"by": "id", "value": "hidden_note"}]},
              "LOC_no_frame": {"frames": [{"by": "id", "value": "no_such_frame"}],
                "strategies": [{"by": "id", "value": "deep"}]}
            }
            """;

    private static BrowserFactory.Session session;
    private static Page page;
    private static Locators locators;

    @BeforeAll
    static void startChrome() {
        locators = Locators.load(new ByteArrayInputStream(LOCATORS.getBytes(StandardCharsets.UTF_8)))
                .withStrategyWait(Duration.ofMillis(500));
        try {
            session = BrowserFactory.open(true, null);
            page = session.page();
        } catch (BrowserFactory.BrowserNotAvailableException e) {
            // no usable browser here: Layer B is skipped, never passed; any other error fails
            Assumptions.abort("headless browser could not start: " + e.getMessage());
        }
    }

    @AfterAll
    static void stopChrome() {
        if (session != null) {
            session.close();
        }
    }

    @BeforeEach
    void openFixture() throws Exception {
        URL fixture = LocatorsFixtureTest.class.getResource("/fixtures/template-fixture.html");
        page.navigate(fixture.toURI().toString());
    }

    @Test
    void tc000_firstStrategyWrongSecondMatches() {
        Locator user = locators.find(page, "LOC_user");
        assertEquals("user", user.getAttribute("id"));
    }

    @Test
    void tc000_findsInsideNestedIframe() {
        Locator deep = locators.find(page, "LOC_deep");
        assertEquals("Deep", deep.innerText());
        // the next lookup is independent of the frame the previous one used
        assertEquals("user", locators.find(page, "LOC_user").getAttribute("id"));
    }

    @Test
    void tc000_errorNamesAllStrategies() {
        Locators.NotFound e = assertThrows(Locators.NotFound.class,
                () -> locators.find(page, "LOC_gone", Map.of("field", "sample_field")));
        String msg = e.getMessage();
        assertTrue(msg.contains("LOC_gone"), msg);
        assertTrue(msg.contains("id=gone"), msg);
        assertTrue(msg.contains("xpath=//form[@name='loginForm']//input[@name='${field}']"), msg);
        assertFalse(msg.contains("sample_field"), "the substituted value must not appear: " + msg);
    }

    @Test
    void tc000_parameterizedStrategy() {
        assertEquals("Beta", locators.find(page, "LOC_row", Map.of("row_name", "Beta")).innerText());
        assertEquals("Alpha", locators.find(page, "LOC_row_text", Map.of("row_name", "Alpha")).innerText());
    }

    @Test
    void tc000_missingParamNamed() {
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> locators.find(page, "LOC_row", Map.of("other", "x")));
        assertTrue(e.getMessage().contains("row_name"), e.getMessage());
        assertTrue(e.getMessage().contains("LOC_row"), e.getMessage());
    }

    @Test
    void tc000_findAllUsesFirstStrategyWithMatches() {
        List<Locator> cells = locators.findAll(page, "LOC_cells");
        assertEquals(List.of("Alpha", "Beta", "O'Brien"), cells.stream().map(Locator::innerText).toList());
    }

    @Test
    void tc000_waitsSeeVisibleClickableAbsent() {
        Duration t = Duration.ofSeconds(2);
        assertEquals("user", Waits.visible(page, locators, "LOC_user", t).getAttribute("id"));
        assertEquals("Deep", Waits.clickable(page, locators, "LOC_deep", t).innerText());
        Waits.absent(page, locators, "LOC_gone_plain", t);
        Waits.absent(page, locators, "LOC_no_frame", t);
    }

    @Test
    void tc000_waitsOnParameterizedLocators() {
        Duration t = Duration.ofSeconds(2);
        Map<String, String> beta = Map.of("row_name", "Beta");
        assertEquals("Beta", Waits.visible(page, locators, "LOC_row", beta, t).innerText());
        assertEquals("Beta", Waits.present(page, locators, "LOC_row", beta, t).innerText());
        assertEquals("Beta", Waits.hasText(page, locators, "LOC_row", beta, "Beta", t).innerText());
        // the expected text is literal: a regex metacharacter in it matches only itself
        assertThrows(TimeoutError.class,
                () -> Waits.hasText(page, locators, "LOC_row", beta, "Be.a", Duration.ofMillis(400)));
        assertEquals("user", Waits.clickable(page, locators, "LOC_input_css", Map.of("field", "user_name"), t)
                .getAttribute("id"));
        Waits.absent(page, locators, "LOC_row", Map.of("row_name", "Nobody"), t);
        assertEquals(List.of("Alpha"), locators.findAll(page, "LOC_row", Map.of("row_name", "Alpha")).stream()
                .map(Locator::innerText).toList());
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> Waits.visible(page, locators, "LOC_row", Map.of(), t));
        assertTrue(e.getMessage().contains("row_name"), e.getMessage());
    }

    @Test
    void tc000_presentSeesHiddenElements() {
        Duration t = Duration.ofSeconds(2);
        assertEquals("hidden_note", Waits.present(page, locators, "LOC_hidden", t).getAttribute("id"));
        Waits.absent(page, locators, "LOC_hidden", t);
        assertThrows(TimeoutError.class, () -> Waits.visible(page, locators, "LOC_hidden", Duration.ofMillis(600)));
    }

    @Test
    void tc000_waitTimeoutsHideValues() {
        Duration t = Duration.ofMillis(600);
        TimeoutError missing = assertThrows(TimeoutError.class,
                () -> Waits.visible(page, locators, "LOC_row", Map.of("row_name", "sample_missing"), t));
        assertTrue(missing.getMessage().contains("LOC_row"), missing.getMessage());
        assertFalse(missing.getMessage().contains("sample_missing"), missing.getMessage());
        TimeoutError text = assertThrows(TimeoutError.class,
                () -> Waits.hasText(page, locators, "LOC_row", Map.of("row_name", "Beta"), "sample_other", t));
        assertTrue(text.getMessage().contains("LOC_row"), text.getMessage());
        assertFalse(text.getMessage().contains("sample_other"), text.getMessage());
    }

    @Test
    void tc000_quotesInParameterValues() {
        assertEquals("O'Brien", locators.find(page, "LOC_row", Map.of("row_name", "O'Brien")).innerText());
        assertEquals("O'Brien", locators.find(page, "LOC_row_text", Map.of("row_name", "O'Brien")).innerText());
        assertEquals("user",
                locators.find(page, "LOC_input_css", Map.of("field", "user_name")).getAttribute("id"));
        assertEquals("quoted",
                locators.find(page, "LOC_input_css", Map.of("field", "it's \"here\"")).getAttribute("id"));
    }

    @Test
    void tc000_invalidSelectorHidesValue() {
        PlaywrightException e = assertThrows(PlaywrightException.class,
                () -> locators.find(page, "LOC_bad", Map.of("predicate", "text()='sample_secret' and (")));
        String msg = e.getMessage();
        assertTrue(msg.contains("LOC_bad") && msg.contains("strategy 1"), msg);
        assertFalse(msg.contains("sample_secret"), "the substituted value must not appear: " + msg);
        assertNull(e.getCause());
    }
}
