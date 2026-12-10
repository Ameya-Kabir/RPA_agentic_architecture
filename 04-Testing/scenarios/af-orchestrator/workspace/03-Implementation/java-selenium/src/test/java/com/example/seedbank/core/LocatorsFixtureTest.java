package com.example.seedbank.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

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
import org.openqa.selenium.InvalidSelectorException;
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.SessionNotCreatedException;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.remote.NoSuchDriverException;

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
              "LOC_hidden": {"frames": [], "strategies": [{"by": "id", "value": "hidden_note"}]}
            }
            """;

    private static WebDriver driver;
    private static Locators locators;

    @BeforeAll
    static void startChrome() {
        locators = Locators.load(new ByteArrayInputStream(LOCATORS.getBytes(StandardCharsets.UTF_8)))
                .withStrategyWait(Duration.ofMillis(500));
        try {
            driver = DriverFactory.chrome(true, null);
        } catch (SessionNotCreatedException | NoSuchDriverException e) {
            // no usable Chrome or chromedriver here: Layer B is skipped, never passed; any other error fails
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
        URL page = LocatorsFixtureTest.class.getResource("/fixtures/template-fixture.html");
        driver.switchTo().defaultContent();
        driver.get(page.toURI().toString());
    }

    @Test
    void tc000_firstStrategyWrongSecondMatches() {
        WebElement user = locators.find(driver, "LOC_user");
        assertEquals("user", user.getDomAttribute("id"));
    }

    @Test
    void tc000_findsInsideNestedIframe() {
        WebElement deep = locators.find(driver, "LOC_deep");
        assertEquals("Deep", deep.getText());
        // the next lookup starts again from the top document
        assertEquals("user", locators.find(driver, "LOC_user").getDomAttribute("id"));
    }

    @Test
    void tc000_errorNamesAllStrategies() {
        NoSuchElementException e = assertThrows(NoSuchElementException.class,
                () -> locators.find(driver, "LOC_gone", Map.of("field", "sample_field")));
        String msg = e.getMessage();
        assertTrue(msg.contains("LOC_gone"), msg);
        assertTrue(msg.contains("id=gone"), msg);
        assertTrue(msg.contains("xpath=//form[@name='loginForm']//input[@name='${field}']"), msg);
        assertFalse(msg.contains("sample_field"), "the substituted value must not appear: " + msg);
    }

    @Test
    void tc000_parameterizedStrategy() {
        assertEquals("Beta", locators.find(driver, "LOC_row", Map.of("row_name", "Beta")).getText());
        assertEquals("Alpha", locators.find(driver, "LOC_row_text", Map.of("row_name", "Alpha")).getText());
    }

    @Test
    void tc000_missingParamNamed() {
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> locators.find(driver, "LOC_row", Map.of("other", "x")));
        assertTrue(e.getMessage().contains("row_name"), e.getMessage());
        assertTrue(e.getMessage().contains("LOC_row"), e.getMessage());
    }

    @Test
    void tc000_findAllUsesFirstStrategyWithMatches() {
        List<WebElement> cells = locators.findAll(driver, "LOC_cells");
        assertEquals(List.of("Alpha", "Beta", "O'Brien"), cells.stream().map(WebElement::getText).toList());
    }

    @Test
    void tc000_waitsSeeVisibleClickableAbsent() {
        Duration t = Duration.ofSeconds(2);
        assertEquals("user", Waits.visible(driver, locators, "LOC_user", t).getDomAttribute("id"));
        assertEquals("Deep", Waits.clickable(driver, locators, "LOC_deep", t).getText());
        Waits.absent(driver, locators, "LOC_gone_plain", t);
    }

    @Test
    void tc000_waitsOnParameterizedLocators() {
        Duration t = Duration.ofSeconds(2);
        Map<String, String> beta = Map.of("row_name", "Beta");
        assertEquals("Beta", Waits.visible(driver, locators, "LOC_row", beta, t).getText());
        assertEquals("Beta", Waits.present(driver, locators, "LOC_row", beta, t).getText());
        assertEquals("Beta", Waits.hasText(driver, locators, "LOC_row", beta, "Beta", t).getText());
        assertEquals("user", Waits.clickable(driver, locators, "LOC_input_css", Map.of("field", "user_name"), t)
                .getDomAttribute("id"));
        Waits.absent(driver, locators, "LOC_row", Map.of("row_name", "Nobody"), t);
        assertEquals(List.of("Alpha"), locators.findAll(driver, "LOC_row", Map.of("row_name", "Alpha")).stream()
                .map(WebElement::getText).toList());
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> Waits.visible(driver, locators, "LOC_row", Map.of(), t));
        assertTrue(e.getMessage().contains("row_name"), e.getMessage());
    }

    @Test
    void tc000_presentSeesHiddenElements() {
        Duration t = Duration.ofSeconds(2);
        assertEquals("hidden_note", Waits.present(driver, locators, "LOC_hidden", t).getDomAttribute("id"));
        Waits.absent(driver, locators, "LOC_hidden", t);
        assertThrows(TimeoutException.class, () -> Waits.visible(driver, locators, "LOC_hidden", Duration.ofMillis(600)));
    }

    @Test
    void tc000_waitTimeoutsHideValues() {
        Duration t = Duration.ofMillis(600);
        TimeoutException missing = assertThrows(TimeoutException.class,
                () -> Waits.visible(driver, locators, "LOC_row", Map.of("row_name", "sample_missing"), t));
        assertTrue(missing.getMessage().contains("LOC_row"), missing.getMessage());
        assertFalse(missing.getMessage().contains("sample_missing"), missing.getMessage());
        TimeoutException text = assertThrows(TimeoutException.class,
                () -> Waits.hasText(driver, locators, "LOC_row", Map.of("row_name", "Beta"), "sample_other", t));
        assertTrue(text.getMessage().contains("LOC_row"), text.getMessage());
        assertFalse(text.getMessage().contains("sample_other"), text.getMessage());
    }

    @Test
    void tc000_quotesInParameterValues() {
        assertEquals("O'Brien", locators.find(driver, "LOC_row", Map.of("row_name", "O'Brien")).getText());
        assertEquals("O'Brien", locators.find(driver, "LOC_row_text", Map.of("row_name", "O'Brien")).getText());
        assertEquals("user",
                locators.find(driver, "LOC_input_css", Map.of("field", "user_name")).getDomAttribute("id"));
        assertEquals("quoted",
                locators.find(driver, "LOC_input_css", Map.of("field", "it's \"here\"")).getDomAttribute("id"));
    }

    @Test
    void tc000_invalidSelectorHidesValue() {
        InvalidSelectorException e = assertThrows(InvalidSelectorException.class,
                () -> locators.find(driver, "LOC_bad", Map.of("predicate", "text()='sample_secret' and (")));
        String msg = e.getMessage();
        assertTrue(msg.contains("LOC_bad") && msg.contains("strategy 1"), msg);
        assertFalse(msg.contains("sample_secret"), "the substituted value must not appear: " + msg);
        assertNull(e.getCause());
    }
}
