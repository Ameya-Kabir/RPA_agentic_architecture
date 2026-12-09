import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "af-standards-core", "scripts"))
import journey_to_stepdoc as j2s  # noqa: E402
import leak_check  # noqa: E402
import validate_contract  # noqa: E402

ALL = sorted(n for n in os.listdir(FIX) if n.endswith(".json"))


def fx(name):
    return os.path.join(FIX, name)


def errors(doc):
    return [f for f in validate_contract.validate_stepdoc(doc) if f.severity == "error"]


def build(*names, manifest=None):
    return j2s.build_stepdoc([fx(n) for n in names], "Demo", manifest)


def mod(doc, mid):
    return next(m for m in doc["modules"] if m["id"] == mid)


def strategies(doc):
    return [s for loc in doc["locators"].values() for s in loc["strategies"] + loc["frames"]]


def near_qs(doc):
    return [q for q in doc["open_questions"] if "which one is current" in q["text"]]


def headers(*cols):
    """A synthetic journey of header clicks (keep-tag text, so the XPaths stay as recorded)."""
    return {"URL": "", "actions": [
        {"eventType": "Web Click", "tagName": "TH", "xPath": "//th[text()='%s']" % c,
         "absXPath": "html/body/table/thead/tr/th[%d]" % (i + 1)} for i, c in enumerate(cols)]}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="j2s[x] ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def p(self, *parts):
        return os.path.join(self.tmp, *parts)

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = j2s.main(list(args))
        return code, buf.getvalue()


class ModuleShapeTests(unittest.TestCase):
    def test_login_module_shape(self):
        doc, _ = build("journey_login.json")
        self.assertEqual(errors(doc), [])
        self.assertEqual(doc["meta"]["status"], "draft")
        m = mod(doc, "MOD_journey_login")
        self.assertEqual([s["action"] for s in m["steps"]], ["navigate", "set_value", "set_value", "click"])
        self.assertEqual(m["steps"][0]["value"], "${portal_url}")
        self.assertEqual([s["id"] for s in m["steps"]],
                         ["MOD_journey_login.S%03d" % n for n in (10, 20, 30, 40)])
        for s in m["steps"]:
            self.assertEqual(s["reqs"], [])
            self.assertNotIn("_sig", s)
            if "locator" in s:
                self.assertIn(s["locator"], doc["locators"])
        portal = next(p for p in doc["process"]["parameters"] if p["name"] == "portal_url")
        self.assertNotIn("default", portal)
        self.assertNotIn("owner_literals", doc)
        self.assertEqual(doc["flow"], ["MOD_journey_login"])
        self.assertIn("portal_url", m["inputs"])

    def test_values_replaced(self):
        for name in ALL:
            j = j2s.load_journey(fx(name))
            doc, notes = build(name)
            dump = json.dumps(doc, ensure_ascii=False) + notes
            for a in j["actions"]:
                v = (a.get("value") or "").strip()
                if v:
                    self.assertNotIn(v, dump, name)

    def test_secret_detection(self):
        doc, _ = build("journey_login.json", "journey_otp_iframe.json")
        ps = {p["name"]: p for p in doc["process"]["parameters"]}
        self.assertEqual((ps["password"]["type"], ps["password"]["secret"]), ("credential", True))
        self.assertEqual((ps["passcode"]["type"], ps["passcode"]["secret"]), ("credential", True))
        self.assertEqual((ps["user_id"]["type"], ps["user_id"]["secret"]), ("string", False))

    def test_get_value_outputs(self):
        doc, _ = build("journey_read_values.json")
        m = mod(doc, "MOD_journey_read_values")
        gets = [s for s in m["steps"] if s["action"] == "get_value"]
        self.assertEqual([s["output"] for s in gets], ["patient_name", "birth_date"])
        self.assertEqual([o["name"] for o in doc["process"]["outputs"]], ["patient_name", "birth_date"])
        self.assertEqual(m["outputs"], ["patient_name", "birth_date"])
        self.assertEqual(errors(doc), [])

    def test_unknown_event_is_custom(self):
        doc, notes = build("journey_noise.json")
        customs = [s for s in mod(doc, "MOD_journey_noise")["steps"] if s["action"] == "custom"]
        self.assertEqual([s["description"] for s in customs], ["unmapped eventType Web Hover"])
        self.assertIn("unmapped eventType Web Hover", notes)

    def test_unsafe_stepname_not_used(self):
        doc, notes = build("journey_noise.json")
        dump = json.dumps(doc) + notes
        self.assertNotIn("Kim Lee Ray", dump)
        self.assertNotIn("Jane Roe", dump)
        ps = [p["name"] for p in doc["process"]["parameters"]]
        self.assertIn("member_ref", ps)
        self.assertIn("LOC_cell_name", doc["locators"])
        self.assertEqual(j2s.placeholder_name({"tagName": "TD", "stepName": "Kim Lee Ray"}, set()), "td_1")
        self.assertEqual(j2s.placeholder_name({"tagName": "INPUT", "stepName": "User ID"}, {"user_id"}),
                         "user_id_2")
        self.assertEqual(j2s.placeholder_name({"tagName": "INPUT", "id": "fld_20260117", "name": "dob"}, set()),
                         "dob")


