import contextlib
import importlib.util
import io
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import leak_check  # noqa: E402
from html import escape as html_escape  # noqa: E402

# Synthetic recorded values only (invented for these tests).
OTP = "735-9921"
USER = "user-x1"
EMAIL = "pat.doe@mail.example.test"


def load_reference(name):
    """A test-only module of this folder (_reference_pre8b.py, _reference_8c91333.py, _fuzz8b.py), by path."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def event(**kw):
    base = {"eventType": "Web Click", "tagName": "INPUT"}
    base.update(kw)
    return base


def journey(*actions):
    return {"browser": "Google Chrome", "URL": "https://portal.example.test/login.asp?x=1",
            "actions": list(actions)}


class CollectJourneyTests(unittest.TestCase):
    def test_values_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(eventType="Web Set Value", id="Account_ID", value=USER),
            {"eventType": "Web Set Value", "value": " %s " % OTP}))
        self.assertIn(USER, got)
        self.assertIn(OTP, got)

    def test_ignores_short_and_boolean(self):
        got = leak_check.collect_from_journey(journey(
            event(value="abc"), event(value="true"), event(value="False"), event(value="null"),
            event(value="None"), event(value="   "), event(value="abcd")))
        self.assertEqual(got, {"abcd"})

    def test_text_predicate_literals_collected(self):
        got = leak_check.collect_from_journey(journey(event(
            xPath="//td[text()='Visit 2026-01-02']",
            allPossibleXPaths=["//*[@id=\"Account_ID\"]", "//input[@name='Account_Name']",
                               "//td[contains(text(),'Jane Roe')]",
                               "//tr[td[normalize-space()=\"Rowan Pike\"]]"])))
        self.assertEqual(got, {"Jane Roe", "Visit 2026-01-02", "Rowan Pike"})

    def test_kept_text_predicates_not_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="BUTTON", stepName="Sign In", allPossibleXPaths=[
                "//button[text()='Sign In']", "//h2[contains(text(),'Forgot Password')]",
                "//*[contains(text(),'Continue')]", "//label[@title='Help Text']"])))
        self.assertEqual(got, set())

    def test_star_tag_uses_event_tag(self):
        # '*' falls back to tagName: INPUT is not a keep tag, so the literal is collected
        got = leak_check.collect_from_journey(journey(
            event(tagName="INPUT", xPath="//*[text()='Continue']"),
            event(tagName="TD", xPath="//*[@title='Jane Roe']")))
        self.assertEqual(got, {"Continue", "Jane Roe"})

    def test_title_literal_uses_text_rule(self):
        got = leak_check.collect_from_journey(journey(event(allPossibleXPaths=[
            "//span[@title='Jane Roe']", "//h2[@title='Results']", "//th[contains(@title,'MRN 4410')]"])))
        self.assertEqual(got, {"Jane Roe", "MRN 4410"})

    def test_xpath_value_and_text_like_attributes(self):
        got = leak_check.collect_from_journey(journey(event(allPossibleXPaths=[
            "//input[@value='abcd-x']", "//input[@aria-label='Jane Roe']", "//button[@aria-label='Close Dialog']",
            "//img[@alt='Rowan Pike']", "//input[@placeholder='Search here']", "//label[@placeholder='Your Name']",
            "//option[@value='Kim Lee']"])))
        self.assertEqual(got, {"abcd-x", "Jane Roe", "Rowan Pike", "Search here", "Kim Lee"})

    def test_dynamic_ids_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(id="row_884213", name="Account_ID", className="cell deadbeef42"),
            event(id="Account_ID", name="fld_20260117", className="login-text"),
            event(allPossibleXPaths=["//div[@data-key='a1b2c3d4e5']", "//input[@name='Account_ID']",
                                     "//div[contains(@id,'grid_99812')]"])))
        self.assertEqual(got, {"row_884213", "cell deadbeef42", "deadbeef42", "fld_20260117", "a1b2c3d4e5",
                               "grid_99812"})

    def test_dynamic_tokens_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(className="cell deadbeef42 wide", id="main row_77312", name="grp f00dcafe99")))
        self.assertEqual(got, {"deadbeef42", "row_77312", "f00dcafe99", "cell deadbeef42 wide",
                               "main row_77312", "grp f00dcafe99"})

    def test_unsafe_stepname_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(stepName="User ID"), event(stepName="Jane Roe 0412"), event(stepName=EMAIL),
            event(stepName="A very long step name that goes beyond thirty one chars"),
            event(tagName="H2", stepName="Results"), event(tagName="SELECT", stepName="State"),
            event(tagName="TD", stepName="Rowan Pike"), event(tagName="A", stepName="Open Chart"),
            event(tagName="DIV", stepName="Abc"), {"stepName": "Kim Lee Ray"}))
        self.assertEqual(got, {"Jane Roe 0412", EMAIL, "A very long step name that goes beyond thirty one chars",
                               "Rowan Pike", "Open Chart", "Kim Lee Ray"})

    def test_linktext_visible_text(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="A", linkText="&lt;div class=&quot;b&quot;&gt;LOG IN&lt;/div&gt;\n"),
            event(tagName="A", linkText="&lt;span&gt;Ref 4471-22&lt;/span&gt;"),
            event(tagName="A", linkText="&lt;b&gt;%s&lt;/b&gt;" % EMAIL)))
        # link text is data: even a UI word like "LOG IN" is collected
        self.assertEqual(got, {"LOG IN", "Ref 4471-22", EMAIL})

    def test_link_text_is_data(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="A", linkText="&lt;span&gt;Jane Roe&lt;/span&gt;"),
            event(tagName="A", xPath="//a[text()='Rowan Pike']"),
            event(tagName="SPAN", allPossibleXPaths=["//a[contains(.,'Kim Lee')]"])))
        self.assertEqual(got, {"Jane Roe", "Rowan Pike", "Kim Lee"})
        self.assertEqual(leak_check.collect_from_html("<table><tr><td><a href='/p'>Jane Roe</a></td></tr></table>"),
                         {"Jane Roe"})

    def test_css_selector_literals_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="TD", cssSelector="td[abbr='Quinn Vale']"),
            event(cssSelector="div[data-name='Rowan Pike'] > span.cell"),
            event(cssSelector="input[value='abcd-x']"),
            event(cssSelector="span[title='Jane Roe']"),           # text attribute on a non-keep tag
            event(cssSelector="th[title='Results']"),              # kept by the text rule
            event(cssSelector="input[name='Account_ID'][type=text]"),  # stable locator attributes
            event(cssSelector="input[aria-describedby='hint_88213']"),  # stable attribute, dynamic value
            event(cssSelector="td.patient-row.deadbeef42 #grid_77231"),
            event(cssSelector="td[abbr='Kim Lee")))                # unterminated: collected anyway
        self.assertEqual(got, {"Quinn Vale", "Rowan Pike", "abcd-x", "Jane Roe", "hint_88213", "deadbeef42",
                               "grid_77231", "Kim Lee"})
        self.assertEqual(list(leak_check.css_literals("form#f input[name=q][type='text']", "input")),
                         [("name", "input", "q"), ("type", "input", "text")])
        self.assertEqual(leak_check.css_tokens("td.a.b-c[title='x.y'] #main"), ["a", "b-c", "main"])

    def test_css_stable_set_matches_xpath(self):
        # for and role are stable locator attributes (same set as XPath strategies): not collected
        got = leak_check.collect_from_journey(journey(
            event(cssSelector="div[role='button'] > span:nth-of-type(2)"),
            event(tagName="LABEL", cssSelector="label[for='chkRemember']"),
            event(cssSelector="div[role='row_88213']")))  # still collected when dynamic
        self.assertEqual(got, {"row_88213"})

    def test_role_for_and_descriptive_aria_are_data_unless_stable(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="TD", cssSelector="td[role='Jane Roe']"),
            event(tagName="LABEL", cssSelector="label[for='Kim Lee']"),
            event(tagName="DIV", cssSelector="div[aria-valuetext='Rowan Pike']"),
            event(tagName="DIV", cssSelector="div[aria-description='Ann Bell Chart']"),
            event(tagName="TD", allPossibleXPaths=["//td[@role='Quinn Vale']", "//td[@role='gridcell']"]),
            event(tagName="LABEL", xPath="//label[@for='Mia Sol']"),
            event(tagName="DIV", allPossibleXPaths=["//div[@aria-valuetext='Ivy Moss']",
                                                   "//div[@aria-roledescription='Eli Park slide']",
                                                   "//div[@aria-placeholder='Zoe Hart']"]),
            event(tagName="LABEL", allPossibleXPaths=["//label[@for='chkRemember']", "//div[@role='row button']"])))
        self.assertEqual(got, {"Jane Roe", "Kim Lee", "Rowan Pike", "Ann Bell Chart", "Quinn Vale", "Mia Sol",
                               "Ivy Moss", "Eli Park slide", "Zoe Hart"})

    def test_css_quoted_and_pseudo_arguments_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="TD", cssSelector="td:has-text('Quinn Vale')"),
            event(tagName="TD", cssSelector="td:-soup-contains(Rowan Pike)"),
            event(tagName="TH", cssSelector="th:has-text('Results')"),            # kept by the text rule
            event(tagName="LI", cssSelector="li:nth-child(2n+1):not(.x)")))      # structural arguments
        self.assertEqual(got, {"Quinn Vale", "Rowan Pike"})

    def test_double_escaped_link_text(self):
        self.assertEqual(leak_check.visible_text("&amp;lt;span&amp;gt;Jane Roe&amp;lt;/span&amp;gt;"), "Jane Roe")
        got = leak_check.collect_from_journey(journey(
            event(tagName="A", linkText="&amp;lt;b&amp;gt;Kim Lee&amp;lt;/b&amp;gt;")))
        self.assertEqual(got, {"Kim Lee"})

    def test_iframe_xpath_literals_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(iframeXPath="//iframe[@id='frame_77812']"),
            event(iframeXPath="//iframe[@title='Jane Roe Chart']"),
            event(iframeXPath="//iframe[@id='Login2FA-IFrame']"),
            event(iframeXPath="//*[@name='Login2FA-IFrame']")))
        self.assertEqual(got, {"frame_77812", "Jane Roe Chart"})

    def test_url_query_values_collected(self):
        j = {"URL": "https://portal.example.test/view.asp?mrn=MRN%2044102&name=Jane+Roe&x=1&flag=true&e="
                    "#tab=Visit%20Notes", "actions": []}
        # decoded and raw-as-written
        self.assertEqual(leak_check.collect_from_journey(j), {"MRN 44102", "MRN%2044102", "Jane Roe", "Jane+Roe",
                                                              "Visit Notes", "Visit%20Notes"})
        self.assertEqual(leak_check.collect_from_journey({"URL": "https://portal.example.test/a#top"}), set())
        self.assertEqual(leak_check.collect_from_journey({"URL": "http://[bad/x?k=Rowan%20Pike"}),
                         {"Rowan Pike", "Rowan%20Pike"})

    def test_url_dynamic_path_segments(self):
        got = leak_check.collect_from_journey({"URL": "https://portal.example.test/patients/884213/view"
                                                      "#/referral/a1b2c3d4e5/notes", "actions": [
            {"URL": "https://portal.example.test/r/%2F77123x#/case/55421?tab=Notes%20Here"}]})
        self.assertEqual(got, {"884213", "a1b2c3d4e5", "%2F77123x", "/77123x", "55421", "Notes Here",
                               "Notes%20Here"})

    def test_safelinks_inner_query_collected(self):
        inner = "https://mail.example.test/open?user=pat.doe%40mail.example.test&sdata=AbCdEf123#ref=Zz99Qq"
        outer = ("https://nam02.safelinks.protection.outlook.com/?url=" + urllib.parse.quote(inner, safe="")
                 + "&data=05%7C01%7Cqx&reserved=0")
        got = leak_check.collect_from_journey({"URL": outer, "actions": []})
        for v in ("pat.doe@mail.example.test", "pat.doe%40mail.example.test", "AbCdEf123", "Zz99Qq",
                  "05|01|qx", "05%7C01%7Cqx", inner):
            self.assertIn(v, got)
        self.assertNotIn("0", got)

    def test_missing_fields_and_bad_shapes(self):
        self.assertEqual(leak_check.collect_from_journey({}), set())
        self.assertEqual(leak_check.collect_from_journey({"actions": None}), set())
        self.assertEqual(leak_check.collect_from_journey(
            {"actions": ["x", None, 3, {"value": 12345}, {"value": None}, {"allPossibleXPaths": [None, 7]},
                         {"className": 5, "URL": 9, "stepName": None}]}),
            {"12345"})


class CollectHtmlTests(unittest.TestCase):
    def test_html_text_nodes_collected(self):
        html = ("<html><head><title>Portal</title><script>var secret='zzzz';</script></head><body>"
                "<!-- note qqqq -->"
                "<table><tr><th>Patient</th><td>Jane Roe</td></tr></table>"
                "<p>Born 1990-02-03 <b>x</b> Rowan Pike</p>"
                "<input type='text' value='%s'><option value='keep'>Texas</option>"
                "<h1>Order 5521</h1></body></html>" % USER)
        got = leak_check.collect_from_html(html)
        self.assertIn("Jane Roe", got)
        self.assertIn("Born 1990-02-03", got)
        self.assertIn("Rowan Pike", got)
        self.assertIn(USER, got)
        self.assertIn("keep", got)
        self.assertIn("Order 5521", got)
        for kept in ("Portal", "Patient", "Texas", "zzzz", "qqqq", "secret"):
            self.assertFalse(any(kept in v for v in got), kept)

    def test_kept_label_text_not_collected(self):
        got = leak_check.collect_from_html("<form><label for='u'>User ID</label><input id='u'>"
                                           "<button>Sign In</button><h3>Forgot Password</h3></form>")
        self.assertEqual(got, set())

    def test_whitespace_collapsed_text(self):
        got = leak_check.collect_from_html("<td>Jane\n     Roe</td>")
        self.assertEqual(got, {"Jane\n     Roe", "Jane Roe"})

    def test_html_attributes_collected(self):
        got = leak_check.collect_from_html(
            "<img alt='Jane Roe' src='/img/a.png?u=Rowan%20Pike'><button title='Close'>x</button>"
            "<input placeholder='Search text' aria-label='Kim Lee'><h2 title='Results'>y</h2>"
            "<a href='https://portal.example.test/p/884213/view?mrn=MRN-5521&amp;t=1'>z</a>"
            "<div id='row_99812' class='cell deadbeef42 big' data-key='k-12345' data-x='plain words'>w</div>"
            "<span id='main' class='plain'>v</span>")
        # attr_literal_kind on every value: a dynamic href / class value is collected whole as well
        self.assertEqual(got, {"Jane Roe", "Rowan Pike", "Rowan%20Pike", "Search text", "Kim Lee", "884213",
                               "MRN-5521", "row_99812", "deadbeef42", "k-12345", "cell deadbeef42 big",
                               "https://portal.example.test/p/884213/view?mrn=MRN-5521&t=1", "plain words"})

    def test_html_data_attributes_are_data_unless_test_hook(self):
        got = leak_check.collect_from_html(
            "<tr data-patient='Rowan Pike' data-kind='referral' data-testid='inbox-row' data-qa='row_88213'>"
            "<td data-cy='name-cell' data-automation-id='cell' data-test='c' data-test-id='cell-a'>x</td></tr>")
        self.assertEqual(got, {"Rowan Pike", "referral", "row_88213"})

    def test_html_unlisted_aria_is_text(self):
        got = leak_check.collect_from_html(
            "<div aria-braillelabel='Jane Roe' aria-brailleroledescription='Kim Lee' aria-foo='Rowan Pike'"
            " aria-keyshortcuts='Alt Shift' aria-expanded='false' aria-controls='panelMain'>x</div>"
            "<button aria-braillelabel='Close Dialog' data-testid='Ivy Moss'>Close</button>")
        self.assertEqual(got, {"Jane Roe", "Kim Lee", "Rowan Pike", "Alt Shift", "Ivy Moss"})

    def test_journey_unlisted_aria_is_text(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="DIV", allPossibleXPaths=["//div[@aria-braillelabel='Jane Roe']",
                                                   "//div[@aria-controls='panelMain']"]),
            event(tagName="DIV", cssSelector="div[aria-foo='Kim Lee']"),
            event(tagName="BUTTON", cssSelector="button[aria-braillelabel='Close Dialog']")))
        self.assertEqual(got, {"Jane Roe", "Kim Lee"})
        self.assertEqual([k for k, _, _ in leak_check.xpath_literals("//div[@aria-foo='x']", "div")], ["text"])

    def test_journey_data_attributes_are_data_unless_test_hook(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="DIV", allPossibleXPaths=["//div[@data-kind='referral']", "//button[@data-testid='save']",
                                                   "//tr[@data-qa='inbox-row']"]),
            event(tagName="DIV", cssSelector="div[data-patient='Rowan Pike']"),
            event(tagName="BUTTON", cssSelector="button[data-testid='login-btn']"),
            event(tagName="BUTTON", cssSelector="button[data-cy='row_99812']")))
        self.assertEqual(got, {"referral", "Rowan Pike", "row_99812"})
        for attr in ("data-testid", "data-test", "data-test-id", "data-qa", "data-cy", "data-automation-id"):
            self.assertTrue(leak_check.css_attr_is_stable(attr), attr)
        self.assertFalse(leak_check.css_attr_is_stable("data-kind"))

    def test_html_attributes_follow_attr_literal_kind(self):
        # gate parity (ruling 2026-11-22): the same predicate as the converters, on every attribute of every element
        got = leak_check.collect_from_html(
            "<td role='Jane Roe'>a</td><div role='button'>b</div><div role='row gridcell'>c</div>"
            "<label for='Kim Lee'>Name</label><label for='chkRemember'>Remember</label>"
            "<div aria-valuetext='Rowan Pike' aria-describedby='hint_88213' aria-valuenow='7'>d</div>"
            "<div aria-roledescription='Eli Park slide' aria-placeholder='Zoe Hart'>e</div>"
            "<button aria-roledescription='Close Dialog'>Close</button>"
            "<input name='fld_20260117' type='text'><input name='Account_ID'>"
            "<input name='grp f00dcafe99'>"
            "<div onclick='openRow(884213)' style='color:red'>f</div>")
        self.assertEqual(got, {"Jane Roe", "Kim Lee", "Rowan Pike", "hint_88213", "Eli Park slide", "Zoe Hart",
                               "fld_20260117", "grp f00dcafe99", "f00dcafe99", "openRow(884213)"})

    def test_html_url_attributes_collected_by_url_rules(self):
        got = leak_check.collect_from_html(
            "<a href='patients/77123/chart?tab=Notes#sec=Visit'>x</a>"
            "<iframe src='/frame/a1b2c3d4e5/view'></iframe><a href='/plain/path'>y</a>")
        self.assertEqual(got, {"77123", "Notes", "Visit", "a1b2c3d4e5",
                               "patients/77123/chart?tab=Notes#sec=Visit", "/frame/a1b2c3d4e5/view"})

    def test_page_parser_is_public(self):
        p = leak_check.PageParser()
        p.feed("<div><span>x")
        self.assertEqual(p.current_tag(), "span")

    def test_sanitizer_text_marker_is_not_data(self):
        # fix round 3: the sanitizer's own marker [text] is an ignored word (like true/false/null/none)
        self.assertEqual(leak_check.collect_from_html("<td>[text]</td><td> [TEXT] </td>"), set())
        self.assertIn("[text]", leak_check.IGNORED)

    def test_entities_unescaped(self):
        got = leak_check.collect_from_html("<div>Jane &amp; Roe</div>")
        self.assertEqual(got, {"Jane & Roe"})


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="leak[x] ")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.write("01-Resources/raw/journey.json", "\ufeff" + json.dumps(journey(
            event(eventType="Web Set Value", id="Account_ID", value=USER),
            event(eventType="Web Set Value", value=OTP))))
        self.write("01-Resources/raw/page.html", "<div>%s</div><label>User ID</label>" % EMAIL)

    def p(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def write(self, rel, text):
        path = self.p(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = leak_check.main(["leak_check.py"] + list(args))
        return code, out.getvalue()

    def test_collect_recorded_values(self):
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(vals, {USER, OTP, EMAIL})

    def test_clean_project(self):
        self.write("step-document.json", json.dumps({"schema": "af-stepdoc/1", "label": "User ID",
                                                     "value": "${user_id}"}))
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(leak_check.scan(self.root, vals), [])
        self.assertEqual(self.run_cli(self.root)[0], 0)

    def test_finds_value_in_stepdoc(self):
        self.write("step-document.json", json.dumps({"schema": "af-stepdoc/1", "value": OTP}))
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        fs = leak_check.scan(self.root, vals)
        self.assertEqual(len(fs), 1)
        f = fs[0]
        self.assertEqual((f.code, f.severity, f.path), ("LK1", "error", "step-document.json"))
        k = sorted(vals).index(OTP) + 1
        self.assertEqual(f.message, "recorded value #%d (length %d) found" % (k, len(OTP)))

    def test_each_file_value_pair_once(self):
        self.write("src/A.java", "%s %s %s" % (USER, USER, EMAIL))
        self.write("notes.md", USER)
        with open(self.p("image.png"), "wb") as f:  # binary (a NUL in the first bytes): never scanned
            f.write(bytes([0x89, 0x50, 0x4E, 0x47, 0, 0]) + USER.encode("ascii"))
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        got = sorted((f.path, f.message) for f in leak_check.scan(self.root, vals))
        self.assertEqual([p for p, _ in got], ["notes.md", "src/A.java", "src/A.java"])
        self.assertEqual(len(set(got)), 3)

    def test_ignores_raw_dir(self):
        self.write("01-Resources/raw/copy.txt", USER)
        self.write("01-Resources/raw/sub/deeper/copy.log", USER)
        self.write("03-Implementation/app/pom.xml", "<project/>")
        self.write("03-Implementation/app/target/out.txt", USER)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(leak_check.scan(self.root, vals), [])

    def test_scans_everything_but_raw_inputs_and_maven_build_output(self):
        # final review item 5: no bare-name skips; only <root>/01-Resources/raw and a Maven project's target/
        poms = ("03-Implementation/app/pom.xml",)
        leaks = ("x/raw/also.txt", "target/out.txt", ".git/COMMIT_EDITMSG", "node_modules/pkg/f.js",
                 ".venv/lib/f.py", "src/__pycache__/f.txt", "raw/top.txt", "01-Resources/raw2/n.txt",
                 "01-Resources/sanitized/raw/n.txt", "03-Implementation/notmaven/target/x.txt",
                 "03-Implementation/app/src/target/c.txt", "03-Implementation/app/raw/d.txt")
        for rel in poms:
            self.write(rel, "<project/>")
        for rel in leaks:
            self.write(rel, USER)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, vals)), sorted(leaks))

    def test_maven_target_skipped_in_every_module_of_a_maven_project(self):
        self.write("03-Implementation/java-selenium/pom.xml", "<project/>")
        self.write("03-Implementation/java-selenium/target/surefire-reports/TEST-a.xml", USER)
        self.write("03-Implementation/java-selenium/mod/pom.xml", "<project/>")
        self.write("03-Implementation/java-selenium/mod/target/classes/b.properties", USER)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(leak_check.scan(self.root, vals), [])
        self.write("03-Implementation/java-selenium/target-notes.md", USER)   # a file, not the build folder
        self.assertEqual([f.path for f in leak_check.scan(self.root, vals)],
                         ["03-Implementation/java-selenium/target-notes.md"])

    def test_every_extension_and_no_extension_is_scanned(self):
        names = ("run.bat", "x.cmd", "a.ps1", "b.sh", "q.sql", "c.ini", "d.cfg", "e.conf", ".env", "f.toml", "g.tsv",
                 "h.log", "K.kt", "mvnw", "Dockerfile", "notes", "my.weird.ext")
        for n in names:
            self.write("scripts/" + n, "echo %s" % USER)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        got = sorted(f.path for f in leak_check.scan(self.root, vals))
        self.assertEqual(got, sorted("scripts/" + n for n in names))

    def test_binary_files_are_not_scanned_text_after_the_probe_is(self):
        nul, user = bytes(1), USER.encode("ascii")
        with open(self.p("a.jar"), "wb") as f:
            f.write(b"PK" + bytes([3, 4]) + nul + nul + user)
        with open(self.p("big.log"), "wb") as f:          # the first 8 KB is text: scanned as text, NUL later or not
            f.write(b"a" * 9000 + user + nul + nul)
        with open(self.p("utf16.dat"), "wb") as f:        # NULs everywhere, but a BOM says text
            f.write((chr(0xFEFF) + USER).encode("utf-16"))
        with open(self.p("nul_early.bin"), "wb") as f:    # NUL inside the probe: binary
            f.write(b"x" * 100 + nul + user)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, vals)), ["big.log", "utf16.dat"])
        self.assertTrue(leak_check.is_text_file(self.p("utf16.dat")))
        self.assertFalse(leak_check.is_text_file(self.p("a.jar")))

    def test_ignores_short_and_boolean(self):
        self.write("01-Resources/raw/j2.json", json.dumps(journey(
            event(value="abc"), event(value="true"), event(value="none"))))
        self.write("step-document.json", json.dumps({"a": "abc", "b": True, "c": None, "d": "none"}))
        code, out = self.run_cli(self.root)
        self.assertEqual(code, 0, out)

    def test_reports_never_print_value(self):
        self.write("03-Implementation/src/Login.java", 'String u = "%s"; String o = "%s";' % (USER, OTP))
        self.write("doc.yaml", "mail: %s" % EMAIL)
        code, out = self.run_cli(self.root)
        self.assertEqual(code, 1)
        self.assertIn("LK1 error 03-Implementation/src/Login.java: recorded value #", out)
        self.assertIn("LK1 error doc.yaml: recorded value #", out)
        self.assertEqual(out.count("LK1 error"), 3)
        for v in (USER, OTP, EMAIL):
            self.assertNotIn(v, out)

    def test_raw_override(self):
        other = os.path.join(self.tmp, "elsewhere")
        os.makedirs(other)
        with open(os.path.join(other, "j.json"), "w", encoding="utf-8") as f:
            json.dump(journey(event(value="zq-secret-77")), f)
        self.write("README.md", "zq-secret-77 and %s" % USER)
        code, out = self.run_cli(self.root, "--raw", other)
        self.assertEqual(code, 1)
        self.assertEqual(out.count("LK1 error README.md"), 1)
        self.assertNotIn("zq-secret-77", out)

    def test_raw_override_inside_root_is_skipped(self):
        self.write("inputs/j.json", json.dumps(journey(event(value="zq-secret-77"))))
        code, out = self.run_cli(self.root, "--raw", self.p("inputs"))
        self.assertEqual(code, 0, out)

    def test_malformed_raw_json_fails_closed(self):
        self.write("01-Resources/raw/broken.json", '{"actions": [ {"value": "%s"' % USER)
        code, out = self.run_cli(self.root)
        self.assertEqual(code, 1)
        self.assertIn("LK0 error", out)
        self.assertNotIn(USER, out)

    def test_escaped_forms_detected(self):
        quoted, amp, mail = 'Jane "JR" Roe', "Tom & Jerry's", "pat.doe@mail.example.test"
        self.write("01-Resources/raw/esc.json", json.dumps(journey(
            event(value=quoted), event(value=amp), event(value=mail))))
        self.write("a.json", json.dumps({"v": quoted}))
        self.write("b.html", "<p>%s</p>" % html_escape(amp))
        self.write("c.txt", "https://x.example.test/?u=" + urllib.parse.quote(mail, safe=""))
        self.write("d.md", "%s and %s" % (amp, html_escape(amp)))
        for rel in ("a.json", "b.html", "c.txt"):
            with open(self.p(rel), encoding="utf-8") as f:
                body = f.read()
            self.assertFalse(any(v in body for v in (quoted, amp, mail)), rel)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        fs = leak_check.scan(self.root, vals)
        self.assertEqual(sorted(f.path for f in fs), ["a.json", "b.html", "c.txt", "d.md"])
        code, out = self.run_cli(self.root)
        for v in (quoted, amp, mail, json.dumps(quoted)[1:-1], html_escape(amp),
                  urllib.parse.quote(mail, safe="")):
            self.assertNotIn(v, out)

    def test_quote_plus_and_xml_escape_forms(self):
        self.write("01-Resources/raw/p2.html", "<td>Rowan Pike Jr</td><td>Jane's Chart</td><td>Tom & Kim's</td>")
        self.write("a.txt", "q=Rowan+Pike+Jr")
        self.write("b.xml", "<v>Jane&apos;s Chart</v>")
        self.write("c.xml", "<v>Jane&#39;s Chart</v>")
        self.write("d.xml", "<v>Tom &amp; Kim's</v>")
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, vals)),
                         ["a.txt", "b.xml", "c.xml", "d.xml"])

    def test_canonical_form_searched(self):
        # fix round 2: canon(file text) is searched for canon(value), once per (file, value) pair
        self.write("a.txt", "id=Kim%252BLee")
        self.write("b.html", "<input id='Kim%20%26amp%3Bamp%3B%20Lee'>")
        self.write("c.md", "Rowan\n   Pike and again Rowan  Pike, Rowan%20Pike")
        self.write("d.txt", "O&amp;#x27;Neil Ray")
        self.write("e.txt", "Kim Leeway")  # canon substring rule: still a hit (fails closed)
        self.write("f.txt", "nothing to see")
        fs = leak_check.scan(self.root, {"Kim Lee", "Kim & Lee", "Rowan Pike", "O'Neil Ray"})
        got = sorted((f.path, f.message) for f in fs)
        self.assertEqual(sorted(p for p, _ in got), ["a.txt", "b.html", "c.md", "d.txt", "e.txt"])
        self.assertEqual(len(set(got)), len(got))

    def test_owner_literal_exempts_canonical_variants(self):
        # fix round 3 (probe6): a collected sibling differing only by whitespace or '+' is exempt too
        raw = "<td>Patient\n    Name</td><td>Referral+Status</td>"
        vals = leak_check.collect_from_html(raw)
        self.assertIn("Patient\n    Name", vals)
        self.assertIn("Referral+Status", vals)
        self.write("stepdoc.json", '{"owner_literals": ["Patient Name", "Referral Status"],'
                                   ' "x": "Patient Name / Referral Status"}')
        self.assertEqual(leak_check.scan(self.root, vals, owner_literals={"Patient Name", "Referral Status"}), [])
        # without the literals both are found; a literal that only shares a prefix exempts nothing
        self.assertEqual(len(leak_check.scan(self.root, vals)), 3)
        self.assertEqual(len(leak_check.scan(self.root, vals, owner_literals={"Patient"})), 3)

    def test_value_matcher_is_the_scan_matching(self):
        m = leak_check.ValueMatcher({"Kim Lee", "Rowan Pike", "Patient Name"}, owner_literals={"Patient Name"})
        self.assertEqual(m.values, ["Kim Lee", "Rowan Pike"])
        self.assertEqual(m.hits("id=Kim%252BLee"), [0])
        self.assertEqual(m.hits("Rowan+Pike and Kim &amp; x"), [1])
        self.assertEqual(m.hits("Patient Name"), [])
        # the indexed path (many values) gives the same answers as the plain one
        many = {"typed-%05d" % i for i in range(3000)} | {"Kim Lee"}
        big = leak_check.ValueMatcher(many)
        text = "x typed-00042 y Kim%20Lee z typed%2D00007"
        self.assertEqual(sorted(big.values[k] for k in big.hits(text)), ["Kim Lee", "typed-00007", "typed-00042"])
        # both index search paths (str.find per prefix, and the per-position scan) give the same answers
        with mock.patch.object(leak_check, "_FIND_BY_PREFIX", 0):
            self.assertEqual(sorted(big.values[k] for k in big.hits(text, html=True)),
                             ["Kim Lee", "typed-00007", "typed-00042"])
        varied = leak_check.ValueMatcher({"v%04d-%s" % (i, chr(97 + i % 26) * 3) for i in range(400)})
        sample = "a v0007-hhh b v0399-jjj c v0400-kkk"
        fast = varied.hits(sample)
        with mock.patch.object(leak_check, "_FIND_BY_PREFIX", 10 ** 6):
            self.assertEqual(varied.hits(sample), fast)
        self.assertEqual([varied.values[k] for k in fast], ["v0007-hhh", "v0399-jjj"])

    def test_html_rendered_text_matched(self):
        # fix round 4: for .html/.htm, the text a browser shows is matched too (inline tags join with no separator)
        self.write("a.html", "<label>Kim<b></b> Lee</label>")
        self.write("b.html", "<option>Kim<wbr> Lee</option>")
        self.write("c.htm", "<option>Kim<x-y></x-y> Lee</option>")
        self.write("d.html", "<p>Kim<!-- x --><script>1</script><style>p{}</style> Lee</p>")
        self.write("e.txt", "<label>Kim<b></b> Lee</label>")  # not HTML: no rendered view
        self.write("f.html", "<p>Kim<br>Lee</p>")              # br: the spaced view
        fs = leak_check.scan(self.root, {"Kim Lee"})
        self.assertEqual(sorted(f.path for f in fs), ["a.html", "b.html", "c.htm", "d.html", "f.html"])
        # owner literals exempt in the rendered view as well
        self.assertEqual(leak_check.scan(self.root, {"Kim Lee"}, owner_literals={"Kim Lee"}), [])

    def test_html_every_tag_boundary_joins_and_spaces(self):
        # fix round 5: no inline-tag list. Every tag boundary is matched both ways: joined with no separator
        # (view J) and as one space (view S). So "KimLee" and "Kim Lee" are both found across cells as well as
        # across inline tags. This over-matches on purpose (fails closed). The page's own per-cell values
        # ("Kim", "Lee") are shorter than MIN_LEN and are never collected.
        self.write("cells.html", "<table><tr><td>Kim</td><td>Lee</td></tr></table>")
        self.write("inline.html", "<p><b>Kim</b><b>Lee</b></p>")
        self.write("plain.txt", "<p><b>Kim</b><b>Lee</b></p>")  # not HTML: no rendered views
        self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, {"KimLee"})), ["cells.html", "inline.html"])
        self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, {"Kim Lee"})), ["cells.html", "inline.html"])
        self.assertEqual(leak_check.collect_from_html("<table><tr><td>Kim</td><td>Lee</td></tr></table>"), set())

    def test_html_probe9_inline_level_elements(self):
        # fix round 5 (probe9/probe10): label, img, input, button, del, ins, select, textarea and </br> inside text
        files = {"label.html": "<label>Kim<label></label>Lee</label>", "img.html": "<label>Kim<img src='x'>Lee</label>",
                 "input.html": "<label>Kim<input type='hidden'>Lee</label>",
                 "button.html": "<label>Kim<button></button>Lee</label>", "del.html": "<button>Kim<del></del>Lee</button>",
                 "ins.html": "<p>Kim<ins></ins>Lee</p>", "select.html": "<p>Kim<select></select>Lee</p>",
                 "textarea.html": "<p>Kim<textarea></textarea>Lee</p>", "endbr.html": "<label>Kim</br>Lee</label>",
                 "page.xhtml": "<p>Kim<del></del>Lee</p>", "page.mhtml": "<p>Kim<del></del>Lee</p>"}
        for name, text in files.items():
            self.write(name, text)
        self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, {"KimLee"})), sorted(files))
        self.assertEqual([f.path for f in leak_check.scan(self.root, {"Kim Lee"}) if f.path == "endbr.html"],
                         ["endbr.html"])
        self.assertIn(".xhtml", leak_check.HTML_EXTS)
        self.assertIn(".mhtml", leak_check.HTML_EXTS)

    def test_mixed_boundary_join_caught(self):
        # Task 8b (N1): a rendering that needs a space at one tag boundary and a join at another is in neither
        # view J nor view S. View J with all whitespace removed is searched for canon(value) with all whitespace
        # removed (at least MIN_LEN long), in addition to every other path.
        cases = {"btn.html": ("<td>Kim Lee</td>", "<button>Kim<br>L<b></b>ee</button>"),
                 "lbl.html": ("<td>Ann KimLee</td>", "<label>Ann</label><label>Kim<b></b>Lee</label>"),
                 "opt.html": ("<td>Kim Lee</td>", "<select><option>Kim</option><option>L<b></b>ee</option></select>")}
        for name, (raw, page) in cases.items():
            with self.subTest(case=name):
                vals = leak_check.collect_from_html(raw)
                self.assertEqual(len(vals), 1)
                j, sp = leak_check.rendered_text(page)
                self.assertTrue(all(v not in j and v not in sp for v in vals))  # neither view holds it
                self.assertEqual(leak_check.ValueMatcher(vals).hits(page, html=True), [0])
                self.assertEqual(leak_check.ValueMatcher(vals).hits(page), [])  # not HTML: no rendered views
                self.write(name, page)
                self.assertEqual([f.path for f in leak_check.scan(self.root, vals)], [name])
                os.remove(self.p(name))
        # whitespace inside the value and the page is ignored in both directions
        self.write("w.html", "<p>Kim\n L<b></b>e e</p>")
        self.write("w.txt", "<p>Kim\n L<b></b>e e</p>")  # not HTML: no rendered views
        self.assertEqual([f.path for f in leak_check.scan(self.root, {"KimLee"})], ["w.html"])
        self.assertEqual([f.path for f in leak_check.scan(self.root, {"Ki m Lee"})], ["w.html"])
        # a whitespace-free form shorter than MIN_LEN, or an ignored word, never matches by this path
        self.write("s.html", "<p>abc</p><p>null</p><p>[text]</p>")
        self.assertEqual(leak_check.scan(self.root, {"a b c", "nu ll", "[te xt]"}), [])
        # the indexed matcher (many values) and both index search paths give the same answers
        many = {"typed-%05d" % i for i in range(3000)} | {"Kim Lee", "Ann KimLee"}
        big = leak_check.ValueMatcher(many)
        self.assertIsNotNone(big._idx)
        page = "<button>Kim<br>L<b></b>ee</button><p>typed-<i></i>0 0042</p><label>Ann</label><p>Kim<b></b>Lee</p>"
        want = ["Ann KimLee", "Kim Lee", "typed-00042"]
        self.assertEqual(sorted(big.values[k] for k in big.hits(page, html=True)), want)
        with mock.patch.object(leak_check, "_FIND_BY_PREFIX", 0):
            self.assertEqual(sorted(big.values[k] for k in big.hits(page, html=True)), want)
        with mock.patch.object(leak_check, "_INDEX_MIN_FORMS", 10 ** 9):
            plain = leak_check.ValueMatcher(many)
        self.assertIsNone(plain._idx)
        self.assertEqual(sorted(plain.values[k] for k in plain.hits(page, html=True)), want)

    def test_invisible_format_chars_stripped(self):
        # Task 8b (N2): every format character (Cf) and the listed default-ignorable code points are removed by
        # canon, so a kept text with one between the pieces of a recorded value is found, in every file type.
        cps = (0x200E, 0x200F, 0x2061, 0x2063, 0x180E, 0x034F, 0x202A, 0x2066)
        vals = leak_check.collect_from_html("<td>KimLee</td>")
        self.assertEqual(vals, {"KimLee"})
        for cp in cps:
            with self.subTest(cp="U+%04X" % cp):
                self.write("p.html", "<button>Kim&#x%X;Lee</button>" % cp)
                self.write("q.html", "<button>Kim%sLee</button>" % chr(cp))
                self.write("r.json", json.dumps({"t": "Kim%sLee" % chr(cp)}, ensure_ascii=False))
                self.write("s.md", "Kim%sLee" % chr(cp))
                self.write("t.txt", "Kim%sLee" % urllib.parse.quote(chr(cp)))  # URL-encoded
                self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, vals)),
                                 ["p.html", "q.html", "r.json", "s.md", "t.txt"])
        m = leak_check.ValueMatcher(vals)
        self.assertEqual(m.hits("<button>Kim&lrm;Lee&rlm;</button>"), [0])
        self.assertEqual(m.hits("<button>Kim&lrm;Lee</button>", html=True), [0])

    def test_fix_round1_probes_on_the_gate(self):
        # Task 8b fix round 1 (probe13/14/16/17): the full strip runs after decoding, never inside the loop (a '%'
        # before a removed mark must not join the hex letters after it), and variant B (nothing removed inside the
        # loop) also catches the original six; the whole Default_Ignorable_Code_Point set and non-whitespace
        # controls are removed. Each leaking page is found in .html files through scan.
        cases = {
            "pct_lrm_label": ("<td>BedSmith</td>", "<label>%&lrm;Bed<b></b>Smith</label>"),
            "pct_lrm_btn": ("<td>Dean Fox</td>", "<button>%&rlm;Dean<br>F<b></b>ox</button>"),
            "pct_lrm_raw": ("<td>BedSmith</td>", "<label>%" + chr(0x200E) + "Bed<b></b>Smith</label>"),
            "amp_case": ("<td>Adam Cole</td>", "<label>%&#x2066;Adam</label><label>Cole</label>"),
            "pct_zwsp": ("<td>BedSmith</td>", "<label>%&#8203;Bed<b></b>Smith</label>"),
            "pct_shy": ("<td>BedSmith</td>", "<label>%&shy;Bed<b></b>Smith</label>"),
        }
        for cp in (0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180F, 0x2065, 0xFFF0, 0xE0000, 0xE0080, 0xE01F0,
                   0x0001, 0x007F, 0x001C):
            cases["ent_%04X" % cp] = ("<td>KimLee</td>", "<button>Kim&#x%X;Lee</button>" % cp)
            cases["chr_%04X" % cp] = ("<td>KimLee</td>", "<button>Kim%sLee</button>" % chr(cp))
        cases["chr_0085"] = ("<td>KimLee</td>", "<button>Kim%sLee</button>" % chr(0x85))
        for name, (raw, page) in cases.items():
            with self.subTest(case=name):
                vals = leak_check.collect_from_html(raw)
                self.assertEqual(leak_check.ValueMatcher(vals).hits(page, html=True), [0])
                self.write("p.html", page)
                self.assertEqual([f.path for f in leak_check.scan(self.root, vals)], ["p.html"])
        # outside HTML the same marks are found by the canon variants (no rendered view needed)
        m = leak_check.ValueMatcher({"BedSmith"})
        for t in ("%&lrm;BedSmith", "%&#8203;BedSmith", "%&shy;BedSmith", "Bed" + chr(0x180B) + "Smith",
                  "Bed" + chr(1) + "Smith", "Bed%E1%A0%8BSmith"):
            self.assertEqual(m.hits(t), [0], ascii(t))

    def test_min_len_uses_pre_strip_length(self):
        # Task 8b fix round 1: a value that becomes shorter than MIN_LEN once invisible characters are stripped
        # keeps every canon path it had before Task 8b; one of invisible characters only is matched as before
        lrm = chr(0x200E)
        m = leak_check.ValueMatcher({"Kim" + lrm})
        self.assertEqual(m.values, ["Kim" + lrm])
        self.assertEqual(m.hits("<p>Kim&lrm;</p>"), [0])
        self.assertEqual(m.hits("<p>Kim&lrm;</p>", html=True), [0])
        self.assertEqual(m.hits("<p>Ki<b></b>m</p>", html=True), [0])  # its stripped variant, in view J
        bare = leak_check.ValueMatcher({lrm * 4})
        self.assertEqual(bare.hits("x&lrm;&lrm;&lrm;&lrm;y"), [0])
        self.assertEqual(bare.hits("plain text", html=True), [])  # stripping to nothing never matches everything
        self.assertEqual(leak_check.value_forms(lrm * 4), ((), (lrm * 4,), (), None))
        # an ignored word is decided on the pre-strip form, the flat path on its whitespace-free pre-strip form
        self.assertEqual(leak_check.value_forms("nu ll"), (("nu ll",), (), (), None))

    def test_no_match_lost_against_references(self):
        # Task 8b fix rounds 1-3: seeded differential fuzz. Every match the frozen pre-8b matching
        # (_reference_pre8b.py) or the frozen 8c91333 matching (_reference_8c91333.py) finds (both test-only) is still
        # found, as plain text and as HTML, by the plain matcher and by the indexed matcher in all three index modes:
        # str.find per prefix (at most 256 prefixes), per position (_FIND_BY_PREFIX=0), both forced on small value
        # sets, and naturally indexed with filler values (more than 2000 forms, more than 256 distinct prefixes) on
        # every 20th case. Owner literals include stripped / whitespace-free copies of values (_fuzz8b).
        refs = [load_reference(n) for n in ("_reference_pre8b", "_reference_8c91333")]
        fuzz = load_reference("_fuzz8b")
        rnd = random.Random(8022)
        az = "abcdefghijklmnopqrstuvwxyz"
        filler = ["%s '&%s" % ("".join(rnd.choice(az) for _ in range(5)), "".join(rnd.choice(az) for _ in range(3)))
                  for _ in range(300)]
        lost, natural, modes = [], 0, set()
        default = leak_check._FIND_BY_PREFIX
        for case, (vals, owners, text) in enumerate(fuzz.fuzz_cases(rnd, 2000)):
            olds = [ref.ValueMatcher(vals, owners) for ref in refs]
            plain = leak_check.ValueMatcher(vals, owners)
            with mock.patch.object(leak_check, "_INDEX_MIN_FORMS", 0):
                forced = leak_check.ValueMatcher(vals, owners)
            if forced._idx is not None:  # None only when every value is an owner literal
                self.assertLessEqual(max(len(e.idx) for e in forced._entries), default)
            runs = [("plain", plain, default), ("str.find", forced, default), ("per-position", forced, 0)]
            if case % 20 == 0:
                big = leak_check.ValueMatcher(vals | set(filler), owners)
                self.assertIsNotNone(big._idx)
                self.assertGreater(len(big._entries[0].idx), default)
                runs.append(("natural", big, default))
                natural += 1
            for html in (False, True):
                want = set().union(*({o.values[k] for k in o.hits(text, html=html)} for o in olds))
                for mode, m, by_prefix in runs:
                    modes.add(mode)
                    with mock.patch.object(leak_check, "_FIND_BY_PREFIX", by_prefix):
                        got = {m.values[k] for k in m.hits(text, html=html)}
                    if want - got:
                        lost.append((case, html, mode))
        self.assertEqual(natural, 100)
        self.assertEqual(modes, {"plain", "str.find", "per-position", "natural"})
        self.assertEqual(lost, [])

    def test_probe21_c8_whitespace_free_paths(self):
        # Task 8b fix round 3 (probe21): 8c91333's whitespace-free form keeps a control character its canon did not
        # remove ("Kim<U+0001>Lee"); the owner literal "KimLee" exempts only the fully stripped flat "KimLee". The
        # value is found only through c_flat (value_forms) searched in no_space of view J's C pre-strip form
        # (_Texts.c_pre): J is "Kim<U+0001> Lee", whose stripped forms hold "Kim Lee", not "KimLee".
        for v, page in (("Kim" + chr(1) + "Lee", "<p>Kim" + chr(1) + " Le</p>e"),
                        ("Kim" + chr(0x7F) + "Lee", "<td>Kim" + chr(0x7F) + " L</td>ee")):
            with self.subTest(value=ascii(v)):
                for ref in (load_reference("_reference_8c91333"),):
                    self.assertEqual(ref.ValueMatcher({v}, {"KimLee"}).hits(page, html=True), [0])
                m = leak_check.ValueMatcher({v}, {"KimLee"})
                self.assertEqual(m.flats, [(v,)])  # the stripped flat "KimLee" is exempt; c_flat stays
                self.assertEqual(m.hits(page, html=True), [0])
                self.assertEqual(m.hits(page), [])
                with mock.patch.object(leak_check, "_INDEX_MIN_FORMS", 0):
                    self.assertEqual(leak_check.ValueMatcher({v}, {"KimLee"}).hits(page, html=True), [0])
                self.write("02-Design/p.html", page)
                self.assertEqual([f.path for f in leak_check.scan(self.root, {v}, frozenset({"KimLee"}))],
                                 ["02-Design/p.html"])

    def test_probe18_escape_broken_by_mark(self):
        # Task 8b fix round 2 (probe18): an escape broken by an invisible mark is found in every file type
        # (variant C, canon as of 8c91333, removes the mark inside the decode loop), not only in HTML
        lrm = chr(0x200E)
        cases = [("Smith Jones", "Smith%" + lrm + "20Jones"), ("Smith Jones", "Smith%&lrm;20Jones"),
                 ("Tom & Co", "Tom &a" + lrm + "mp; Co"), ("Smith Jones", "Smith&" + lrm + "#32;Jones"),
                 ("Smith Jones", "Smith%2" + lrm + "0Jones"), ("O'Brien Kay", "O&#" + lrm + "39;Brien Kay")]
        for v, t in cases:
            with self.subTest(text=ascii(t)):
                m = leak_check.ValueMatcher({v})
                self.assertEqual(m.hits(t), [0])
                self.assertEqual(m.hits("<p>%s</p>" % t, html=True), [0])
                self.write("f.md", t)
                self.write("f.json", json.dumps({"x": t}, ensure_ascii=False))
                self.write("f.html", "<p>%s</p>" % t)
                self.assertEqual(sorted(f.path for f in leak_check.scan(self.root, {v})), ["f.html", "f.json", "f.md"])

    def test_probe19_short_variant_indexed(self):
        # Task 8b fix round 2 (probe19): a variant shorter than MIN_LEN (`Kim` from `Kim<LRM>`) is never indexed; it
        # is searched plainly, so the indexed matcher (400 filler values: more than 2000 forms and 256 prefixes)
        # finds what the plain one finds
        rnd = random.Random(5)
        az = "abcdefghijklmnopqrstuvwxyz"
        filler = {"".join(rnd.choice(az) for _ in range(5)) + " '&" + "".join(rnd.choice(az) for _ in range(3))
                  for _ in range(400)}
        lrm = chr(0x200E)
        for v, t in (("Kim" + lrm, "note: Kim&lrm; here"), ("Kim" + lrm, "note: Kim" + lrm + " here"),
                     ("Bo" + lrm + lrm, "x Bo&lrm;&lrm; y"), ("Kim" + lrm, "<p>Ki<b></b>m</p>")):
            with self.subTest(value=ascii(v), text=ascii(t)):
                html = t.startswith("<")
                big = leak_check.ValueMatcher(filler | {v})
                self.assertIsNotNone(big._idx)
                self.assertGreater(len(big._entries[0].idx), leak_check._FIND_BY_PREFIX)
                self.assertIn(big.values.index(v), big.hits(t, html=html))
                with mock.patch.object(leak_check, "_FIND_BY_PREFIX", 10 ** 6):
                    self.assertIn(big.values.index(v), big.hits(t, html=html))
                self.assertEqual(leak_check.ValueMatcher({v}).hits(t, html=html), [0])
        # the flats index has the same rule: a whitespace-free form shorter than MIN_LEN is searched plainly
        v, page = "Km o" + lrm, "<p>K m<b></b>o</p>"  # J "K mo", S "K m o": only the 3-char flat "Kmo" matches
        self.assertEqual(leak_check.ValueMatcher({v}).flats, [("Kmo",)])
        big = leak_check.ValueMatcher(filler | {v})
        self.assertIn(big.values.index(v), big.hits(page, html=True))

    def test_rendered_text(self):
        # fix round 5: two views (J joined, S spaced); comments, script and style add nothing; </br> is a tag
        r = leak_check.rendered_text
        self.assertEqual(r("<label>Kim<b></b>Lee</label>"), ("KimLee", "Kim Lee"))
        self.assertEqual(r("<label>Kim<b></b> Lee</label>"), ("Kim Lee", "Kim Lee"))
        self.assertEqual(r("<div>Kim</div><div>Lee</div>"), ("KimLee", "Kim Lee"))
        self.assertEqual(r("<label>Kim</br>Lee</label>"), ("KimLee", "Kim Lee"))
        self.assertEqual(r("<label>Kim<br/>Lee</label>"), ("KimLee", "Kim Lee"))
        self.assertEqual(r("<p>a<script>var x=1</script><style>.y{}</style><!-- c --><?pi?>b</p>"), ("ab", "ab"))
        self.assertEqual(r("<td>Tom &amp;amp; Co</td>"), ("Tom & Co", "Tom & Co"))
        self.assertEqual(r("<td>Kim&#8203;Lee</td><td>Ann&shy;Bell</td>"), ("KimLeeAnnBell", "KimLee AnnBell"))
        self.assertEqual(r(""), ("", ""))

    def test_rendered_text_malformed_never_raises(self):
        for c in ("<![foo", "<![if !IE]>Kim<![endif]>", "<!", "</", "<a b='", "<!--", "<!DOCTYPE", "<?",
                  "<![CDATA[x", "<a<b<c", "&#xffffffff;", "&#0;", "</>", "<script>", "<x " * 200, "<!--->", "<!a"):
            j, sp = leak_check.rendered_text(c)
            self.assertIsInstance(j, str)
            self.assertIsInstance(sp, str)

    def test_raw_utf16_page_collected(self):
        # fix round 4: raw pages are decoded by BOM like scanned files (read_text)
        with open(self.p("01-Resources/raw/p16.html"), "wb") as f:
            f.write("<td>Quinn Vale</td>".encode("utf-16"))
        self.assertIn("Quinn Vale", leak_check.collect_recorded_values(self.p("01-Resources/raw")))
        self.assertEqual(leak_check.read_text(self.p("01-Resources/raw/p16.html")), "<td>Quinn Vale</td>")

    def test_canonical_value_shorter_than_min_len_ignored(self):
        # a value whose canonical form is too short must not match everything
        self.write("a.txt", "plain text with spaces")
        self.assertEqual(leak_check.scan(self.root, {"%20%20%20%20", "+++++"}), [])

    def test_lk0_path_relative(self):
        self.write("01-Resources/raw/sub/broken.json", "{")
        code, out = self.run_cli(self.root)
        self.assertEqual(code, 1)
        self.assertIn("LK0 error 01-Resources/raw/sub/broken.json: raw input could not be parsed", out)
        other = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(other, "deep"))
        with open(os.path.join(other, "deep", "bad.json"), "w", encoding="utf-8") as f:
            f.write("[")
        code, out = self.run_cli(self.root, "--raw", other)
        self.assertEqual(code, 1)
        self.assertIn("LK0 error deep/bad.json: raw input could not be parsed", out)
        self.assertNotIn(self.tmp, out)

    def test_raw_html_unreadable_is_lk0(self):
        real_open = open

        def fake_open(path, *a, **kw):
            if str(path).endswith(".html"):
                raise PermissionError("denied")
            return real_open(path, *a, **kw)

        with mock.patch.object(leak_check, "open", fake_open, create=True):
            code, out = self.run_cli(self.root)
        self.assertEqual(code, 1)
        self.assertIn("LK0 error 01-Resources/raw/page.html: raw input could not be read", out)
        self.assertNotIn(self.tmp, out)

    def test_lk2_missing_default_raw_warns(self):
        shutil.rmtree(self.p("01-Resources/raw"))
        code, out = self.run_cli(self.root)
        self.assertEqual(code, 2)
        self.assertIn("LK2 warn 01-Resources/raw: raw input folder not found", out)

    def test_lk2_explicit_raw_typo_or_file_errors(self):
        code, out = self.run_cli(self.root, "--raw", self.p("01-Resources/rwa"))
        self.assertEqual(code, 1)
        self.assertIn("LK2 error 01-Resources/rwa: raw input folder not found", out)
        code, out = self.run_cli(self.root, "--raw", self.p("01-Resources/raw/page.html"))
        self.assertEqual(code, 1)
        self.assertIn("LK2 error 01-Resources/raw/page.html: raw input folder not found", out)
        self.assertNotIn(self.tmp, out)

    def test_lk2_nothing_collected(self):
        empty = self.p("01-Resources/raw")
        shutil.rmtree(empty)
        os.makedirs(empty)
        self.write("01-Resources/raw/readme.txt", "no inputs")
        code, out = self.run_cli(self.root)
        self.assertEqual(code, 2)
        self.assertIn("LK2 warn 01-Resources/raw: no recorded values collected", out)
        self.write("01-Resources/raw/j.json", json.dumps(journey(event(value="ab"))))
        self.assertEqual(self.run_cli(self.root)[0], 2)
        self.write("01-Resources/raw2/j.json", json.dumps(journey(event(value="ab"))))
        code, out = self.run_cli(self.root, "--raw", self.p("01-Resources/raw2"))
        self.assertEqual(code, 1)
        self.assertIn("LK2 error 01-Resources/raw2: no recorded values collected", out)

    def test_lk2_raw_is_root_or_parent(self):
        for raw in (self.root, self.tmp):
            code, out = self.run_cli(self.root, "--raw", raw)
            self.assertEqual(code, 1, raw)
            self.assertIn("LK2 error", out)
            self.assertIn("contains the project root", out)
            self.assertNotIn(self.tmp, out)
            self.assertNotIn(USER, out)

    def test_bracket_path(self):
        self.assertIn("[", self.root)
        self.write("deep/[sub]/file.txt", OTP)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        fs = leak_check.scan(self.root, vals)
        self.assertEqual([f.path for f in fs], ["deep/[sub]/file.txt"])

    def test_undecodable_bytes_tolerated(self):
        path = self.p("bin.txt")
        with open(path, "wb") as f:
            f.write(bytes([0xFF, 0x80]) + USER.encode("utf-8"))  # undecodable, no NUL (a NUL in the first 8 KB: binary)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual([f.path for f in leak_check.scan(self.root, vals)], ["bin.txt"])

    def test_utf16_file_scanned(self):
        with open(self.p("notes.txt"), "wb") as f:
            f.write(("x " + OTP).encode("utf-16"))
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual([f.path for f in leak_check.scan(self.root, vals)], ["notes.txt"])


class OwnerLiteralTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="leak[ol] ")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.write("01-Resources/raw/j.json", json.dumps(journey(
            event(eventType="Web Click", tagName="A", linkText="Sign Out"),
            event(eventType="Web Click", tagName="A", linkText="Sign Out Now"))))

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def stepdoc(self, literals, text):
        d = {"schema": "af-stepdoc/1", "note": text}
        if literals is not None:
            d["owner_literals"] = literals
        self.write("02-Design/step-document.json", json.dumps(d))

    def cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = leak_check.main(["leak_check.py", self.root])
        return code, out.getvalue()

    def vals(self):
        return leak_check.collect_recorded_values(os.path.join(self.root, "01-Resources", "raw"))

    def test_owner_literal_exact_match_excluded(self):
        self.assertIn("Sign Out", self.vals())
        self.stepdoc(["Sign Out"], "Sign Out")
        self.assertEqual(leak_check.scan(self.root, self.vals(), frozenset({"Sign Out"})), [])
        code, out = self.cli()
        self.assertEqual(code, 0, out)

    def test_owner_literal_whitespace_free_exemption(self):
        # Task 8b: the whitespace-free comparison honours owner literals in the same whitespace-free form. A value
        # whose canon without whitespace equals an owner literal's canon without whitespace is not matched by that
        # comparison; every other path (raw, search forms, canon, views J and S) is unchanged.
        page = "<label>User</label> <label>I<b></b>D</label>"  # J "User ID", S "User I D": only whitespace-free
        self.assertEqual(leak_check.ValueMatcher({"UserID"}).hits(page, html=True), [0])
        for lit in ("User ID", "UserID", "User  I D", "User+ID", "User&nbsp;ID"):
            with self.subTest(owner_literal=lit):
                m = leak_check.ValueMatcher({"UserID"}, owner_literals={lit})
                if leak_check.afcore.canon(lit) == "UserID":  # equal in canonical form: exempt everywhere (unchanged)
                    self.assertEqual(m.values, [])
                    continue
                self.assertEqual(m.values, ["UserID"])
                self.assertEqual(m.hits(page, html=True), [])        # whitespace-free path: exempt
                self.assertEqual(m.hits("<p>UserID</p>", html=True), [0])  # raw / canon paths: not narrowed
                self.assertEqual(m.hits("<p>User<b></b>ID</p>", html=True), [0])  # view J: not narrowed
        # the other direction: value with whitespace, owner literal without
        m = leak_check.ValueMatcher({"User ID"}, owner_literals={"UserID"})
        self.assertEqual(m.hits("<label>User</label><label>I</label> <label>D</label>", html=True), [])
        self.assertEqual(m.hits("<td>User ID</td>", html=True), [0])
        # a different owner literal exempts nothing
        m = leak_check.ValueMatcher({"UserID"}, owner_literals={"User Name"})
        self.assertEqual(m.hits(page, html=True), [0])
        # through scan, with the literal from a valid step document
        self.write("02-Design/page.html", page)
        vals = {"UserID"}
        self.assertEqual([f.path for f in leak_check.scan(self.root, vals)], ["02-Design/page.html"])
        self.assertEqual(leak_check.scan(self.root, vals, frozenset({"User ID"})), [])

    def test_owner_literal_view_s_case(self):
        # Task 8b fix round 2: value "Kim Lee", owner literal "KimLee", page <td>Kim</td><td>Lee</td>. The value is not
        # exempt: its canonical form "Kim Lee" differs from the literal's "KimLee", and value-level exemption is by
        # canonical equality only. The whitespace-free comparison is exempt ("KimLee" is the literal's whitespace-free
        # form), but view S shows "Kim Lee" across the two cells, so the gate still finds it there (fails closed).
        # View J ("KimLee") does not hold "Kim Lee". So only view S produces this hit.
        page = "<td>Kim</td><td>Lee</td>"
        m = leak_check.ValueMatcher({"Kim Lee"}, owner_literals={"KimLee"})
        self.assertEqual(m.values, ["Kim Lee"])
        self.assertEqual(m.flats, [()])
        self.assertEqual(leak_check.rendered_text(page), ("KimLee", "Kim Lee"))
        self.assertEqual(m.hits(page, html=True), [0])
        self.assertEqual(m.hits(page), [])

    def test_owner_literal_near_match_still_flagged(self):
        self.stepdoc(["Sign Out"], "Sign Out Now")
        fs = leak_check.scan(self.root, self.vals(), frozenset({"Sign Out"}))
        self.assertEqual([f.code for f in fs], ["LK1"])
        self.assertEqual(self.cli()[0], 1)
        # case-sensitive
        self.assertEqual([f.code for f in leak_check.scan(self.root, {"Sign Out"}, frozenset({"sign out"}))],
                         ["LK1"])

    def test_literal_is_stripped_like_collector(self):
        self.stepdoc([" Sign Out "], "Sign Out")
        self.assertEqual(self.cli()[0], 0)

    def test_invalid_stepdoc_ignores_literals(self):
        # "Sign Out" is a valid literal but the document is invalid (V15 for "Bad 9"): none may apply.
        self.stepdoc(["Sign Out", "Bad 9"], "Sign Out")
        code, out = self.cli()
        self.assertEqual(code, 1, out)
        self.assertIn("LK1 error", out)
        self.assertIn("LK3 warn 02-Design/step-document.json: step document invalid, owner literals ignored", out)

    def test_invalid_stepdoc_bad_schema_ignores_literals(self):
        self.write("02-Design/step-document.json", json.dumps(
            {"schema": "wrong/1", "owner_literals": ["Sign Out"], "note": "Sign Out"}))
        code, out = self.cli()
        self.assertEqual(code, 1, out)
        self.assertIn("LK1 error", out)
        self.assertIn("LK3 warn", out)

    def test_scan_ignores_invalid_literal_itself(self):
        for bad in ("Sign Out 9", "x" * 41, "pat.x@mail.test", "deadbeef1234"):
            self.write("a.txt", "see %s here" % bad)
            fs = leak_check.scan(self.root, {bad}, frozenset({bad}))
            self.assertEqual([f.code for f in fs], ["LK1"], repr(bad))
        # non-string / empty entries are ignored without error
        self.assertEqual([f.code for f in leak_check.scan(self.root, {"deadbeef1234"}, frozenset({"", "  ", 7}))],
                         ["LK1"])

    def test_validator_exception_becomes_lk3(self):
        self.stepdoc(["Sign Out"], "Sign Out")
        with mock.patch.object(leak_check.validate_contract, "validate_stepdoc", side_effect=RuntimeError("x")):
            code, out = self.cli()
        self.assertEqual(code, 1, out)
        self.assertIn("LK3 warn", out)
        self.assertIn("LK1 error", out)

    def test_invalid_stepdoc_lk3_only_exit_2(self):
        self.write("01-Resources/raw/j.json", json.dumps(journey(
            event(eventType="Web Click", tagName="A", linkText="Sign Out"))))
        self.write("02-Design/step-document.json", "{not json")
        code, out = self.cli()
        self.assertEqual(code, 2, out)
        self.assertIn("LK3 warn", out)

    def test_missing_stepdoc_no_finding(self):
        code, out = self.cli()
        self.assertEqual(code, 0, out)
        self.assertNotIn("LK3", out)


if __name__ == "__main__":
    unittest.main()
