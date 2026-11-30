package com.example.seedbank.flows;

import com.example.seedbank.config.AppConfig;
import com.example.seedbank.core.Result;
import com.example.seedbank.core.Retry;
import com.example.seedbank.model.RunData;
import com.example.seedbank.pages.ArrivalsSearchPage;
import com.example.seedbank.pages.PageException;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** MOD_arrivals_search: open Arrivals, choose the depot, search, and confirm each listed parcel. */
public final class ArrivalsSearchFlow {

    private static final Logger LOG = LoggerFactory.getLogger(ArrivalsSearchFlow.class);
    private static final String MODULE = "MOD_arrivals_search";
    private static final Duration BACKOFF = Duration.ofMillis(100);
    private static final Duration SEARCH_TIMEOUT = Duration.ofSeconds(30);   // S040 timeout_s

    private final AppConfig config;
    private final ArrivalsSearchPage page;
    private final ParcelCheckFlow parcelCheck;

    public ArrivalsSearchFlow(AppConfig config, ArrivalsSearchPage page, ParcelCheckFlow parcelCheck) {
        this.config = config;
        this.page = page;
        this.parcelCheck = parcelCheck;
    }

    public Result run(RunData data) {
        LOG.info("{} start", MODULE);
        String step = "S010";
        try {
            retry(page::clickArrivalsTab);                                        // S010 click
            step = "S020";
            page.chooseDepot(config.get("depot_code"));                           // S020 select_option
            step = "S030";
            retry(page::clickFindParcels);                                        // S030 click
            step = "S040";
            page.waitForSearchDone(SEARCH_TIMEOUT);                               // S040 wait absent
            step = "S050";
            if (page.isNoParcelsNoteShown()) {                                    // S050 decision -> end
                data.endRun();
                LOG.info("{}.S050 no arrivals for the depot", MODULE);
                return Result.diverted(MODULE + ".S050: no arrivals for the depot, nothing to do");
            }
            step = "S060";
            int rows = page.countParcelRows();                                    // S060 loop rows
            int max = Integer.parseInt(config.get("max_parcels_per_run"));
            if (rows > max) {
                LOG.warn("{}.S060 {} rows, more than the limit {}", MODULE, rows, max);
                return Result.diverted(MODULE + ".S060: " + rows + " rows, more than max_parcels_per_run " + max);
            }
            for (int row = 0; row < rows; row++) {
                Result r = parcelCheck.run(data, row);                            //   body MOD_parcel_check
                if (r.status() != Result.Status.COMPLETE) {
                    return r;
                }
            }
            LOG.info("{} done, {} rows", MODULE, rows);
            return Result.complete(MODULE + " done, " + rows + " parcels");
        } catch (PageException e) {
            LOG.warn("{}.{} stopped: {}", MODULE, step, e.getClass().getSimpleName());
            return Result.failure(MODULE + "." + step + ": " + e.getMessage(), e);
        }
    }

    private static void retry(Runnable click) {
        Retry.times(3, BACKOFF, () -> {
            click.run();
            return null;
        }, PageException.Stale.class, PageException.NotClickable.class);
    }
}
