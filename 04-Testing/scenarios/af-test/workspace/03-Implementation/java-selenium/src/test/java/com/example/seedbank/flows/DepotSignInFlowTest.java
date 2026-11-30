package com.example.seedbank.flows;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import com.example.seedbank.config.AppConfig;
import com.example.seedbank.config.TestConfig;
import com.example.seedbank.core.Result;
import com.example.seedbank.fakes.FakeDepotSignInPage;
import com.example.seedbank.fakes.PageStates;
import com.example.seedbank.model.RunData;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Layer A for MOD_depot_sign_in. */
class DepotSignInFlowTest {

    private static final Map<String, String> HAPPY = Map.of(
            "LOC_depot_user", "present", "LOC_depot_passkey", "present", "LOC_sign_in_button", "present",
            "LOC_sign_in_rejected", "absent", "LOC_arrivals_tab", "present");
    private static final AppConfig CONFIG = TestConfig.of(
            Map.of("depot_console_url", "http://localhost/fixture/tidewell/console.html",
                    "depot_code", "sample_depot", "max_parcels_per_run", "40"),
            Map.of("depot_credentials.username", "sample_user", "depot_credentials.password", "sample_pw"));

    private PageStates states;
    private RunData data;

    private Result run(Map<String, String> pageStates) {
        states = new PageStates(HAPPY, pageStates);
        data = new RunData();
        return new DepotSignInFlow(CONFIG, new FakeDepotSignInPage(states)).run(data);
    }

    @Test
    void tc002_signInWithOperatorAccountOpensNavigationPane() {
        Result r = run(Map.of("LOC_sign_in_rejected", "absent", "LOC_arrivals_tab", "present"));
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(0, r.exitCode());
    }

    @Test
    void tc003_rejectedSignInStopsBeforeAnyParcelIsTouched() {
        Result r = run(Map.of("LOC_sign_in_rejected", "present"));
        assertEquals(Result.Status.FAILURE, r.status());
        assertEquals(1, r.exitCode());
        assertFalse(r.message().isBlank());
        assertEquals(true, r.message().contains("MOD_depot_sign_in"), r.message());
        assertEquals(0, data.parcelsConfirmed());
        assertFalse(r.message().contains("sample_user") || r.message().contains("sample_pw"), r.message());
    }

    @Test
    void tc012_coveredSignInButtonIsPressedAgain() {
        Result r = run(Map.of("LOC_sign_in_button", "error:not_clickable"));
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(2, states.touches("LOC_sign_in_button"));
    }
}
