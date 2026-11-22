"""The shared locator rules (journey intake now, HTML intake next), imported directly."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import locator_rules as lr  # noqa: E402


class LocatorRulesTests(unittest.TestCase):
    def test_taint_folded_and_exact(self):
        t = lr.Taint({"Logout", "abc"})  # shorter than leak_check.MIN_LEN is ignored
        self.assertTrue(t.hit("btn_logout_x"))
        self.assertFalse(t.hit("btn_logout_x", exact=True))
        self.assertTrue(t.hit("Logout_flow", exact=True))
        self.assertFalse(t.hit("xabcx"))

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

    def test_sanitize_url_relative(self):
        # page URLs need scheme + host; HTML href/src may be relative (path only, same segment rules)
        self.assertEqual(lr.sanitize_url("/patients/77123/chart?mrn=1#x"), "")
        self.assertEqual(lr.sanitize_url("/patients/77123/chart?mrn=1#x", relative=True), "/patients/{id}/chart")
        self.assertEqual(lr.sanitize_url("view.asp;jsessionid=AB12CD?id=9", relative=True), "view.asp")
        self.assertEqual(lr.sanitize_url("//cdn.example.test/a/deadbeef42.js", relative=True),
                         "//cdn.example.test/a/{id}")
        for bad in ("javascript:openRow('Jane Roe')", "mailto:pat.doe@mail.example.test", "#top", "?page=2",
                    "data:image/png;base64,AAAA", ""):
            self.assertEqual(lr.sanitize_url(bad, relative=True), "", bad)
        self.assertEqual(lr.sanitize_url("/a/Jane Roe/b", lr.Taint({"Jane Roe"}), relative=True), "/a/{id}/b")


if __name__ == "__main__":
    unittest.main()
