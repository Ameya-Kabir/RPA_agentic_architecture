"""The shared locator rules (journey intake now, HTML intake next), imported directly."""
import importlib.util
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import locator_rules as lr  # noqa: E402

CORE_TESTS = os.path.join(HERE, "..", "..", "..", "af-standards-core", "scripts", "tests")


def load_core_test_module(name):
    """A module of af-standards-core's test folder (the frozen references and the fuzz generator), by path."""
    spec = importlib.util.spec_from_file_location("core_" + name, os.path.join(CORE_TESTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LocatorRulesTests(unittest.TestCase):
    def test_taint_folded_and_exact(self):
        t = lr.Taint({"Logout", "abc"})  # shorter than leak_check.MIN_LEN is ignored
        self.assertTrue(t.hit("btn_logout_x"))
        self.assertFalse(t.hit("btn_logout_x", exact=True))
        self.assertTrue(t.hit("Logout_flow", exact=True))
        self.assertFalse(t.hit("xabcx"))

    def test_taint_is_canon_aware(self):
        # fix round 3: canon(v) in canon(s), folded and exact
        t = lr.Taint({"Kim Lee", "Tom &amp; Co", "%41%42"})
        for s in ("id_Kim%252BLee", "Kim+Lee", "Kim\n  Lee", "Kim&amp;nbsp;Lee", "x Tom & Co y", "Tom &amp;amp; Co"):
            self.assertTrue(t.hit(s, exact=True), s)
            self.assertTrue(t.hit(s), s)
        self.assertTrue(t.hit("KIM%20lee"))
        self.assertFalse(t.hit("KIM%20lee", exact=True))
        self.assertFalse(t.hit("Kimberly"))
        self.assertFalse(t.hit("AB"))  # canon of a value shorter than MIN_LEN never taints

    def test_taint_short_variant_and_marks(self):
        # Task 8b fix round 2 (probe19): a variant shorter than MIN_LEN is searched plainly, never via the 4-char index
        lrm = chr(0x200E)
        for v, t in (("Kim" + lrm, "Kim&lrm;x"), ("Kim" + lrm, "Kim" + lrm + "x"), ("Kim" + lrm, "Kimx"),
                     ("Bo" + lrm + lrm, "Bo&lrm;&lrm;x")):
            self.assertTrue(lr.Taint([v]).hit(t), ascii(t))
            self.assertTrue(lr.Taint([v]).hit(t, exact=True), ascii(t))
        self.assertFalse(lr.Taint(["Kim" + lrm]).hit("Kix"))
        self.assertTrue(lr.Taint(["Smith Jones"]).hit("Smith%" + lrm + "20Jones"))  # variant C (probe18)

    def test_taint_no_match_lost_against_references(self):
        # Task 8b fix round 2: seeded differential vs the frozen pre-8b and 8c91333 Taint (test-only references in
        # af-standards-core/scripts/tests), one Taint per value and one per case, folded and exact
        refs = [load_core_test_module(n) for n in ("_reference_pre8b", "_reference_8c91333")]
        fuzz = load_core_test_module("_fuzz8b")
        lost = []
        for case, (vals, _, text) in enumerate(fuzz.fuzz_cases(random.Random(4711), 1500)):
            for exact in (False, True):
                for v in sorted(vals):
                    if any(ref.Taint([v]).hit(text, exact=exact) for ref in refs) and \
                            not lr.Taint([v]).hit(text, exact=exact):
                        lost.append((case, exact, "one"))
                if any(ref.Taint(vals).hit(text, exact=exact) for ref in refs) and not lr.Taint(vals).hit(text, exact):
                    lost.append((case, exact, "all"))
        self.assertEqual(lost, [])

    def test_parameterize_text(self):
        used = set()
        s, n = lr.parameterize_text({"by": "xpath", "value": "//td[text()='Ann Bell']"}, "td", used, {}, "cell_text")
        self.assertEqual((s["value"], n), ("//td[text()='${cell_text}']", "cell_text"))
        self.assertIn("cell_text", used)
        self.assertEqual(lr.parameterize_text({"by": "id", "value": "x"}, "td", set()), ({"by": "id", "value": "x"},
                                                                                         None))

    def test_css_ok(self):
        self.assertTrue(lr.css_ok("input[name='q'][aria-required=true]", "input"))
        self.assertFalse(lr.css_ok("input[aria-label='Jane Roe']", "input"))  # text-like
        self.assertFalse(lr.css_ok("td:nth-of-type(2)", "td"))
        self.assertFalse(lr.css_ok("td.row-Kim", "td", lr.Taint({"row-Kim"})))
        self.assertFalse(lr.css_ok("td#grid_88213", "td"))

    def test_rank_and_frames(self):
        st, inputs = lr.rank_strategies({"tagName": "TD", "id": "c1", "absXPath": "html/body/td",
                                         "allPossibleXPaths": ["//td[text()='Ann Bell']"]}, set())
        self.assertEqual([s["by"] for s in st], ["id", "xpath", "xpath"])
        self.assertEqual(st[-1]["value"], "/html/body/td")
        self.assertEqual(inputs, ["row_key"])
        self.assertEqual(lr.frame_chain({"iframeXPath": "//iframe[@id='a'],//iframe[@id='b']"}),
                         ([{"by": "xpath", "value": "//iframe[@id='a']"},
                           {"by": "xpath", "value": "//iframe[@id='b']"}], None))
        self.assertEqual(lr.frames_of({"iframeIndices": [0, 2]}), [{"by": "index", "value": 0},
                                                                    {"by": "index", "value": 2}])

    def test_frame_xpath_allowlist(self):
        # OOS2: frame levels pass the element XPath attribute allowlist
        self.assertEqual(lr.frame_chain({"iframeXPath": "//iframe[@data-x='abc']", "iframeIndices": "1"}),
                         ([{"by": "index", "value": 1}], None))
        self.assertEqual(lr.frame_chain({"iframeXPath": "//iframe[@data-x='abc']"}), ([], 1))
        self.assertEqual(lr.frames_of({"iframeXPath": "//iframe[@name='main'],//iframe"}),
                         [{"by": "xpath", "value": "//iframe[@name='main']"}, {"by": "xpath", "value": "//iframe"}])

    def test_css_role_for_allowed_text_pseudo_rejected(self):
        self.assertTrue(lr.css_ok("div[role='button'] > label[for=chk]", "div"))
        self.assertFalse(lr.css_ok("div[role='row_88213']", "div"))
        self.assertFalse(lr.css_ok("td:has-text('Quinn Vale')", "td"))
        self.assertFalse(lr.css_ok("td:-soup-contains(Quinn)", "td"))
        self.assertTrue(lr.css_ok("tr:nth-child(2) > td:not(.x)", "td"))

    def test_sanitize_url(self):
        self.assertEqual(lr.sanitize_url("https://h.example.test/p/48213;s=1/v?q=1#f"),
                         "https://h.example.test/p/{id}/v")

    def test_unlisted_aria_is_text(self):
        # fix round 1: only ARIA_TOKEN_ATTRS are CSS attributes; any other aria-* literal is text (parameterized)
        self.assertTrue(lr.css_ok("div[aria-controls='panelMain'][aria-expanded=false]", "div"))
        self.assertFalse(lr.css_ok("button[aria-braillelabel='Close']", "button"))
        self.assertFalse(lr.css_ok("div[aria-foo=x]", "div"))
        s, n = lr.parameterize_text({"by": "xpath", "value": "//div[@aria-braillelabel='Jane Roe']"}, "div", set())
        self.assertEqual((s["value"], n), ("//div[@aria-braillelabel='${row_key}']", "row_key"))
        self.assertIsNone(lr.parameterize_text({"by": "xpath", "value": "//div[@data-testid='Rowan Pike']"},
                                               "div", set())[0])

    def test_test_hook_attributes_allowed_other_data_dropped(self):
        # ruling 2026-11-22: test-hook data-* attributes are locator attributes, any other data-* literal is data
        self.assertTrue(lr.css_ok("button[data-testid='login-btn']", "button"))
        self.assertTrue(lr.css_ok("tr[data-qa=inbox-row]", "tr"))
        self.assertFalse(lr.css_ok("tr[data-qa='row_88213']", "tr"))
        self.assertFalse(lr.css_ok("div[data-kind='referral']", "div"))
        st, _ = lr.rank_strategies({"tagName": "BUTTON", "allPossibleXPaths": [
            "//button[@data-testid='login-btn']", "//div[@data-kind='referral']//button",
            "//button[@data-cy='row_99812']"]}, set())
        self.assertEqual(st, [{"by": "xpath", "value": "//button[@data-testid='login-btn']"}])
        s, _ = lr.parameterize_text({"by": "xpath", "value": "//div[@data-patient='Rowan Pike']"}, "div", set())
        self.assertIsNone(s)


if __name__ == "__main__":
    unittest.main()
