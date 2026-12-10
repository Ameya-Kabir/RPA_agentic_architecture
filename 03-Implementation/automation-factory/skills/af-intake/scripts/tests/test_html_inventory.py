"""html_inventory.py: locator proposals and checks against a sanitized page. All fixtures are synthetic."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "af-standards-core", "scripts"))
import html_inventory as hi  # noqa: E402
import sanitize_html as sh  # noqa: E402
import leak_check  # noqa: E402
import afcore  # noqa: E402
from test_sanitize_html import (FALLBACK, PROBE3, PROBE4, PROBE5, PROBE6, PROBE7_FORMAT, PROBE7_MIXED,  # noqa: E402
                                PROBE8, PROBE8_NAMES, UNSANITIZABLE)

OWNER_PROBE = "<td>Patient\n    Name</td><td>Referral+Status</td><th>Patient Name</th><th>Referral Status</th>"
OWNER_LITERALS = {"Patient Name", "Referral Status"}

PAGES = sorted(n for n in os.listdir(FIX) if n.startswith("page_") and n.endswith(".html"))


def read_fixture(name):
    with open(os.path.join(FIX, name), "r", encoding="utf-8-sig") as f:
        return f.read()


def sanitized(name):
    return sh.sanitize_html(read_fixture(name))[0]


def by_attr(inv, key, value):
    return next(e for e in inv if e["attrs"].get(key) == value)


def stepdoc(locators, steps, module="MOD_login", other=None):
    mods = [{"id": module, "steps": steps}]
    if other:
        mods.append(other)
    return {"schema": "af-stepdoc/1", "locators": locators, "modules": mods}


class InventoryTests(unittest.TestCase):
    def test_inventory_finds_inputs_and_frames(self):
        inv = hi.inventory(sanitized("page_login.html"))
        tags = [e["tag"] for e in inv]
        self.assertEqual(tags.count("input"), 4)
        self.assertIn("button", tags)
        self.assertIn("a", tags)
        self.assertIn("iframe", tags)
        user = by_attr(inv, "id", "Account_ID")
        self.assertEqual(user["suggested"][:2], [{"by": "id", "value": "Account_ID"},
                                                 {"by": "name", "value": "Account_ID"}])
        self.assertNotIn("value", [k for k, v in user["attrs"].items() if v])
        frame = by_attr(inv, "id", "Login2FA-IFrame")
        self.assertIn({"by": "index", "value": 0}, frame["suggested"])
        fs = hi.inventory(sanitized("page_frameset.html"))
        self.assertEqual([e["tag"] for e in fs], ["frame", "frame", "frame"])
        self.assertEqual([s for s in by_attr(fs, "name", "main")["suggested"] if s["by"] == "index"],
                         [{"by": "index", "value": 2}])

    def test_inventory_tables_and_role_button(self):
        inv = hi.inventory(sanitized("page_table.html"))
        table = by_attr(inv, "id", "inboxGrid")
        self.assertEqual(table["tag"], "table")
        self.assertIn({"by": "css", "value": "table.grid"}, table["suggested"])
        btn = by_attr(inv, "id", "btnFilter")
        self.assertEqual(btn["tag"], "div")
        self.assertIn({"by": "xpath", "value": "//div[@role='button']"}, btn["suggested"])
        save = by_attr(inv, "id", "btnSave")
        self.assertIn({"by": "xpath", "value": "//button[text()='Save Note']"}, save["suggested"])
        self.assertFalse(any(e["attrs"].get("role") == "search" for e in inv))  # not interactive
        self.assertEqual(table["suggested"][1], {"by": "css", "value": "table[data-testid='inbox-grid']"})

    def test_test_hook_suggested_other_data_never(self):
        inv = hi.inventory("<button data-qa='save-note' data-kind='referral' class='b'>Save</button>"
                           "<a data-cy='open_77812' href='/p/x'>Kim Lee</a>")
        self.assertEqual(inv[0]["suggested"][0], {"by": "css", "value": "button[data-qa='save-note']"})
        self.assertNotIn("referral", json.dumps(inv))
        self.assertEqual(inv[1]["attrs"], {"href": ""})

    def test_link_text_is_a_parameter(self):
        inv = hi.inventory(sanitized("page_table.html"))
        links = [e for e in inv if e["tag"] == "a"]
        self.assertEqual(len(links), 5)
        for e in links:
            self.assertIn({"by": "xpath", "value": "//a[text()='${link_text}']"}, e["suggested"])

    def test_at_most_four_strategies_and_only_allowed_by(self):
        for name in PAGES:
            for e in hi.inventory(sanitized(name)):
                self.assertLessEqual(len(e["suggested"]), 4)
                for s in e["suggested"]:
                    self.assertIn(s["by"], ("id", "name", "css", "xpath", "text", "index"))
                    if s["by"] == "index":
                        self.assertIn(e["tag"], ("iframe", "frame"))

    def test_inventory_never_suggests_data_literal(self):
        # even when handed a RAW page, no suggestion or attribute carries what the gate collects
        for name in PAGES:
            raw = read_fixture(name)
            values = leak_check.collect_from_html(raw)
            dumped = json.dumps(hi.inventory(raw), ensure_ascii=False)
            for v in values:
                self.assertNotIn(v, dumped, name)
        raw = ("<input id='row_884213' name='fld_20260117' title='Kim Lee' placeholder='Rowan Pike' type='text'>"
               "<div role='patient Ivy' id='x1'>Ivy Moss</div><button aria-label='Code 4471'>Go</button>"
               "<label for='Zoe Hart'>Who</label><a href='/p/55421?n=Jane' class='lnk deadbeef42'>Mia Sol</a>"
               "<input name='first last' value='Quinn Vale'>")
        inv = hi.inventory(raw)
        dumped = json.dumps(inv)
        for v in ("884213", "20260117", "Kim Lee", "Rowan Pike", "patient Ivy", "Ivy Moss", "4471", "Zoe Hart",
                  "55421", "Jane", "deadbeef42", "Mia Sol", "Quinn Vale"):
            self.assertNotIn(v, dumped)
        # a kept value that is not a safe locator literal (whitespace) is listed but never proposed
        self.assertNotIn("first last", json.dumps([e["suggested"] for e in inv]))

    def test_encoded_forms_never_listed_or_suggested(self):
        # fix round 1 (review probes): nothing encoded from a collected value reaches the inventory
        raw = ('<td>Jane Roe</td><input id="Jane%20Roe" name="Jane+Roe" type="text">'
               '<td>Kim &amp; Lee</td><button title="Kim &amp;amp; Lee">Kim &amp;amp; Lee</button>'
               "<div role='button' aria-braillelabel='Rowan Pike' data-testid='Ivy Moss'>Go</div>")
        dumped = json.dumps(hi.inventory(raw))
        for v in ("Jane", "Kim", "Rowan", "Ivy"):
            self.assertNotIn(v, dumped)

    def test_probe3_never_listed_or_suggested(self):
        # fix round 2: nothing whose canonical form holds a collected value reaches the inventory output
        for name, raw in PROBE3.items():
            with self.subTest(probe=name):
                inv = hi.inventory(raw)
                ctext = afcore.canon(json.dumps(inv)) + " | " + afcore.canon(json.dumps(inv, ensure_ascii=False))
                for v in leak_check.collect_from_html(raw):
                    self.assertNotIn(afcore.canon(v), ctext)
                self.assertFalse([s for e in inv for s in e["suggested"] if s["by"] == "id"])

    def test_strategy_ok_uses_encoded_forms(self):
        taint = hi.parity_taint("<td>Jane Roe</td>")
        self.assertFalse(hi.strategy_ok({"by": "id", "value": "Jane%20Roe"}, "input", taint))
        self.assertFalse(hi.strategy_ok({"by": "name", "value": "Jane+Roe"}, "input", taint))
        self.assertTrue(hi.strategy_ok({"by": "id", "value": "userBox"}, "input", taint))

    def test_suggestions_are_checked_by_the_rules(self):
        # values a sanitized page may still hold but a strategy must not: quotes, data characters
        inv = hi.inventory("<input id=\"it's\" name='a@b' class='ok-1 x'><button type='a=b'>Go</button>")
        dumped = json.dumps(inv)
        self.assertNotIn("it's", json.dumps([e["suggested"] for e in inv]))
        self.assertNotIn("a@b", json.dumps([e["suggested"] for e in inv]))
        self.assertIn("input.ok-1", dumped)
        self.assertNotIn("a=b", json.dumps([e["suggested"] for e in inv]))

    def test_malformed_html_does_not_crash(self):
        for html in ("\ufeff<input id='a'", "</div><button>Go", "<table><tr><td><a href='/x'>y", "", "<<>>"):
            hi.inventory(html)
            hi.check_locators(stepdoc({}, []), html, "MOD_login")


class CheckLocatorTests(unittest.TestCase):
    HTML = sanitized("page_login.html")

    def check(self, locators, steps, **kw):
        return hi.check_locators(stepdoc(locators, steps, **kw), self.HTML, "MOD_login")

    def test_check_locators_flags_missing(self):
        locs = {"LOC_user_id": {"strategies": [{"by": "id", "value": "Account_ID"}]},
                "LOC_gone": {"strategies": [{"by": "id", "value": "NoSuchField"},
                                            {"by": "css", "value": "input[name='nope']"}]}}
        steps = [{"id": "MOD_login.S010", "action": "set_value", "locator": "LOC_user_id", "value": "${u}"},
                 {"id": "MOD_login.S020", "action": "click", "locator": "LOC_gone"}]
        fs = self.check(locs, steps)
        self.assertEqual([(f.code, f.severity, f.path) for f in fs], [("HL1", "warn", "locators.LOC_gone")])
        self.assertNotIn("NoSuchField", fs[0].message)

    def test_any_matching_strategy_is_enough(self):
        locs = {"LOC_submit": {"strategies": [{"by": "id", "value": "wrong"},
                                              {"by": "css", "value": "button[type='submit']"}]},
                "LOC_form_user": {"strategies": [
                    {"by": "xpath", "value": "//form[@name='loginForm']//input[@name='Account_ID']"}]},
                "LOC_cls": {"strategies": [{"by": "css", "value": "button.btn-primary"}]}}
        steps = [{"id": "MOD_login.S0%d0" % i, "action": "click", "locator": k} for i, k in enumerate(locs, 1)]
        self.assertEqual(self.check(locs, steps), [])

    def test_scope_must_be_an_ancestor(self):
        locs = {"LOC_x": {"strategies": [{"by": "xpath", "value": "//div[@id='footer']//input[@name='Account_ID']"}]}}
        fs = self.check(locs, [{"id": "MOD_login.S010", "action": "click", "locator": "LOC_x"}])
        self.assertEqual([f.code for f in fs], ["HL1"])

    def test_param_strategy_matches_when_attribute_present(self):
        locs = {"LOC_p": {"strategies": [{"by": "xpath", "value": "//input[@name='${field_name}']"}]},
                "LOC_q": {"strategies": [{"by": "xpath", "value": "//input[@data-row='${row_key}']"}]},
                "LOC_r": {"strategies": [{"by": "id", "value": "${frame_id}"}]}}
        steps = [{"id": "MOD_login.S0%d0" % i, "action": "click", "locator": k} for i, k in enumerate(locs, 1)]
        fs = self.check(locs, steps)
        self.assertEqual([(f.code, f.path) for f in fs], [("HL1", "locators.LOC_q")])

    def test_unparseable_strategy_is_info(self):
        locs = {"LOC_link": {"strategies": [{"by": "xpath", "value": "//a[text()='${link_text}']"},
                                            {"by": "text", "value": "Sign In"}]},
                "LOC_mixed": {"strategies": [{"by": "xpath", "value": "/html/body/form/input"},
                                             {"by": "id", "value": "Account_ID"}]}}
        steps = [{"id": "MOD_login.S010", "action": "click", "locator": "LOC_link"},
                 {"id": "MOD_login.S020", "action": "click", "locator": "LOC_mixed"}]
        fs = self.check(locs, steps)
        self.assertEqual(sorted((f.code, f.severity, f.path) for f in fs),
                         [("HL2", "info", "locators.LOC_link.strategies[0]"),
                          ("HL2", "info", "locators.LOC_link.strategies[1]"),
                          ("HL2", "info", "locators.LOC_mixed.strategies[0]")])

    def test_only_the_module_is_checked(self):
        locs = {"LOC_a": {"strategies": [{"by": "id", "value": "Account_ID"}]},
                "LOC_b": {"strategies": [{"by": "id", "value": "elsewhere"}]},
                "LOC_c": {"strategies": [{"by": "id", "value": "alsoMissing"}]}}
        steps = [{"id": "MOD_login.S010", "action": "wait", "condition": "present:LOC_c", "locator": "LOC_a"}]
        other = {"id": "MOD_other", "steps": [{"id": "MOD_other.S010", "action": "click", "locator": "LOC_b"}]}
        fs = self.check(locs, steps, other=other)
        self.assertEqual([f.path for f in fs], ["locators.LOC_c"])

    def test_unknown_module_and_undefined_locator(self):
        fs = hi.check_locators(stepdoc({}, []), self.HTML, "MOD_nope")
        self.assertEqual([(f.code, f.severity) for f in fs], [("HL0", "error")])
        fs = self.check({}, [{"id": "MOD_login.S010", "action": "click", "locator": "LOC_undefined"}])
        self.assertEqual([(f.code, f.severity) for f in fs], [("HL0", "error")])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="inv[cli] ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, rel, text):
        path = os.path.join(self.tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = hi.main(["html_inventory.py"] + list(args))
        return code, out.getvalue()

    def test_refuses_input_outside_sanitized(self):
        raw = self.write("01-Resources/raw/p.html", read_fixture("page_table.html"))
        code, out = self.run_cli(raw)
        self.assertEqual(code, 1)
        self.assertIn("sanitized", out)
        self.assertNotIn("Jane Roe", out)
        self.assertNotIn(self.tmp, out)

    def test_refuses_raw_component_around_sanitized(self):
        # fix round 1: a sanitized/ folder inside (or holding) a raw/ folder is still raw
        for rel in ("01-Resources/raw/sanitized/p.html", "raw/x/sanitized/p.html", "sanitized/raw/p.html"):
            p = self.write(rel, read_fixture("page_table.html"))
            code, out = self.run_cli(p)
            self.assertEqual(code, 1, rel)
            self.assertIn("refused", out)
            self.assertNotIn("Jane Roe", out)

    def _stdout_clean(self, name, raw, owner_literals=frozenset()):
        p = self.write("01-Resources/sanitized/%s.html" % name, sh.sanitize_html(raw)[0])
        code, out = self.run_cli(p)
        self.assertEqual(code, 0, out)
        m = leak_check.ValueMatcher(leak_check.collect_from_html(raw), owner_literals)
        self.assertEqual(m.hits(out), [], name)  # the gate's own matching on stdout
        return json.loads(out)

    def test_probe4_and_fallback_stdout_passes_gate(self):
        # fix round 3: joined pieces never reach stdout, neither as attributes nor as suggestions
        for name, raw in dict(PROBE4, fallback=FALLBACK, **PROBE5, **PROBE6).items():
            with self.subTest(probe=name):
                inv = self._stdout_clean(name, raw)
                self.assertNotIn("Kim", json.dumps(inv))
        self.assertFalse([s for e in hi.inventory(PROBE4["comment_join"]) for s in e["suggested"]
                          if "Kim" in s["value"]])
        # probe10: no text suggestion carries the joined value, raw or sanitized input
        for name in ("btn_del", "lbl_input_q", "btn_end_br", "lbl_end_br_q", "soft_hyphen"):
            for page in (PROBE6[name], sh.sanitize_html(PROBE6[name])[0]):
                self.assertNotIn("Kim", json.dumps(hi.inventory(page)), name)

    def test_mixed_boundary_join_caught(self):
        # Task 8b (N1): no suggestion such as //button[text()='KimLee'] reaches stdout, raw or sanitized input
        for name, raw in PROBE7_MIXED.items():
            with self.subTest(probe=name):
                inv = self._stdout_clean(name, raw)
                self.assertNotIn("Kim", json.dumps(inv))
                for page in (raw, sh.sanitize_html(raw)[0]):
                    self.assertNotIn("Kim", json.dumps(hi.inventory(page)))

    def test_invisible_format_chars_stripped(self):
        # Task 8b (N2): no suggestion such as //button[text()='Kim<LRM>Lee'] reaches stdout
        for name, raw in PROBE7_FORMAT.items():
            with self.subTest(probe=name):
                inv = self._stdout_clean(name, raw)
                self.assertNotIn("Kim", json.dumps(inv, ensure_ascii=False))
                for page in (raw, sh.sanitize_html(raw)[0]):
                    self.assertNotIn("Kim", json.dumps(hi.inventory(page), ensure_ascii=False))

    def test_fix_round1_probes_stdout_passes_gate(self):
        # Task 8b fix round 1 (probe13-17): no name reaches stdout, raw or sanitized input
        for name, raw in PROBE8.items():
            with self.subTest(probe=name):
                inv = json.dumps(self._stdout_clean(name, raw), ensure_ascii=False)
                self.assertFalse([n for n in PROBE8_NAMES if n in inv])
                for page in (raw, sh.sanitize_html(raw)[0]):
                    text = json.dumps(hi.inventory(page), ensure_ascii=False)
                    self.assertFalse([n for n in PROBE8_NAMES if n in text])

    def test_owner_literal_probe_stdout_passes_gate(self):
        # fix round 3 (probe6): canonical owner-literal variants; the step document's literals pass too
        inv = self._stdout_clean("owner", OWNER_PROBE, OWNER_LITERALS)
        self.assertEqual(inv, [])
        self.write("02-Design/step-document.json", json.dumps({"owner_literals": sorted(OWNER_LITERALS)}))
        vals = leak_check.collect_from_html(OWNER_PROBE)
        self.assertEqual(leak_check.scan(self.tmp, vals, owner_literals=OWNER_LITERALS), [])

    def test_cli_reads_utf16_like_the_gate(self):
        # fix round 4: the page is decoded by BOM through leak_check.read_text
        p = os.path.join(self.tmp, "01-Resources", "sanitized", "login16.html")
        os.makedirs(os.path.dirname(p))
        with open(p, "wb") as f:
            f.write(sanitized("page_login.html").encode("utf-16"))
        code, out = self.run_cli(p)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out), hi.inventory(sanitized("page_login.html")))
        raw = self.write("01-Resources/raw/t.html", "")
        with open(raw, "wb") as f:
            f.write(read_fixture("page_table.html").encode("utf-32"))
        code, out = self.run_cli(raw, "--allow-raw")
        self.assertEqual(code, 0, out)
        self.assertIn("elements=12 ", out)

    def test_unsanitizable_page_refused(self):
        raw = self.write("01-Resources/raw/u.html", UNSANITIZABLE)
        code, out = self.run_cli(raw, "--allow-raw")
        self.assertEqual(code, 1)
        self.assertIn("self-check", out)
        with self.assertRaises(sh.SanitizeError):
            hi.inventory(UNSANITIZABLE)

    def test_probe3_stdout_passes_gate(self):
        # fix round 2: inventory stdout of each sanitized probe holds nothing the gate finds
        for name, raw in PROBE3.items():
            with self.subTest(probe=name):
                p = self.write("01-Resources/sanitized/%s.html" % name, sh.sanitize_html(raw)[0])
                code, out = self.run_cli(p)
                self.assertEqual(code, 0, out)
                ctext = afcore.canon(out)
                for v in leak_check.collect_from_html(raw):
                    for f in leak_check.search_forms(v):
                        self.assertNotIn(f, out)
                    self.assertNotIn(afcore.canon(v), ctext)

    def test_allow_raw_prints_counts_only(self):
        raw = self.write("01-Resources/raw/p.html", read_fixture("page_table.html"))
        code, out = self.run_cli(raw, "--allow-raw")
        self.assertEqual(code, 0, out)
        self.assertIn("elements=", out)
        for v in leak_check.collect_from_html(read_fixture("page_table.html")):
            self.assertNotIn(v, out)
        for attr in ("inboxGrid", "btnSave", "searchBox", "{"):
            self.assertNotIn(attr, out)

    def test_sanitized_prints_inventory_json(self):
        p = self.write("01-Resources/sanitized/login.html", sanitized("page_login.html"))
        code, out = self.run_cli(p)
        self.assertEqual(code, 0, out)
        inv = json.loads(out)
        self.assertTrue(any(e["attrs"].get("id") == "Account_ID" for e in inv))

    def test_stepdoc_check_exit_codes(self):
        p = self.write("01-Resources/sanitized/login.html", sanitized("page_login.html"))
        doc = stepdoc({"LOC_gone": {"strategies": [{"by": "id", "value": "NoSuchField"}]}},
                      [{"id": "MOD_login.S010", "action": "click", "locator": "LOC_gone"}])
        sd = self.write("02-Design/step-document.json", "\ufeff" + json.dumps(doc))
        code, out = self.run_cli(p, "--stepdoc", sd, "--module", "MOD_login")
        self.assertEqual(code, 2, out)
        self.assertIn("HL1 warn locators.LOC_gone:", out)
        code, out = self.run_cli(p, "--stepdoc", sd)
        self.assertEqual(code, 1)  # --stepdoc needs --module
        code, out = self.run_cli(p, "--stepdoc", os.path.join(self.tmp, "missing.json"), "--module", "MOD_login")
        self.assertEqual(code, 1)
        self.assertNotIn(self.tmp, out)

    def test_allow_raw_with_stepdoc_prints_counts(self):
        raw = self.write("01-Resources/raw/login.html", read_fixture("page_login.html"))
        doc = stepdoc({"LOC_gone": {"strategies": [{"by": "id", "value": "NoSuchField"}]}},
                      [{"id": "MOD_login.S010", "action": "click", "locator": "LOC_gone"}])
        sd = self.write("02-Design/step-document.json", json.dumps(doc))
        code, out = self.run_cli(raw, "--allow-raw", "--stepdoc", sd, "--module", "MOD_login")
        self.assertEqual(code, 2, out)
        self.assertIn("HL1=1", out)
        self.assertNotIn("LOC_gone", out)


if __name__ == "__main__":
    unittest.main()
