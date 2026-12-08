import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, ".."))
SKILL = os.path.abspath(os.path.join(SCRIPTS, ".."))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(SKILL, "..", "af-standards-core", "scripts"))
import afcore  # noqa: E402
import scaffold_java  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "scaffold_java.py")
TEMPLATE = os.path.join(SKILL, "assets", "maven-template")
DEFAULTS = os.path.join(SKILL, "references", "java-defaults.json")
PW_DEFAULTS = os.path.join(SKILL, "..", "af-gen-playwright", "references", "playwright-defaults.json")
POM_NS = {"m": "http://maven.apache.org/POM/4.0.0"}
TOKENS = ("__GROUP_ID__", "__ARTIFACT_ID__", "__BASE_PACKAGE__", "__base__", "__V_", "AF:DEPENDENCIES")


def defaults():
    with open(DEFAULTS, encoding="utf-8-sig") as f:
        return json.load(f)


def playwright_defaults():
    with open(PW_DEFAULTS, encoding="utf-8-sig") as f:
        return json.load(f)


def walk(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            out.append(os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, "/"))
    return sorted(out)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "demo-bot")

    def make(self, **kw):
        return scaffold_java.scaffold(self.out, "com.acme", "demo-bot", "com.acme.demo", **kw)

    def test_tokens_replaced(self):
        files = self.make()
        self.assertEqual(sorted(files), walk(self.out))
        base = os.path.join(self.out, "src", "main", "java", "com", "acme", "demo")
        self.assertTrue(os.path.isdir(base))
        for rel in ("App.java", "config/AppConfig.java", "core/Result.java", "core/Retry.java",
                    "core/LocatorSpec.java", "core/Locators.java", "core/Waits.java", "core/DriverFactory.java"):
            self.assertTrue(os.path.isfile(os.path.join(base, rel)), rel)
        test_base = os.path.join(self.out, "src", "test", "java", "com", "acme", "demo", "core")
        for rel in ("ResultTest.java", "RetryTest.java", "LocatorsFixtureTest.java", "LocatorsParamTest.java"):
            self.assertTrue(os.path.isfile(os.path.join(test_base, rel)), rel)
        self.assertTrue(read(os.path.join(base, "core", "Locators.java")).startswith("package com.acme.demo.core;"))
        for rel in files:
            self.assertNotIn("__base__", rel)
            text = read(os.path.join(self.out, rel))
            for tok in TOKENS:
                self.assertNotIn(tok, text, "%s in %s" % (tok, rel))
        for junk in ("pom-dependencies.xml", "target"):
            self.assertFalse(os.path.exists(os.path.join(self.out, junk)), junk)

    def test_dependencies_merged(self):
        self.make()
        d = defaults()
        pom_text = read(os.path.join(self.out, "pom.xml"))
        pom = ET.fromstring(pom_text)
        self.assertEqual(pom.find("m:groupId", POM_NS).text, "com.acme")
        self.assertEqual(pom.find("m:artifactId", POM_NS).text, "demo-bot")
        self.assertEqual(pom.find("m:properties/m:maven.compiler.release", POM_NS).text, str(d["java_release"]))
        deps = {e.find("m:artifactId", POM_NS).text: e.find("m:version", POM_NS)
                for e in pom.findall("m:dependencies/m:dependency", POM_NS)}
        for art in ("selenium-chrome-driver", "selenium-support"):
            self.assertEqual(deps[art].text, d["selenium"], art)
        self.assertEqual(deps["jackson-databind"].text, d["jackson"])
        self.assertEqual(deps["logback-classic"].text, d["logback"])
        self.assertIn("junit-jupiter", deps)
        bom = pom.find("m:dependencyManagement/m:dependencies/m:dependency", POM_NS)
        self.assertEqual((bom.find("m:artifactId", POM_NS).text, bom.find("m:version", POM_NS).text),
                         ("junit-bom", d["junit"]))
        plugins = {e.find("m:artifactId", POM_NS).text: e.find("m:version", POM_NS).text
                   for e in pom.findall("m:build/m:plugins/m:plugin", POM_NS)}
        self.assertEqual(plugins["maven-shade-plugin"], d["shade_plugin"])
        self.assertEqual(plugins["maven-surefire-plugin"], d["surefire_plugin"])
        self.assertIn("<mainClass>com.acme.demo.App</mainClass>", pom_text)

    def test_refuses_non_empty(self):
        os.makedirs(self.out)
        with open(os.path.join(self.out, "keep.txt"), "w") as f:
            f.write("x")
        with self.assertRaises(ValueError) as cm:
            self.make()
        self.assertIn("not empty", str(cm.exception))
        self.assertEqual(os.listdir(self.out), ["keep.txt"])
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, self.out, "--group", "com.acme",
                            "--artifact", "demo-bot", "--package", "com.acme.demo"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not empty", r.stderr)
        # an existing empty folder is fine
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        self.assertTrue(scaffold_java.scaffold(empty, "com.acme", "demo-bot", "com.acme.demo"))

    def test_bad_arguments_refused(self):
        for kw in ({"group_id": "com acme"}, {"artifact_id": "Demo Bot"}, {"base_package": "com.acme.Demo-x"},
                   {"base_package": "com..acme"}, {"flavor": "cobol"}):
            args = {"out_dir": self.out, "group_id": "com.acme", "artifact_id": "demo-bot",
                    "base_package": "com.acme.demo"}
            args.update(kw)
            with self.assertRaises(ValueError, msg=repr(kw)):
                scaffold_java.scaffold(**args)
            self.assertFalse(os.path.exists(self.out), repr(kw))

    def test_cli_scaffolds(self):
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, self.out, "--group", "com.acme",
                            "--artifact", "demo-bot", "--package", "com.acme.demo"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "pom.xml")))
        self.assertIn("pom.xml", r.stdout)

    def test_playwright_flavor_reads_its_own_defaults_file(self):
        # the pinned versions come from af-gen-playwright/references/playwright-defaults.json
        pw = playwright_defaults()
        sel = defaults()
        for key in sel:
            if key != "selenium":
                self.assertEqual(pw.get(key), sel[key], "playwright-defaults.json must repeat %s" % key)
        self.assertRegex(pw["playwright"], r"^1\.\d+\.\d+$")
        self.assertNotIn("selenium", pw)
        self.make(flavor="playwright")
        pom = ET.fromstring(read(os.path.join(self.out, "pom.xml")))
        deps = {e.find("m:artifactId", POM_NS).text: e.find("m:version", POM_NS)
                for e in pom.findall("m:dependencies/m:dependency", POM_NS)}
        self.assertEqual(deps["playwright"].text, pw["playwright"])
        for art in ("selenium-chrome-driver", "selenium-support"):
            self.assertNotIn(art, deps)

    def test_playwright_flavor_with_missing_defaults_file_is_refused_and_writes_nothing(self):
        missing = os.path.join(self.tmp.name, "nowhere", "playwright-defaults.json")
        flavors = dict(scaffold_java.FLAVORS, playwright=missing)
        with mock.patch.dict(scaffold_java.FLAVORS, flavors):
            with self.assertRaises(ValueError) as cm:
                self.make(flavor="playwright")
            self.assertIn("playwright-defaults.json", str(cm.exception))
            self.assertIn("does not exist", str(cm.exception))
            self.assertFalse(os.path.exists(self.out))
            self.assertEqual(scaffold_java.main([self.out, "--group", "com.acme", "--artifact", "demo-bot",
                                                 "--package", "com.acme.demo", "--flavor", "playwright"]), 1)
            self.assertFalse(os.path.exists(self.out))

    def test_playwright_overlay_files_and_tokens(self):
        files = self.make(flavor="playwright")
        self.assertEqual(sorted(files), walk(self.out))
        base = os.path.join(self.out, "src", "main", "java", "com", "acme", "demo")
        for rel in ("App.java", "config/AppConfig.java", "core/Result.java", "core/Retry.java",
                    "core/LocatorSpec.java", "core/Locators.java", "core/Waits.java", "core/BrowserFactory.java"):
            self.assertTrue(os.path.isfile(os.path.join(base, rel)), rel)
        self.assertFalse(os.path.exists(os.path.join(base, "core", "DriverFactory.java")))
        test_base = os.path.join(self.out, "src", "test", "java", "com", "acme", "demo", "core")
        for rel in ("ResultTest.java", "RetryTest.java", "LocatorsFixtureTest.java", "LocatorsParamTest.java"):
            self.assertTrue(os.path.isfile(os.path.join(test_base, rel)), rel)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "src", "test", "resources", "fixtures",
                                                    "template-fixture.html")))
        for rel in files:
            text = read(os.path.join(self.out, rel))
            for tok in TOKENS:
                self.assertNotIn(tok, text, "%s in %s" % (tok, rel))
            self.assertNotIn("org.openqa.selenium", text, rel)
        self.assertFalse(os.path.exists(os.path.join(self.out, "pom-dependencies.xml")))

    def test_playwright_cli_flavor(self):
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, self.out, "--group", "com.acme",
                            "--artifact", "demo-bot", "--package", "com.acme.demo", "--flavor", "playwright"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("core/BrowserFactory.java", r.stdout)

    def test_wrapper_files_present_and_executable_bit_kept(self):
        self.make()
        for rel in ("mvnw", "mvnw.cmd", ".mvn/wrapper/maven-wrapper.properties"):
            self.assertTrue(os.path.isfile(os.path.join(self.out, rel)), rel)
        props = read(os.path.join(self.out, ".mvn", "wrapper", "maven-wrapper.properties"))
        d = defaults()
        self.assertTrue(d["maven"].startswith("3.9."), d["maven"])
        self.assertIn("distributionType=only-script", props)
        self.assertIn("distributionUrl=https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/"
                      "%s/apache-maven-%s-bin.zip" % (d["maven"], d["maven"]), props)
        self.assertIn("distributionSha256Sum=" + d["maven_sha256"], props)
        tmpl = os.path.join(TEMPLATE, "common", "mvnw")
        mode = stat.S_IMODE(os.stat(os.path.join(self.out, "mvnw")).st_mode)
        if os.name == "nt":  # Windows has no executable bit: the mode must simply match the template's
            self.assertEqual(mode, stat.S_IMODE(os.stat(tmpl).st_mode))
        else:
            self.assertEqual(mode, 0o755)
        with open(os.path.join(self.out, "mvnw"), "rb") as f:
            self.assertNotIn(b"\r", f.read(), "mvnw must keep LF line endings")
        git = shutil.which("git")
        if git is None:
            return
        top = subprocess.run([git, "-C", SKILL, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                             timeout=60)
        if top.returncode != 0:
            return
        r = subprocess.run([git, "-C", os.path.dirname(tmpl), "ls-files", "-s", "--", "mvnw"],
                           capture_output=True, text=True, timeout=60)
        self.assertTrue(r.stdout.startswith("100755 "), "template mvnw must be 100755 in git: %r" % r.stdout)


class ParamContractTests(unittest.TestCase):
    """Locators.java and afcore.PARAM_RE must agree on what ${...} is a placeholder (step doc is authoritative)."""

    SAMPLES = ("${order_ref}", "${a1}", "${portal_credentials.username}", "${x.y_2}", "${Order_ref}", "${order-ref}",
               "${a.b.c}", "${1st}", "${}", "${ order_ref}", "${a.}", "${a.B}", "${_a}")

    FLAVOR = "selenium"

    def java_name_re(self):
        src = read(os.path.join(TEMPLATE, self.FLAVOR, "src", "main", "java", "__base__", "core", "Locators.java"))
        m = re.search(r'String NAME = "((?:[^"\\]|\\.)*)";', src)
        self.assertIsNotNone(m, "Locators.NAME not found")
        return re.compile(r"\$\{(" + m.group(1).replace("\\\\", "\\") + r")\}")

    def test_locator_param_names_match_afcore(self):
        java = self.java_name_re()
        for s in self.SAMPLES:
            self.assertEqual(bool(java.fullmatch(s)), bool(afcore.PARAM_RE.fullmatch(s)), s)
        self.assertTrue(java.fullmatch("${portal_credentials.username}"))
        self.assertFalse(java.fullmatch("${Order_ref}"))


class PlaywrightParamContractTests(ParamContractTests):
    """The Playwright Locators.java agrees with afcore.PARAM_RE exactly as the Selenium one does."""

    FLAVOR = "playwright"


def maven_gate(test):
    """Skip (with the reason) when Maven cannot run here, unless AF_REQUIRE_MAVEN=1 makes that a failure."""
    require = os.environ.get("AF_REQUIRE_MAVEN") == "1"
    if os.environ.get("AF_SKIP_MAVEN") == "1" and not require:
        test.skipTest("AF_SKIP_MAVEN=1")
    if shutil.which("java") is None:
        if require:
            test.fail("AF_REQUIRE_MAVEN=1 but java is not on PATH")
        test.skipTest("java is not on PATH; Maven test skipped")
    return require


def run_maven(project, *args, timeout=1800):
    return subprocess.run(afcore.maven_cmd(project) + list(args), cwd=project, env=afcore.maven_env(),
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                          timeout=timeout)


SUITES = ("core.ResultTest", "core.RetryTest", "config.AppConfigTest", "core.LocatorsFixtureTest",
          "core.LocatorsParamTest")


class MavenTests(unittest.TestCase):
    def test_mvn_test_passes_on_scaffold(self):
        require = maven_gate(self)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = os.path.join(tmp, "[x] ws", "demo-bot")  # brackets and a space, like the owner's workspace
            scaffold_java.scaffold(out, "com.acme", "demo-bot", "com.acme.demo")
            r = run_maven(out, "-q", "-B", "test")
            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-4000:])
            reports = os.path.join(out, "target", "surefire-reports")
            for name in SUITES:
                path = os.path.join(reports, "TEST-com.acme.demo.%s.xml" % name)
                self.assertTrue(os.path.isfile(path), name)
                suite = ET.parse(path).getroot()
                self.assertGreater(int(suite.get("tests")), 0, name)
                self.assertEqual((suite.get("failures"), suite.get("errors")), ("0", "0"), name)
                skipped = [(c.get("name"), s.get("message") or "")
                           for c in suite.iter("testcase") for s in c.findall("skipped")]
                for case, reason in skipped:
                    print("SKIPPED %s.%s: %s" % (name, case, reason), file=sys.stderr)
                if require and name.endswith("LocatorsFixtureTest"):
                    self.assertEqual(skipped, [], "AF_REQUIRE_MAVEN=1: Layer B self-tests must run, not skip")

    def test_playwright_scaffold_builds(self):
        require = maven_gate(self)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = os.path.join(tmp, "[x] ws", "demo-pw")
            scaffold_java.scaffold(out, "com.acme", "demo-pw", "com.acme.demo", flavor="playwright")
            r = run_maven(out, "-q", "-B", "test")
            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-4000:])
            reports = os.path.join(out, "target", "surefire-reports")
            for name in SUITES:
                path = os.path.join(reports, "TEST-com.acme.demo.%s.xml" % name)
                self.assertTrue(os.path.isfile(path), name)
                suite = ET.parse(path).getroot()
                self.assertGreater(int(suite.get("tests")), 0, name)
                self.assertEqual((suite.get("failures"), suite.get("errors")), ("0", "0"), name)
                skipped = [(c.get("name"), s.get("message") or "")
                           for c in suite.iter("testcase") for s in c.findall("skipped")]
                for case, reason in skipped:
                    print("SKIPPED %s.%s: %s" % (name, case, reason), file=sys.stderr)
                if require and name.endswith("LocatorsFixtureTest"):
                    self.assertEqual(skipped, [], "AF_REQUIRE_MAVEN=1: Layer B self-tests must run, not skip")
            suite = ET.parse(os.path.join(reports, "TEST-com.acme.demo.core.LocatorsFixtureTest.xml")).getroot()
            self.assertEqual(sum(1 for c in suite.iter("testcase") if c.get("name", "").startswith("tc000_")),
                             int(suite.get("tests")))

    @unittest.skipUnless(os.name == "nt", "mvnw.cmd is the Windows wrapper")
    def test_wrapper_cmd_runs_in_bracket_path(self):
        # Cheap check of the patched mvnw.cmd alone (-LiteralPath): it reads the properties from a [x] path and
        # starts the pinned Maven. The full build in such a path is test_mvn_test_passes_on_scaffold.
        maven_gate(self)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = os.path.join(tmp, "a[x]b", "demo-bot")
            scaffold_java.scaffold(out, "com.acme", "demo-bot", "com.acme.demo")
            r = run_maven(out, "-B", "-v", timeout=900)
            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-4000:])
            self.assertIn("Apache Maven " + defaults()["maven"], r.stdout)


if __name__ == "__main__":
    unittest.main()
