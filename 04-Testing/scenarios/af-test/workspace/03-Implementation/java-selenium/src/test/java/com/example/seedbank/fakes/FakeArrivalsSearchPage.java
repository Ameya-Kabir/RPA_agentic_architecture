package com.example.seedbank.fakes;

import com.example.seedbank.pages.ArrivalsSearchPage;
import java.time.Duration;

public final class FakeArrivalsSearchPage implements ArrivalsSearchPage {

    private final PageStates states;

    public FakeArrivalsSearchPage(PageStates states) {
        this.states = states;
    }

    @Override
    public void clickArrivalsTab() {
        states.awaitPresent("LOC_arrivals_tab");
    }

    @Override
    public void chooseDepot(String depotName) {
        states.awaitPresent("LOC_depot_picker");
    }

    @Override
    public void clickFindParcels() {
        states.awaitPresent("LOC_find_parcels");
    }

    @Override
    public void waitForSearchDone(Duration timeout) {
        states.awaitAbsent("LOC_loading_banner");
    }

    @Override
    public boolean isNoParcelsNoteShown() {
        return states.isPresent("LOC_no_parcels_note");
    }

    @Override
    public int countParcelRows() {
        return states.rows("LOC_parcel_rows");
    }
}
