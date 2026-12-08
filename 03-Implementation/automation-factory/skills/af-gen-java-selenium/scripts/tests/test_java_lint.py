import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, ".."))
SKILL = os.path.abspath(os.path.join(SCRIPTS, ".."))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(SKILL, "..", "af-standards-core", "scripts"))
import afcore  # noqa: E402
import java_lint  # noqa: E402
import scaffold_java  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "java_lint.py")
MAIN = "src/main/java/com/acme/demo/"
TEST = "src/test/java/com/acme/demo/"


def java(package, body, imports=()):
    lines = ["package com.acme.demo.%s;" % package, ""]
    lines += ["import %s;" % i for i in imports]
    lines += ["", body, ""]
    return "\n".join(lines)


def stepdoc():
    """Synthetic af-stepdoc/1: one secret credential, one plain parameter, one get_value output."""
    return {
        "schema": "af-stepdoc/1",
        "meta": {"project": "Sample", "status": "draft", "sources": []},
        "process": {"name": "Sample", "purpose": "p", "trigger": "manual",
                    "parameters": [
                        {"name": "portal_url", "type": "string", "required": True, "secret": False},
                        {"name": "portal_credentials", "type": "credential", "required": True, "secret": True},
                        {"name": "api_token", "type": "string", "required": True, "secret": True}],
                    "outputs": [{"name": "order_status", "type": "string"}]},
        "locators": {"LOC_status": {"frames": [], "strategies": [{"by": "id", "value": "status"}]}},
        "modules": [{"id": "MOD_orders", "name": "Orders", "steps": [
            {"id": "MOD_orders.S010", "action": "get_value", "locator": "LOC_status", "output": "order_status",
             "reqs": ["REQ-001"]}]}],
        "flow": ["MOD_orders"],
    }


def one_word_stepdoc():
    """Secrets and get_value outputs named with single common words (name, status, id, result)."""
    doc = stepdoc()
    doc["process"]["parameters"] += [{"name": "id", "type": "string", "required": True, "secret": True},
                                     {"name": "name", "type": "string", "required": True, "secret": True}]
    doc["locators"]["LOC_result"] = {"frames": [], "strategies": [{"by": "id", "value": "result"}]}
    doc["modules"][0]["steps"] += [
        {"id": "MOD_orders.S020", "action": "get_value", "locator": "LOC_status", "output": "status",
         "reqs": ["REQ-001"]},
        {"id": "MOD_orders.S030", "action": "get_value", "locator": "LOC_result", "output": "result",
         "reqs": ["REQ-001"]}]
    return doc


class LintTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "[x] bot")
        os.makedirs(os.path.join(self.root, "src", "main", "java"))

    def put(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def lint(self, stepdoc_path=None):
        return java_lint.lint(self.root, stepdoc_path)

    def codes(self, findings, code):
        return [f for f in findings if f.code == code]

    def write_stepdoc(self, doc=None):
        path = os.path.join(self.tmp.name, "step-document.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc or stepdoc(), f)
        return path


class J1Tests(LintTestBase):
    def test_j1_flow_imports_selenium(self):
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "public final class OrdersFlow {\n    private WebDriver d;\n}",
            ["org.openqa.selenium.WebDriver"]))
        fs = self.codes(self.lint(), "J1")
        self.assertTrue(fs)
        self.assertTrue(all(f.severity == "error" for f in fs))
        self.assertTrue(fs[0].path.startswith(MAIN + "flows/OrdersFlow.java:"), fs[0].path)

    def test_j1_fully_qualified_and_core_driver_classes(self):
        self.put(MAIN + "flows/AFlow.java", java(
            "flows", "class AFlow {\n    org.openqa.selenium.WebElement e;\n}"))
        self.put(MAIN + "flows/BFlow.java", java(
            "flows", "class BFlow {\n    Locators l;\n}", ["com.acme.demo.core.Locators"]))
        self.put(MAIN + "flows/CFlow.java", java(
            "flows", "class CFlow {\n    void w() { Waits.visible(null, null, \"LOC_a\", null); }\n}",
            ["com.acme.demo.core.*"]))
        paths = {f.path.split(":")[0] for f in self.codes(self.lint(), "J1")}
        self.assertEqual(paths, {MAIN + "flows/AFlow.java", MAIN + "flows/BFlow.java", MAIN + "flows/CFlow.java"})

    def test_j1_pages_core_and_comments_are_fine(self):
        self.put(MAIN + "pages/selenium/SeleniumOrdersPage.java", java(
            "pages.selenium", "class SeleniumOrdersPage {\n    WebDriver d;\n}", ["org.openqa.selenium.WebDriver"]))
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "/** Never uses org.openqa.selenium.WebDriver directly. */\nclass OrdersFlow {\n"
                     "    String s = \"org.openqa.selenium\"; // WebDriver lives in pages\n"
                     "    Result r;\n}", ["com.acme.demo.core.Result"]))
        self.assertEqual(self.codes(self.lint(), "J1"), [])


