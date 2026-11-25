import contextlib
import io
import os
import sys
import tempfile
import unicodedata
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import afcore  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


class AfcoreTests(unittest.TestCase):
    def test_is_valid_owner_literal(self):
        for ok in ("Sign Out", " Logout ", "x" * 40):
            self.assertTrue(afcore.is_valid_owner_literal(ok), ok)
        for bad in ("", "  ", "x" * 41, "Sign Out 2", "a@b", "deadbeef1234", 7, None):
            self.assertFalse(afcore.is_valid_owner_literal(bad), repr(bad))

    def test_dump_json_atomic_on_failure(self):
        import json
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.json")
            afcore.dump_json(p, {"k": 1})
            before = open(p, "rb").read()

            def boom(obj, fp, **kw):
                fp.write("{ trunc")
                raise OSError("disk full")
            with mock.patch.object(json, "dump", boom):
                with self.assertRaises(OSError):
                    afcore.dump_json(p, {"k": 2})
            self.assertEqual(open(p, "rb").read(), before)
            self.assertEqual(os.listdir(d), ["a.json"])

    def test_id_patterns(self):
        self.assertTrue(afcore.ID_RE["REQ"].fullmatch("REQ-001"))
        self.assertFalse(afcore.ID_RE["REQ"].fullmatch("REQ-1"))
        self.assertTrue(afcore.ID_RE["STEP"].fullmatch("MOD_login.S010"))
        self.assertFalse(afcore.ID_RE["MOD"].fullmatch("MOD_login.S010"))
        self.assertTrue(afcore.ID_RE["LOC"].fullmatch("LOC_user_id"))

    def test_constants(self):
        self.assertEqual(len(afcore.ACTIONS), 21)
        self.assertEqual(afcore.PHASES[0], "intake")
        self.assertEqual(afcore.TARGETS, ("java-selenium", "playwright", "ae"))
        self.assertNotIn("index", afcore.STRATEGY_BY)

    def test_parse_id_table(self):
        with open(os.path.join(FIX, "requirements_ok.md"), encoding="utf-8") as f:
            rows = afcore.parse_id_table(f.read(), "REQ")
        self.assertEqual([r["id"] for r in rows], ["REQ-001", "REQ-002", "REQ-003"])
        self.assertEqual(rows[0]["cells"][3], "P1")

    def test_dump_load_roundtrip_utf8_bom(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.json")
            with open(p, "wb") as f:
                f.write(b"\xef\xbb\xbf" + '{"k": "café"}'.encode("utf-8"))
            self.assertEqual(afcore.load_json(p), {"k": "café"})
            afcore.dump_json(p, {"k": "café"})
            with open(p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertTrue(raw.endswith(b"\n"))
            self.assertIn("café".encode("utf-8"), raw)

    def _touch(self, *parts):
        p = os.path.join(*parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").close()

    def test_walk_files_skips_target_and_raw(self):
        with tempfile.TemporaryDirectory() as d:
            self._touch(d, "a", "x.json")
            self._touch(d, "target", "y.json")
            self._touch(d, "raw", "z.json")
            self._touch(d, "a", "raw", "w.json")
            self._touch(d, "a", "n.txt")
            got = afcore.walk_files(d, (".json",))
            self.assertEqual([os.path.basename(p) for p in got], ["x.json"])

    def test_bracket_path(self):
        with tempfile.TemporaryDirectory() as d:
            self._touch(d, "ws [x] y", "sub", "f.html")
            got = afcore.walk_files(os.path.join(d, "ws [x] y"), (".html",))
            self.assertEqual(len(got), 1)

    def test_classify_text(self):
        c = afcore.classify_text
        self.assertEqual(c("label", "User ID"), "keep")
        self.assertEqual(c("td", "Jane Roe"), "replace")
        self.assertEqual(c("button", "Page 2"), "replace")
        self.assertEqual(c("a", "x@y.org"), "replace")
        self.assertEqual(c("label", "a" * 41), "replace")
        self.assertEqual(c("label", "a" * 40), "keep")
        # link text is data (patient rows are links): <a> is not a keep tag
        self.assertEqual(c("a", "LOG IN"), "replace")
        self.assertEqual(c("A", "Jane Roe"), "replace")

    def test_safe_step_name(self):
        s = afcore.safe_step_name
        for tag in ("INPUT", "select", "TextArea", "BUTTON", "label", "TH", "LEGEND", "option", "H1", "h6"):
            self.assertEqual(s("User ID", tag), "User ID", tag)
        for tag in ("TD", "A", "DIV", "SPAN", "", None, "h7"):
            self.assertIsNone(s("User ID", tag), tag)
        self.assertIsNone(s("Jane Roe 0412", "INPUT"))
        self.assertIsNone(s("x@y.org", "INPUT"))
        self.assertIsNone(s(" User ID", "INPUT"))
        self.assertIsNone(s("A" + "b" * 31, "INPUT"))
        self.assertEqual(s("A" + "b" * 30, "INPUT"), "A" + "b" * 30)
        self.assertIsNone(s(None, "INPUT"))
        self.assertIsNone(s(42, "INPUT"))

    def test_is_dynamic_id(self):
        self.assertTrue(afcore.is_dynamic_id("row_48213"))
        self.assertFalse(afcore.is_dynamic_id("Account_ID"))
        self.assertTrue(afcore.is_dynamic_id("a1b2c3d4e5"))
        self.assertTrue(afcore.is_dynamic_id("3f2504e0-4f89-11d3-9a0c-0305e82c3301"))

    def test_report_exit_codes(self):
        F = afcore.Finding
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(afcore.report([]), 0)
            self.assertEqual(afcore.report([F("V12", "warn", "p", "m")]), 2)
            self.assertEqual(afcore.report([F("V12", "warn", "p", "m"), F("V2", "error", "p", "m")]), 1)
        self.assertIn("V12 warn p: m", buf.getvalue())

    def test_attr_literal_kind(self):
        k = afcore.attr_literal_kind
        # role: only WAI-ARIA tokens (case-insensitive, every whitespace-separated token)
        self.assertEqual(k("role", "button", "div"), "keep")
        self.assertEqual(k("role", "GridCell", "td"), "keep")
        self.assertEqual(k("role", "row presentation", "tr"), "keep")
        self.assertEqual(k("role", "Jane Roe", "td"), "data")
        self.assertEqual(k("role", "button Jane", "div"), "data")
        self.assertEqual(k("role", "cell_48213", "td"), "data")
        self.assertIn("treeitem", afcore.ARIA_ROLES)
        self.assertIn("checkbox", afcore.ARIA_ROLES)
        # for: an element id (no whitespace, not dynamic)
        self.assertEqual(k("for", "chkRemember", "label"), "keep")
        self.assertEqual(k("for", "Jane Roe", "label"), "data")
        self.assertEqual(k("for", "mrn44102", "label"), "data")
        # text-like attributes follow the text rule with the tag
        for attr in ("aria-valuetext", "aria-description", "aria-placeholder", "aria-roledescription", "title"):
            self.assertIn(attr, afcore.TEXT_ATTRS)
            self.assertEqual(k(attr, "Jane Roe", "div"), "data", attr)
            self.assertEqual(k(attr, "Results", "h2"), "keep", attr)
        # @value always data; other attributes only when dynamic
        self.assertEqual(k("value", "Search", "input"), "data")
        self.assertEqual(k("id", "Account_ID", "input"), "keep")
        self.assertEqual(k("id", "row_48213", "td"), "data")
        self.assertEqual(k("ROLE", "Button", "div"), "keep")

    def test_attr_literal_kind_data_attributes(self):
        # ruling 2026-11-22: only test-hook data-* attributes are locator attributes; any other data-* is data
        k = afcore.attr_literal_kind
        self.assertEqual(afcore.TEST_HOOK_ATTRS, frozenset((
            "data-testid", "data-test", "data-test-id", "data-qa", "data-cy", "data-automation-id")))
        for attr in afcore.TEST_HOOK_ATTRS:
            self.assertEqual(k(attr, "login-btn", "button"), "keep", attr)
            self.assertEqual(k(attr, "row-48213", "tr"), "data", attr)
        self.assertEqual(k("DATA-TESTID", "save", "button"), "keep")
        # test-hook values hold no whitespace (fix round 1)
        self.assertEqual(k("data-testid", "Rowan Pike", "div"), "data")
        self.assertEqual(k("data-qa", "save\tnote", "button"), "data")

    def test_canon(self):
        # fix round 2: one canonical form (unquote_plus and html.unescape alternated until stable, max 6 passes,
        # whitespace runs collapsed, stripped); all five review probe strings
        c = afcore.canon
        self.assertEqual(c("Tom &amp;amp; Co"), "Tom & Co")
        self.assertEqual(c("Tom &amp; Co"), "Tom & Co")
        self.assertEqual(c("O&amp;#x27;Neil Ray"), "O'Neil Ray")
        self.assertEqual(c("O'Neil Ray"), "O'Neil Ray")
        self.assertEqual(c("Kim%252BLee"), "Kim Lee")
        self.assertEqual(c("Kim%20%26amp%3Bamp%3B%20Lee"), "Kim & Lee")
        self.assertEqual(c("  Jane\n\t  Roe+Jr "), "Jane Roe Jr")
        self.assertEqual(c(""), "")
        self.assertEqual(c(None), "")
        # fix round 5: zero-width and soft-hyphen characters are removed
        self.assertEqual(c("Kim&#8203;Lee"), "KimLee")
        self.assertEqual(c("Kim&shy;Lee"), "KimLee")
        self.assertEqual(c("K\u200bi\u200cm\u200d \u2060Lee\ufeff\u00ad"), "Kim Lee")
        self.assertEqual(c("Kim%E2%80%8BLee"), "KimLee")
        # at most 6 passes: a 7-fold encoding stops partway (no endless decoding)
        deep = "Kim Lee"
        for _ in range(8):
            deep = deep.replace("%", "%25").replace(" ", "%20")
        self.assertNotEqual(c(deep), "Kim Lee")

    def test_invisible_format_chars_stripped(self):
        # Task 8b (N2): canon removes every format character (category Cf) and the default-ignorable code points
        # U+034F, U+115F, U+1160, U+3164, U+FFA0, U+FE00-U+FE0F and U+E0100-U+E01EF, raw, as entities and
        # URL-encoded. Code points are built with chr() so the source holds no invisible character.
        c = afcore.canon
        probe = (0x200E, 0x200F, 0x2061, 0x2063, 0x180E, 0x034F, 0x202A, 0x2066)
        extra = (0x115F, 0x1160, 0x3164, 0xFFA0, 0xFE00, 0xFE0F, 0xE0100, 0xE01EF, 0x061C, 0xFFF9, 0xE0001, 0x1D173)
        for cp in probe + extra:
            with self.subTest(cp="U+%04X" % cp):
                self.assertEqual(c("Kim" + chr(cp) + "Lee"), "KimLee")
                self.assertEqual(c("Kim&#x%X;Lee" % cp), "KimLee")
                self.assertEqual(c("Kim&#%d;Lee" % cp), "KimLee")
                self.assertEqual(c(urllib.parse.quote("Kim" + chr(cp) + "Lee")), "KimLee")
                self.assertEqual(c("Kim " + chr(cp) + " Lee"), "Kim Lee")
        self.assertEqual(c("Kim&lrm;Lee&rlm;"), "KimLee")
        # every Cf character of this Python's Unicode database, and every listed default-ignorable code point
        cf = [chr(i) for i in range(0x110000) if unicodedata.category(chr(i)) == "Cf"]
        ign = [chr(i) for i in (0x034F, 0x115F, 0x1160, 0x3164, 0xFFA0)] + \
            [chr(i) for i in range(0xFE00, 0xFE10)] + [chr(i) for i in range(0xE0100, 0xE01F0)]
        self.assertGreater(len(cf), 150)
        self.assertEqual(c("Kim" + "".join(cf) + "Lee"), "KimLee")
        self.assertEqual(c("Kim" + "".join(ign) + "Lee"), "KimLee")
        self.assertEqual([ch for ch in cf + ign if c("a" + ch + "b") != "ab"], [])
        # visible characters stay: accented letters, other combining marks, symbols
        for s in ("Jos" + chr(0xE9), "Jose" + chr(0x301), chr(0x41F) + chr(0x435) + chr(0x442) + chr(0x440),
                  chr(0x4E2D) + chr(0x6587), "a" + chr(0x2192) + "b"):
            self.assertEqual(c(s), s)

    def test_aria_token_allowlist_other_aria_is_text(self):
        # ruling 2026-11-22 (fix round 1): a closed allowlist of token ARIA attributes; any other aria-* is text
        names = ("activedescendant atomic autocomplete busy checked colcount colindex colspan controls current "
                 "describedby details disabled dropeffect errormessage expanded flowto grabbed haspopup hidden invalid "
                 "labelledby level live modal multiline multiselectable orientation owns posinset pressed readonly "
                 "relevant required rowcount rowindex rowspan selected setsize sort valuemax valuemin valuenow").split()
        self.assertEqual(afcore.ARIA_TOKEN_ATTRS, frozenset("aria-" + n for n in names))
        k = afcore.attr_literal_kind
        for attr in ("aria-braillelabel", "aria-brailleroledescription", "aria-keyshortcuts", "aria-foo",
                     "aria-label", "aria-valuetext", "ARIA-BrailleLabel", "title", "alt", "placeholder"):
            self.assertTrue(afcore.is_text_attr(attr), attr)
            self.assertEqual(k(attr, "Jane Roe", "div"), "data", attr)
            self.assertEqual(k(attr, "Close", "button"), "keep", attr)
        for attr in ("aria-expanded", "aria-controls", "aria-describedby", "aria-rowindex", "id", "role"):
            self.assertFalse(afcore.is_text_attr(attr), attr)
        self.assertEqual(k("aria-expanded", "false", "div"), "keep")
        self.assertEqual(k("aria-controls", "panelMain", "div"), "keep")
        self.assertEqual(k("aria-controls", "panel_88213", "div"), "data")
        for attr in ("data-kind", "data-patient", "data-key", "data-label", "data-"):
            self.assertEqual(k(attr, "referral", "div"), "data", attr)

    def test_param_re(self):
        self.assertEqual(afcore.PARAM_RE.findall("a ${x_1.user} ${y}"), ["x_1", "y"])


if __name__ == "__main__":
    unittest.main()
