package com.example.seedbank.pages;

import java.time.Duration;

/** MOD_arrivals_search: the Arrivals search screen (navigation pane and work pane). */
public interface ArrivalsSearchPage {

    void clickArrivalsTab();                     // S010 click LOC_arrivals_tab

    void chooseDepot(String depotName);          // S020 select_option LOC_depot_picker

    void clickFindParcels();                     // S030 click LOC_find_parcels

    void waitForSearchDone(Duration timeout);    // S040 wait absent LOC_loading_banner

    boolean isNoParcelsNoteShown();              // S050 decision present:LOC_no_parcels_note

    int countParcelRows();                       // S060 loop rows:LOC_parcel_rows
}
