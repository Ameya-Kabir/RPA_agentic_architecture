package __BASE_PACKAGE__.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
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
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;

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
              "LOC_cells": {"frames": [], "strategies": [
                {"by": "css", "value": "#nothing td"},
                {"by": "css", "value": "#rows td"}]}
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
        } catch (RuntimeException e) {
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
        assertEquals(List.of("Alpha", "Beta"), cells.stream().map(WebElement::getText).toList());
    }

    @Test
    void tc000_waitsSeeVisibleClickableAbsent() {
        Duration t = Duration.ofSeconds(2);
        assertEquals("user", Waits.visible(driver, locators, "LOC_user", t).getDomAttribute("id"));
        assertEquals("Deep", Waits.clickable(driver, locators, "LOC_deep", t).getText());
        Waits.absent(driver, locators, "LOC_gone_plain", t);
    }
}
