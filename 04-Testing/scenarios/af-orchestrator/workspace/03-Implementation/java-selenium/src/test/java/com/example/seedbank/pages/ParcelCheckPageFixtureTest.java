package com.example.seedbank.pages;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.example.seedbank.core.DriverFactory;
import com.example.seedbank.core.Locators;
import com.example.seedbank.pages.selenium.SeleniumParcelCheckPage;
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

/** Layer B for MOD_parcel_check: nested frames twWork > twDetail, parameterized row link, wait for text. */
class ParcelCheckPageFixtureTest {

    private static final Duration T = Duration.ofSeconds(5);
    private static WebDriver driver;
    private static Locators locators;

    @BeforeAll
    static void startChrome() throws IOException {
        try (InputStream in = ParcelCheckPageFixtureTest.class.getResourceAsStream("/locators.json")) {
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
    void tc009_parcelDetailInTheNestedPaneGivesItsGradeAndAcceptsMarkReceived() throws Exception {
        URL fixture = ParcelCheckPageFixtureTest.class.getResource("/fixtures/MOD_parcel_check.html");
        Assumptions.assumeTrue(fixture != null, "fixture MOD_parcel_check.html is missing");
        driver.get(fixture.toURI().toString());
        SeleniumParcelCheckPage page = new SeleniumParcelCheckPage(driver, locators, T);
        assertEquals("sample_parcel_ref", page.readParcelRef(0));
        page.openParcel("sample_parcel_ref");
        page.waitForGrade(T);
        assertEquals("sample_grade_b", page.readGrade());
        page.clickMarkReceived();
        page.waitForReceived(T);
        page.clickBackToArrivals();
        page.waitForParcelRows(T);
    }
}
