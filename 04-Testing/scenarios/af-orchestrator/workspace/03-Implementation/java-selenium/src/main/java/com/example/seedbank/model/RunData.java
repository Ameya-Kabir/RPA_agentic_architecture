package com.example.seedbank.model;

import java.util.ArrayList;
import java.util.List;

/** Outputs of one run. Never holds a secret; toString gives counts only. */
public final class RunData {

    private int parcelsConfirmed;
    private final List<String> germinationGrade = new ArrayList<>();
    private final List<String> parcelRef = new ArrayList<>();
    private boolean ended;

    /** One parcel confirmed: its reference and grade are kept in list order. */
    public void addParcel(String ref, String grade) {
        parcelRef.add(ref);
        germinationGrade.add(grade);
        parcelsConfirmed++;
    }

    public int parcelsConfirmed() {
        return parcelsConfirmed;
    }

    public List<String> germinationGrade() {
        return List.copyOf(germinationGrade);
    }

    public List<String> parcelRef() {
        return List.copyOf(parcelRef);
    }

    /** The run ended on a goto end branch: MainFlow stops after the current module. */
    public void endRun() {
        ended = true;
    }

    public boolean ended() {
        return ended;
    }

    @Override
    public String toString() {
        return "RunData[parcels=" + parcelsConfirmed + ", grades=" + germinationGrade.size() + "]";
    }
}
