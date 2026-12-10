package com.example.seedbank.core;

import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.chrome.ChromeDriver;
import org.openqa.selenium.chrome.ChromeOptions;

/** Chrome sessions. Selenium Manager resolves chromedriver; nothing is installed system-wide. */
public final class DriverFactory {

    private DriverFactory() {
    }

    /** A Chrome session; {@code downloadDir} (may be null) receives downloads without a prompt. */
    public static WebDriver chrome(boolean headless, Path downloadDir) {
        ChromeOptions options = new ChromeOptions();
        if (headless) {
            options.addArguments("--headless=new");
        }
        options.addArguments("--window-size=1366,900", "--no-first-run", "--no-default-browser-check");
        if (downloadDir != null) {
            Map<String, Object> prefs = new HashMap<>();
            prefs.put("download.default_directory", downloadDir.toAbsolutePath().toString());
            prefs.put("download.prompt_for_download", false);
            prefs.put("safebrowsing.enabled", true);
            options.setExperimentalOption("prefs", prefs);
        }
        return new ChromeDriver(options);
    }
}