class J1PlaywrightTests(LintTestBase):
    def test_j1_flow_imports_playwright(self):
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "public final class OrdersFlow {\n    private Page p;\n}",
            ["com.microsoft.playwright.Page"]))
        fs = self.codes(self.lint(), "J1")
        self.assertTrue(fs)
        self.assertTrue(all(f.severity == "error" for f in fs))
        self.assertTrue(fs[0].path.startswith(MAIN + "flows/OrdersFlow.java:"), fs[0].path)
        self.assertIn("playwright", " ".join(f.message for f in fs).lower())

    def test_j1_fully_qualified_playwright_and_page_types(self):
        self.put(MAIN + "flows/AFlow.java", java(
            "flows", "class AFlow {\n    com.microsoft.playwright.Locator e;\n}"))
        self.put(MAIN + "flows/BFlow.java", java(
            "flows", "class BFlow {\n    Locator l;\n}"))
        self.put(MAIN + "flows/CFlow.java", java(
            "flows", "class CFlow {\n    BrowserContext c;\n    FrameLocator f;\n}"))
        self.put(MAIN + "flows/DFlow.java", java(
            "flows", "class DFlow {\n    void w(Page p) { }\n}"))
        self.put(TEST + "flows/EFlowTest.java", java(
            "flows", "class EFlowTest {\n    BrowserFactory b;\n}"))
        paths = {f.path.split(":")[0] for f in self.codes(self.lint(), "J1")}
        self.assertEqual(paths, {MAIN + "flows/AFlow.java", MAIN + "flows/BFlow.java", MAIN + "flows/CFlow.java",
                                 MAIN + "flows/DFlow.java", TEST + "flows/EFlowTest.java"})

    def test_j1_page_interfaces_pages_core_and_comments_are_fine(self):
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java(
            "pages.playwright", "class PlaywrightOrdersPage {\n    Page p;\n    Locator l;\n}",
            ["com.microsoft.playwright.Page", "com.microsoft.playwright.Locator"]))
        self.put(MAIN + "core/Helper.java", java("core", "class Helper {\n    Page p;\n}",
                                                  ["com.microsoft.playwright.Page"]))
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "/** Never uses com.microsoft.playwright.Page directly. */\nclass OrdersFlow {\n"
                     "    String s = \"com.microsoft.playwright\"; // Page lives in pages\n"
                     "    OrdersPage page;\n    SignInPage signIn;\n    Result r;\n}",
            ["com.acme.demo.core.Result", "com.acme.demo.pages.OrdersPage", "com.acme.demo.pages.SignInPage"]))
        self.assertEqual(self.codes(self.lint(), "J1"), [])


