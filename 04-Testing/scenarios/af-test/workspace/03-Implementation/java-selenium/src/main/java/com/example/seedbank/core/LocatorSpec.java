package com.example.seedbank.core;

import java.util.List;
import java.util.Objects;

/**
 * One entry of locators.json: the frame path (outermost first) and the element strategies (most stable first).
 * Strategy {@code by} is id, name, css, xpath or text; frames may also use index. Values may hold ${param}.
 */
public record LocatorSpec(String id, List<Strategy> frames, List<Strategy> strategies) {

    public LocatorSpec {
        Objects.requireNonNull(id, "id");
        frames = frames == null ? List.of() : List.copyOf(frames);
        strategies = strategies == null ? List.of() : List.copyOf(strategies);
    }

    /** One way to find an element or frame; {@code value} is a template that may hold ${param}. */
    public record Strategy(String by, String value) {

        public Strategy {
            Objects.requireNonNull(by, "by");
            Objects.requireNonNull(value, "value");
        }

        @Override
        public String toString() {
            return by + "=" + value;
        }
    }
}
