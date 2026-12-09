"""Tests for psw_to_stepdoc.py. All workflows are synthetic (built with ps-workflow-standards' make_psw).

The module is skipped when the ps-workflow-standards skill is not installed (AF_SKILLS_HOME or ~/.claude/skills).
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, ".."))
CORE = os.path.normpath(os.path.join(HERE, "..", "..", "..", "af-standards-core", "scripts"))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, CORE)
import psw_to_stepdoc as p2s  # noqa: E402
import validate_contract  # noqa: E402

PS_SCRIPTS = os.path.join(os.environ.get("AF_SKILLS_HOME") or os.path.join(os.path.expanduser("~"), ".claude", "skills"),
                          "ps-workflow-standards", "scripts")
SUPPORT = os.path.join(PS_SCRIPTS, "tests", "support.py")
if not os.path.isfile(SUPPORT):
    raise unittest.SkipTest("ps-workflow-standards is not installed (no %s)" % SUPPORT)
_spec = importlib.util.spec_from_file_location("ps_support_for_af", SUPPORT)
support = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(support)
make_psw = support.make_psw

SENTINEL_DEFAULT = "zz-default-sentinel-q81"
SENTINEL_TEXT = "zz-typed-sentinel-k44"


def web(kind, name, locator, extra=""):
    """A classic web-gui step with an X-Path locator (invented field values)."""
    return (name, kind, "<criteria>X-Path</criteria><value>%s</value><index>0</index>%s" % (locator, extra))


def click(name, locator):
    return web("ClickStep", name, locator)


def settext(name, locator, text):
    return (name, "SetTextStep", "<setTextFields><field><criteria>X-Path</criteria><value>%s</value><text>%s</text>"
            "<clearText>Y</clearText></field></setTextFields>" % (locator, text))


def gettext(name, locator, out):
    return (name, "GetTextStep", "<getTextRow><field><criteria>X-Path</criteria><value>%s</value>"
            "<outputField>%s</outputField></field></getTextRow>" % (locator, out))


def hop(a, b):
    return (a, b)


def run(mod, picks=None, limit=300):
    """Read one module the way the Step Document says: steps in order, a decision jumps to its branch's goto
    (`next` = the following step, `end` = stop). `picks` maps a text found in a decision's description to the branch
    taken (`true` / `false`); an `always` jump takes its only branch, a `failed:` decision takes `false` unless picked.
    Returns the labels (locator id without LOC_, `call:<module>`, or the action) of the steps that ran, decisions
    left out."""
    picks = picks or {}
    steps = mod["steps"]
    at = {s["id"]: i for i, s in enumerate(steps)}
    out, i = [], 0
    while i < len(steps) and limit:
        limit -= 1
        st = steps[i]
        if st["action"] != "decision":
            out.append(st["locator"][4:] if st.get("locator") else "call:" + st["module"] if st["action"] == "call"
                       else st["action"])
            i += 1
            continue
        when = next((w for k, w in picks.items() if k in st["description"]),
                    "true" if st["condition"] == "always" else "false" if st["condition"].startswith("failed:")
                    else "true")
        goto = next(b["goto"] for b in st["branches"] if b["when"] == when)
        if goto == "end":
            break
        i = i + 1 if goto == "next" else at[goto]
    return out


def errors(doc):
    return [f for f in validate_contract.validate_stepdoc(doc) if f.severity == "error"]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="p2s_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def put(self, name, text, sub=""):
        d = os.path.join(self.tmp, sub) if sub else self.tmp
        return support.write(os.path.join(d, name), text)

    def steps_of(self, doc, mid=None):
        mods = doc["modules"] if mid is None else [m for m in doc["modules"] if m["id"] == mid]
        return [s for m in mods for s in m["steps"]]

    def login_psw(self):
        steps = [("Open Portal", "BeginStep", "<url>http://example.invalid/start</url>"),
                 settext("Type User", "//input[@id='user_box']", "${Portal_User}"),
                 settext("Type Pass", "//input[@type='password']", SENTINEL_TEXT),
                 click("Click Sign In", "//button[@id='sign_in']"),
                 gettext("Read Banner", "//div[@id='banner']", "BannerText")]
        hops = [("Open Portal", "Type User"), ("Type User", "Type Pass"), ("Type Pass", "Click Sign In"),
                ("Click Sign In", "Read Banner")]
        return make_psw("WF_Demo_Login", steps, params=[("Portal_User", ""), ("Portal_Url", "")], hops=hops)


class ConvertTests(Case):
    def test_linear_web_steps(self):
        p = self.put("WF_Demo_Login.psw", self.login_psw())
        doc, findings = p2s.convert(p)
        self.assertEqual([f for f in findings if f.severity == "error"], [])
        self.assertEqual(len(doc["modules"]), 1)
        m = doc["modules"][0]
        self.assertEqual(m["id"], "MOD_demo_login")
        self.assertEqual([s["action"] for s in m["steps"]],
                         ["navigate", "set_value", "set_value", "click", "get_value"])
        self.assertEqual([s["id"] for s in m["steps"]], ["MOD_demo_login.S%03d" % n for n in (10, 20, 30, 40, 50)])
        self.assertEqual(m["steps"][0]["value"], "${portal_url}")
        self.assertEqual(m["steps"][1]["value"], "${portal_user}")        # the workflow variable, renamed
        self.assertRegex(m["steps"][2]["value"], r"^\$\{[a-z][a-z0-9_]*\}$")  # a typed literal became a parameter
        self.assertEqual(m["steps"][4]["output"], "banner_text")
        self.assertEqual(m["outputs"], ["banner_text"])
        loc = doc["locators"][m["steps"][3]["locator"]]
        self.assertEqual(loc["strategies"][0]["by"], "xpath")
        self.assertEqual(loc["frames"], [])
        self.assertEqual(doc["flow"], ["MOD_demo_login"])
        self.assertEqual(doc["meta"]["sources"][0]["kind"], "workflow")

    def test_frames_become_part_of_the_locator(self):
        steps = [("Frame In", "SwitchFrameStep", "<locateCriteria>Id</locateCriteria><criteria>Id</criteria>"
                                                 "<value>work_frame</value>"),
                 click("Click Go", "//button[@id='go_button']"),
                 ("Frame Out", "SwitchFrameStep", "<locateCriteria>Default Content</locateCriteria>"),
                 click("Click Out", "//button[@id='out_button']")]
        p = self.put("WF_Frames.psw", make_psw("WF_Frames", steps, hops=[("Frame In", "Click Go"),
                                                                       ("Click Go", "Frame Out"),
                                                                       ("Frame Out", "Click Out")]))
        doc, findings = p2s.convert(p)
        self.assertEqual([s["action"] for s in doc["modules"][0]["steps"]], ["click", "click"])   # no frame steps
        a, b = [doc["locators"][s["locator"]] for s in doc["modules"][0]["steps"]]
        self.assertEqual(a["frames"], [{"by": "id", "value": "work_frame"}])
        self.assertEqual(b["frames"], [])
        self.assertEqual(errors(doc), [])

    def test_filter_rows_becomes_decision(self):
        fr = ("Check Banner", "FilterRows",
              "<send_true_to>Click Yes</send_true_to><send_false_to>Click No</send_false_to>"
              "<compare><condition><negated>N</negated><leftvalue>BannerText</leftvalue><function>=</function>"
              "<rightvalue/><value><name>constant</name><type>String</type><text>%s</text></value></condition></compare>"
              % SENTINEL_TEXT)
        steps = [gettext("Read Banner", "//div[@id='banner']", "BannerText"), fr,
                 click("Click Yes", "//button[@id='yes_button']"), click("Click No", "//button[@id='no_button']")]
        hops = [("Read Banner", "Check Banner"), ("Check Banner", "Click Yes"), ("Check Banner", "Click No")]
        p = self.put("WF_Branch.psw", make_psw("WF_Branch", steps, hops=hops))
        doc, findings = p2s.convert(p)
        m = doc["modules"][0]
        d = next(s for s in m["steps"] if s["action"] == "decision" and "Check Banner" in s["description"])
        by_loc = {s.get("locator"): s["id"] for s in m["steps"]}
        self.assertEqual(d["branches"], [{"when": "true", "goto": by_loc["LOC_click_yes"]},
                                         {"when": "false", "goto": by_loc["LOC_click_no"]}])
        self.assertIn("banner_text", d["condition"])
        self.assertEqual(run(m, {"Check Banner": "true"}), ["read_banner", "click_yes"])
        self.assertEqual(run(m, {"Check Banner": "false"}), ["read_banner", "click_no"])
        self.assertNotIn(SENTINEL_TEXT, json.dumps(doc))   # the compared constant is not copied
        self.assertEqual(errors(doc), [])

    def test_conditions_step_fused_with_its_filter(self):
        cs = ("Is Banner Shown", "ConditionsStep", "<criteria>X-Path</criteria><value>//div[@id='banner']</value>"
                                                 "<conditions>is displayed</conditions><output>Shown</output>")
        fr = ("Test Shown", "FilterRows", "<send_true_to>Click Yes</send_true_to><send_false_to>Click No</send_false_to>"
              "<compare><condition><negated>N</negated><leftvalue>Shown</leftvalue><function>=</function>"
              "<rightvalue/><value><name>c</name><type>Boolean</type><text>Y</text></value></condition></compare>")
        steps = [cs, fr, click("Click Yes", "//button[@id='yes_button']"), click("Click No", "//button[@id='no_button']")]
        hops = [("Is Banner Shown", "Test Shown"), ("Test Shown", "Click Yes"), ("Test Shown", "Click No")]
        doc, _ = p2s.convert(self.put("WF_Cond.psw", make_psw("WF_Cond", steps, hops=hops)))
        m = doc["modules"][0]
        d = m["steps"][0]
        self.assertEqual(d["action"], "decision")
        self.assertTrue(d["condition"].startswith("visible:LOC_"))
        self.assertEqual(len([s for s in m["steps"] if s["action"] == "click"]), 2)
        self.assertEqual(run(m, {"Is Banner Shown": "true"}), ["click_yes"])
        self.assertEqual(run(m, {"Is Banner Shown": "false"}), ["click_no"])
        self.assertEqual(errors(doc), [])

    def test_executor_becomes_call(self):
        child = make_psw("WF_Child_Job", [click("Click Go", "//button[@id='go_button']")])
        exe = ("Run Child", "WorkflowExecutor",
               "<specification_method>filename</specification_method>"
               "<filename>${Internal.Entry.Current.Directory}/WF_Child_Job.psw</filename>")
        parent = make_psw("WF_Parent_Job", [exe, click("Click Done", "//button[@id='done_button']")],
                          hops=[("Run Child", "Click Done")])
        self.put("WF_Child_Job.psw", child)
        self.put("WF_Parent_Job.psw", parent)
        doc, findings = p2s.convert(self.tmp)
        ids = [m["id"] for m in doc["modules"]]
        self.assertEqual(sorted(ids), ["MOD_child_job", "MOD_parent_job"])
        call = [s for s in self.steps_of(doc, "MOD_parent_job") if s["action"] == "call"]
        self.assertEqual([c["module"] for c in call], ["MOD_child_job"])
        self.assertEqual(doc["flow"], ["MOD_parent_job"])      # the called module is not a flow entry
        self.assertEqual(errors(doc), [])

    def test_process_hops_give_the_flow(self):
        self.put("WF_Alpha_Step.psw", make_psw("WF_Alpha_Step", [click("Click A", "//button[@id='a_button']")]))
        self.put("WF_Beta_Step.psw", make_psw("WF_Beta_Step", [click("Click B", "//button[@id='b_button']")]))
        self.put("PR_Main_Job.psp", psp("PR_Main_Job", [("Run Beta", "WF_Beta_Step.psw"),
                                                        ("Run Alpha", "WF_Alpha_Step.psw")]))
        doc, findings = p2s.convert(os.path.join(self.tmp, "PR_Main_Job.psp"))
        self.assertEqual(doc["flow"], ["MOD_beta_step", "MOD_alpha_step"])
        self.assertEqual(sorted(m["id"] for m in doc["modules"]), ["MOD_alpha_step", "MOD_beta_step"])
        self.assertEqual(errors(doc), [])

    def test_unknown_type_custom(self):
        steps = [click("Click One", "//button[@id='one_button']"), ("Do Zeta", "Zeta_Widget", "<opt>1</opt>")]
        p = self.put("WF_Odd.psw", make_psw("WF_Odd", steps, hops=[("Click One", "Do Zeta")]))
        doc, findings = p2s.convert(p)
        st = doc["modules"][0]["steps"]
        self.assertEqual(st[1]["action"], "custom")
        self.assertIn("Zeta_Widget", st[1]["description"])
        pw2 = [f for f in findings if f.code == "PW2"]
        self.assertEqual(len(pw2), 1)
        self.assertEqual(pw2[0].severity, "info")
        qs = doc["open_questions"]
        self.assertTrue(any(st[1]["id"] in q["text"] for q in qs))
        self.assertEqual(errors(doc), [])

    def test_unreachable_step_skipped(self):
        steps = [click("Click One", "//button[@id='one_button']"), click("Click Two", "//button[@id='two_button']"),
                 click("Click Lost", "//button[@id='lost_button']")]
        p = self.put("WF_Lost.psw", make_psw("WF_Lost", steps, hops=[("Click One", "Click Two")]))
        doc, findings = p2s.convert(p)
        self.assertEqual(len(doc["modules"][0]["steps"]), 2)
        pw3 = [f for f in findings if f.code == "PW3"]
        self.assertEqual([f.severity for f in pw3], ["warn"])
        self.assertIn("Click Lost", pw3[0].path + pw3[0].message)

    def test_sealed_refused(self):
        p = self.put("WF_Sealed.psw", "\x00\x01sealed-bytes-not-xml")
        doc, findings = p2s.convert(p)
        self.assertFalse(doc)
        pw1 = [f for f in findings if f.code == "PW1"]
        self.assertEqual([f.severity for f in pw1], ["error"])
        self.assertIn("unseal_copy.py", pw1[0].message)
        self.assertNotIn(self.tmp, pw1[0].path + pw1[0].message)   # no absolute path

    def test_sealed_in_folder_blocks_everything(self):
        self.put("WF_Plain.psw", make_psw("WF_Plain", [click("Click A", "//button[@id='a_button']")]))
        self.put("WF_Sealed.psw", "not xml at all")
        doc, findings = p2s.convert(self.tmp)
        self.assertFalse(doc)
        self.assertEqual([f.code for f in findings if f.severity == "error"], ["PW1"])

    def test_defaults_not_copied(self):
        raw = make_psw("WF_Secrets", [settext("Type Pass", "//input[@type='password']", "${Portal_Pass}"),
                                       click("Click In", "//button[@id='in_button']")],
                       params=[("Portal_Pass", SENTINEL_DEFAULT), ("Portal_Url", SENTINEL_DEFAULT + "-url")],
                       hops=[("Type Pass", "Click In")])
        raw = raw.replace("<name>Portal_Pass</name><description>Portal_Pass</description><type>String</type>"
                          "<default_value>" + support.enc(SENTINEL_DEFAULT) + "</default_value><secret>N</secret>",
                          "<name>Portal_Pass</name><description>Portal_Pass</description><type>String</type>"
                          "<default_value>" + support.enc(SENTINEL_DEFAULT) + "</default_value><secret>Y</secret>")
        self.assertIn("<secret>Y</secret>", raw)
        doc, _ = p2s.convert(self.put("WF_Secrets.psw", raw))
        text = json.dumps(doc, ensure_ascii=False)
        self.assertNotIn(SENTINEL_DEFAULT, text)
        self.assertNotIn("default", json.dumps([list(p) for p in doc["process"]["parameters"]]).lower())
        by = {p["name"]: p for p in doc["process"]["parameters"]}
        self.assertTrue(by["portal_pass"]["secret"])
        self.assertEqual(by["portal_pass"]["type"], "credential")
        self.assertFalse(by["portal_url"]["secret"])
        self.assertNotIn(SENTINEL_TEXT, text)

    def test_typed_literal_never_copied(self):
        doc, _ = p2s.convert(self.put("WF_Demo_Login.psw", self.login_psw()))
        self.assertNotIn(SENTINEL_TEXT, json.dumps(doc))
        self.assertNotIn("example.invalid", json.dumps(doc))
        pw = next(p for p in doc["process"]["parameters"] if p["name"] != "portal_user" and p["name"] != "portal_url")
        self.assertTrue(pw["secret"])      # the xpath says type=password

    def test_data_literal_in_xpath_becomes_a_parameter(self):
        steps = [click("Click Row", "//a[text()='%s']" % SENTINEL_TEXT)]
        doc, _ = p2s.convert(self.put("WF_Row.psw", make_psw("WF_Row", steps)))
        text = json.dumps(doc)
        self.assertNotIn(SENTINEL_TEXT, text)
        loc = next(iter(doc["locators"].values()))
        self.assertIn("${", loc["strategies"][0]["value"])
        self.assertEqual(errors(doc), [])

    def test_output_validates(self):
        self.put("WF_Demo_Login.psw", self.login_psw())
        fr = ("Check", "FilterRows", "<send_true_to>Click Yes</send_true_to><send_false_to>Click No</send_false_to>"
              "<compare><condition><leftvalue>BannerText</leftvalue><function>=</function><rightvalue/>"
              "<value><text>x</text></value></condition></compare>")
        self.put("WF_Main_Run.psw", make_psw("WF_Main_Run", [
            ("Run Login", "WorkflowExecutor", "<filename>WF_Demo_Login.psw</filename>"), gettext("Read", "//p[@id='t']", "BannerText"),
            fr, click("Click Yes", "//button[@id='y']"), click("Click No", "//button[@id='n']"),
            ("Zeta", "Zeta_Widget", ""), ("Missing", "WorkflowExecutor", "<filename>WF_Nowhere.psw</filename>")],
            hops=[("Run Login", "Read"), ("Read", "Check"), ("Check", "Click Yes"), ("Check", "Click No"),
                  ("Click No", "Zeta"), ("Zeta", "Missing")]))
        doc, findings = p2s.convert(self.tmp)
        self.assertEqual(errors(doc), [])
        self.assertEqual(doc["schema"], "af-stepdoc/1")
        self.assertTrue(any(f.code == "PW4" and f.severity == "warn" for f in findings))
        self.assertTrue(all(f.code != "PW1" for f in findings))

    def test_more_than_99_steps_are_chained(self):
        names = ["Click %03d" % i for i in range(120)]
        steps = [click(n, "//button[@id='b%s']" % chr(97 + i % 26)) for i, n in enumerate(names)]
        hops = list(zip(names, names[1:]))
        doc, _ = p2s.convert(self.put("WF_Long.psw", make_psw("WF_Long", steps, hops=hops)))
        self.assertEqual(len(doc["modules"]), 2)
        self.assertEqual(doc["modules"][0]["steps"][-1]["action"], "call")
        self.assertEqual(errors(doc), [])

    def test_missing_ps_standards_is_a_clear_error(self):
        p = self.put("WF_Demo_Login.psw", self.login_psw())
        old = os.environ.get("AF_SKILLS_HOME")
        os.environ["AF_SKILLS_HOME"] = os.path.join(self.tmp, "no-skills-here")
        try:
            doc, findings = p2s.convert(p)
        finally:
            if old is None:
                del os.environ["AF_SKILLS_HOME"]
            else:
                os.environ["AF_SKILLS_HOME"] = old
        self.assertFalse(doc)
        self.assertEqual([(f.code, f.severity) for f in findings], [("PW0", "error")])
        self.assertIn("ps-workflow-standards", findings[0].message)


class BracketPathTests(Case):
    def test_folder_with_brackets_in_its_name(self):
        d = os.path.join(self.tmp, "[x] work [bots]")
        os.makedirs(d)
        support.write(os.path.join(d, "WF_Demo_Login.psw"), self.login_psw())
        doc, findings = p2s.convert(d)
        self.assertEqual(len(doc["modules"]), 1)
        doc, findings = p2s.convert(os.path.join(d, "WF_Demo_Login.psw"))
        self.assertEqual(len(doc["modules"]), 1)


class FlowShapeTests(Case):
    """The Step Document read in sequence (with its gotos) must follow the workflow's control flow."""

    CHECK = ("Check Banner", "FilterRows",
             "<send_true_to>Click Yes</send_true_to><send_false_to>Click No</send_false_to>"
             "<compare><condition><negated>N</negated><leftvalue>BannerText</leftvalue><function>=</function>"
             "<rightvalue/><value><name>c</name><type>String</type><text>x</text></value></condition></compare>")

    def conv(self, name, steps, hops):
        doc, findings = p2s.convert(self.put(name + ".psw", make_psw(name, steps, hops=hops)))
        self.assertEqual(errors(doc), [])
        return doc, doc["modules"][0], findings

    def read(self):
        return gettext("Read Banner", "//div[@id='banner']", "BannerText")

    def blocking(self, doc):
        return [q["text"] for q in doc["open_questions"] if q["blocking"]]

    def test_if_else_with_a_join(self):
        steps = [self.read(), self.CHECK, click("Click Yes", "//button[@id='yes_b']"),
                 click("Click No", "//button[@id='no_b']"), click("Click Join", "//button[@id='join_b']")]
        hops = [("Read Banner", "Check Banner"), ("Check Banner", "Click Yes"), ("Check Banner", "Click No"),
                ("Click Yes", "Click Join"), ("Click No", "Click Join")]
        doc, m, _ = self.conv("WF_Diamond", steps, hops)
        self.assertEqual(run(m, {"Check Banner": "true"}), ["read_banner", "click_yes", "click_join"])
        self.assertEqual(run(m, {"Check Banner": "false"}), ["read_banner", "click_no", "click_join"])
        self.assertEqual(self.blocking(doc), [])        # a plain if/else needs no question

    def test_a_branch_that_reaches_an_already_placed_join(self):
        steps = [self.read(), self.CHECK, click("Click Yes", "//button[@id='yes_b']"),
                 click("Click Extra", "//button[@id='extra_b']"), click("Click No", "//button[@id='no_b']"),
                 click("Click Join", "//button[@id='join_b']"), click("Click After", "//button[@id='after_b']")]
        hops = [("Read Banner", "Check Banner"), ("Check Banner", "Click Yes"), ("Check Banner", "Click No"),
                ("Click Yes", "Click Extra"), ("Click Extra", "Click Join"), ("Click No", "Click Join"),
                ("Click Join", "Click After")]
        _, m, _ = self.conv("WF_Join", steps, hops)
        self.assertEqual(run(m, {"Check Banner": "true"}),
                         ["read_banner", "click_yes", "click_extra", "click_join", "click_after"])
        self.assertEqual(run(m, {"Check Banner": "false"}), ["read_banner", "click_no", "click_join", "click_after"])

    def test_branches_that_never_rejoin(self):
        steps = [self.read(), self.CHECK, click("Click Yes", "//button[@id='yes_b']"),
                 click("Yes Done", "//button[@id='yes_d']"), click("Click No", "//button[@id='no_b']"),
                 click("No Done", "//button[@id='no_d']")]
        hops = [("Read Banner", "Check Banner"), ("Check Banner", "Click Yes"), ("Check Banner", "Click No"),
                ("Click Yes", "Yes Done"), ("Click No", "No Done")]
        _, m, _ = self.conv("WF_Split", steps, hops)
        self.assertEqual(run(m, {"Check Banner": "true"}), ["read_banner", "click_yes", "yes_done"])
        self.assertEqual(run(m, {"Check Banner": "false"}), ["read_banner", "click_no", "no_done"])

    def test_an_error_path_cannot_be_fallen_into(self):
        a = web("ClickStep", "Click A", "//button[@id='a_b']",
                "<error><source_step>Click A</source_step><target_step>Handle Error</target_step></error>")
        steps = [a, click("Click B", "//button[@id='b_b']"), click("Handle Error", "//button[@id='h_b']"),
                 click("Notify", "//button[@id='n_b']")]
        hops = [("Click A", "Click B"), ("Click A", "Handle Error"), ("Handle Error", "Notify")]
        doc, m, _ = self.conv("WF_Err", steps, hops)
        self.assertEqual(run(m), ["click_a", "click_b"])                              # success: no handler
        self.assertEqual(run(m, {"Click A": "true"}), ["click_a", "handle_error", "notify"])   # failure
        d = next(s for s in m["steps"] if s["action"] == "decision")
        self.assertTrue(d["condition"].startswith("failed:" + m["steps"][0]["id"]))
        self.assertTrue(any(d["id"] in q for q in self.blocking(doc)), "the error decision needs a blocking question")

    def test_a_step_that_fans_out_is_a_question_not_a_layout(self):
        steps = [click("Click A", "//button[@id='a_b']"), click("Click B", "//button[@id='b_b']"),
                 click("Click C", "//button[@id='c_b']")]
        doc, m, _ = self.conv("WF_Fan", steps, [("Click A", "Click B"), ("Click A", "Click C")])
        self.assertEqual(run(m), ["click_a", "click_b"])          # C is not run as if it followed B
        c = next(s for s in m["steps"] if s.get("locator") == "LOC_click_c")
        self.assertTrue(any(c["id"] in q for q in self.blocking(doc)))

    def test_a_loop_back_is_a_question(self):
        steps = [click("Click Start", "//button[@id='s_b']"), click("Click A", "//button[@id='a_b']"),
                 ("Check Banner", "FilterRows",
                 "<send_true_to>Click A</send_true_to><send_false_to>Click Done</send_false_to><compare><condition>"
                 "<leftvalue>BannerText</leftvalue><function>=</function><rightvalue/><value><text>x</text></value>"
                 "</condition></compare>"), click("Click Done", "//button[@id='d_b']")]
        doc, m, _ = self.conv("WF_Back", steps, [("Click Start", "Click A"), ("Click A", "Check Banner"),
                                                  ("Check Banner", "Click A"), ("Check Banner", "Click Done")])
        d = next(s for s in m["steps"] if s["action"] == "decision")
        self.assertEqual(d["branches"][0]["goto"], m["steps"][1]["id"])          # the true branch goes back to A
        self.assertEqual(run(m, {"Check Banner": "false"}), ["click_start", "click_a", "click_done"])
        self.assertTrue(any(d["id"] in q for q in self.blocking(doc)), "a loop back needs a bound")

    def test_a_jump_across_the_split_of_a_long_module_is_a_question(self):
        names = ["Click %03d" % i for i in range(120)]
        steps = [click(n, "//button[@id='b%s']" % chr(97 + i % 26)) for i, n in enumerate(names)]
        steps.insert(2, ("Check Far", "FilterRows", "<send_true_to>Click 003</send_true_to>"
                         "<send_false_to>Click 110</send_false_to><compare><condition><leftvalue>X</leftvalue>"
                         "<function>=</function><rightvalue/><value><text>x</text></value></condition></compare>"))
        hops = [("Click 000", "Click 001"), ("Click 001", "Check Far"), ("Check Far", "Click 003"),
                ("Check Far", "Click 110")] + list(zip(names[3:], names[4:]))
        doc, _ = p2s.convert(self.put("WF_Far.psw", make_psw("WF_Far", steps, hops=hops)))
        self.assertEqual(errors(doc), [])
        ids = [m["id"] for m in doc["modules"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(len(ids) >= 2)
        self.assertTrue(any("split" in q for q in self.blocking(doc)))

    def test_part_module_ids_never_collide_with_other_modules(self):
        names = ["Click %03d" % i for i in range(120)]
        steps = [click(n, "//button[@id='b%s']" % chr(97 + i % 26)) for i, n in enumerate(names)]
        self.put("WF_Long.psw", make_psw("WF_Long", steps, hops=list(zip(names, names[1:]))))
        self.put("WF_Long_Part_2.psw", make_psw("WF_Long_Part_2", [click("Click Z", "//button[@id='z_b']")]))
        doc, _ = p2s.convert(self.tmp)
        ids = [m["id"] for m in doc["modules"]]
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertEqual(errors(doc), [])


class RobustnessTests(Case):
    def wait_doc(self, delay):
        w = web("WaitUntil", "Wait Banner", "//div[@id='banner_w']",
                "<expectedCondition>ElementPresent</expectedCondition><delay>%s</delay>" % delay)
        return p2s.convert(self.put("WF_Wait.psw", make_psw("WF_Wait", [w])))

    def test_non_numeric_wait_delay_defaults_to_30_seconds_with_a_note(self):
        for delay in ("${Wait_Time}", "zz-garbage-sentinel", "0", ""):
            doc, findings = self.wait_doc(delay)
            self.assertEqual([f for f in findings if f.severity == "error"], [], delay)
            st = doc["modules"][0]["steps"][0]
            self.assertEqual((st["action"], st["timeout_s"]), ("wait", 30), delay)
            self.assertIn("default 30 s", st["description"], delay)
            self.assertNotIn("zz-garbage-sentinel", json.dumps(doc))

    def test_a_numeric_wait_delay_is_kept_without_a_note(self):
        doc, _ = self.wait_doc("45")
        st = doc["modules"][0]["steps"][0]
        self.assertEqual(st["timeout_s"], 45)
        self.assertNotIn("default 30 s", st["description"])

    def test_an_unexpected_crash_is_a_pw0_error_without_values(self):
        p = self.put("WF_Demo_Login.psw", Case.login_psw(self))
        out = os.path.join(self.tmp, "step-document.json")

        def boom(*a, **k):
            raise ValueError("zz-crash-sentinel-77 in /some/path")
        old = p2s.Conv.build
        p2s.Conv.build = boom
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = p2s.main([p, "--out", out])
        finally:
            p2s.Conv.build = old
        self.assertEqual(code, 1)
        self.assertIn("PW0 error", buf.getvalue())
        self.assertIn("ValueError", buf.getvalue())
        self.assertNotIn("zz-crash-sentinel-77", buf.getvalue())
        self.assertFalse(os.path.exists(out))

    def test_page_scroll_with_a_failed_locator_is_custom_with_a_question(self):
        s = web("PageScroll", "Scroll Down", "${Internal.Entry.Current.Directory}//div")
        doc, _ = p2s.convert(self.put("WF_Scroll.psw", make_psw("WF_Scroll", [s])))
        st = doc["modules"][0]["steps"][0]
        self.assertEqual(st["action"], "custom")
        self.assertTrue(any(st["id"] in q["text"] and q["blocking"] for q in doc["open_questions"]))

    def test_page_scroll_without_a_locator_stays_a_scroll(self):
        s = ("Scroll Page", "PageScroll", "<criteria></criteria><value></value>")
        doc, _ = p2s.convert(self.put("WF_Scroll2.psw", make_psw("WF_Scroll2", [s])))
        self.assertEqual([x["action"] for x in doc["modules"][0]["steps"]], ["scroll"])

    def test_an_odd_condition_text_is_custom_and_never_echoed(self):
        cs = ("Is Odd", "ConditionsStep", "<criteria>X-Path</criteria><value>//div[@id='odd_d']</value>"
                                        "<conditions>zz-cond-sentinel-91!</conditions><output>Shown</output>")
        doc, _ = p2s.convert(self.put("WF_Odd2.psw", make_psw("WF_Odd2", [cs])))
        self.assertEqual(doc["modules"][0]["steps"][0]["action"], "custom")
        self.assertNotIn("zz-cond-sentinel-91", json.dumps(doc))
        self.assertEqual(errors(doc), [])


class SecretVariableTests(Case):
    def params(self, doc):
        return {p["name"]: p for p in doc["process"]["parameters"]}

    def test_a_variable_typed_into_a_password_field_is_secret(self):
        steps = [settext("Type Entry", "//input[@type='password']", "${Pwd}")]
        doc, _ = p2s.convert(self.put("WF_Pw.psw", make_psw("WF_Pw", steps, params=[("Pwd", "")])))
        p = self.params(doc)["pwd"]
        self.assertTrue(p["secret"])
        self.assertEqual(p["type"], "credential")

    def test_a_variable_in_a_field_named_for_a_secret_is_secret(self):
        steps = [settext("WSV_Passcode", "//input[@id='pc_box']", "${Passcode}")]
        doc, _ = p2s.convert(self.put("WF_Pc.psw", make_psw("WF_Pc", steps, params=[("Passcode", "")])))
        self.assertTrue(self.params(doc)["passcode"]["secret"])

    def test_an_ordinary_variable_stays_plain(self):
        steps = [settext("Type User", "//input[@id='user_box']", "${Portal_User}")]
        doc, _ = p2s.convert(self.put("WF_U.psw", make_psw("WF_U", steps, params=[("Portal_User", "")])))
        self.assertFalse(self.params(doc)["portal_user"]["secret"])

    def test_the_declared_secret_flag_survives(self):
        raw = make_psw("WF_D", [settext("Type User", "//input[@id='user_box']", "${Portal_User}")],
                       params=[("Portal_User", "")]).replace("<secret>N</secret>", "<secret>Y</secret>")
        doc, _ = p2s.convert(self.put("WF_D.psw", raw))
        self.assertTrue(self.params(doc)["portal_user"]["secret"])


class CliTests(Case):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = p2s.main(list(argv))
        return code, buf.getvalue()

    @staticmethod
    def status(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)["meta"]["status"]

    def test_cli_writes_json_and_markdown(self):
        d = os.path.join(self.tmp, "[in] bots")
        os.makedirs(d)
        support.write(os.path.join(d, "WF_Demo_Login.psw"), self.login_psw())
        out = os.path.join(self.tmp, "out dir", "step-document.json")
        md = os.path.join(self.tmp, "out dir", "step-document.md")
        code, text = self.run_cli(d, "--out", out, "--md", md)
        self.assertIn(code, (0, 2))
        with open(out, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(raw.endswith(b"\n"))
        doc = json.loads(raw.decode("utf-8"))
        self.assertEqual(errors(doc), [])
        with open(md, encoding="utf-8") as f:
            self.assertIn("## MOD_demo_login", f.read())
        self.assertIn("modules=1", text)
        self.assertNotIn(SENTINEL_TEXT, text)

    def test_cli_sealed_exits_1_and_writes_nothing(self):
        p = self.put("WF_Sealed.psw", "sealed bytes")
        out = os.path.join(self.tmp, "step-document.json")
        code, text = self.run_cli(p, "--out", out)
        self.assertEqual(code, 1)
        self.assertIn("PW1 error", text)
        self.assertIn("unseal_copy.py", text)
        self.assertFalse(os.path.exists(out))

    def test_cli_refuses_a_reviewed_output_without_force(self):
        p = self.put("WF_Demo_Login.psw", self.login_psw())
        out = os.path.join(self.tmp, "step-document.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"schema": "af-stepdoc/1", "meta": {"status": "reviewed"}}, f)
        code, text = self.run_cli(p, "--out", out)
        self.assertEqual(code, 1)
        self.assertEqual(self.status(out), "reviewed")
        code, _ = self.run_cli(p, "--out", out, "--force")
        self.assertIn(code, (0, 2))
        self.assertEqual(self.status(out), "draft")

    def test_cli_subprocess_isolated_mode(self):
        import subprocess
        p = self.put("WF_Demo_Login.psw", self.login_psw())
        out = os.path.join(self.tmp, "step-document.json")
        r = subprocess.run([sys.executable, "-I", "-B", os.path.join(SCRIPTS, "psw_to_stepdoc.py"), p, "--out", out],
                           capture_output=True, text=True, timeout=120)
        self.assertIn(r.returncode, (0, 2), r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(out))


def psp(name, calls):
    """A process: START -> each WORKFLOW entry in order (calls: [(entry name, file name)])."""
    ents = "<entry><name>START</name><type>SPECIAL</type></entry>"
    ents += "".join("<entry><name>%s</name><type>WORKFLOW</type><filename>${Internal.Entry.Current.Directory}/%s</filename>"
                    "</entry>" % c for c in calls)
    chain = ["START"] + [c[0] for c in calls]
    hops = "".join("<hop><from>%s</from><to>%s</to><enabled>Y</enabled><evaluation>Y</evaluation>"
                   "<unconditional>Y</unconditional></hop>" % x for x in zip(chain, chain[1:]))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<job><name>%s</name><parameters/><entries>%s</entries>'
            '<hops>%s</hops></job>\n' % (name, ents, hops))


if __name__ == "__main__":
    unittest.main()
