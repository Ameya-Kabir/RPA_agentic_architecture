package com.example.seedbank.config;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Map;
import java.util.Properties;
import org.junit.jupiter.api.Test;

class AppConfigTest {

    @Test
    void envNameIsUpperSnake() {
        assertEquals("AF_PORTAL_PASSWORD", AppConfig.envName("portal_password"));
        assertEquals("AF_PORTAL_CREDENTIALS_USERNAME", AppConfig.envName("portal_credentials.username"));
        assertEquals("AF_PORTAL_CREDENTIALS_USERNAME", AppConfig.envName("portalCredentialsUsername"));
        assertThrows(IllegalArgumentException.class, () -> AppConfig.envName("._"));
    }

    @Test
    void secretComesFromEnvironment() {
        Map<String, String> env = Map.of("AF_PORTAL_PASSWORD", "sample_pw");
        AppConfig cfg = new AppConfig(new Properties(), env::get);
        assertEquals("sample_pw", cfg.secret("portal_password"));
    }

    @Test
    void missingSecretNamesOnlyTheVariable() {
        Map<String, String> env = Map.of("AF_OTHER_SECRET", "sample_other");
        AppConfig cfg = new AppConfig(new Properties(), env::get);
        IllegalStateException e = assertThrows(IllegalStateException.class, () -> cfg.secret("portal_password"));
        assertTrue(e.getMessage().contains("AF_PORTAL_PASSWORD"), e.getMessage());
        assertFalse(e.getMessage().contains("sample_other"), e.getMessage());
    }

    @Test
    void missingKeyIsNamed() {
        Properties p = new Properties();
        p.setProperty("portal_url", "https://portal.example.test/");
        AppConfig cfg = new AppConfig(p, name -> null);
        assertEquals("https://portal.example.test/", cfg.get("portal_url"));
        IllegalStateException e = assertThrows(IllegalStateException.class, () -> cfg.get("download_dir"));
        assertTrue(e.getMessage().contains("download_dir"), e.getMessage());
    }
}
