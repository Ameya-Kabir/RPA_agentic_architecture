package com.example.seedbank.pages;

/** Why a page step failed, without Selenium types. The message names the locator id only. */
public class PageException extends RuntimeException {

    private final String locatorId;

    protected PageException(String locatorId, String why) {
        super("locator " + locatorId + ": " + why);
        this.locatorId = locatorId;
    }

    public String locatorId() {
        return locatorId;
    }

    /** Not retried. */
    public static final class Timeout extends PageException {
        public Timeout(String locatorId) {
            super(locatorId, "timed out");
        }
    }

    /** Transient: retried. */
    public static final class Stale extends PageException {
        public Stale(String locatorId) {
            super(locatorId, "stale element");
        }
    }

    /** Transient: retried. */
    public static final class NotClickable extends PageException {
        public NotClickable(String locatorId) {
            super(locatorId, "not clickable");
        }
    }

    /** Not retried. */
    public static final class SessionExpired extends PageException {
        public SessionExpired(String locatorId) {
            super(locatorId, "session expired");
        }
    }

    /** Not retried. */
    public static final class NotFound extends PageException {
        public NotFound(String locatorId) {
            super(locatorId, "not found");
        }
    }

    /** Any other Selenium error; not retried. */
    public static final class BrowserError extends PageException {
        public BrowserError(String locatorId, String errorType) {
            super(locatorId, "browser error " + errorType);
        }
    }
}
