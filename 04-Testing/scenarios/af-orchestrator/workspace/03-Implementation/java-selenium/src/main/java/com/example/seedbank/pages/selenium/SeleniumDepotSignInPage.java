package com.example.seedbank.pages.selenium;

import com.example.seedbank.core.Locators;
import com.example.seedbank.core.Waits;
import com.example.seedbank.pages.DepotSignInPage;
import java.time.Duration;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;

public final class SeleniumDepotSignInPage implements DepotSignInPage {

    private static final String LOC_DEPOT_USER = "LOC_depot_user";
    private static final String LOC_DEPOT_PASSKEY = "LOC_depot_passkey";
    private static final String LOC_SIGN_IN_BUTTON = "LOC_sign_in_button";
    private static final String LOC_SIGN_IN_REJECTED = "LOC_sign_in_rejected";
    private static final String LOC_ARRIVALS_TAB = "LOC_arrivals_tab";
    private static final Duration PROBE = Duration.ofSeconds(1);

    private final WebDriver driver;
    private final Locators locators;
    private final Duration timeout;

    public SeleniumDepotSignInPage(WebDriver driver, Locators locators, Duration timeout) {
        this.driver = driver;
        this.locators = locators;
        this.timeout = timeout;
    }

    @Override
    public void open(String url) {
        PageActions.run("navigate", () -> driver.get(url));
    }

    @Override
    public void enterOperatorId(String operatorId) {
        PageActions.run(LOC_DEPOT_USER, () -> type(LOC_DEPOT_USER, operatorId));
    }

    @Override
    public void enterPasskey(String passkey) {
        PageActions.run(LOC_DEPOT_PASSKEY, () -> type(LOC_DEPOT_PASSKEY, passkey));
    }

    @Override
    public void clickSignIn() {
        PageActions.run(LOC_SIGN_IN_BUTTON,
                () -> Waits.clickable(driver, locators, LOC_SIGN_IN_BUTTON, timeout).click());
    }

    @Override
    public boolean isSignInRejectedShown() {
        return PageActions.on(LOC_SIGN_IN_REJECTED, () -> {
            try {
                Waits.present(driver, locators, LOC_SIGN_IN_REJECTED, PROBE);
                return true;
            } catch (TimeoutException e) {
                return false;
            }
        });
    }

    @Override
    public void waitForArrivalsTab(Duration t) {
        PageActions.run(LOC_ARRIVALS_TAB, () -> Waits.visible(driver, locators, LOC_ARRIVALS_TAB, t));
    }

    private void type(String id, String value) {
        WebElement field = Waits.visible(driver, locators, id, timeout);
        field.clear();
        field.sendKeys(value);
    }
}