class J2Tests(LintTestBase):
    def test_j2_selector_like_literals(self):
        self.put(MAIN + "pages/selenium/SeleniumOrdersPage.java", java("pages.selenium", "\n".join([
            "class SeleniumOrdersPage {",
            '    String a = "//input[@name=\'sample_field\']";',
            '    String b = "#sample_id";',
            '    String c = "css=.sample";',
            '    String d = "input[@type]";',
            '    String e = """',
            '        div > #sample_block',
            '        """;',
            "}"])))
        fs = self.codes(self.lint(), "J2")
        lines = sorted(int(f.path.rsplit(":", 1)[1]) for f in fs)
        self.assertEqual(len(lines), 5, fs)
        self.assertTrue(all(f.severity == "error" for f in fs))
        out = "\n".join(f.message for f in fs)
        for value in ("sample_field", "sample_id", "sample_block"):
            self.assertNotIn(value, out, "the literal itself must never be printed")

    def test_j2_by_calls_in_flows_and_pages(self):
        self.put(MAIN + "pages/selenium/SeleniumOrdersPage.java", java("pages.selenium", "\n".join([
            "class SeleniumOrdersPage {",
            '    Object a = By.id("sample");',
            '    Object b = By .cssSelector("x");',
            '    Object cells = row.findElements(By.tagName("td"));',
            "}"])))
        fs = self.codes(self.lint(), "J2")
        self.assertEqual(len(fs), 2, fs)

    def test_j2_playwright_selector_calls_in_pages_and_flows(self):
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java("pages.playwright", "\n".join([
            "class PlaywrightOrdersPage {",
            '    Object a = page.locator("button.save");',
            '    Object b = page .getByRole(AriaRole.BUTTON);',
            '    Object c = page.getByText("Save");',
            '    Object d = page.frameLocator("iframe.main");',
            '    Object e = row.locator(CELL);',
            '    Object f = page.getByLabel("User");',
            "}"])))
        fs = self.codes(self.lint(), "J2")
        self.assertEqual(len(fs), 6, fs)
        out = "\n".join(f.message for f in fs)
        for value in ("button.save", "iframe.main", "Save"):
            self.assertNotIn(value, out, "the literal itself must never be printed")
        self.put(MAIN + "flows/OrdersFlow.java", java("flows", 'class OrdersFlow {\n    Object a = p.locator("x");\n}'))
        self.assertEqual(len(self.codes(self.lint(), "J2")), 7)

    def test_j2_each_playwright_get_by_method_flags_but_accessors_do_not(self):
        for name in ("getByAltText", "getByLabel", "getByPlaceholder", "getByRole", "getByTestId", "getByText",
                     "getByTitle"):
            self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java(
                "pages.playwright", "class PlaywrightOrdersPage {\n    Object a = page.%s(x);\n}" % name))
            self.assertEqual(len(self.codes(self.lint(), "J2")), 1, name)
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java("pages.playwright", "class P { }"))
        self.put(MAIN + "flows/OrdersFlow.java", java("flows", "\n".join([
            "class OrdersFlow {",
            "    Object a = runs.getById(id);",
            "    Object b = repo.getByName(n);",
            "    Object c = data.getByIndex(3);",
            "}"])))
        self.assertEqual(self.codes(self.lint(), "J2"), [])

    def test_j2_row_structure_exemption_needs_a_non_page_receiver(self):
        for receiver in ("page", "frame", "mainFrame", "session.page()", "p"):
            self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java(
                "pages.playwright", 'class PlaywrightOrdersPage {\n    Object a = %s.locator("td");\n}' % receiver))
            self.assertEqual(len(self.codes(self.lint(), "J2")), 1, receiver)
        # a receiver declared as a Playwright page, frame or context is flagged whatever it is called
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java("pages.playwright", "\n".join([
            "class PlaywrightOrdersPage {",
            "    Page main;",
            '    Object a = main.locator("tr");',
            "    void m(Frame inner, FrameLocator fl) {",
            '        inner.locator("td");',
            '        fl.locator("th");',
            "    }",
            "}"])))
        self.assertEqual(len(self.codes(self.lint(), "J2")), 3)
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java("pages.playwright", "\n".join([
            "class PlaywrightOrdersPage {",
            '    Object a = row.locator("td");',
            '    Object b = locators.find(page, "LOC_row").locator("th");',
            '    Object c = rows.get(0).locator("td");',
            "}"])))
        self.assertEqual(self.codes(self.lint(), "J2"), [])

    def test_j2_playwright_row_structure_and_core_are_fine(self):
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java("pages.playwright", "\n".join([
            "class PlaywrightOrdersPage {",
            '    Object cells = row.locator("td");',
            '    Object heads = row.locator("th").allInnerTexts();',
            '    Object tr = table.locator( "tr" );',
            '    Object found = locators.find(page, "LOC_status");',
            "}"])))
        self.put(MAIN + "core/Helper.java", java("core", 'class Helper {\n    Object x = p.locator("button.save");\n}'))
        self.assertEqual(self.codes(self.lint(), "J2"), [])

    def test_j2_plain_strings_comments_and_core_are_fine(self):
        self.put(MAIN + "flows/OrdersFlow.java", java("flows", "\n".join([
            "class OrdersFlow {",
            '    // see //docs and #notes and [@x]',
            '    /* css=.nothing */',
            '    String url = "https://portal.example.test/start";',
            '    String msg = "module MOD_orders step S010 failed: row #3";',
            '    String loc = "LOC_status";',
            '    char c = \'#\';',
            "}"])))
        self.put(MAIN + "core/Helper.java", java("core", 'class Helper {\n    String x = "//td[@id]";\n}'))
        self.assertEqual(self.codes(self.lint(), "J2"), [])


