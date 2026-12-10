package com.example.seedbank.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/**
 * Template self-tests (tc000_), no browser: placeholder names follow the step-document contract (afcore.PARAM_RE):
 * ${name} or ${name.field}, name [a-z][a-z0-9_]*, field [a-z0-9_]+. Anything else stays literal text.
 */
class LocatorsParamTest {

    private static final Map<String, String> PARAMS = Map.of(
            "order_ref", "A1", "portal_credentials.username", "sample_user");

    @Test
    void tc000_placeholderNamesFollowStepDocContract() {
        assertEquals("//td[text()='A1']",
                Locators.substitute("LOC_x", "xpath", "//td[text()='${order_ref}']", PARAMS));
        assertEquals("input[name=\"A1\"]", Locators.substitute("LOC_x", "css", "input[name='${order_ref}']", PARAMS));
        assertEquals("row-A1", Locators.substitute("LOC_x", "id", "row-${order_ref}", PARAMS));
        assertEquals("sample_user", Locators.substitute("LOC_x", "name", "${portal_credentials.username}", PARAMS));
    }

    @Test
    void tc000_nonPlaceholdersStayLiteral() {
        for (String literal : List.of("${Order_ref}", "${order-ref}", "${a.b.c}", "${1st}", "${}", "${ order_ref}")) {
            assertEquals(literal, Locators.substitute("LOC_x", "id", literal, PARAMS), literal);
        }
    }

    @Test
    void tc000_missingParameterNamedValueHidden() {
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> Locators.substitute("LOC_x", "xpath", "//td[text()='${row_name}']", PARAMS));
        assertTrue(e.getMessage().contains("LOC_x") && e.getMessage().contains("row_name"), e.getMessage());
        assertFalse(e.getMessage().contains("sample_user"), e.getMessage());
    }
}
