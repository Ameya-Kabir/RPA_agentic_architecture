package com.example.seedbank.pages;

import java.time.Duration;

/** MOD_parcel_check: one parcel of the arrivals list and its detail pane. */
public interface ParcelCheckPage {

    String readParcelRef(int row);               // S010 get_value LOC_parcel_ref_cell

    void openParcel(String parcelRef);           // S020 click LOC_parcel_link

    void waitForGrade(Duration timeout);         // S030 wait visible LOC_germination_grade

    String readGrade();                          // S040 get_value LOC_germination_grade

    void clickMarkReceived();                    // S050 click LOC_mark_received

    void waitForReceived(Duration timeout);      // S060 wait text:Received LOC_parcel_state_badge

    void clickBackToArrivals();                  // S070 click LOC_back_to_arrivals

    void waitForParcelRows(Duration timeout);    // S080 wait visible LOC_parcel_rows
}