class J3Tests(LintTestBase):
    def test_j3_sleep_and_park_in_main_sources(self):
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "class OrdersFlow {\n    void a() throws Exception { Thread.sleep(500); }\n}"))
        self.put(MAIN + "pages/selenium/SeleniumOrdersPage.java", java(
            "pages.selenium", "class SeleniumOrdersPage {\n    void a() { LockSupport.parkNanos(1000L); }\n}",
            ["java.util.concurrent.locks.LockSupport"]))
        self.put(MAIN + "core/Other.java", java(
            "core", "class Other {\n    void a() throws Exception { TimeUnit.SECONDS.sleep(1); }\n"
                    "    void b() throws Exception { synchronized (this) { wait(100); } }\n}",
            ["java.util.concurrent.TimeUnit"]))
        fs = self.codes(self.lint(), "J3")
        self.assertEqual(sorted(f.path.split(":")[0] for f in fs),
                         [MAIN + "core/Other.java", MAIN + "core/Other.java", MAIN + "flows/OrdersFlow.java",
                          MAIN + "pages/selenium/SeleniumOrdersPage.java"])
        self.assertTrue(all(f.severity == "error" for f in fs))

    def app(self):
        self.put(MAIN + "App.java", "package com.acme.demo;\n\npublic final class App {\n}\n")

    def test_j3_retry_exempt_tests_comments_strings_fine(self):
        self.app()
        self.put(MAIN + "core/Retry.java", java(
            "core", "class Retry {\n    void p() { LockSupport.parkNanos(10L); }\n}",
            ["java.util.concurrent.locks.LockSupport"]))
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "class OrdersFlow {\n    // never Thread.sleep(1)\n    String s = \"Thread.sleep(1)\";\n"
                     "    Object w = new WebDriverWait(null, null);\n    void waiter(int x) { }\n}"))
        self.put(TEST + "flows/OrdersFlowTest.java", java(
            "flows", "class OrdersFlowTest {\n    void tc001_x() throws Exception { Thread.sleep(1); }\n}"))
        self.assertEqual(self.codes(self.lint(), "J3"), [])

    def test_j3_playwright_wait_for_timeout_is_a_sleep(self):
        self.app()
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "class OrdersFlow {\n    void a(Object page) { page.waitForTimeout(500); }\n}"))
        self.put(MAIN + "pages/playwright/PlaywrightOrdersPage.java", java(
            "pages.playwright", "class PlaywrightOrdersPage {\n    void a() { page\n        .waitForTimeout(100); }\n}"))
        self.put(MAIN + "core/Other.java", java(
            "core", "class Other {\n    void a() { page.waitForTimeout(1); }\n}"))
        fs = self.codes(self.lint(), "J3")
        self.assertEqual(sorted(f.path.split(":")[0] for f in fs),
                         [MAIN + "core/Other.java", MAIN + "flows/OrdersFlow.java",
                          MAIN + "pages/playwright/PlaywrightOrdersPage.java"])
        self.assertTrue(all("waitForTimeout" in f.message for f in fs), [f.message for f in fs])

    def test_j3_wait_for_timeout_retry_exempt_comments_strings_other_waits_fine(self):
        self.app()
        self.put(MAIN + "core/Retry.java", java(
            "core", "class Retry {\n    void p(Object page) { page.waitForTimeout(10); }\n}"))
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "class OrdersFlow {\n    // never page.waitForTimeout(1)\n    String s = \"waitForTimeout(1)\";\n"
                     "    void a(Object page) { page.waitForSelector(\"x\"); page.waitForLoadState(); }\n}"))
        self.put(TEST + "flows/OrdersFlowTest.java", java(
            "flows", "class OrdersFlowTest {\n    void tc001_x(Object p) { p.waitForTimeout(1); }\n}"))
        self.assertEqual(self.codes(self.lint(), "J3"), [])

    def test_j3_retry_name_elsewhere_not_exempt(self):
        self.app()
        for pkg in ("flows.core", "services.core", "core.extra.core"):
            self.put(MAIN + pkg.replace(".", "/") + "/Retry.java", java(
                pkg, "class Retry {\n    void p() throws Exception { Thread.sleep(10L); }\n}"))
        fs = self.codes(self.lint(), "J3")
        self.assertEqual(sorted(f.path.split(":")[0] for f in fs),
                         [MAIN + "core/extra/core/Retry.java", MAIN + "flows/core/Retry.java",
                          MAIN + "services/core/Retry.java"])

    def test_j3_retry_without_app_base_not_exempt(self):
        # <base> is the package folder holding App.java; without it nothing is exempt
        self.put(MAIN + "core/Retry.java", java(
            "core", "class Retry {\n    void p() { LockSupport.parkNanos(10L); }\n}"))
        self.assertEqual(len(self.codes(self.lint(), "J3")), 1)


