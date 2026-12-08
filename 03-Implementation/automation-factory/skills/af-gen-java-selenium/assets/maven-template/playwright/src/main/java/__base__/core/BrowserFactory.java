package __BASE_PACKAGE__.core;

import com.microsoft.playwright.Browser;
import com.microsoft.playwright.BrowserContext;
import com.microsoft.playwright.BrowserType;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.Playwright;
import com.microsoft.playwright.PlaywrightException;
import java.nio.file.Path;
import java.util.Map;

/**
 * Chromium sessions. By default the machine's installed Google Chrome is driven (channel "chrome"): nothing is
 * downloaded and nothing is installed system-wide. Set the environment variable AF_BROWSER_CHANNEL to another
 * Chromium channel ("msedge", "chrome-beta", ...), or to "chromium" for the Chromium build Playwright downloads to
 * the user cache on first use (about 150 MB, no admin rights).
 */
public final class BrowserFactory {

    public static final String CHANNEL_ENV = "AF_BROWSER_CHANNEL";
    public static final String DEFAULT_CHANNEL = "chrome";
    private static final String BUNDLED = "chromium";

    private BrowserFactory() {
    }

    /** The configured channel: AF_BROWSER_CHANNEL, else "chrome". */
    public static String channel() {
        String c = System.getenv(CHANNEL_ENV);
        return c == null || c.isBlank() ? DEFAULT_CHANNEL : c.strip();
    }

    /** A session on the configured channel; {@code downloadDir} (may be null) receives downloads. */
    public static Session open(boolean headless, Path downloadDir) {
        return open(headless, downloadDir, channel());
    }

    /**
     * A session on {@code channel} ("chromium" or null: the Chromium build Playwright manages). With a system
     * channel Playwright is told not to download browsers. Throws BrowserNotAvailableException when the browser is
     * missing or cannot be installed, so a caller can tell that from a defect.
     */
    public static Session open(boolean headless, Path downloadDir, String channel) {
        boolean bundled = channel == null || channel.isBlank() || BUNDLED.equalsIgnoreCase(channel.strip());
        Playwright playwright = null;
        try {
            Playwright.CreateOptions create = new Playwright.CreateOptions();
            if (!bundled) {
                create.setEnv(Map.of("PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD", "1"));
            }
            playwright = Playwright.create(create);
            BrowserType.LaunchOptions launch = new BrowserType.LaunchOptions().setHeadless(headless);
            if (!bundled) {
                launch.setChannel(channel.strip());
            }
            if (downloadDir != null) {
                launch.setDownloadsPath(downloadDir.toAbsolutePath());
            }
            Browser browser = playwright.chromium().launch(launch);
            BrowserContext context = browser.newContext(new Browser.NewContextOptions()
                    .setViewportSize(1366, 900).setAcceptDownloads(true));
            return new Session(playwright, browser, context);
        } catch (PlaywrightException e) {
            if (playwright != null) {
                playwright.close();
            }
            String first = firstLine(e.getMessage());
            if (first.contains("is not found") || first.contains("doesn't exist") || first.contains("Failed to install")
                    || first.contains("Failed to download")) {
                throw new BrowserNotAvailableException("browser channel " + (bundled ? BUNDLED : channel.strip())
                        + " is not available (" + e.getClass().getSimpleName() + ")");
            }
            throw e;
        }
    }

    private static String firstLine(String message) {
        if (message == null) {
            return "";
        }
        int nl = message.indexOf('\n');
        return nl < 0 ? message : message.substring(0, nl);
    }

    /** The browser is not installed (or cannot be installed) here. */
    public static final class BrowserNotAvailableException extends RuntimeException {
        public BrowserNotAvailableException(String message) {
            super(message);
        }
    }

    /** One Playwright connection, browser and context with its first page; close() releases all of them. */
    public static final class Session implements AutoCloseable {
        private final Playwright playwright;
        private final Browser browser;
        private final BrowserContext context;
        private final Page page;

        private Session(Playwright playwright, Browser browser, BrowserContext context) {
            this.playwright = playwright;
            this.browser = browser;
            this.context = context;
            this.page = context.newPage();
        }

        public Page page() {
            return page;
        }

        public BrowserContext context() {
            return context;
        }

        @Override
        public void close() {
            try {
                browser.close();
            } finally {
                playwright.close();
            }
        }
    }
}
