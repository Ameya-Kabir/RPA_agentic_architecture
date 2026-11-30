package com.example.seedbank.config;

import java.util.HashMap;
import java.util.Map;
import java.util.Properties;

/** AppConfig with invented settings and invented secrets, for tests only. */
public final class TestConfig {

    private TestConfig() {
    }

    public static AppConfig of(Map<String, String> settings, Map<String, String> secrets) {
        Properties props = new Properties();
        props.putAll(settings);
        Map<String, String> env = new HashMap<>();
        secrets.forEach((name, value) -> env.put(AppConfig.envName(name), value));
        return new AppConfig(props, env::get);
    }
}