class J4Tests(LintTestBase):
    def sized(self, rel, package, lines):
        head = "package com.acme.demo.%s;\nclass X {\n" % package
        body = "    int f;\n" * (lines - 3)
        text = head + body + "}\n"
        self.assertEqual(text.count("\n"), lines)
        self.put(rel, text)

    def test_j4_size_limits(self):
        self.sized(MAIN + "flows/OkFlow.java", "flows", 300)
        self.sized(MAIN + "flows/WarnFlow.java", "flows", 301)
        self.sized(MAIN + "flows/BigFlow.java", "flows", 451)
        self.sized(MAIN + "flows/EdgeFlow.java", "flows", 450)
        self.sized(MAIN + "pages/OkPage.java", "pages", 400)
        self.sized(MAIN + "pages/selenium/WarnPage.java", "pages.selenium", 401)
        self.sized(MAIN + "pages/selenium/BigPage.java", "pages.selenium", 601)
        self.sized(MAIN + "core/Huge.java", "core", 900)
        got = {f.path: f.severity for f in self.codes(self.lint(), "J4")}
        self.assertEqual(got, {MAIN + "flows/WarnFlow.java": "warn", MAIN + "flows/BigFlow.java": "error",
                               MAIN + "flows/EdgeFlow.java": "warn",
                               MAIN + "pages/selenium/WarnPage.java": "warn",
                               MAIN + "pages/selenium/BigPage.java": "error"})


