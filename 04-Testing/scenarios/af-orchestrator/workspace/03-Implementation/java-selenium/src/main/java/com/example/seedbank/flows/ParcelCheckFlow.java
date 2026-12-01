package com.example.seedbank.flows;

import com.example.seedbank.core.Result;
import com.example.seedbank.core.Retry;
import com.example.seedbank.model.RunData;
import com.example.seedbank.pages.PageException;
import com.example.seedbank.pages.ParcelCheckPage;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** MOD_parcel_check: for one row of the arrivals list, open the parcel, read its grade, mark it received, go back. */
public final class ParcelCheckFlow {

    private static final Logger LOG = LoggerFactory.getLogger(ParcelCheckFlow.class);
    private static final String MODULE = "MOD_parcel_check";
    private static final Duration BACKOFF = Duration.ofMillis(100);
    private static final Duration WAIT = Duration.ofSeconds(30);   // S030, S060, S080 timeout_s

    private final ParcelCheckPage page;

    public ParcelCheckFlow(ParcelCheckPage page) {
        this.page = page;
    }

    public Result run(RunData data, int row) {
        LOG.info("{} start, row {}", MODULE, row);
        String step = "S010";
        try {
            String ref = page.readParcelRef(row);                                 // S010 get_value
            step = "S020";
            retry(() -> page.openParcel(ref));                                    // S020 click
            step = "S030";
            page.waitForGrade(WAIT);                                              // S030 wait visible
            step = "S040";
            String grade = page.readGrade();                                      // S040 get_value
            step = "S050";
            retry(page::clickMarkReceived);                                       // S050 click
            step = "S060";
            page.waitForReceived(WAIT);                                           // S060 wait text:Received
            data.addParcel(ref, grade);                                           // counted once it shows Received
            step = "S070";
            retry(page::clickBackToArrivals);                                     // S070 click
            step = "S080";
            page.waitForParcelRows(WAIT);                                         // S080 wait visible
            LOG.info("{} done, row {}", MODULE, row);
            return Result.complete(MODULE + " done");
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
