package com.example.seedbank.pages.selenium;

import com.example.seedbank.core.Locators;
import com.example.seedbank.core.Waits;
import com.example.seedbank.pages.ArrivalsSearchPage;
import java.time.Duration;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.support.ui.Select;

public final class SeleniumArrivalsSearchPage implements ArrivalsSearchPage {

    private static final String LOC_ARRIVALS_TAB = "LOC_arrivals_tab";
    private static final String LOC_DEPOT_PICKER = "LOC_depot_picker";
    private static final String LOC_FIND_PARCELS = "LOC_find_parcels";
    private static final String LOC_LOADING_BANNER = "LOC_loading_banner";
    private static final String LOC_NO_PARCELS_NOTE = "LOC_no_parcels_note";
    private static final String LOC_PARCEL_ROWS = "LOC_parcel_rows";
    private static final Duration PROBE = Duration.ofSeconds(1);

    private final WebDriver driver;
    private final Locators locators;
    private final Duration timeout;

    public SeleniumArrivalsSearchPage(WebDriver driver, Locators locators, Duration timeout) {
        this.driver = driver;
        this.locators = locators;
        this.timeout = timeout;
    }

    @Override
    public void clickArrivalsTab() {
        PageActions.run(LOC_ARRIVALS_TAB, () -> Waits.clickable(driver, locators, LOC_ARRIVALS_TAB, timeout).click());
    }

    @Override
    public void chooseDepot(String depotName) {
        PageActions.run(LOC_DEPOT_PICKER, () ->
                new Select(Waits.visible(driver, locators, LOC_DEPOT_PICKER, timeout)).selectByVisibleText(depotName));
    }

    @Override
    public void clickFindParcels() {
        PageActions.run(LOC_FIND_PARCELS, () -> Waits.clickable(driver, locators, LOC_FIND_PARCELS, timeout).click());
    }

    @Override
    public void waitForSearchDone(Duration t) {
        PageActions.run(LOC_LOADING_BANNER, () -> Waits.absent(driver, locators, LOC_LOADING_BANNER, t));
    }

    @Override
    public boolean isNoParcelsNoteShown() {
        return PageActions.on(LOC_NO_PARCELS_NOTE, () -> {
            try {
                Waits.present(driver, locators, LOC_NO_PARCELS_NOTE, PROBE);
                return true;
            } catch (TimeoutException e) {
                return false;
            }
        });
    }

    @Override
    public int countParcelRows() {
        return PageActions.on(LOC_PARCEL_ROWS, () -> locators.findAll(driver, LOC_PARCEL_ROWS).size());
    }
}
