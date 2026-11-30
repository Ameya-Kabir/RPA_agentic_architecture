package com.example.seedbank.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.time.Duration;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class RetryTest {

    private static final Duration NO_BACKOFF = Duration.ZERO;

    @Test
    void succeedsOnThirdTry() {
        AtomicInteger calls = new AtomicInteger();
        String out = Retry.times(3, Duration.ofMillis(5), () -> {
            if (calls.incrementAndGet() < 3) {
                throw new IllegalStateException("stale");
            }
            return "ok";
        }, IllegalStateException.class);
        assertEquals("ok", out);
        assertEquals(3, calls.get());
    }

    @Test
    void rethrowsAfterNAttempts() {
        AtomicInteger calls = new AtomicInteger();
        IllegalStateException last = new IllegalStateException("still stale");
        IllegalStateException thrown = assertThrows(IllegalStateException.class,
                () -> Retry.times(4, NO_BACKOFF, () -> {
                    calls.incrementAndGet();
                    throw last;
                }, IllegalStateException.class));
        assertSame(last, thrown);
        assertEquals(4, calls.get());
    }

    @Test
    void doesNotRetryOtherExceptions() {
        AtomicInteger calls = new AtomicInteger();
        assertThrows(IllegalArgumentException.class, () -> Retry.times(5, NO_BACKOFF, () -> {
            calls.incrementAndGet();
            throw new IllegalArgumentException("not retryable");
        }, IllegalStateException.class));
        assertEquals(1, calls.get());
    }

    @Test
    void rejectsNonPositiveAttempts() {
        assertThrows(IllegalArgumentException.class, () -> Retry.times(0, NO_BACKOFF, () -> "x"));
    }
}
