package com.example.seedbank.pages.selenium;

import com.example.seedbank.pages.PageException;
import java.util.function.Supplier;
import org.openqa.selenium.ElementNotInteractableException;
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.NoSuchSessionException;
import org.openqa.selenium.StaleElementReferenceException;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriverException;

/** Every page method body runs through here, so no Selenium exception leaves a page. */
final class PageActions {

    private PageActions() {
    }

    static <T> T on(String locatorId, Supplier<T> step) {
        try {
            return step.get();
        } catch (TimeoutException e) {
            throw new PageException.Timeout(locatorId);
        } catch (StaleElementReferenceException e) {
            throw new PageException.Stale(locatorId);
        } catch (ElementNotInteractableException e) {
            throw new PageException.NotClickable(locatorId);
        } catch (NoSuchSessionException e) {
            throw new PageException.SessionExpired(locatorId);
        } catch (NoSuchElementException e) {
            throw new PageException.NotFound(locatorId);
        } catch (WebDriverException e) {
            throw new PageException.BrowserError(locatorId, e.getClass().getSimpleName());
        }
    }

    static void run(String locatorId, Runnable step) {
        on(locatorId, () -> {
            step.run();
            return null;
        });
    }
}
