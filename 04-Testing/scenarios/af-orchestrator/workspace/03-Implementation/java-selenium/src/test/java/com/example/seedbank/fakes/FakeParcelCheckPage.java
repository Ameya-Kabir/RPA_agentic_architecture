package com.example.seedbank.fakes;

import com.example.seedbank.pages.ParcelCheckPage;
import java.time.Duration;

public final class FakeParcelCheckPage implements ParcelCheckPage {

    private final PageStates states;

    public FakeParcelCheckPage(PageStates states) {
        this.states = states;
    }

    @Override
    public String readParcelRef(int row) {
        return states.value("LOC_parcel_ref_cell");
    }

    @Override
    public void openParcel(String parcelRef) {
        states.awaitPresent("LOC_parcel_link");
    }

    @Override
    public void waitForGrade(Duration timeout) {
        states.awaitPresent("LOC_germination_grade");
    }

    @Override
    public String readGrade() {
        return states.value("LOC_germination_grade");
    }

    @Override
    public void clickMarkReceived() {
        states.awaitPresent("LOC_mark_received");
    }

    @Override
    public void waitForReceived(Duration timeout) {
        states.awaitPresent("LOC_parcel_state_badge");
    }

    @Override
    public void clickBackToArrivals() {
        states.awaitPresent("LOC_back_to_arrivals");
    }

    @Override
    public void waitForParcelRows(Duration timeout) {
        states.awaitPresent("LOC_parcel_rows");
    }
}
