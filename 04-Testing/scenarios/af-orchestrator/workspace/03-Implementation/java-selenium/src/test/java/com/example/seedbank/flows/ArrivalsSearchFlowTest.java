package com.example.seedbank.flows;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.seedbank.config.AppConfig;
import com.example.seedbank.config.TestConfig;
import com.example.seedbank.core.Result;
import com.example.seedbank.fakes.FakeArrivalsSearchPage;
import com.example.seedbank.fakes.FakeParcelCheckPage;
import com.example.seedbank.fakes.PageStates;
import com.example.seedbank.model.RunData;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Layer A for MOD_arrivals_search (with the MOD_parcel_check loop body over a fake page). */
class ArrivalsSearchFlowTest {

    private static final Map<String, String> HAPPY = Map.ofEntries(
            Map.entry("LOC_arrivals_tab", "present"), Map.entry("LOC_depot_picker", "present"),
            Map.entry("LOC_find_parcels", "present"), Map.entry("LOC_loading_banner", "absent"),
            Map.entry("LOC_no_parcels_note", "absent"), Map.entry("LOC_parcel_rows", "rows:3"),
            Map.entry("LOC_parcel_ref_cell", "value:sample_parcel_ref"), Map.entry("LOC_parcel_link", "present"),
            Map.entry("LOC_germination_grade", "value:sample_grade_b"), Map.entry("LOC_mark_received", "present"),
            Map.entry("LOC_parcel_state_badge", "present"), Map.entry("LOC_back_to_arrivals", "present"));

    private PageStates states;
    private RunData data;

    private Result run(int maxParcels, Map<String, String> pageStates) {
        AppConfig config = TestConfig.of(
                Map.of("depot_code", "sample_depot", "max_parcels_per_run", String.valueOf(maxParcels)), Map.of());
        states = new PageStates(HAPPY, new HashMap<>(pageStates));
        data = new RunData();
        ParcelCheckFlow parcelCheck = new ParcelCheckFlow(new FakeParcelCheckPage(states));
        return new ArrivalsSearchFlow(config, new FakeArrivalsSearchPage(states), parcelCheck).run(data);
    }

    @Test
    void tc004_noParcelsForTheDepotDivertsTheRunWithNoneConfirmed() {
        Result r = run(40, Map.of("LOC_no_parcels_note", "present", "LOC_parcel_rows", "rows:0"));
        assertEquals(Result.Status.DIVERTED, r.status());
        assertEquals(2, r.exitCode());
        assertEquals(0, data.parcelsConfirmed());
        assertEquals(0, states.touches("LOC_parcel_link"));
        assertTrue(data.ended());
    }

    @Test
    void tc005_moreParcelsThanTheLimitDivertsBeforeTouchingAny() {
        Result r = run(3, Map.of("LOC_parcel_rows", "rows:4", "LOC_no_parcels_note", "absent"));
        assertEquals(Result.Status.DIVERTED, r.status());
        assertEquals(2, r.exitCode());
        assertTrue(r.message().contains("MOD_arrivals_search"), r.message());
        assertEquals(0, states.touches("LOC_parcel_link"));
        assertEquals(0, data.parcelsConfirmed());
    }

    @Test
    void tc007_loadingBannerThatNeverClearsFailsTheRun() {
        Result r = run(40, Map.of("LOC_loading_banner", "error:timeout"));
        assertEquals(Result.Status.FAILURE, r.status());
        assertTrue(r.message().contains("MOD_arrivals_search"), r.message());
        assertEquals(0, states.touches("LOC_parcel_link"));
    }
}