class CleanTests(unittest.TestCase):
    def test_echo_and_overlay_dropped(self):
        j = j2s.load_journey(fx("journey_noise.json"))
        kept, drops = j2s.clean_actions(j["actions"])
        self.assertEqual(drops, {"echo": 2, "overlay": 2, "collapsed": 2})
        self.assertEqual(len(kept), len(j["actions"]) - 6)
        _, notes = build("journey_noise.json")
        self.assertIn("| MOD_journey_noise | 2 | 2 | 2 |", notes)

    def test_click_then_set_collapsed(self):
        click = {"eventType": "Web Click", "id": "findBox", "xPath": "//*[@id='findBox']", "tagName": "INPUT"}
        setv = dict(click, eventType="Web Set Value", value="abcd")
        kept, drops = j2s.clean_actions([click, setv])
        self.assertEqual(kept, [setv])
        self.assertEqual(drops["collapsed"], 1)
        other = dict(setv, id="otherBox", xPath="//*[@id='otherBox']")
        kept, drops = j2s.clean_actions([click, other])
        self.assertEqual(len(kept), 2)
        self.assertEqual(drops["collapsed"], 0)
        label = {"eventType": "Web Click", "tagName": "LABEL", "xPath": "//label[text()='Agree']",
                 "allPossibleXPaths": ["//label[@for='chk']"]}
        box = {"eventType": "Web Click", "tagName": "INPUT", "id": "chk"}
        kept, drops = j2s.clean_actions([label, box])
        self.assertEqual(kept, [box])
        self.assertEqual(drops["collapsed"], 1)
        # M1: only when the label's for= names the input's id
        css_label = {"eventType": "Web Click", "tagName": "LABEL", "cssSelector": "label[for=chk]"}
        self.assertEqual(j2s.clean_actions([css_label, box])[1]["collapsed"], 1)
        for lab in (dict(label, allPossibleXPaths=[]), dict(label, allPossibleXPaths=["//label[@for='other']"])):
            kept, drops = j2s.clean_actions([lab, box])
            self.assertEqual((len(kept), drops["collapsed"]), (2, 0))


class FrameTests(unittest.TestCase):
    def test_frame_by_xpath(self):
        doc, _ = build("journey_otp_iframe.json")
        loc = doc["locators"]["LOC_passcode"]
        self.assertEqual(loc["frames"], [{"by": "xpath", "value": "//iframe[@id='Login2FA-IFrame']"}])
        nested = j2s.frames_of({"iframeXPath": "//iframe[@id='outer'],//iframe[contains(@name,'inner')]",
                                "iframeIndices": "0,1"})
        self.assertEqual(nested, [{"by": "xpath", "value": "//iframe[@id='outer']"},
                                  {"by": "xpath", "value": "//iframe[contains(@name,'inner')]"}])

    def test_frame_by_index(self):
        doc, _ = build("journey_otp_iframe.json")
        self.assertEqual(doc["locators"]["LOC_verify"]["frames"], [{"by": "index", "value": 0}])
        # a dynamic frame id is never kept: falls back to the index
        self.assertEqual(doc["locators"]["LOC_agree"]["frames"], [{"by": "index", "value": 2}])
        self.assertEqual(j2s.frames_of({"iframeIndices": "", "iframeXPath": ""}), [])
        self.assertEqual(errors(doc), [])


    def test_unresolved_frame_level_becomes_custom(self):
        a = {"eventType": "Web Click", "tagName": "BUTTON", "id": "btnGo",
             "iframeXPath": "//iframe[@id='outer'],//iframe[@title='Jane Roe Chart']", "iframeIndices": ""}
        self.assertIsNone(j2s.frames_of(a))  # never a shorter chain
        self.assertEqual(j2s.frame_chain(a), ([{"by": "xpath", "value": "//iframe[@id='outer']"}], 2))
        doc, notes = j2s.build_stepdoc_from_journeys([("f.json", {"URL": "", "actions": [a]})], "Demo")
        step = doc["modules"][0]["steps"][1]
        self.assertEqual(step["action"], "custom")
        self.assertEqual(step["description"], "frame level 2 unresolved for LOC_btn_go")
        self.assertNotIn("locator", step)
        self.assertEqual(doc["locators"], {})
        q = [q for q in doc["open_questions"] if step["id"] in q["text"]]
        self.assertEqual(len(q), 1)
        self.assertTrue(q[0]["blocking"])
        self.assertNotIn("Jane Roe", json.dumps(doc) + notes)
        self.assertEqual(errors(doc), [])
        dyn = dict(a, iframeXPath="//iframe[@id='frame_77812']")
        self.assertEqual(j2s.frame_chain(dyn), ([], 1))


