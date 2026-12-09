"""sanitize_html.py: keep only what locators need (spec section 12). All fixtures are synthetic."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "af-standards-core", "scripts"))
import sanitize_html as sh  # noqa: E402
import afcore  # noqa: E402
import leak_check  # noqa: E402

PAGES = sorted(n for n in os.listdir(FIX) if n.startswith("page_") and n.endswith(".html"))
# Re-review probes (fix round 2): synthetic values.
PROBE3 = {
    "rev_text": "<td>Tom &amp;amp; Co</td><label>Tom &amp; Co</label>",
    "rev_attr": "<td>Tom &amp;amp; Co</td><button title='Tom &amp; Co'>x</button>",
    "rev_quote": "<td>O&amp;#x27;Neil Ray</td><button title=\"O'Neil Ray\">x</button>",
    "dbl_url": "<td>Kim Lee</td><input id='Kim%252BLee'>",
    "unq_then_unesc": "<td>Kim &amp; Lee</td><input id='Kim%20%26amp%3Bamp%3B%20Lee'>",
}
# Re-review probes (fix round 3): kept pieces that join into a collected value.
PROBE4 = {
    "class_whole": "<td>Kim Lee</td><button class='Kim Lee' type='button'>Go</button>",
    "class_pct": "<td>Kim Lee</td><div role='button' class='Kim%20 Lee'>x</div>",
    "comment_join": "<td>Kim Lee</td><button>Kim<!--x--> Lee</button>",
    "script_join": "<td>Kim Lee</td><label>Kim<script>1</script> Lee</label>",
    "style_join": "<td>Kim Lee</td><label>Kim<style>p{}</style> Lee</label>",
    "pi_join": "<td>Kim Lee</td><label>Kim<?x?> Lee</label>",
}
# Re-review probes (fix round 4): kept pieces joined across a WRITTEN inline tag (a browser shows "Kim Lee").
PROBE5 = {
    "b_join": "<td>Kim Lee</td><label>Kim<b></b> Lee</label>",
    "wbr_join": "<td>Kim Lee</td><select><option>Kim<wbr> Lee</option></select>",
    "custom_join": "<td>Kim Lee</td><select><option>Kim<x-y></x-y> Lee</option></select>",
}
# Re-review probes (fix round 5, probe9/probe10): joins across ANY written tag, also inline-level elements
# outside the old inline list, </br>, and zero-width characters.
PROBE6 = {
    "label_in": "<td>KimLee</td><label>Kim<label></label>Lee</label>",
    "img_in": "<td>KimLee</td><label>Kim<img src='x.png'>Lee</label>",
    "input_in": "<td>KimLee</td><label>Kim<input type='hidden'>Lee</label>",
    "button_in": "<td>KimLee</td><label>Kim<button></button>Lee</label>",
    "del_in": "<td>KimLee</td><label>Kim<del></del>Lee</label>",
    "b_ctrl": "<td>KimLee</td><label>Kim<b></b>Lee</label>",
    "end_br": "<td>Kim Lee</td><label>Kim</br>Lee</label>",
    "br_ctrl": "<td>Kim Lee</td><label>Kim<br>Lee</label>",
    "btn_del": "<td>KimLee</td><button>Kim<del></del>Lee</button>",
    "lbl_input_q": "<td>KimLee</td><label for='q'>Kim<input type='hidden'>Lee</label><input id='q'>",
    "btn_end_br": "<td>Kim Lee</td><button>Kim</br>Lee</button>",
    "lbl_end_br_q": "<td>Kim Lee</td><label for='q'>Kim</br>Lee</label><input id='q'>",
    "zero_width": "<td>Kim Lee</td><label>Kim&#8203; Lee</label>",
    "soft_hyphen": "<td>KimLee</td><button>Kim&shy;Lee</button>",
}
# Task 8b (N1): a rendering that needs a space at one tag boundary and a join at another (neither view J nor S).
PROBE7_MIXED = {
    "mixed_btn": "<td>Kim Lee</td><button>Kim<br>L<b></b>ee</button>",
    "mixed_lbl2": "<td>Ann KimLee</td><label>Ann</label><label>Kim<b></b>Lee</label>",
    "mixed_opt": "<td>Kim Lee</td><select><option>Kim</option><option>L<b></b>ee</option></select>",
}
# Task 8b (N2): a format character (or U+034F) between the pieces, as an entity and as the raw character.
FORMAT_CPS = (0x200E, 0x200F, 0x2061, 0x2063, 0x180E, 0x034F, 0x202A, 0x2066)
PROBE7_FORMAT = dict(
    [("ent_%04X" % cp, "<td>KimLee</td><button>Kim&#x%X;Lee</button>" % cp) for cp in FORMAT_CPS] +
    [("chr_%04X" % cp, "<td>KimLee</td><button>Kim%sLee</button>" % chr(cp)) for cp in FORMAT_CPS] +
    [("lrm", "<td>KimLee</td><button>Kim&lrm;Lee</button>"), ("rlm", "<td>KimLee</td><button>Kim&rlm;Lee</button>")])
PROBE7 = dict(PROBE7_MIXED, **PROBE7_FORMAT)
# Task 8b fix round 1 (probe13-17): a mark removed only AFTER decoding (a '%' before it never joins the hex letters
# after it); the whole Default_Ignorable_Code_Point set; non-whitespace control characters.
LRM = chr(0x200E)
PROBE8_DECODE = {
    "pct_lrm_label": "<td>BedSmith</td><label>%&lrm;Bed<b></b>Smith</label>",
    "pct_lrm_btn": "<td>Dean Fox</td><button>%&rlm;Dean<br>F<b></b>ox</button>",
    "pct_lrm_raw": "<td>BedSmith</td><label>%" + LRM + "Bed<b></b>Smith</label>",
    "amp_case": "<td>Adam Cole</td><label>%&#x2066;Adam</label><label>Cole</label>",
    "btn_pct_lrm": "<td>BedSmith</td><button>%&lrm;Bed<b></b>Smith</button>",
    "btn_pct_rlm": "<td>Ada Cole</td><button>%&#x200F;Ada<b></b> Cole</button>",
    "btn_pct_2061": "<td>FabLee</td><button>%&#x2061;Fab<i></i>Lee</button>",
    "pct_zwsp": "<td>BedSmith</td><label>%&#8203;Bed<b></b>Smith</label>",
    "pct_shy": "<td>BedSmith</td><label>%&shy;Bed<b></b>Smith</label>",
}
PROBE8_CPS = (0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180F, 0x2065, 0xFFF0, 0xE0000, 0xE0080, 0xE01F0,
              0x0001, 0x007F, 0x001C)
PROBE8_IGNORABLE = dict(
    [("ent_%04X" % cp, "<td>KimLee</td><button>Kim&#x%X;Lee</button>" % cp) for cp in PROBE8_CPS] +
    [("chr_%04X" % cp, "<td>KimLee</td><button>Kim%sLee</button>" % chr(cp)) for cp in PROBE8_CPS + (0x0085,)])
# Task 8b fix round 3 (probe21): a control character between the pieces, the second piece split across a tag.
# (The sanitizer has no owner literals, so its self-check finds these by the whitespace-free form "KimLee"; the
# owner-literal side is tested in af-standards-core's test_probe21_c8_whitespace_free_paths.)
PROBE8_CTRL_SPLIT = {
    "ctrl01_split": "<td>Kim" + chr(1) + "Lee</td><label>Kim" + chr(1) + " Le</label><label>e</label>",
    "ctrl7f_split": "<td>Kim" + chr(0x7F) + "Lee</td><label>Kim" + chr(0x7F) + " L</label><label>ee</label>",
}
PROBE8 = dict(PROBE8_DECODE, **PROBE8_IGNORABLE, **PROBE8_CTRL_SPLIT)
PROBE8_NAMES = ("Kim", "Bed", "Dean", "Adam", "Ada", "Fab")
# Kept pieces that only form a collected value across an emitted tag: only the final self-check sees it.
FALLBACK = "<td>Kim&quot;&gt;Lee</td><label title='Kim'>Lee</label><input id='userBox' class='wide'>"
UNSANITIZABLE = "<td>label&gt;</td><label>Name</label>"


def read_fixture(name):
    with open(os.path.join(FIX, name), "r", encoding="utf-8-sig") as f:
        return f.read()


def san(html):
    return sh.sanitize_html(html)[0]


class TextTests(unittest.TestCase):
    def test_text_in_td_replaced(self):
        out, counts = sh.sanitize_html("<table><tr><td>Jane Roe</td></tr></table>")
        self.assertNotIn("Jane Roe", out)
        self.assertIn("<td>[text]</td>", out)
        self.assertEqual(counts["text_replaced"], 1)

    def test_label_text_kept(self):
        out = san("<form><label for='u'>User ID</label><button>Sign In</button><th>Patient</th>"
                  "<h2>Forgot Password</h2><option>Texas</option></form>")
        for kept in ("User ID", "Sign In", "Patient", "Forgot Password", "Texas"):
            self.assertIn(">%s<" % kept, out)

    def test_text_with_digits_replaced_even_in_label(self):
        out = san("<label>Code 4471</label><label>pat.doe@mail.example.test</label><h3>%s</h3>" % ("Long " * 10))
        self.assertNotIn("4471", out)
        self.assertNotIn("pat.doe", out)
        self.assertNotIn("Long", out)
        self.assertEqual(out.count("[text]"), 3)

    def test_link_text_is_data(self):
        out = san("<a href='/x'>Sign Out</a><a href='/y'><span>Jane Roe</span></a>")
        self.assertNotIn("Sign Out", out)
        self.assertNotIn("Jane Roe", out)

    def test_nested_inline_text_follows_innermost_tag(self):
        out = san("<label>Name <b>Jane Roe</b></label>")
        self.assertEqual(out, "<label>Name <b>[text]</b></label>")

    def test_entities_escaped_on_output(self):
        out = san("<label>Terms &amp; Rules</label><td>Tom &amp; Kim</td><th>a &lt;b&gt;</th>")
        self.assertIn("<label>Terms &amp; Rules</label>", out)
        self.assertIn("<td>[text]</td>", out)
        self.assertIn("<th>a &lt;b&gt;</th>", out)

    def test_whitespace_kept(self):
        self.assertEqual(san("<div>\n  <td>Jane</td>\n</div>"), "<div>\n  <td>[text]</td>\n</div>")


class AttributeTests(unittest.TestCase):
    def test_value_attr_cleared(self):
        out, counts = sh.sanitize_html("<input id='u' value='pat.doe.x1'><option value='Kim Lee'>State</option>"
                                       "<input type='checkbox' checked>")
        self.assertNotIn("pat.doe.x1", out)
        self.assertNotIn("Kim Lee", out)
        self.assertIn('<input id="u" value="">', out)
        self.assertIn('<option value="">State</option>', out)
        self.assertIn('<input type="checkbox">', out)
        self.assertEqual(counts["values_cleared"], 2)

    def test_href_query_dropped(self):
        # ruling 2026-11-22: href/src stay as attributes but their value is cleared (path slugs can carry names)
        out = san("<a href='https://portal.example.test/p/884213/view?mrn=MRN-5521&amp;t=1#tab=Notes'>x</a>"
                  "<a href='/patients/Jane-Roe/chart?x=Jane+Roe'>y</a><img src='/img/a1b2c3d4e5.png?u=Kim'>"
                  "<a href=\"javascript:openRow('Rowan Pike')\">z</a><a href='mailto:pat.doe@mail.example.test'>m</a>"
                  "<a href='#top'>t</a><a>u</a>")
        self.assertEqual(out.count('<a href="">'), 5)
        self.assertIn('<img src="">', out)
        self.assertIn("<a>[text]</a>", out)
        for gone in ("portal", "patients", "chart", "MRN-5521", "Notes", "Jane", "Kim", "Rowan", "pat.doe",
                     "javascript", "mailto", "#top", "img/"):
            self.assertNotIn(gone, out)

    def test_safelinks_cleared(self):
        inner = "https%3A%2F%2Fportal.example.test%2Fp%2F55421%2Fview%3Fname%3DAnn%2520Bell"
        out = san("<a href='https://nam02.safelinks.protection.outlook.com/?url=%s&amp;data=05%%7C01'>x</a>" % inner)
        self.assertEqual(out, '<a href="">[text]</a>')

    def test_attribute_allowlist(self):
        out = san("<div id='main' style='color:red' onclick='go(1)' tabindex='0' lang='en' class='a b'>.</div>"
                  "<img alt='Jane Roe' src='/i.png'><input name='q' type='text' placeholder='Search here'"
                  " autocomplete='off' data-kind='referral' data-testid='search-box' aria-required='true'"
                  " title='Kim Lee'>")
        self.assertIn('<div id="main" class="a b">', out)
        self.assertIn('<img src="">', out)
        self.assertIn('<input name="q" type="text" data-testid="search-box" aria-required="true">', out)
        for gone in ("style", "onclick", "tabindex", "lang", "alt", "Jane Roe", "Search here", "autocomplete",
                     "Kim Lee", "data-kind", "referral"):
            self.assertNotIn(gone, out)

    def test_text_like_attributes_follow_text_rule(self):
        out = san("<th title='Sort by date'>x</th><td title='Jane Roe'>y</td><button aria-label='Close'>z</button>"
                  "<div aria-label='Hide Panel'>w</div><button title='Code 4471'>v</button>")
        self.assertIn('<th title="Sort by date">', out)
        self.assertIn('<button aria-label="Close">', out)
        self.assertIn("<td>", out)
        self.assertIn("<div>", out)
        self.assertNotIn("4471", out)

    def test_role_for_and_aria_rules(self):
        out = san("<div role='button'>a</div><div role='row gridcell'>b</div><td role='Jane Roe'>c</td>"
                  "<label for='chkRemember'>Remember</label><label for='Kim Lee'>Assigned</label>"
                  "<div aria-valuetext='Rowan Pike' aria-describedby='hint_88213' aria-expanded='false'>d</div>")
        self.assertIn('<div role="button">', out)
        self.assertIn('<div role="row gridcell">', out)
        self.assertIn('<label for="chkRemember">', out)
        self.assertIn('<div aria-expanded="false">', out)
        for gone in ("Jane Roe", "Kim Lee", "Rowan Pike", "hint_88213"):
            self.assertNotIn(gone, out)

    def test_dynamic_ids_classes_and_data_dropped(self):
        out = san("<tr id='row_884213' name='fld_20260117' class='row row-884213 deadbeef42 wide'"
                  " data-key='k-55120' data-kind='referral' data-qa='inbox-row'>x</tr><div class='cell-99812'"
                  " data-testid='cell_77812'>y</div>")
        self.assertIn('<tr class="row wide" data-qa="inbox-row">', out)
        self.assertIn("<div>", out)
        for gone in ("884213", "20260117", "deadbeef42", "55120", "99812", "77812", "referral", "data-key"):
            self.assertNotIn(gone, out)

    def test_only_test_hook_data_attributes_kept(self):
        hooks = ("data-testid", "data-test", "data-test-id", "data-qa", "data-cy", "data-automation-id")
        out = san("<button %s data-patient='Rowan Pike' data-label='Name' data-id='a'>Go</button>"
                  % " ".join("%s='hook-%s'" % (h, chr(97 + i)) for i, h in enumerate(hooks)))
        for i, h in enumerate(hooks):
            self.assertIn('%s="hook-%s"' % (h, chr(97 + i)), out)
        for gone in ("data-patient", "Rowan Pike", "data-label", "data-id"):
            self.assertNotIn(gone, out)

    def test_attribute_holding_replaced_text_dropped(self):
        # parity safety net: no kept value may contain a value the gate collects from the same page
        out, counts = sh.sanitize_html("<div role='button' id='btnApply' class='btn Apply'>Apply</div>"
                                       "<td>Kim Lee</td><th>Kim Lee</th>")
        self.assertNotIn("Apply", out)
        self.assertNotIn("Kim Lee", out)
        self.assertIn('<div role="button" class="btn">', out)
        self.assertEqual(counts["parity_dropped"], 3)  # id, class token, th text: kept by the rules, not by parity
        self.assertEqual(sh.sanitize_html("<label>User ID</label>")[1]["parity_dropped"], 0)

    def test_encoded_forms_of_collected_values_dropped(self):
        # fix round 1 (review probe 1): URL-encoded forms of a collected value are caught too
        out, counts = sh.sanitize_html('<td>Jane Roe</td><input id="Jane%20Roe" name="Jane+Roe">'
                                       '<input id="Jane&amp;#x20;Roe" name="ok"><label for="Jane%20Roe">Who</label>')
        self.assertNotIn("Jane", out)
        self.assertIn('<input name="ok">', out)
        self.assertEqual(counts["parity_dropped"], 4)

    def test_escaped_forms_of_collected_values_replaced(self):
        # fix round 1 (review probe 2): an HTML-escaped form in kept text is caught too
        out, counts = sh.sanitize_html("<td>Kim &amp; Lee</td><label>Kim &amp;amp; Lee</label>"
                                       "<label>Kim &amp;amp;amp; Lee</label><th title='Kim &amp;amp; Lee'>x</th>")
        self.assertNotIn("Kim", out)
        self.assertEqual(out.count("<label>[text]</label>"), 2)
        self.assertIn("<th>", out)
        self.assertEqual(counts["parity_dropped"], 3)

    def test_canonical_forms_of_collected_values_dropped(self):
        # fix round 2 (probe3): reverse direction (the written escape equals the collected escaped value) and
        # composed / repeated decoding
        for html in PROBE3.values():
            with self.subTest(html=html):
                out, counts = sh.sanitize_html(html)
                self.assertGreater(counts["parity_dropped"], 0)
                ctext = afcore.canon(out)
                for v in leak_check.collect_from_html(html):
                    self.assertNotIn(afcore.canon(v), ctext)
        self.assertEqual(san(PROBE3["rev_text"]), "<td>[text]</td><label>[text]</label>")
        self.assertEqual(san(PROBE3["dbl_url"]), "<td>[text]</td><input>")

    def test_joined_pieces_never_form_a_collected_value(self):
        # fix round 3 (probe4/5): whole class value, text runs across dropped comment/script/style/PI
        for name, html in PROBE4.items():
            with self.subTest(probe=name):
                out, counts = sh.sanitize_html(html)
                self.assertGreater(counts["parity_dropped"], 0)
                self.assertEqual(counts["fallback_strict"], 0)
                ctext = afcore.canon(out)
                for v in leak_check.collect_from_html(html):
                    self.assertNotIn(afcore.canon(v), ctext)
        self.assertEqual(san(PROBE4["class_whole"]), '<td>[text]</td><button type="button">Go</button>')
        self.assertEqual(san(PROBE4["comment_join"]), "<td>[text]</td><button>[text]</button>")
        self.assertEqual(san(PROBE4["script_join"]), "<td>[text]</td><label>[text]</label>")
        self.assertIn('<div role="button">', san(PROBE4["class_pct"]))
        # a run that does not join into a value is still kept as it was
        self.assertEqual(san("<td>Kim Lee</td><label>User<!--x--> ID</label>"), "<td>[text]</td><label>User ID</label>")
        self.assertEqual(san("<button class='btn primary'>Save</button>"),
                         '<button class="btn primary">Save</button>')

    def test_self_check_falls_back_to_strict(self):
        out, counts = sh.sanitize_html(FALLBACK)
        self.assertEqual(counts["fallback_strict"], 1)
        self.assertEqual(out, '<td>[text]</td><label>[text]</label><input id="userBox">')
        self.assertEqual(sh.sanitize_html("<label>User ID</label>")[1]["fallback_strict"], 0)
        self.assertEqual(set(counts), {"text_replaced", "values_cleared", "scripts_dropped", "parity_dropped",
                                       "fallback_strict"})

    def test_join_across_written_inline_tag_caught_by_self_check(self):
        # fix round 4: the self-check matches the rendered text (inline tags join with no separator)
        for name, html in PROBE5.items():
            with self.subTest(probe=name):
                out, counts = sh.sanitize_html(html)
                self.assertEqual(counts["fallback_strict"], 1)
                self.assertNotIn("Kim", out)
                self.assertNotIn("Kim Lee", " | ".join(leak_check.rendered_text(out)))
        # inline tags inside a kept label that do not join into a value stay as they were
        self.assertEqual(san("<td>Kim Lee</td><label>User<b></b> ID</label>"),
                         "<td>[text]</td><label>User<b></b> ID</label>")

    def test_probe6_joins_across_any_tag(self):
        # fix round 5: every probe9/probe10 case; caught by the run parity check or the two-view self-check
        for name, html in PROBE6.items():
            with self.subTest(probe=name):
                out, counts = sh.sanitize_html(html)
                self.assertGreater(counts["fallback_strict"] + counts["parity_dropped"], 0)
                self.assertNotIn("Kim", out)
                j, sp = leak_check.rendered_text(out)
                self.assertNotIn("KimLee", j)
                self.assertNotIn("Kim Lee", sp)

    def test_mixed_boundary_join_caught(self):
        # Task 8b (N1): the self-check's whitespace-free comparison sees "Kim Lee" in "Kim<br>L<b></b>ee"
        for name, html in PROBE7_MIXED.items():
            with self.subTest(probe=name):
                out, counts = sh.sanitize_html(html)
                self.assertEqual(counts["fallback_strict"], 1)
                self.assertNotIn("Kim", out)
                m = leak_check.ValueMatcher(leak_check.collect_from_html(html))
                self.assertEqual(m.hits(out, html=True), [])
                self.assertNotIn("KimLee", "".join(leak_check.rendered_text(out)[0].split()))

    def test_invisible_format_chars_stripped(self):
        # Task 8b (N2): canon removes every format character, so the self-check sees "KimLee" in the kept button
        for name, html in PROBE7_FORMAT.items():
            with self.subTest(probe=name):
                out, counts = sh.sanitize_html(html)
                self.assertGreater(counts["fallback_strict"] + counts["parity_dropped"], 0)
                self.assertNotIn("Kim", out)
                m = leak_check.ValueMatcher(leak_check.collect_from_html(html))
                self.assertEqual(m.hits(out, html=True), [])

    def test_fix_round1_probes_caught(self):
        # Task 8b fix round 1: probe13-17 cases are caught by the parity net or the self-check; no name is kept
        for name, html in PROBE8.items():
            with self.subTest(probe=name):
                out, counts = sh.sanitize_html(html)
                self.assertGreater(counts["fallback_strict"] + counts["parity_dropped"], 0)
                self.assertFalse([n for n in PROBE8_NAMES if n in out])
                m = leak_check.ValueMatcher(leak_check.collect_from_html(html))
                self.assertEqual(m.hits(out, html=True), [])
        # &#x85; is NEL by number: HTML maps it to U+2026 (as browsers do), so "KimLee" is never shown; kept as is
        out, counts = sh.sanitize_html("<td>KimLee</td><button>Kim&#x85;Lee</button>")
        self.assertEqual(counts["fallback_strict"], 0)

    def test_self_check_error_when_strict_still_hits(self):
        with self.assertRaises(sh.SanitizeError) as cm:
            sh.sanitize_html(UNSANITIZABLE)
        self.assertNotIn("label>", str(cm.exception))

    def test_parity_hit_written_form(self):
        pt = sh.parity_taint("<td>Tom &amp;amp; Co</td>")
        self.assertTrue(sh.parity_hit(pt, "Tom & Co"))               # text: escape(quote=False) -> Tom &amp; Co
        self.assertTrue(sh.parity_hit(pt, "Tom & Co", quote=True))
        self.assertFalse(sh.parity_hit(pt, "Sign In"))

    def test_unlisted_aria_follows_text_rule(self):
        out = san("<div aria-braillelabel='Jane Roe' aria-foo='Kim Lee' aria-expanded='false'>x</div>"
                  "<button aria-braillelabel='Close' aria-keyshortcuts='Alt Shift'>Go</button>")
        self.assertIn('<div aria-expanded="false">', out)
        self.assertIn('<button aria-braillelabel="Close" aria-keyshortcuts="Alt Shift">', out)
        for gone in ("Jane Roe", "Kim Lee", "aria-foo"):
            self.assertNotIn(gone, out)

    def test_test_hook_with_whitespace_dropped(self):
        out = san("<div data-testid='Rowan Pike' data-qa='inbox-row'>x</div>")
        self.assertEqual(out, '<div data-qa="inbox-row">[text]</div>')

    def test_duplicate_attribute_first_occurrence_wins(self):
        self.assertEqual(san('<input id="row 12345" id="ok">'), "<input>")
        self.assertEqual(san('<input id="ok" id="row 12345">'), '<input id="ok">')

    def test_bare_and_duplicate_attributes(self):
        out = san("<input id='a' id='b' disabled name><div class='x' class='y'>z</div>")
        self.assertIn('<input id="a" name="">', out)
        self.assertIn('<div class="x">', out)


class StructureTests(unittest.TestCase):
    def test_script_body_and_comments_dropped(self):
        out, counts = sh.sanitize_html(
            "<html><head><script>var u='pat.doe';</script><style>.x{}</style></head>"
            "<body><!-- user Jane Roe --><script src='/a.js'>alert('Kim')</script><p>Text</p>"
            "<![CDATA[Rowan]]><?xml-stylesheet x?></body></html>")
        for gone in ("pat.doe", "Jane Roe", "Kim", "Rowan", "<script", "<style", "<!--", ".x{}", "xml-stylesheet"):
            self.assertNotIn(gone, out)
        self.assertEqual(counts["scripts_dropped"], 2)
        self.assertEqual(set(counts), {"text_replaced", "values_cleared", "scripts_dropped", "parity_dropped",
                                       "fallback_strict"})
        self.assertIn("<p>[text]</p>", out)

    def test_doctype_normalized(self):
        out = san('<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN"><html></html>')
        self.assertTrue(out.startswith("<!DOCTYPE html><html>"))

    def test_malformed_html_does_not_crash(self):
        cases = ["\ufeff<html><body><td>Jane Roe", "</div></div><td>Kim Lee</td></span>",
                 "<table><tr><td>Rowan Pike<td>MRN-5521</table></tr>", "<div class='a' id=\"b", "<a href='/x",
                 "<script>var a = 'Quinn Vale';", "<!-- Ivy Moss", "<<<>>> & < Zoe Hart", "", "\ufeff"]
        for html in cases:
            with self.subTest(html=html[:20]):
                out, _ = sh.sanitize_html(html)
                self.assertNotIn("\ufeff", out)
                for v in leak_check.collect_from_html(html):
                    self.assertNotIn(v, out)
                for name in ("Jane Roe", "Kim Lee", "Rowan Pike", "MRN-5521", "Quinn Vale", "Ivy Moss", "Zoe Hart"):
                    self.assertNotIn(name, out)

    def test_idempotent(self):
        for name in PAGES:
            with self.subTest(page=name):
                once = san(read_fixture(name))
                self.assertEqual(san(once), once)

    def test_tag_names_kept(self):
        out = san("<form><input id='u'><select name='s'><option>New</option></select><iframe name='f'></iframe>"
                  "<frameset><frame name='m'></frameset></form>")
        for t in ("<form>", '<input id="u">', '<select name="s">', "<option>New</option>", '<iframe name="f">',
                  '<frame name="m">'):
            self.assertIn(t, out)


class LeakParityTests(unittest.TestCase):
    """Self-consistency (ruling 3): the gate on the RAW page finds nothing in the sanitized copy."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="san[html] ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def place(self, name, html):
        raw = os.path.join(self.tmp, "01-Resources", "raw")
        sani = os.path.join(self.tmp, "01-Resources", "sanitized")
        os.makedirs(raw, exist_ok=True)
        os.makedirs(sani, exist_ok=True)
        with open(os.path.join(raw, name), "w", encoding="utf-8") as f:
            f.write(html)
        out, _ = sh.sanitize_html(html)
        with open(os.path.join(sani, name), "w", encoding="utf-8") as f:
            f.write(out)
        return leak_check.collect_recorded_values(raw)

    def test_sanitized_html_passes_leak_check(self):
        self.assertEqual(len(PAGES), 3)
        for name in PAGES:
            with self.subTest(page=name):
                values = self.place(name, read_fixture(name))
                self.assertGreater(len(values), 5)
                self.assertEqual(leak_check.scan(self.tmp, values), [])

    def test_review_probes_pass_leak_check(self):
        # fix round 1: both review probes, and the unlisted-aria / test-hook cases, end to end through scan
        probes = {"probe1.html": '<td>Jane Roe</td><input id="Jane%20Roe" name="Jane+Roe">',
                  "probe2.html": "<td>Kim &amp; Lee</td><label>Kim &amp;amp; Lee</label>",
                  "aria.html": "<div aria-braillelabel='Rowan Pike' aria-brailleroledescription='Ivy Moss'>x</div>"
                               "<div data-testid='Zoe Hart'>y</div>"}
        for name, html in probes.items():
            with self.subTest(probe=name):
                values = self.place(name, html)
                self.assertTrue(values)
                self.assertEqual(leak_check.scan(self.tmp, values), [])

    def test_probe3_pass_leak_check(self):
        # fix round 2: the five re-review probes end to end through the (widened) gate
        for name, html in PROBE3.items():
            with self.subTest(probe=name):
                values = self.place(name + ".html", html)
                self.assertTrue(values)
                self.assertEqual(leak_check.scan(self.tmp, values), [])

    def test_probe4_and_fallback_pass_leak_check(self):
        # fix round 3: joins, class whole value and the strict fallback, end to end through the gate
        cases = dict(PROBE4, fallback=FALLBACK, **PROBE5, **PROBE6, **PROBE7, **PROBE8)
        for name, html in cases.items():
            with self.subTest(probe=name):
                values = self.place(name + ".html", html)
                self.assertTrue(values)
                self.assertEqual(leak_check.scan(self.tmp, values), [])

    def test_raw_copy_outside_raw_is_caught(self):
        # control: the same check does find the raw page when it is not sanitized
        html = read_fixture("page_table.html")
        values = self.place("page_table.html", html)
        with open(os.path.join(self.tmp, "leaky.html"), "w", encoding="utf-8") as f:
            f.write(html)
        self.assertTrue(leak_check.scan(self.tmp, values))

    def test_patient_table_values_collected_and_gone(self):
        html = read_fixture("page_table.html")
        values = leak_check.collect_from_html(html)
        out = san(html)
        for v in ("Jane Roe", "Eli Park", "Zoe Hart", "Mia Sol", "Ann Bell", "MRN-884213", "1990-02-03",
                  "Rowan Pike", "Ivy Moss, 52 years", "patient Ivy Moss", "row_884213", "k-55120", "tok-9f8e7d6c5b",
                  "Vale", "Search patients", "Open Jane Roe", "Received Monday", "Recent Patients", "Kim Lee Ray",
                  "referral"):
            self.assertIn(v, values)
            self.assertNotIn(v, out)
        for kept in ("<h1>Referral Inbox</h1>", '<label for="statusFilter">Status</label>', "<th>Patient</th>",
                     '<th title="Sort by date">Received</th>', 'role="search"', 'data-testid="inbox-grid"',
                     '<tr class="row" data-qa="inbox-row">', '<a href="">[text]</a>',
                     '<button type="submit" id="btnSave">Save Note</button>', 'id="btnFilter"'):
            self.assertIn(kept, out)
        for gone in ("data-patient", "data-kind", "data-key", "data-label", "/patients/", "detail.asp", "safelinks"):
            self.assertNotIn(gone, out)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="san[cli] ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = sh.main(["sanitize_html.py"] + list(args))
        return code, out.getvalue()

    def test_cli_writes_utf8_and_prints_counts_only(self):
        src = os.path.join(self.tmp, "01-Resources", "raw", "p.html")
        dst = os.path.join(self.tmp, "01-Resources", "sanitized", "p.html")
        os.makedirs(os.path.dirname(src))
        with open(src, "w", encoding="utf-8-sig") as f:  # BOM on input
            f.write(read_fixture("page_login.html"))
        code, out = self.run_cli(src, dst)
        self.assertEqual(code, 0, out)
        with open(dst, "rb") as f:
            data = f.read()
        self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn("text_replaced=", out)
        self.assertIn("parity_dropped=", out)
        for v in leak_check.collect_from_html(read_fixture("page_login.html")):
            self.assertNotIn(v, out)
        self.assertNotIn(self.tmp, out)

    def test_cli_refuses_same_file_and_missing_input(self):
        src = os.path.join(self.tmp, "p.html")
        with open(src, "w", encoding="utf-8") as f:
            f.write("<td>Jane Roe</td>")
        code, out = self.run_cli(src, src)
        self.assertEqual(code, 1)
        with open(src, encoding="utf-8") as f:
            self.assertEqual(f.read(), "<td>Jane Roe</td>")
        code, out = self.run_cli(os.path.join(self.tmp, "nope.html"), os.path.join(self.tmp, "o.html"))
        self.assertEqual(code, 1)
        self.assertNotIn(self.tmp, out)

    def test_cli_reads_utf16_like_the_gate(self):
        # fix round 4: input decoded by BOM through leak_check.read_text (UTF-16 here), output UTF-8
        src = os.path.join(self.tmp, "01-Resources", "raw", "p16.html")
        dst = os.path.join(self.tmp, "01-Resources", "sanitized", "p16.html")
        os.makedirs(os.path.dirname(src))
        with open(src, "wb") as f:
            f.write(read_fixture("page_table.html").encode("utf-16"))
        code, out = self.run_cli(src, dst)
        self.assertEqual(code, 0, out)
        with open(dst, "rb") as f:
            data = f.read().decode("utf-8")
        self.assertIn("<h1>Referral Inbox</h1>", data)
        self.assertEqual(data, sh.sanitize_html(read_fixture("page_table.html"))[0])
        values = leak_check.collect_recorded_values(os.path.join(self.tmp, "01-Resources", "raw"))
        self.assertIn("Jane Roe", values)
        self.assertEqual(leak_check.scan(self.tmp, values), [])

    def test_cli_self_check_error_writes_nothing(self):
        src = os.path.join(self.tmp, "01-Resources", "raw", "p.html")
        dst = os.path.join(self.tmp, "01-Resources", "sanitized", "p.html")
        os.makedirs(os.path.dirname(src))
        with open(src, "w", encoding="utf-8") as f:
            f.write(UNSANITIZABLE)
        code, out = self.run_cli(src, dst)
        self.assertEqual(code, 1)
        self.assertIn("self-check", out)
        self.assertNotIn("label&gt;", out)
        self.assertFalse(os.path.exists(dst))
        code, out = self.run_cli(os.path.join(FIX, "page_login.html"), dst)
        self.assertEqual(code, 0, out)
        self.assertIn("fallback_strict=0", out)


if __name__ == "__main__":
    unittest.main()
