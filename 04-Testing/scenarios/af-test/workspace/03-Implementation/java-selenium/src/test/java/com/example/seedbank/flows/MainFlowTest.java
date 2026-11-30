package com.example.seedbank.flows;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.example.seedbank.config.AppConfig;
import com.example.seedbank.config.TestConfig;
import com.example.seedbank.core.Result;
import com.example.seedbank.fakes.FakeArrivalsSearchPage;
import com.example.seedbank.fakes.FakeDepotSignInPage;
import com.example.seedbank.fakes.FakeParcelCheckPage;
import com.example.seedbank.fakes.PageStates;
import com.example.seedbank.model.RunData;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Layer A end to end: MainFlow over the three fake pages. */
class MainFlowTest {

    private static final Map<String, String> HAPPY = Map.ofEntries(
            Map.entry("LOC_depot_user", "present"), Map.entry("LOC_depot_passkey", "present"),
            Map.entry("LOC_sign_in_button", "present"), Map.entry("LOC_sign_in_rejected", "absent"),
            Map.entry("LOC_arrivals_tab", "present"), Map.entry("LOC_depot_picker", "present"),
            Map.entry("LOC_find_parcels", "present"), Map.entry("LOC_loading_banner", "absent"),
            Map.entry("LOC_no_parcels_note", "absent"), Map.entry("LOC_parcel_rows", "rows:3"),
            Map.entry("LOC_parcel_ref_cell", "value:sample_parcel_ref"), Map.entry("LOC_parcel_link", "present"),
            Map.entry("LOC_germination_grade", "value:sample_grade_b"), Map.entry("LOC_mark_received", "present"),
            Map.entry("LOC_parcel_state_badge", "present"), Map.entry("LOC_back_to_arrivals", "present"));

    @Test
    void tc001_normalAfternoonConfirmsEveryListedParcelAndReportsTheCount() {
        AppConfig config = TestConfig.of(
                Map.of("depot_console_url", "http://localhost/fixture/tidewell/console.html",
                        "depot_code", "sample_depot", "max_parcels_per_run", "40"),
                Map.of("depot_credentials.username", "sample_user", "depot_credentials.password", "sample_pw"));
        PageStates states = new PageStates(HAPPY, new HashMap<>(Map.of("LOC_parcel_rows", "rows:3",
                "LOC_no_parcels_note", "absent", "LOC_parcel_ref_cell", "value:sample_parcel_ref",
                "LOC_germination_grade", "value:sample_grade_b")));
        MainFlow main = new MainFlow(
                new DepotSignInFlow(config, new FakeDepotSignInPage(states)),
                new ArrivalsSearchFlow(config, new FakeArrivalsSearchPage(states),
                        new ParcelCheckFlow(new FakeParcelCheckPage(states))));
        RunData data = new RunData();
        Result r = main.run(data);
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(0, r.exitCode());
        assertEquals(3, data.parcelsConfirmed());
        assertEquals(3, data.germinationGrade().size());
    }
}
