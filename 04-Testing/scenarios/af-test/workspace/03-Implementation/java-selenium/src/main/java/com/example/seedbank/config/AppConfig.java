package com.example.seedbank.config;

import java.io.IOException;
import java.io.Reader;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;
import java.util.Properties;
import java.util.function.UnaryOperator;

/** Run settings from a properties file; secrets only from environment variables AF_NAME, never from the file. */
public final class AppConfig {

    private final Properties props;
    private final UnaryOperator<String> env;

    AppConfig(Properties props, UnaryOperator<String> env) {
        this.props = props;
        this.env = env;
    }

    public static AppConfig load(Path propertiesFile) {
        Properties p = new Properties();
        try (Reader r = Files.newBufferedReader(propertiesFile, StandardCharsets.UTF_8)) {
            p.load(r);
        } catch (IOException e) {
            throw new UncheckedIOException("cannot read config file " + propertiesFile, e);
        }
        return new AppConfig(p, System::getenv);
    }

    /** The value of {@code key}; throws naming the key when it is missing or blank. */
    public String get(String key) {
        String v = props.getProperty(key);
        if (v == null || v.isBlank()) {
            throw new IllegalStateException("config key missing: " + key);
        }
        return v.trim();
    }

    /** The secret {@code name} from env AF_NAME (upper snake). The value is never logged or put in a message. */
    public String secret(String name) {
        String var = envName(name);
        String v = env.apply(var);
        if (v == null || v.isEmpty()) {
            throw new IllegalStateException("secret not set: environment variable " + var);
        }
        return v;
    }

    /** portal_credentials.username and portalCredentialsUsername both give AF_PORTAL_CREDENTIALS_USERNAME. */
    static String envName(String name) {
        String snake = name.replaceAll("([a-z0-9])([A-Z])", "$1_$2").replaceAll("[^A-Za-z0-9]+", "_");
        snake = snake.replaceAll("^_+|_+$", "").toUpperCase(Locale.ROOT);
        if (snake.isEmpty()) {
            throw new IllegalArgumentException("secret name must contain a letter or digit");
        }
        return "AF_" + snake;
    }
}