class StrategyTests(unittest.TestCase):
    def test_dynamic_id_not_primary(self):
        j = j2s.load_journey(fx("journey_read_values.json"))
        row = j["actions"][1]
        st, _ = j2s.rank_strategies(row, set())
        self.assertNotEqual(st[0]["by"], "id")
        self.assertFalse(any("48213" in s["value"] for s in st))
        self.assertFalse(any("deadbeef42" in s["value"] for s in st))

    def test_abs_xpath_last(self):
        j = j2s.load_journey(fx("journey_login.json"))
        st, _ = j2s.rank_strategies(j["actions"][0], set())
        self.assertLessEqual(len(st), 4)
        self.assertEqual(st[0], {"by": "id", "value": "Account_ID"})
        self.assertEqual(st[-1], {"by": "xpath", "value": "/html/body/form/div[1]/input"})
        self.assertEqual(st[2]["value"], "//form[@name='loginForm']//input[@name='Account_ID']")
        self.assertEqual(len({(s["by"], s["value"]) for s in st}), len(st))
        # the AE recorder writes absXPath without the leading slash
        st, _ = j2s.rank_strategies({"tagName": "INPUT", "id": "x1", "absXPath": "html/body/div[2]/input"}, set())
        self.assertEqual(st[-1], {"by": "xpath", "value": "/html/body/div[2]/input"})

    def test_text_predicate_parameterized(self):
        used = set()
        s, name = j2s.parameterize_text({"by": "xpath", "value": "//td[contains(text(),'Jane Roe')]"}, "td", used)
        self.assertEqual(s, {"by": "xpath", "value": "//td[contains(text(),'${row_key}')]"})
        self.assertEqual(name, "row_key")
        s, name = j2s.parameterize_text({"by": "xpath", "value": "//td[text()='Kim Lee']"}, "td", used)
        self.assertEqual(name, "row_key_2")
        s, name = j2s.parameterize_text({"by": "xpath", "value": "//a[text()='Rowan Pike']"}, "a", used)
        self.assertEqual(s["value"], "//a[text()='${link_text}']")
        # no anchor left after parameterizing: dropped
        self.assertEqual(j2s.parameterize_text({"by": "xpath", "value": "//*[text()='Jane Roe']"}, "td", set()),
                         (None, None))
        # @value is always data; a dynamic attribute literal drops the strategy
        s, name = j2s.parameterize_text({"by": "xpath", "value": "//input[@value='abc']"}, "input", set())
        self.assertEqual((s["value"], name), ("//input[@value='${row_key}']", "row_key"))
        self.assertEqual(j2s.parameterize_text({"by": "xpath", "value": "//div[@id='grid_99812']"}, "div", set()),
                         (None, None))
        # an unterminated literal cannot be replaced in place: fail closed
        self.assertEqual(j2s.parameterize_text({"by": "xpath", "value": "//td[text()='Jane Roe"}, "td", set()),
                         (None, None))
        doc, _ = build("journey_read_values.json")
        ps = {p["name"]: p for p in doc["process"]["parameters"]}
        self.assertEqual(ps["td_1_text"], {"name": "td_1_text", "type": "string", "required": False,
                                           "secret": False, "description": "row selector value"})
        self.assertIn("lnk_patient_text", ps)
        vals = [s["value"] for s in strategies(doc)]
        self.assertIn("//td[contains(text(),'${td_1_text}')]", vals)
        self.assertIn("//a[text()='${lnk_patient_text}']", vals)
        self.assertIn("//a[@title='${lnk_patient_text}']", vals)
        self.assertEqual(errors(doc), [])

    def test_same_literal_shares_one_parameter(self):
        cell = {"eventType": "Web Click", "tagName": "TD", "absXPath": "html/body/table/tr[2]/td[1]",
                "xPath": "//td[text()='Ann Bell']", "allPossibleXPaths": ["//td[contains(text(),'Ann Bell')]"]}
        head = {"eventType": "Web Get Value", "tagName": "SPAN", "id": "hdrName", "value": "Ann Bell",
                "xPath": "//span[@id='hdrName']", "allPossibleXPaths": ["//span[contains(text(),'Ann Bell')]"],
                "absXPath": "html/body/div[1]/span"}
        doc, notes = j2s.build_stepdoc_from_journeys([("rows.json", {"URL": "", "actions": [cell, head]})], "Demo")
        text_params = [p["name"] for p in doc["process"]["parameters"] if p["name"].endswith("_text")]
        self.assertEqual(text_params, ["td_1_text"])
        refs = [r for s in strategies(doc) for r in j2s.afcore.PARAM_RE.findall(s["value"])]
        self.assertEqual(refs, ["td_1_text"] * 3)  # two strategies of the cell, one of the header
        self.assertNotIn("Ann Bell", json.dumps(doc) + notes)  # the mapping itself is never written
        self.assertEqual(errors(doc), [])

    def test_parameter_named_after_locator(self):
        j = j2s.load_journey(fx("journey_read_values.json"))
        doc, _ = j2s.build_stepdoc_from_journeys([("r.json", j)], "Demo")
        self.assertEqual(doc["locators"]["LOC_lnk_patient"]["strategies"][1]["value"],
                         "//a[text()='${lnk_patient_text}']")
        # a clash gets _2
        doc, _ = j2s.build_stepdoc_from_journeys([("r.json", j)], "Demo", reserved={"lnk_patient_text"})
        self.assertEqual(doc["locators"]["LOC_lnk_patient"]["strategies"][1]["value"],
                         "//a[text()='${lnk_patient_text_2}']")
        self.assertEqual(errors(doc), [])

    def test_label_text_predicate_kept(self):
        s = {"by": "xpath", "value": "//label[text()='User ID']"}
        self.assertEqual(j2s.parameterize_text(s, "label", set()), (s, None))
        doc, _ = build("journey_read_values.json")
        self.assertIn("//label[text()='User ID']", [s["value"] for s in strategies(doc)])

    def test_leak_paths_other_than_value(self):
        doc, notes = build("journey_read_values.json")
        dump = json.dumps(doc, ensure_ascii=False) + notes
        for bad in ("row_48213", "48213", "Rowan Pike", "0412", "deadbeef42", "MRN", "44102", "Jane", "1960",
                    "20260117"):
            self.assertNotIn(bad, dump)
        self.assertIn("https://portal.example.test/chart/page.asp", notes)
        self.assertNotIn("portal.example.test", json.dumps(doc))

    def test_tainted_strategy_dropped(self):
        # a recorded value elsewhere that equals an id is never written as a strategy
        a = {"eventType": "Web Click", "tagName": "A", "id": "Logout", "linkText": "Logout",
             "absXPath": "/html/body/a"}
        doc, notes = j2s.build_stepdoc_from_journeys([("Logout_flow.json", {"URL": "", "actions": [a]})], "Demo")
        self.assertNotIn("Logout", json.dumps(doc) + notes)  # nor the file label that contains it
        self.assertEqual(doc["meta"]["sources"], [{"kind": "journey", "file": "journey file 1"}])
        self.assertEqual(doc["modules"][0]["id"], "MOD_logout_flow")  # case-sensitive, as leak_check
        self.assertEqual(errors(doc), [])


    def test_tainted_count_in_notes(self):
        a = {"eventType": "Web Click", "tagName": "A", "id": "Logout", "linkText": "Logout",
             "absXPath": "/html/body/a"}
        _, notes = j2s.build_stepdoc_from_journeys([("x.json", {"URL": "", "actions": [a]})], "Demo")
        self.assertIn("| Module | Parameterized | Dropped | Tainted |", notes)
        self.assertIn("| MOD_x | 0 | 0 | 1 |", notes)

    def test_css_attribute_outside_allowlist_dropped(self):
        for css in ("td[abbr='Quinn Vale']", "div[data-name='Rowan Pike']", "td[role='cell_48213']",
                    "span[title='Jane Roe']", "input[value='abcd']", "td[abbr='Kim", "a[href='/x?id=1']"):
            st, _ = j2s.rank_strategies({"tagName": "TD", "cssSelector": css}, set())
            self.assertFalse([s for s in st if s["by"] == "css"], css)
        st, _ = j2s.rank_strategies({"tagName": "INPUT", "cssSelector": "form#f input[name=q][type='text']"}, set())
        self.assertEqual(st, [{"by": "css", "value": "form#f input[name=q][type='text']"}])
        j = {"URL": "", "actions": [{"eventType": "Web Click", "tagName": "TD", "absXPath": "html/body/td",
                                     "cssSelector": "td[abbr='Quinn Vale']"}]}
        doc, notes = j2s.build_stepdoc_from_journeys([("c.json", j)], "Demo")
        self.assertNotIn("Quinn", json.dumps(doc) + notes)
        self.assertEqual(leak_check.collect_from_journey(j), {"Quinn Vale"})  # the gate sees it too

    def test_css_tainted_class_token_dropped(self):
        acts = [{"eventType": "Web Click", "tagName": "TD", "absXPath": "html/body/td[1]",
                 "cssSelector": "td.patient-QuinnVale"},
                {"eventType": "Web Click", "tagName": "TD", "absXPath": "html/body/td[2]",
                 "cssSelector": "td.cell.deadbeef42"},
                {"eventType": "Web Set Value", "tagName": "INPUT", "id": "q", "value": "QuinnVale"}]
        j = {"URL": "", "actions": acts}
        doc, notes = j2s.build_stepdoc_from_journeys([("c.json", j)], "Demo")
        text = json.dumps(doc) + notes
        self.assertNotIn("QuinnVale", text)
        self.assertNotIn("deadbeef42", text)
        self.assertFalse([s for s in strategies(doc) if s["by"] == "css"])
        for v in leak_check.collect_from_journey(j):
            self.assertNotIn(v, text)

    def test_css_role_and_for_are_stable(self):
        # NB1 probe: a stable [role] literal is neither collected by the gate nor a taint on generic words
        acts = [{"eventType": "Web Click", "tagName": "SPAN", "absXPath": "html/body/div/span[2]",
                 "cssSelector": "div[role='button'] > span:nth-of-type(2)"},
                {"eventType": "Web Click", "tagName": "BUTTON", "absXPath": "html/body/button"},
                {"eventType": "Web Click", "tagName": "LABEL", "cssSelector": "label[for='chkRemember']",
                 "absXPath": "html/body/label"},
                {"eventType": "Web Click", "tagName": "A", "absXPath": "html/body/a", "id": "nav1",
                 "cssSelector": "a[role='link']"},
                {"eventType": "Web Click", "tagName": "INPUT", "id": "chkRemember", "absXPath": "html/body/input"}]
        j = {"URL": "", "actions": acts}
        doc, notes = j2s.build_stepdoc_from_journeys([("r.json", j)], "Demo")
        text = json.dumps(doc, indent=2) + notes
        for v in leak_check.collect_from_journey(j):
            for form in leak_check.search_forms(v):
                self.assertNotIn(form, text)
        self.assertIn({"by": "id", "value": "chkRemember"}, doc["locators"]["LOC_chk_remember"]["strategies"])
        self.assertIn({"by": "css", "value": "a[role='link']"}, strategies(doc))
        self.assertEqual(errors(doc), [])

    def test_role_for_aria_probes_not_written(self):
        probes = [("TD", "td[role='Jane Roe']", None), ("LABEL", "label[for='Jane Roe']", None),
                  ("DIV", "div[aria-valuetext='Jane Roe']", None), ("DIV", "div[aria-description='Jane Roe Chart']",
                                                                    None),
                  ("TD", None, "//td[@role='Jane Roe']"), ("LABEL", None, "//label[@for='Jane Roe']"),
                  ("DIV", None, "//div[@aria-valuetext='Jane Roe']"), ("DIV", None, "//div[@aria-description='Jane Roe']")]
        for tag, css, xp in probes:
            a = {"eventType": "Web Click", "tagName": tag, "absXPath": "html/body/x"}
            if css:
                a["cssSelector"] = css
            else:
                a["allPossibleXPaths"] = [xp]
            j = {"URL": "", "actions": [a]}
            doc, notes = j2s.build_stepdoc_from_journeys([("p.json", j)], "Demo")
            text = json.dumps(doc) + notes
            self.assertNotIn("Jane Roe", text, css or xp)
            self.assertTrue(leak_check.collect_from_journey(j), css or xp)  # the gate sees it
            self.assertEqual(errors(doc), [])
        # stable values are still written
        st, _ = j2s.rank_strategies({"tagName": "TD", "cssSelector": "td[role='gridcell']",
                                     "allPossibleXPaths": ["//td[@role='row gridcell']"]}, set())
        self.assertEqual([s["value"] for s in st], ["//td[@role='row gridcell']", "td[role='gridcell']"])

    def test_css_text_pseudo_classes_dropped(self):
        for css in ("td:has-text('Quinn Vale')", "td:-soup-contains(Quinn Vale)", "td:is(.a)", 'td[name="q"] "x"'):
            st, _ = j2s.rank_strategies({"tagName": "TD", "cssSelector": css}, set())
            self.assertFalse([s for s in st if s["by"] == "css"], css)
        for css in ("li:nth-child(2)", "input:not([type=hidden])"):
            st, _ = j2s.rank_strategies({"tagName": "INPUT", "cssSelector": css}, set())
            self.assertEqual(st, [{"by": "css", "value": css}])
        j = {"URL": "", "actions": [{"eventType": "Web Click", "tagName": "TD", "absXPath": "html/body/td",
                                     "cssSelector": "td:has-text('Quinn Vale')"}]}
        doc, notes = j2s.build_stepdoc_from_journeys([("q.json", j)], "Demo")
        self.assertNotIn("Quinn", json.dumps(doc) + notes)

    def test_taint_mirrors_gate(self):
        # NB2: 'true' (and other ignored words) or a stable attribute's literal is no taint
        a = {"eventType": "Web Set Value", "tagName": "INPUT", "name": "q", "value": "abcd-1",
             "cssSelector": "input[aria-required='true'][name='q']"}
        doc, _ = j2s.build_stepdoc_from_journeys([("t.json", {"URL": "", "actions": [a]})], "Demo")
        self.assertEqual([s["by"] for s in strategies(doc)], ["name", "css"])
        self.assertNotIn("true", j2s.taint_values([{"actions": [a]}]))
        # NB3: double-escaped link text still taints (the gate's visible_text unescapes until stable)
        b = {"eventType": "Web Click", "tagName": "A", "id": "Logout", "absXPath": "html/body/a",
             "linkText": "&amp;lt;b&amp;gt;Logout&amp;lt;/b&amp;gt;"}
        doc, notes = j2s.build_stepdoc_from_journeys([("u.json", {"URL": "", "actions": [b]})], "Demo")
        self.assertNotIn("Logout", json.dumps(doc) + notes)

    def test_password_type_marks_secret(self):
        acts = [{"eventType": "Web Set Value", "tagName": "INPUT", "id": "fldA", "value": "zz-1",
                 "allPossibleXPaths": ["//input[@id='fldA' and @type='password']"]},
                {"eventType": "Web Set Value", "tagName": "INPUT", "id": "fldB", "value": "zz-2",
                 "cssSelector": "input[type=password]"},
                {"eventType": "Web Set Value", "tagName": "INPUT", "id": "userPwd", "value": "zz-3"},
                {"eventType": "Web Set Value", "tagName": "INPUT", "id": "fldC", "value": "zz-4",
                 "cssSelector": "input[type=text]"}]
        doc, _ = j2s.build_stepdoc_from_journeys([("p.json", {"URL": "", "actions": acts})], "Demo")
        ps = {p["name"]: (p["type"], p["secret"]) for p in doc["process"]["parameters"]}
        self.assertEqual(ps["fld_a"], ("credential", True))
        self.assertEqual(ps["fld_b"], ("credential", True))
        self.assertEqual(ps["user_pwd"], ("credential", True))
        self.assertEqual(ps["fld_c"], ("string", False))

    def test_tag_and_event_validated(self):
        a = {"eventType": "Web <b>Drag</b>", "tagName": "TD x<y", "absXPath": "html/body/td"}
        doc, notes = j2s.build_stepdoc_from_journeys([("t.json", {"URL": "", "actions": [a]})], "Demo")
        loc = next(iter(doc["locators"].values()))
        self.assertEqual(loc["description"], "el element")
        self.assertEqual(doc["modules"][0]["steps"][1]["description"], "unmapped eventType (not a plain name)")
        self.assertNotIn("<", json.dumps(doc))


