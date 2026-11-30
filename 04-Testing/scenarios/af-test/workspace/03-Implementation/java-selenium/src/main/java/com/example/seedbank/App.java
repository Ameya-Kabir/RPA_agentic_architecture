package com.example.seedbank;

import com.example.seedbank.config.AppConfig;
import com.example.seedbank.core.DriverFactory;
import com.example.seedbank.core.Locators;
import com.example.seedbank.core.Result;
import com.example.seedbank.flows.ArrivalsSearchFlow;
import com.example.seedbank.flows.DepotSignInFlow;
import com.example.seedbank.flows.MainFlow;
import com.example.seedbank.flows.ParcelCheckFlow;
import com.example.seedbank.model.RunData;
import com.example.seedbank.pages.selenium.SeleniumArrivalsSearchPage;
import com.example.seedbank.pages.selenium.SeleniumDepotSignInPage;
import com.example.seedbank.pages.selenium.SeleniumParcelCheckPage;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.file.Path;
import java.time.Duration;
import org.openqa.selenium.WebDriver;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** CLI entry: {@code --config <file>}. Exit codes: 0 Complete, 2 Diverted, 1 Failure. */
public final class App {

    private static final Logger LOG = LoggerFactory.getLogger(App.class);

    private App() {
    }

    public static void main(String[] args) {
        System.exit(run(args).exitCode());
    }

    static Result run(String[] args) {
        Result result;
        if (args.length != 2 || !"--config".equals(args[0])) {
            result = Result.failure("usage: --config <file>", null);
        } else {
            try {
                result = execute(AppConfig.load(Path.of(args[1])));
            } catch (RuntimeException e) {
                result = Result.failure("run failed: " + e.getClass().getSimpleName(), e);
            }
        }
        LOG.info("{}", result);
        return result;
    }

    /** Wires the real pages into MainFlow and runs it; the browser is always closed. */
    static Result execute(AppConfig config) {
        Locators locators;
        try (InputStream in = App.class.getResourceAsStream("/locators.json")) {
            if (in == null) {
                return Result.failure("locators.json missing from the jar", null);
            }
            locators = Locators.load(in);
        } catch (IOException e) {
            throw new UncheckedIOException("cannot read locators.json", e);
        }
        WebDriver driver = DriverFactory.chrome(Boolean.parseBoolean(config.get("headless")),
                Path.of(config.get("download_dir")));
        try {
            Duration timeout = Duration.ofSeconds(30);
            ParcelCheckFlow parcelCheck = new ParcelCheckFlow(new SeleniumParcelCheckPage(driver, locators, timeout));
            MainFlow main = new MainFlow(
                    new DepotSignInFlow(config, new SeleniumDepotSignInPage(driver, locators, timeout)),
                    new ArrivalsSearchFlow(config, new SeleniumArrivalsSearchPage(driver, locators, timeout),
                            parcelCheck));
            return main.run(new RunData());
        } finally {
            driver.quit();
        }
    }
}
