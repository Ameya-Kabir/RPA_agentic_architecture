package com.example.seedbank.fakes;

import com.example.seedbank.pages.DepotSignInPage;
import java.time.Duration;

public final class FakeDepotSignInPage implements DepotSignInPage {

    private final PageStates states;

    public FakeDepotSignInPage(PageStates states) {
        this.states = states;
    }

    @Override
    public void open(String url) {
        // navigation has no locator
    }

    @Override
    public void enterOperatorId(String operatorId) {
        states.awaitPresent("LOC_depot_user");
    }

    @Override
    public void enterPasskey(String passkey) {
        states.awaitPresent("LOC_depot_passkey");
    }

    @Override
    public void clickSignIn() {
        states.awaitPresent("LOC_sign_in_button");
    }

    @Override
    public boolean isSignInRejectedShown() {
        return states.isPresent("LOC_sign_in_rejected");
    }

    @Override
    public void waitForArrivalsTab(Duration timeout) {
        states.awaitPresent("LOC_arrivals_tab");
    }
}