class UrlTests(unittest.TestCase):
    def test_safelinks_unwrapped(self):
        wrapped = ("https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fportal.example.test%2Fapp"
                   "%2F48213%2Fpage%3Fmrn%3D99812&data=05%7C01%7Cpat.doe%40mail.example.test&reserved=0")
        self.assertEqual(j2s.sanitize_url(wrapped), "https://portal.example.test/app/{id}/page")
        self.assertEqual(j2s.sanitize_url("https://Portal.Example.test/a/b?x=1#y"), "https://portal.example.test/a/b")
        self.assertEqual(j2s.sanitize_url("http://[bad/x?k=v"), "")
        self.assertEqual(j2s.sanitize_url("https://h.example.test/a;jsessionid=AB12CD/b;v=Jane"),
                         "https://h.example.test/a/b")  # M5: matrix parameters stripped

    def test_url_that_is_a_recorded_value_reduced(self):
        # a Safe Links `url` value is itself recorded data: the notes never repeat it whole
        inner = "https://portal.example.test/app/signin/start.asp"
        _, notes = build("journey_safelinks.json")
        self.assertNotIn(inner, notes)
        self.assertIn("https://portal.example.test/app/signin/{id}", notes)
        taint = j2s.Taint({inner, "https://portal.example.test"})
        self.assertEqual(j2s.sanitize_url(inner + "?a=1", taint), "")


