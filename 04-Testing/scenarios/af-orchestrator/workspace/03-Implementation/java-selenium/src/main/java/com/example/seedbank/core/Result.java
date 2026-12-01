package com.example.seedbank.core;

import java.util.Objects;
import java.util.Optional;

/** Outcome of a flow or of the whole run: Complete (exit 0), Diverted (exit 2) or Failure (exit 1). */
public final class Result {

    /** Run status with its process exit code. */
    public enum Status {
        COMPLETE(0), DIVERTED(2), FAILURE(1);

        private final int exitCode;

        Status(int exitCode) {
            this.exitCode = exitCode;
        }

        public int exitCode() {
            return exitCode;
        }
    }

    private final Status status;
    private final String message;
    private final Throwable cause;

    private Result(Status status, String message, Throwable cause) {
        this.status = status;
        this.message = Objects.requireNonNull(message, "message");
        this.cause = cause;
    }

    public static Result complete(String msg) {
        return new Result(Status.COMPLETE, msg, null);
    }

    /** The run ended on a known business path that needs a human (exit 2). */
    public static Result diverted(String msg) {
        return new Result(Status.DIVERTED, msg, null);
    }

    public static Result failure(String msg, Throwable t) {
        return new Result(Status.FAILURE, msg, t);
    }

    public Status status() {
        return status;
    }

    public String message() {
        return message;
    }

    public Optional<Throwable> cause() {
        return Optional.ofNullable(cause);
    }

    public int exitCode() {
        return status.exitCode();
    }

    @Override
    public String toString() {
        return status + ": " + message;
    }
}
