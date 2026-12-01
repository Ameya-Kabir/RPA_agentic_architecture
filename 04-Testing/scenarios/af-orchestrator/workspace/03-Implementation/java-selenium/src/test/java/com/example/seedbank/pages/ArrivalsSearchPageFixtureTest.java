package com.example.seedbank.pages;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import com.example.seedbank.core.DriverFactory;
import com.example.seedbank.core.Locators;
import com.example.seedbank.pages.selenium.SeleniumArrivalsSearchPage;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.time.Duration;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.openqa.selenium.SessionNotCreatedException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.remote.NoSuchDriverException;

/** Layer B for MOD_arrivals_search: select in frame twWork, banner wait, row count. */
class ArrivalsSearchPageFixtureTest {

    private static final Duration T = Duration.ofSeconds(5);
    private static WebDriver driver;
    private static Locators locators;

    @BeforeAll
    static void startChrome() throws IOException {
        try (InputStream in = ArrivalsSearchPageFixtureTest.class.getResourceAsStream("/locators.json")) {
            locators = Locators.load(in).withStrategyWait(Duration.ofMillis(500));
        }
        try {
            driver = DriverFactory.chrome(true, null);
        } catch (SessionNotCreatedException | NoSuchDriverException e) {
            Assumptions.abort("headless Chrome could not start: " + e.getClass().getSimpleName());
        }
    }

    @AfterAll
    static void stopChrome() {
        if (driver != null) {
            driver.quit();
        }
    }

    @Test
    void tc010_depotIsChosenAndTheSearchListsTheArrivals() throws Exception {
        URL fixture = ArrivalsSearchPageFixtureTest.class.getResource("/fixtures/MOD_arrivals_search.html");
        Assumptions.assumeTrue(fixture != null, "fixture MOD_arrivals_search.html is missing");
        driver.get(fixture.toURI().toString());
        SeleniumArrivalsSearchPage page = new SeleniumArrivalsSearchPage(driver, locators, T);
        page.clickArrivalsTab();
        page.chooseDepot("sample_depot");
        page.clickFindParcels();
        page.waitForSearchDone(T);
        assertFalse(page.isNoParcelsNoteShown());
        assertEquals(3, page.countParcelRows());
    }
}