class OverlapTests(unittest.TestCase):
    def test_overlap_becomes_call(self):
        doc, notes = build("journey_login.json", "journey_login_then_read.json")
        m = mod(doc, "MOD_journey_login_then_read")
        self.assertEqual(m["steps"][0], {"id": "MOD_journey_login_then_read.S010", "action": "call",
                                         "module": "MOD_journey_login", "reqs": []})
        self.assertEqual([s["action"] for s in m["steps"]], ["call", "click", "get_value"])
        self.assertEqual(doc["flow"], ["MOD_journey_login_then_read"])
        self.assertIn("replaced by call MOD_journey_login", notes)
        self.assertEqual(near_qs(doc), [])  # I1: containment already resolved by the call
        # the replaced run's own parameters are gone
        names = [p["name"] for p in doc["process"]["parameters"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertNotIn("user_id_2", names)
        self.assertEqual(errors(doc), [])

    def test_near_duplicate_raises_question(self):
        doc, notes = build("journey_sort.json", "journey_sort_new.json")
        qs = near_qs(doc)
        self.assertEqual(len(qs), 1)
        self.assertTrue(qs[0]["text"].startswith("MOD_journey_sort and MOD_journey_sort_new"))
        self.assertTrue(qs[0]["blocking"])
        self.assertIn("MOD_journey_sort_new", notes)
        pairs = j2s.near_duplicates(doc["modules"])  # signatures stripped from the output
        self.assertEqual(pairs, [])
        far, _ = build("journey_sort.json", "journey_login.json")
        self.assertFalse(near_qs(far))

    def test_near_duplicate_by_ratio_0_6(self):
        self.assertEqual(j2s.NEAR_DUP_RATIO, 0.6)
        a = headers("Name", "Date", "Status", "Type", "Owner", "Size")
        b = headers("Name", "Date", "Status", "Type", "Rank", "Zone")  # 8/12 = 0.67: below 0.8, above 0.6
        doc, _ = j2s.build_stepdoc_from_journeys([("alpha.json", a), ("beta.json", b)], "Demo")
        qs = near_qs(doc)
        self.assertEqual(len(qs), 1)
        self.assertIn("67% equal", qs[0]["text"])

    def test_near_duplicate_by_suffix(self):
        a = headers("Name", "Date", "Status")
        b = headers("Rank", "Zone", "Kind", "Area")  # nothing in common
        for other in ("Sort_NEW.json", "sort-old.json", "Sort_copy.json", "Sort_v2.json"):
            doc, _ = j2s.build_stepdoc_from_journeys([("Sort.json", a), (other, b)], "Demo")
            qs = near_qs(doc)
            self.assertEqual(len(qs), 1, other)
            self.assertIn("names differ only by a suffix", qs[0]["text"])

    def test_near_duplicate_by_date_suffix(self):
        a, b = headers("Name", "Date"), headers("Rank", "Zone", "Kind")
        for other in ("Report_14042026.json", "Report_260414.json", "report 2026041.json"):
            doc, _ = j2s.build_stepdoc_from_journeys([("Report.json", a), (other, b)], "Demo")
            self.assertEqual(len(near_qs(doc)), 1, other)
        doc, _ = j2s.build_stepdoc_from_journeys([("Report.json", a), ("Report_12345.json", b)], "Demo")
        self.assertEqual(near_qs(doc), [])  # 5 digits is not a date

    def test_unrelated_files_no_question(self):
        a, b = headers("Name", "Date", "Status"), headers("Rank", "Zone", "Kind")
        for x, y in (("alpha.json", "beta.json"), ("Sort.json", "Sorting.json"), ("Login.json", "Login_flow.json"),
                     ("Sort_new.json", "Report_new.json")):
            doc, _ = j2s.build_stepdoc_from_journeys([(x, a), (y, b)], "Demo")
            self.assertEqual(near_qs(doc), [], (x, y))

    def test_signature_stable_under_extra_xpaths(self):
        # recorders list a varying number of allPossibleXPaths: the signature prefers the primary fields
        a = {"eventType": "Web Click", "tagName": "TD", "xPath": "//td[@role='gridcell']",
             "absXPath": "/html/body/table/tr[2]/td[1]", "allPossibleXPaths": ["//td[contains(text(),'Ann Bell')]"]}
        b = dict(a, allPossibleXPaths=a["allPossibleXPaths"] + ["//td[@role='gridcell' and @aria-colindex='a']"])
        self.assertNotEqual(j2s.rank_strategies(a, set())[0][0], j2s.rank_strategies(b, set())[0][0])
        self.assertEqual(j2s.signature(a), j2s.signature(b))

    def test_signature_ignores_values(self):
        a = j2s.load_journey(fx("journey_login.json"))["actions"][0]
        b = j2s.load_journey(fx("journey_login_then_read.json"))["actions"][0]
        self.assertNotEqual(a["value"], b["value"])
        self.assertEqual(j2s.signature(a), j2s.signature(b))
        self.assertNotIn(a["value"], j2s.signature(a))


class ManifestTests(Tmp):
    def copy(self, *names):
        for n in names:
            shutil.copy(fx(n), self.p(n))
        return [self.p(n) for n in names]

    def test_manifest_order_and_names(self):
        paths = self.copy("journey_login.json", "journey_read_values.json")
        with open(self.p("journeys.json"), "w", encoding="utf-8") as f:
            json.dump({"order": [{"file": "journey_read_values.json", "module": "MOD_read"},
                                 {"file": "journey_login.json", "module": "MOD_sign_in"}]}, f)
        manifest = j2s.read_manifest(self.tmp)
        doc, _ = j2s.build_stepdoc(paths, "Demo", manifest)
        self.assertEqual([m["id"] for m in doc["modules"]], ["MOD_read", "MOD_sign_in"])
        self.assertEqual(doc["modules"][0]["steps"][0]["action"], "navigate")
        self.assertFalse([q for q in doc["open_questions"] if "order" in q["text"]])
        out = self.p("02-Design", "step-document.json")
        code, _ = self.cli(*paths, "--project", "Demo", "--out", out, "--notes", self.p("02-Design", "n.md"))
        self.assertEqual(code, 0)
        self.assertEqual(json.load(open(out, encoding="utf-8"))["flow"][0], "MOD_read")
        # --manifest elsewhere wins over the default location; unlisted files follow and the order is asked
        os.makedirs(self.p("m"))
        with open(self.p("m", "order.json"), "w", encoding="utf-8") as f:
            json.dump({"order": [{"file": "journey_login.json"}]}, f)
        code, _ = self.cli(*paths, "--project", "Demo", "--out", out, "--notes", self.p("02-Design", "n.md"),
                           "--manifest", self.p("m", "order.json"))
        self.assertEqual(code, 0)
        doc = json.load(open(out, encoding="utf-8"))
        self.assertEqual([m["id"] for m in doc["modules"]], ["MOD_journey_login", "MOD_journey_read_values"])
        self.assertIn("by journeys.json", doc["open_questions"][0]["text"])

    def test_no_manifest_asks_order(self):
        self.assertIsNone(j2s.read_manifest(self.tmp))
        doc, notes = build("journey_read_values.json", "journey_login.json")
        self.assertEqual([m["id"] for m in doc["modules"]], ["MOD_journey_read_values", "MOD_journey_login"])
        q = doc["open_questions"][0]
        self.assertEqual(q["id"], "Q-001")
        self.assertIn("order", q["text"])
        self.assertIn(q["id"], notes)

    def test_bad_manifest_refused(self):
        paths = self.copy("journey_login.json")
        with open(self.p("journeys.json"), "w", encoding="utf-8") as f:
            json.dump({"order": [{"module": "MOD_x"}]}, f)
        code, out = self.cli(*paths, "--project", "Demo", "--out", self.p("o.json"), "--notes", self.p("n.md"))
        self.assertEqual(code, 1)
        self.assertIn("journeys.json", out)
        self.assertFalse(os.path.exists(self.p("o.json")))


    def test_manifest_duplicate_file_names_refused(self):
        for d in ("a", "b"):
            os.makedirs(self.p(d))
            shutil.copy(fx("journey_login.json"), self.p(d, "journey_login.json"))
        with open(self.p("a", "journeys.json"), "w", encoding="utf-8") as f:
            json.dump({"order": [{"file": "journey_login.json"}]}, f)
        code, out = self.cli(self.p("a", "journey_login.json"), self.p("b", "journey_login.json"), "--project", "D",
                             "--out", self.p("o.json"), "--notes", self.p("n.md"))
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("J1 error"), out)
        self.assertFalse(os.path.exists(self.p("o.json")))


class CliTests(Tmp):
    def test_bom_and_size(self):
        doc, _ = build("journey_bom.json")
        self.assertEqual(errors(doc), [])

        def journey(n, name):
            acts = [{"eventType": "Web Set Value" if i % 3 else "Web Click", "tagName": "INPUT",
                     "id": "field_" + "".join(chr(97 + (i // 26 ** k) % 26) for k in range(3)),
                     "xPath": "//input[@name='f%s']" % chr(97 + i % 26), "absXPath": "/html/body/div[%d]/input" % i,
                     "allPossibleXPaths": ["//form[@name='main']//input[@type='text']"],
                     "value": "typed-%05d" % i} for i in range(n)]
            path = self.p(name)
            with open(path, "w", encoding="utf-8-sig") as f:
                json.dump({"URL": "https://portal.example.test/x", "actions": acts}, f)
            return path

        def cpu_seconds(path):
            t = time.process_time()
            built, _ = j2s.build_stepdoc([path], "Demo")
            return time.process_time() - t, built

        def growth():
            # CPU time, not wall time: a busy machine slows the clock, not the algorithm.
            small, _ = cpu_seconds(journey(1000, "mid.json"))
            large, built = cpu_seconds(path)
            return max(small, 0.05), large, built

        path = journey(3000, "big.json")
        small, large, doc = growth()
        if large / small >= 6.0:  # a noisy sample: measure once more and keep the best of each
            small2, large2, doc = growth()
            small, large = min(small, small2), min(large, large2)
        # What this guards is the growth rate, not the speed of the machine: 3x the actions must cost about 3x
        # (linear). A quadratic build costs about 9x, so 6x separates them with room for timing noise on a loaded
        # box. The absolute cap only catches a hang.
        self.assertLess(large / small, 6.0, "build time grew %.1fx for 3x the actions (1000 actions %.2fs, "
                        "3000 actions %.2fs): not linear" % (large / small, small, large))
        self.assertLess(large, 60.0)
        self.assertEqual(errors(doc), [])
        steps = [s for m in doc["modules"] for s in m["steps"]]
        self.assertEqual(sum(s["action"] != "call" for s in steps), 3001)
        self.assertTrue(all(len(m["steps"]) <= 99 for m in doc["modules"]))
        self.assertEqual(doc["flow"], ["MOD_big"])  # parts are reached by call only
        self.assertEqual(doc["modules"][0]["steps"][-1], {"id": "MOD_big.S990", "action": "call",
                                                          "module": "MOD_big_part_2", "reqs": []})

    def test_reviewed_doc_not_overwritten(self):
        out = self.p("02-Design", "step-document.json")
        os.makedirs(os.path.dirname(out))
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"schema": "af-stepdoc/1", "meta": {"status": "reviewed"}}, f)
        before = open(out, encoding="utf-8").read()
        args = (fx("journey_login.json"), "--project", "Demo", "--out", out, "--notes", self.p("n.md"))
        code, msg = self.cli(*args)
        self.assertEqual(code, 1)
        self.assertIn("reviewed", msg)
        self.assertEqual(open(out, encoding="utf-8").read(), before)
        self.assertEqual(self.cli(*args, "--force")[0], 0)
        self.assertEqual(json.load(open(out, encoding="utf-8"))["meta"]["status"], "draft")

    def test_merge_adds_only_new_modules(self):
        out, notes = self.p("02-Design", "step-document.json"), self.p("02-Design", "intake-notes.md")
        base = ("--project", "Demo", "--out", out, "--notes", notes)
        self.assertEqual(self.cli(fx("journey_login.json"), *base)[0], 0)
        doc = json.load(open(out, encoding="utf-8"))
        doc["modules"][0]["name"] = "Owner edited"
        doc["locators"]["LOC_user_id"]["description"] = "owner text"
        with open(out, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        code, _ = self.cli(fx("journey_login.json"), fx("journey_read_values.json"), *base, "--merge")
        self.assertEqual(code, 0)
        merged = json.load(open(out, encoding="utf-8"))
        self.assertEqual([m["id"] for m in merged["modules"]], ["MOD_journey_login", "MOD_journey_read_values"])
        self.assertEqual(merged["modules"][0], doc["modules"][0])
        self.assertEqual(merged["locators"]["LOC_user_id"]["description"], "owner text")
        self.assertEqual(errors(merged), [])
        ids = [q["id"] for q in merged["open_questions"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_merge_guards(self):
        out = self.p("02-Design", "step-document.json")
        os.makedirs(os.path.dirname(out))
        args = (fx("journey_login.json"), "--project", "Demo", "--out", out, "--notes", self.p("n.md"))
        with open(out, "w", encoding="utf-8") as f:
            f.write("[1, 2]")
        code, msg = self.cli(*args, "--merge")
        self.assertEqual(code, 1)
        self.assertIn("J1 error", msg)
        with open(out, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(self.cli(*args, "--force")[0], 1)  # --force never overwrites an unreadable output
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"schema": "af-stepdoc/1", "meta": {"status": "reviewed"}}, f)
        code, msg = self.cli(*args, "--merge")  # M8: reviewed + --merge without --force
        self.assertEqual(code, 1)
        self.assertIn("reviewed", msg)

    def test_merged_output_leak_scan(self):
        root = self.p("[proj]")
        out = os.path.join(root, "02-Design", "step-document.json")
        notes = os.path.join(root, "02-Design", "intake-notes.md")
        base = ("--project", "Demo", "--out", out, "--notes", notes)
        self.assertEqual(self.cli(fx("journey_login.json"), *base)[0], 0)
        self.assertEqual(self.cli(fx("journey_read_values.json"), fx("journey_otp_iframe.json"), *base,
                                  "--merge")[0], 0)
        self.assertEqual(validate_contract.main([out]), 0)
        self.assertEqual(leak_check.check(root, FIX), [])

    def test_bracket_path_and_leak_check(self):
        root = self.p("[proj]")
        out = os.path.join(root, "02-Design", "step-document.json")
        notes = os.path.join(root, "02-Design", "intake-notes.md")
        journeys = [fx(n) for n in ALL if n != "journey_bom.json"]
        code, msg = self.cli(*journeys, "--project", "Demo", "--out", out, "--notes", notes)
        self.assertEqual(code, 0, msg)
        self.assertIn("modules=", msg)
        self.assertEqual(validate_contract.main([out]), 0)
        self.assertEqual(leak_check.check(root, FIX), [])

    def test_unreadable_journey(self):
        bad = self.p("bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json Jane Roe")
        code, out = self.cli(bad, "--project", "Demo", "--out", self.p("o.json"), "--notes", self.p("n.md"))
        self.assertEqual(code, 1)
        self.assertNotIn("Jane", out)
        self.assertNotIn(self.tmp, out)


class LeakTests(unittest.TestCase):
    def test_no_collected_value_in_output(self):
        """The strongest check: leak_check's own collector finds nothing of any fixture in its output."""
        for name in ALL:
            values = leak_check.collect_from_journey(j2s.load_journey(fx(name)))
            self.assertTrue(values, name)
            doc, notes = build(name)
            text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n" + notes
            for v in values:
                for form in leak_check.search_forms(v):
                    self.assertNotIn(form, text, "%s: a collected value (length %d) leaked" % (name, len(v)))

    def test_self_check_forces_j4(self):
        # fix round 3: the output is searched with the gate's matching; a hit raises J4, names no value,
        # and nothing is written
        planted = {"af-stepdoc/1", "draft from recorded journeys"}
        with mock.patch.object(j2s.leak_check, "collect_from_journey", return_value=planted):
            with self.assertRaises(j2s.JourneyError) as cm:
                build("journey_login.json")
        self.assertEqual(cm.exception.code, "J4")
        self.assertEqual(cm.exception.reason, "output failed self-check: 2 values")
        tmp = tempfile.mkdtemp(prefix="j2s[j4] ")
        self.addCleanup(shutil.rmtree, tmp, True)
        out, notes = os.path.join(tmp, "sd.json"), os.path.join(tmp, "notes.md")
        buf = io.StringIO()
        with mock.patch.object(j2s.leak_check, "collect_from_journey", return_value=planted), \
                contextlib.redirect_stdout(buf):
            code = j2s.main([fx("journey_login.json"), "--project", "Demo", "--out", out, "--notes", notes])
        self.assertEqual(code, 1)
        self.assertIn("J4 error", buf.getvalue())
        self.assertNotIn("af-stepdoc", buf.getvalue())
        self.assertFalse(os.path.exists(out) or os.path.exists(notes))

    def test_self_check_uses_canonical_forms(self):
        # a value that only appears in a composed encoding is still caught by the self-check
        with mock.patch.object(j2s.leak_check, "collect_from_journey", return_value={"recorded+journeys"}):
            with self.assertRaises(j2s.JourneyError) as cm:
                build("journey_login.json")
        self.assertEqual(cm.exception.code, "J4")

    def test_no_collected_value_in_combined_output(self):
        values = set()
        for name in ALL:
            values |= leak_check.collect_from_journey(j2s.load_journey(fx(name)))
        doc, notes = build(*[n for n in ALL if n != "journey_bom.json"])
        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n" + notes
        for v in values:
            for form in leak_check.search_forms(v):
                self.assertNotIn(form, text, "a collected value (length %d) leaked" % len(v))


if __name__ == "__main__":
    unittest.main()