class J5Tests(LintTestBase):
    def flow(self, *statements):
        body = "class OrdersFlow {\n    void run() {\n%s\n    }\n}" % "\n".join("        " + s for s in statements)
        self.put(MAIN + "flows/OrdersFlow.java", java("flows", body))

    def test_j5_secret_parameter_in_log_argument(self):
        self.flow('LOG.info("signing in as {}", portalCredentialsUsername);',
                  'LOG.debug("token {}", api_token);',
                  'log.warn("x {}", data.orderStatus());',
                  'System.out.println(apiToken);')
        fs = self.codes(self.lint(self.write_stepdoc()), "J5")
        self.assertEqual(len(fs), 4, fs)
        self.assertTrue(all(f.severity == "error" for f in fs))
        msgs = " ".join(f.message for f in fs)
        self.assertIn("portal_credentials", msgs)
        self.assertIn("order_status", msgs)

    def test_j5_secret_call_and_config_lookup_by_name(self):
        self.flow('LOG.info("x {}", config.secret("portal_credentials.password"));',
                  'LOG.info("x {}", props.getProperty("api_token"));')
        fs = self.codes(self.lint(self.write_stepdoc()), "J5")
        self.assertEqual(len(fs), 2, fs)

    def test_j5_secret_call_flagged_without_stepdoc(self):
        self.flow('LOG.info("x {}", config.secret("anything"));', 'LOG.info("u {}", portalCredentials);')
        fs = self.codes(self.lint(), "J5")
        self.assertEqual(len(fs), 1, fs)

    def test_j5_names_in_message_text_and_plain_params_fine(self):
        self.flow('LOG.warn("portal_credentials rejected for module {}", moduleId);',
                  'LOG.info("opening {}", portalUrl);',
                  'LOG.info("{} rows", rows.size());',
                  'String spinner = "s"; LOG.info("{}", spinner);',
                  'page.enterPassword(config.secret("portal_credentials.password"));')
        self.assertEqual(self.codes(self.lint(self.write_stepdoc()), "J5"), [])

    def test_j5_one_word_names_match_whole_identifiers_only(self):
        doc = self.write_stepdoc(one_word_stepdoc())
        self.flow('LOG.warn("MOD_x stopped: {}", e.getClass().getSimpleName());',   # output "name": method
                  'LOG.info("module ended {}", r.status());',                       # output "status": method
                  'LOG.debug("locator {}", s.id());',                               # secret "id": method
                  'LOG.info("{}", statusCode);',                                    # a word inside a longer name
                  'LOG.info("{}", userId);',
                  'Result result = run(); LOG.info("{}", result);',                 # a Result: value-free
                  'LOG.info("{}", status);',                                        # true positive
                  'LOG.info("user {}", name);')                                     # true positive
        fs = self.codes(self.lint(doc), "J5")
        lines = sorted(int(f.path.rsplit(":", 1)[1]) for f in fs)
        self.assertEqual(len(fs), 2, fs)
        self.assertEqual(lines, [12, 13])

    def test_j5_multi_word_accessor_methods(self):
        self.flow('LOG.info("{}", data.getOrderStatus());',
                  'LOG.info("{}", data.orderStatusCount());',
                  'LOG.info("{}", data.status());')
        fs = self.codes(self.lint(self.write_stepdoc()), "J5")
        self.assertEqual([int(f.path.rsplit(":", 1)[1]) for f in fs], [6])

    def test_bad_stepdoc_is_j0(self):
        bad = os.path.join(self.tmp.name, "broken.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        fs = self.lint(bad)
        self.assertEqual([f.code for f in fs], ["J0"])
        self.assertEqual(fs[0].severity, "error")


class J6Tests(LintTestBase):
    def test_j6_test_names_in_flows_and_pages(self):
        self.put(TEST + "flows/OrdersFlowTest.java", java("flows", "\n".join([
            "class OrdersFlowTest {",
            "    @Test",
            "    void tc001_happyPathReadsStatus() { }",
            "    @Test",
            '    @DisplayName("named (with parens)")',
            "    void readsStatus() { }",
            "    @ParameterizedTest",
            '    @ValueSource(strings = {"a", "b"})',
            "    void checks(String s) { }",
            "    @Test void tc000_templateSelfTest() { }",
            "    void helperWithoutAnnotation() { }",
            "}"])))
        self.put(TEST + "pages/OrdersPageFixtureTest.java", java("pages", "\n".join([
            "class OrdersPageFixtureTest {",
            "    @org.junit.jupiter.api.Test",
            "    public void opensPage() { }",
            "}"])))
        self.put(TEST + "core/SomethingTest.java", java("core", "class SomethingTest {\n    @Test void anyName() { }\n}"))
        fs = self.codes(self.lint(), "J6")
        got = sorted((f.path.split(":")[0], f.severity) for f in fs)
        self.assertEqual(got, [(TEST + "flows/OrdersFlowTest.java", "warn"),
                               (TEST + "flows/OrdersFlowTest.java", "warn"),
                               (TEST + "pages/OrdersPageFixtureTest.java", "warn")])
        msgs = " ".join(f.message for f in fs)
        for name in ("readsStatus", "checks", "opensPage"):
            self.assertIn(name, msgs)


class ProjectTests(LintTestBase):
    def test_clean_project_passes(self):
        out = os.path.join(self.tmp.name, "[y] fresh", "demo-bot")
        scaffold_java.scaffold(out, "com.acme", "demo-bot", "com.acme.demo")
        self.assertEqual(java_lint.lint(out), [])
        doc = self.write_stepdoc()
        self.assertEqual(java_lint.lint(out, doc), [])
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, out, "--stepdoc", doc],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), "")
        self.assertEqual(java_lint.lint(out, self.write_stepdoc(one_word_stepdoc())), [])

    def test_clean_playwright_project_passes(self):
        out = os.path.join(self.tmp.name, "[y] fresh", "demo-pw")
        scaffold_java.scaffold(out, "com.acme", "demo-pw", "com.acme.demo", flavor="playwright")
        self.assertEqual(java_lint.lint(out), [])
        self.assertEqual(java_lint.lint(out, self.write_stepdoc()), [])

    def test_missing_source_folder_is_j0(self):
        fs = java_lint.lint(os.path.join(self.tmp.name, "nowhere"))
        self.assertEqual([(f.code, f.severity) for f in fs], [("J0", "error")])

    def test_cli_exit_codes_and_format(self):
        self.put(TEST + "flows/OrdersFlowTest.java", java("flows", "class T {\n    @Test void bad() { }\n}"))
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, self.root], capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"^J6 warn src/test/java/com/acme/demo/flows/OrdersFlowTest\.java:\d+: ")
        self.put(MAIN + "flows/OrdersFlow.java", java(
            "flows", "class OrdersFlow { void a() throws Exception { Thread.sleep(1); } }"))
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, self.root], capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("J3 error ", r.stdout)


