package com.example.seedbank.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class ResultTest {

    @Test
    void completeExitsZero() {
        Result r = Result.complete("done");
        assertEquals(Result.Status.COMPLETE, r.status());
        assertEquals(0, r.exitCode());
        assertEquals("done", r.message());
        assertTrue(r.cause().isEmpty());
    }

    @Test
    void divertedExitsTwo() {
        Result r = Result.diverted("needs a human");
        assertEquals(Result.Status.DIVERTED, r.status());
        assertEquals(2, r.exitCode());
    }

    @Test
    void failureExitsOneAndKeepsCause() {
        IllegalStateException boom = new IllegalStateException("boom");
        Result r = Result.failure("login failed", boom);
        assertEquals(Result.Status.FAILURE, r.status());
        assertEquals(1, r.exitCode());
        assertSame(boom, r.cause().orElseThrow());
    }
}
