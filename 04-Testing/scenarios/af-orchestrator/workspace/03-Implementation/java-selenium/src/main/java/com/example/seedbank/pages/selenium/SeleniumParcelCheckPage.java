package com.example.seedbank.pages.selenium;

import com.example.seedbank.core.Locators;
import com.example.seedbank.core.Waits;
import com.example.seedbank.pages.ParcelCheckPage;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;

public final class SeleniumParcelCheckPage implements ParcelCheckPage {

    private static final String LOC_PARCEL_REF_CELL = "LOC_parcel_ref_cell";
    private static final String LOC_PARCEL_LINK = "LOC_parcel_link";
    private static final String LOC_GERMINATION_GRADE = "LOC_germination_grade";
    private static final String LOC_MARK_RECEIVED = "LOC_mark_received";
    private static final String LOC_PARCEL_STATE_BADGE = "LOC_parcel_state_badge";
    private static final String LOC_BACK_TO_ARRIVALS = "LOC_back_to_arrivals";
    private static final String LOC_PARCEL_ROWS = "LOC_parcel_rows";

    private final WebDriver driver;
    private final Locators locators;
    private final Duration timeout;

    public SeleniumParcelCheckPage(WebDriver driver, Locators locators, Duration timeout) {
        this.driver = driver;
        this.locators = locators;
        this.timeout = timeout;
    }

    @Override
    public String readParcelRef(int row) {
        return PageActions.on(LOC_PARCEL_REF_CELL, () -> {
            List<WebElement> cells = locators.findAll(driver, LOC_PARCEL_REF_CELL);
            return cells.get(row).getText().strip();
        });
    }

    @Override
    public void openParcel(String parcelRef) {
        PageActions.run(LOC_PARCEL_LINK, () ->
                Waits.clickable(driver, locators, LOC_PARCEL_LINK, Map.of("parcel_ref", parcelRef), timeout).click());
    }

    @Override
    public void waitForGrade(Duration t) {
        PageActions.run(LOC_GERMINATION_GRADE, () -> Waits.visible(driver, locators, LOC_GERMINATION_GRADE, t));
    }

    @Override
    public String readGrade() {
        return PageActions.on(LOC_GERMINATION_GRADE, () ->
                Waits.visible(driver, locators, LOC_GERMINATION_GRADE, timeout).getText().strip());
    }

    @Override
    public void clickMarkReceived() {
        PageActions.run(LOC_MARK_RECEIVED, () -> Waits.clickable(driver, locators, LOC_MARK_RECEIVED, timeout).click());
    }

    @Override
    public void waitForReceived(Duration t) {
        PageActions.run(LOC_PARCEL_STATE_BADGE, () ->
                Waits.hasText(driver, locators, LOC_PARCEL_STATE_BADGE, Map.of(), "Received", t));
    }

    @Override
    public void clickBackToArrivals() {
        PageActions.run(LOC_BACK_TO_ARRIVALS, () ->
                Waits.clickable(driver, locators, LOC_BACK_TO_ARRIVALS, timeout).click());
    }

    @Override
    public void waitForParcelRows(Duration t) {
        PageActions.run(LOC_PARCEL_ROWS, () -> Waits.visible(driver, locators, LOC_PARCEL_ROWS, t));
    }
}