REFS = os.path.join(SKILL, "references")
REPO = os.path.abspath(os.path.join(SKILL, "..", "..", "..", ".."))
SCENARIOS = os.path.join(REPO, "04-Testing", "scenarios")
# Names the spec itself uses in its examples (spec 7.4, 7.6): not scenario answers.
SPEC_EXAMPLE_NAMES = frozenset(("portal_url", "portal_credentials"))


def scenario_design_dirs():
    """Every <scenario>/workspace/02-Design folder below 04-Testing/scenarios (os.scandir: brackets in the path)."""
    out = []
    if not os.path.isdir(SCENARIOS):
        return out
    with os.scandir(SCENARIOS) as it:
        for e in sorted(it, key=lambda e: e.name):
            d = os.path.join(e.path, "workspace", "02-Design")
            if e.is_dir() and os.path.isdir(d):
                out.append(d)
    return out


def scenario_terms(design):
    """Locator/module ids, parameter/output names, strategy values and test inputs of one scenario."""
    terms = set()
    sd_path = os.path.join(design, "step-document.json")
    if os.path.isfile(sd_path):
        doc = afcore.load_json(sd_path)
        locators = doc.get("locators") or {}
        terms |= set(locators)
        process = doc.get("process") or {}
        terms |= {p["name"] for p in process.get("parameters") or [] if isinstance(p.get("name"), str)}
        terms |= {o["name"] for o in process.get("outputs") or [] if isinstance(o.get("name"), str)}
        for loc in locators.values():
            terms |= {str(s["value"]) for s in (loc.get("strategies") or []) + (loc.get("frames") or [])}
        for m in doc.get("modules") or []:
            terms.add(m["id"])
            terms |= {s["output"] for s in m.get("steps") or [] if isinstance(s.get("output"), str)}
    tc_path = os.path.join(design, "test-cases.json")
    if os.path.isfile(tc_path):
        for c in afcore.load_json(tc_path).get("cases") or []:
            terms |= {str(v) for v in (c.get("inputs") or {}).values()}
    return terms


def ref(name):
    with open(os.path.join(REFS, name), encoding="utf-8") as f:
        return f.read()


def skill_md():
    """SKILL.md of this skill ('' before it is written)."""
    path = os.path.join(SKILL, "SKILL.md")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


