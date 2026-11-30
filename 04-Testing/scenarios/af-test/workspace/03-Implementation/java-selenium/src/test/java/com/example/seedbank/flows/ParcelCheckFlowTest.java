package com.example.seedbank.flows;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.seedbank.core.Result;
import com.example.seedbank.fakes.FakeParcelCheckPage;
import com.example.seedbank.fakes.PageStates;
import com.example.seedbank.model.RunData;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Layer A for MOD_parcel_check, one pass (row 0). */
class ParcelCheckFlowTest {

    private static final Map<String, String> HAPPY = Map.of(
            "LOC_parcel_ref_cell", "value:sample_parcel_ref", "LOC_parcel_link", "present",
            "LOC_germination_grade", "value:sample_grade_b", "LOC_mark_received", "present",
            "LOC_parcel_state_badge", "present", "LOC_back_to_arrivals", "present", "LOC_parcel_rows", "rows:3");

    private PageStates states;
    private RunData data;

    private Result run(Map<String, String> pageStates) {
        states = new PageStates(HAPPY, pageStates);
        data = new RunData();
        return new ParcelCheckFlow(new FakeParcelCheckPage(states)).run(data, 0);
    }

    @Test
    void tc006_redrawnMarkReceivedButtonIsPressedAgain() {
        Result r = run(Map.of("LOC_mark_received", "error:stale", "LOC_parcel_rows", "rows:1"));
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(2, states.touches("LOC_mark_received"));
        assertEquals(1, data.parcelsConfirmed());
    }

    @Test
    void tc008_expiredSessionOnAParcelFailsWithoutAccountOrParcelData() {
        Result r = run(Map.of("LOC_germination_grade", "error:session_expired"));
        assertEquals(Result.Status.FAILURE, r.status());
        assertTrue(r.message().contains("MOD_parcel_check"), r.message());
        assertFalse(r.message().contains("sample_parcel_ref") || r.message().contains("sample_grade_b")
                || r.message().contains("sample_user") || r.message().contains("sample_pw"), r.message());
    }

    @Test
    void tc009_parcelDetailGivesItsGradeAndAcceptsMarkReceived() {
        Result r = run(Map.of());
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(List.of("sample_grade_b"), data.germinationGrade());
        assertEquals(List.of("sample_parcel_ref"), data.parcelRef());
        assertEquals(1, states.touches("LOC_back_to_arrivals"));
    }

    @Test
    void tc011_parcelStateThatNeverShowsReceivedFailsTheRun() {
        Result r = run(Map.of("LOC_parcel_state_badge", "error:timeout"));
        assertEquals(Result.Status.FAILURE, r.status());
        assertTrue(r.message().contains("MOD_parcel_check.S060"), r.message());
        assertEquals(0, data.parcelsConfirmed());
    }
}
