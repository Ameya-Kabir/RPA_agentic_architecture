package com.example.seedbank.core;

import java.time.Duration;
import java.util.Objects;
import java.util.concurrent.locks.LockSupport;
import java.util.function.Supplier;

/** Bounded retry for transient failures (stale or not-yet-clickable elements). Not a wait: use Waits for that. */
public final class Retry {

    private Retry() {
    }

    /**
     * Runs {@code action} up to {@code n} times. A failure whose type is one of {@code retryOn} is retried after
     * {@code backoff}; any other failure, or the last one, is rethrown unchanged.
     */
    @SafeVarargs
    public static <T> T times(int n, Duration backoff, Supplier<T> action, Class<? extends Throwable>... retryOn) {
        if (n < 1) {
            throw new IllegalArgumentException("attempts must be >= 1, got " + n);
        }
        Objects.requireNonNull(action, "action");
        if (backoff == null || backoff.isNegative()) {
            throw new IllegalArgumentException("backoff must be zero or positive");
        }
        for (int attempt = 1; ; attempt++) {
            try {
                return action.get();
            } catch (RuntimeException | Error e) {
                if (attempt >= n || !matches(e, retryOn) || !pause(backoff)) {
                    throw e;
                }
            }
        }
    }

    private static boolean matches(Throwable e, Class<? extends Throwable>[] retryOn) {
        for (Class<? extends Throwable> c : retryOn) {
            if (c.isInstance(e)) {
                return true;
            }
        }
        return false;
    }

    /** Parks for the backoff; false when the thread is interrupted (the retries end, the interrupt stays set). */
    private static boolean pause(Duration backoff) {
        long deadline = System.nanoTime() + backoff.toNanos();
        for (long left = backoff.toNanos(); left > 0; left = deadline - System.nanoTime()) {
            LockSupport.parkNanos(left);
            if (Thread.currentThread().isInterrupted()) {
                return false;
            }
        }
        return !Thread.currentThread().isInterrupted();
    }
}