class DocsTests(unittest.TestCase):
    def test_skill_md_is_lean_and_routes(self):
        text = skill_md()
        self.assertLessEqual(len(text.splitlines()), 250)
        self.assertTrue(text.startswith("---\nname: af-gen-java-selenium\n"), "frontmatter name")
        for needle in ("references/java-selenium-standards.md", "references/generation-method.md",
                       "scaffold_java.py", "emit_locators.py", "java_lint.py", "trace_check.py", "leak_check.py",
                       "af-standards-core", "AppConfig.secret", "04-Testing/iteration-<n>/"):
            self.assertIn(needle, text)
        for verb in ("advance", "approve", "target", "iterate"):  # phase discipline is stated
            self.assertIn("`%s`" % verb, text)

    def test_standards_state_the_rules(self):
        text = ref("java-selenium-standards.md")
        for needle in ("| 300 | 450 |", "| 400 | 600 |", "1.5×", "core/Retry.java", "AppConfig.secret",
                       "AF_<UPPER_SNAKE>", "tcNNN_", "tc000_", "Result.complete", "Result.diverted",
                       "Result.failure", "(exit 0)", "(exit 2)", "(exit 1)", "Thread.sleep", "org.openqa.selenium",
                       "locators.json"):
            self.assertIn(needle, text)
        for code in ("J0", "J1", "J2", "J3", "J4", "J5", "J6"):
            self.assertRegex(text, r"\| `%s` \|" % code)

    def test_generation_method_maps_every_action(self):
        text = ref("generation-method.md")
        table = text.split("## 3. Action map", 1)[1].split("## 4.", 1)[0]
        for action in sorted(afcore.ACTIONS):
            self.assertIn("`%s`" % action, table, action)
        for family in "ABCDEFG":
            self.assertRegex(text, r"\n### %s\. " % family)
        for needle in ("afcore.PARAM_RE", "whole text between the braces", "page_states", "PageStates",
                       "Assumptions.abort", "UNSYNTH"):
            self.assertIn(needle, text)

    @unittest.skipUnless(scenario_design_dirs(), "no scenario workspace present")
    def test_docs_do_not_seed_scenario_answers(self):
        terms = set()
        for design in scenario_design_dirs():
            terms |= scenario_terms(design)
        terms -= SPEC_EXAMPLE_NAMES
        text = ref("java-selenium-standards.md") + ref("generation-method.md") + skill_md()
        text += pw_ref("playwright-standards.md") + pw_skill_md()
        # whole tokens: a scenario value inside a longer identifier (enterPassword) is not that value
        hits = [t for t in terms if len(t) >= 4
                and re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(t), text)]
        self.assertEqual(sorted(hits), [])


PW_SKILL = os.path.join(SKILL, "..", "af-gen-playwright")


def pw_ref(name):
    with open(os.path.join(PW_SKILL, "references", name), encoding="utf-8") as f:
        return f.read()


def pw_skill_md():
    with open(os.path.join(PW_SKILL, "SKILL.md"), encoding="utf-8") as f:
        return f.read()


class PlaywrightDocsTests(unittest.TestCase):
    def test_skill_md_is_lean_and_routes(self):
        text = pw_skill_md()
        self.assertLessEqual(len(text.splitlines()), 250)
        self.assertTrue(text.startswith("---\nname: af-gen-playwright\n"), "frontmatter name")
        for needle in ("references/playwright-standards.md", "af-gen-java-selenium/SKILL.md",
                       "af-gen-java-selenium/references/java-selenium-standards.md", "generation-method.md",
                       "--flavor playwright", "03-Implementation/playwright", "playwright-defaults.json",
                       "af-standards-core", "AF_BROWSER_CHANNEL", "AppConfig.secret", "waitForTimeout",
                       "Diverted", "owner's recorded answer", "238 MB", "not run"):
            self.assertIn(needle, text)
        for verb in ("advance", "approve", "target", "iterate"):  # phase discipline is stated
            self.assertIn(verb, text)
        self.assertIn("even when the owner asks", text)

    def test_skill_name_matches_orchestrator_routing(self):
        orch = os.path.join(SKILL, "..", "af-orchestrator")
        for rel in ("SKILL.md", os.path.join("references", "phases.md")):
            with open(os.path.join(orch, rel), encoding="utf-8") as f:
                self.assertIn("af-gen-playwright", f.read(), rel)

    def test_standards_state_the_differences(self):
        text = pw_ref("playwright-standards.md")
        for needle in ("pages/playwright/Playwright<Module>Page", "BrowserFactory", "com.microsoft.playwright",
                       "waitForTimeout", "frameLocator", "count() > 0", "Locators.NotFound", "Locators.Closed",
                       "TimeoutError", "Assumptions.abort", "AF_BROWSER_CHANNEL", "--flavor playwright",
                       "../../af-gen-java-selenium/references/java-selenium-standards.md"):
            self.assertIn(needle, text)
        for code in ("J1", "J2", "J3"):
            self.assertRegex(text, r"\| `%s` \|" % code)
        for family in "ABCDE":
            self.assertRegex(text, r"\n### %s\. " % family)

    def test_defaults_file_is_the_scaffolders_source(self):
        with open(os.path.join(PW_SKILL, "references", "playwright-defaults.json"), encoding="utf-8-sig") as f:
            self.assertRegex(json.load(f)["playwright"], r"^1\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
