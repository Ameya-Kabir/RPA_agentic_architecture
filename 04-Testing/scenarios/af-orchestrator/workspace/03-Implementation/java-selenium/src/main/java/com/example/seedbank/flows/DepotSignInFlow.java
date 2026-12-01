package com.example.seedbank.flows;

import com.example.seedbank.config.AppConfig;
import com.example.seedbank.core.Result;
import com.example.seedbank.core.Retry;
import com.example.seedbank.model.RunData;
import com.example.seedbank.pages.DepotSignInPage;
import com.example.seedbank.pages.PageException;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** MOD_depot_sign_in: sign in to the depot console with the operator service account. */
public final class DepotSignInFlow {

    private static final Logger LOG = LoggerFactory.getLogger(DepotSignInFlow.class);
    private static final String MODULE = "MOD_depot_sign_in";
    private static final Duration BACKOFF = Duration.ofMillis(100);
    private static final Duration ARRIVALS_TIMEOUT = Duration.ofSeconds(30);   // S060 timeout_s

    private final AppConfig config;
    private final DepotSignInPage page;

    public DepotSignInFlow(AppConfig config, DepotSignInPage page) {
        this.config = config;
        this.page = page;
    }

    public Result run(RunData data) {
        LOG.info("{} start", MODULE);
        String step = "S010";
        try {
            page.open(config.get("depot_console_url"));                           // S010 navigate
            step = "S020";
            page.enterOperatorId(config.secret("depot_credentials.username"));   // S020 set_value (secret)
            step = "S030";
            page.enterPasskey(config.secret("depot_credentials.password"));      // S030 set_value (secret)
            step = "S040";
            Retry.times(3, BACKOFF, () -> {                                       // S040 click
                page.clickSignIn();
                return null;
            }, PageException.Stale.class, PageException.NotClickable.class);
            step = "S050";
            if (page.isSignInRejectedShown()) {                                   // S050 decision -> abort
                LOG.warn("{}.S050 the console refused the account", MODULE);
                return Result.failure(MODULE + ".S050: the console refused the account", null);
            }
            step = "S060";
            page.waitForArrivalsTab(ARRIVALS_TIMEOUT);                            // S060 wait visible
            LOG.info("{} done", MODULE);
            return Result.complete(MODULE + " done");
        } catch (PageException e) {
            LOG.warn("{}.{} stopped: {}", MODULE, step, e.getClass().getSimpleName());
            return Result.failure(MODULE + "." + step + ": " + e.getMessage(), e);
        }
    }
}
