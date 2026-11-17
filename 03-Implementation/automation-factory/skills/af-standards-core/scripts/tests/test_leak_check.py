import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import leak_check  # noqa: E402
from html import escape as html_escape  # noqa: E402

# Synthetic recorded values only (invented for these tests).
OTP = "735-9921"
USER = "user-x1"
EMAIL = "pat.doe@mail.example.test"


def event(**kw):
    base = {"eventType": "Web Click", "tagName": "INPUT", "stepName": "User ID"}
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
            allPossibleXPaths=["//*[@id=\"Account_ID\"]", "//input[@placeholder='User ID']",
                               "//td[contains(text(),'Jane Roe')]",
                               "//tr[td[normalize-space()=\"Rowan Pike\"]]"])))
        self.assertIn("Jane Roe", got)
        self.assertIn("Visit 2026-01-02", got)
        self.assertIn("Rowan Pike", got)
        self.assertNotIn("Account_ID", got)
        self.assertNotIn("User ID", got)

    def test_kept_text_predicates_not_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="BUTTON", allPossibleXPaths=[
                "//button[text()='Sign In']", "//a[contains(text(),'Forgot Password')]",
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

    def test_dynamic_ids_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(id="row_884213", name="Account_ID", className="cell deadbeef42"),
            event(id="Account_ID", name="fld_20260117", className="login-text"),
            event(allPossibleXPaths=["//div[@data-key='a1b2c3d4e5']", "//input[@name='Account_ID']",
                                     "//div[contains(@id,'grid_99812')]"])))
        self.assertEqual(got, {"row_884213", "cell deadbeef42", "fld_20260117", "a1b2c3d4e5", "grid_99812"})

    def test_unsafe_stepname_collected(self):
        got = leak_check.collect_from_journey(journey(
            event(stepName="User ID"), event(stepName="Jane Roe 0412"), event(stepName=EMAIL),
            event(stepName="A very long step name that goes beyond thirty one chars")))
        self.assertEqual(got, {"Jane Roe 0412", EMAIL, "A very long step name that goes beyond thirty one chars"})

    def test_linktext_visible_text(self):
        got = leak_check.collect_from_journey(journey(
            event(tagName="A", linkText="&lt;div class=&quot;b&quot;&gt;LOG IN&lt;/div&gt;\n"),
            event(tagName="A", linkText="&lt;span&gt;Ref 4471-22&lt;/span&gt;"),
            event(tagName="A", linkText="&lt;b&gt;%s&lt;/b&gt;" % EMAIL)))
        # "LOG IN" passes classify_text as link text (kept by the sanitizer), so it is not recorded data
        self.assertEqual(got, {"Ref 4471-22", EMAIL})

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
        self.assertEqual(leak_check.collect_from_journey(j), {"MRN 44102", "Jane Roe", "Visit Notes"})
        self.assertEqual(leak_check.collect_from_journey({"URL": "https://portal.example.test/a#top"}), set())
        self.assertEqual(leak_check.collect_from_journey({"URL": "http://[bad/x?k=Rowan%20Pike"}), {"Rowan Pike"})

    def test_safelinks_inner_query_collected(self):
        inner = "https://mail.example.test/open?user=pat.doe%40mail.example.test&sdata=AbCdEf123#ref=Zz99Qq"
        outer = ("https://nam02.safelinks.protection.outlook.com/?url=" + urllib.parse.quote(inner, safe="")
                 + "&data=05%7C01%7Cqx&reserved=0")
        got = leak_check.collect_from_journey({"URL": outer, "actions": []})
        for v in ("pat.doe@mail.example.test", "AbCdEf123", "Zz99Qq", "05|01|qx", inner):
            self.assertIn(v, got)
        self.assertNotIn("0", got)

    def test_missing_fields_and_bad_shapes(self):
        self.assertEqual(leak_check.collect_from_journey({}), set())
        self.assertEqual(leak_check.collect_from_journey({"actions": None}), set())
        self.assertEqual(leak_check.collect_from_journey(
            {"actions": ["x", None, 3, {"value": 12345}, {"value": None}, {"allPossibleXPaths": [None, 7]}]}),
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
                                           "<button>Sign In</button><a href='/x'>Forgot Password</a></form>")
        self.assertEqual(got, set())

    def test_entities_unescaped(self):
        got = leak_check.collect_from_html("<div>Jane &amp; Roe</div>")
        self.assertEqual(got, {"Jane & Roe"})


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="leak[x] ")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.write("01-Resources/raw/journey.json", "﻿" + json.dumps(journey(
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
        self.write("image.png", USER)  # not a text-like extension
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        got = sorted((f.path, f.message) for f in leak_check.scan(self.root, vals))
        self.assertEqual([p for p, _ in got], ["notes.md", "src/A.java", "src/A.java"])
        self.assertEqual(len(set(got)), 3)

    def test_ignores_raw_dir(self):
        self.write("01-Resources/raw/copy.txt", USER)
        self.write("x/raw/also.txt", USER)
        self.write("target/out.txt", USER)
        self.write(".git/log.txt", USER)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual(leak_check.scan(self.root, vals), [])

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

    def test_bracket_path(self):
        self.assertIn("[", self.root)
        self.write("deep/[sub]/file.txt", OTP)
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        fs = leak_check.scan(self.root, vals)
        self.assertEqual([f.path for f in fs], ["deep/[sub]/file.txt"])

    def test_undecodable_bytes_tolerated(self):
        path = self.p("bin.txt")
        with open(path, "wb") as f:
            f.write(b"\xff\xfe\x00" + USER.encode("utf-8"))
        vals = leak_check.collect_recorded_values(self.p("01-Resources/raw"))
        self.assertEqual([f.path for f in leak_check.scan(self.root, vals)], ["bin.txt"])


if __name__ == "__main__":
    unittest.main()
