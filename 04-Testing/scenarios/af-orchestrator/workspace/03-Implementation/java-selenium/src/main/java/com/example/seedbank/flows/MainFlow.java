package com.example.seedbank.flows;

import com.example.seedbank.core.Result;
import com.example.seedbank.model.RunData;
import java.util.List;
import java.util.function.Function;

/** Runs the modules in step-document flow order; stops at the first result that is not COMPLETE. */
public final class MainFlow {

    private final DepotSignInFlow signIn;
    private final ArrivalsSearchFlow arrivalsSearch;

    public MainFlow(DepotSignInFlow signIn, ArrivalsSearchFlow arrivalsSearch) {
        this.signIn = signIn;
        this.arrivalsSearch = arrivalsSearch;
    }

    public Result run(RunData data) {
        for (Function<RunData, Result> module : List.<Function<RunData, Result>>of(
                signIn::run, arrivalsSearch::run)) {
            Result r = module.apply(data);
            if (r.status() != Result.Status.COMPLETE) {
                return r;
            }
            if (data.ended()) {
                return r;
            }
        }
        return Result.complete("all modules done; " + data);
    }
}
