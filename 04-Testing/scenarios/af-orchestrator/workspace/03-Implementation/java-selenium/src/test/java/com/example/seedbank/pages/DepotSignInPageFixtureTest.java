package com.example.seedbank.pages;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import com.example.seedbank.core.DriverFactory;
import com.example.seedbank.core.Locators;
import com.example.seedbank.pages.selenium.SeleniumDepotSignInPage;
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

/** Layer B for MOD_depot_sign_in: the real page class and locators.json in headless Chrome against the fixture. */
class DepotSignInPageFixtureTest {

    private static final Duration T = Duration.ofSeconds(3);
    private static WebDriver driver;
    private static Locators locators;

    @BeforeAll
    static void startChrome() throws IOException {
        try (InputStream in = DepotSignInPageFixtureTest.class.getResourceAsStream("/locators.json")) {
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
    void tc002_signInFieldsAcceptInputAndTheArrivalsTabAppearsInTheNavigationFrame() throws Exception {
        URL fixture = DepotSignInPageFixtureTest.class.getResource("/fixtures/MOD_depot_sign_in.html");
        Assumptions.assumeTrue(fixture != null, "fixture MOD_depot_sign_in.html is missing");
        SeleniumDepotSignInPage page = new SeleniumDepotSignInPage(driver, locators, T);
        page.open(fixture.toURI().toString());
        page.enterOperatorId("sample_user");
        assertEquals("sample_user", locators.find(driver, "LOC_depot_user").getDomProperty("value"));
        page.enterPasskey("sample_pw");
        assertEquals("sample_pw", locators.find(driver, "LOC_depot_passkey").getDomProperty("value"));
        page.clickSignIn();
        assertFalse(page.isSignInRejectedShown());
        page.waitForArrivalsTab(T);
    }
}
