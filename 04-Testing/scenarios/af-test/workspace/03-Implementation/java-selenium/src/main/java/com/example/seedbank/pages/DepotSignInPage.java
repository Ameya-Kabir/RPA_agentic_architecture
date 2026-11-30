package com.example.seedbank.pages;

import java.time.Duration;

/** MOD_depot_sign_in: the console sign-in screen. */
public interface DepotSignInPage {

    void open(String url);                       // S010 navigate

    void enterOperatorId(String operatorId);     // S020 set_value LOC_depot_user

    void enterPasskey(String passkey);           // S030 set_value LOC_depot_passkey

    void clickSignIn();                          // S040 click LOC_sign_in_button

    boolean isSignInRejectedShown();             // S050 decision present:LOC_sign_in_rejected

    void waitForArrivalsTab(Duration timeout);   // S060 wait visible LOC_arrivals_tab
}
