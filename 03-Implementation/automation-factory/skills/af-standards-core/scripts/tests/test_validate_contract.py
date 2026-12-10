import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import afcore  # noqa: E402
import validate_contract as vc  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def fx(name):
    return afcore.load_json(os.path.join(FIX, name))


def codes(findings):
    return {f.code for f in findings}


def good_state():
    return {"schema": "af-state/1", "project": "P", "input_modes": ["journey"], "target": None,
            "phase": "intake",
            "gates": {"requirements": {"status": "pending", "mode": "human"},
                      "design": {"status": "pending", "mode": "human"}},
            "iteration": 0, "max_iterations": 3,
            "kb": {"domain_skills": [], "local": "02-Design/kb"},
            "history": [{"at": "2026-11-17T10:00:00Z", "phase": "intake", "event": "started"}]}


def good_results():
    return {"schema": "af-results/1", "iteration": 1, "environment": {"maven": True, "browser": True},
            "cases": {"TC-001": "pass", "TC-002": "skip"}, "verdict": "INCOMPLETE"}


class OkFixtures(unittest.TestCase):
    def test_ok_fixtures_clean(self):
        sd = fx("stepdoc_ok.json")
        self.assertEqual(vc.validate_stepdoc(sd), [])
        self.assertEqual(vc.validate_testcases(fx("testcases_ok.json")), [])
        self.assertEqual(vc.validate_testcases(fx("testcases_ok.json"), sd), [])
        with open(os.path.join(FIX, "requirements_ok.md"), encoding="utf-8") as f:
            self.assertEqual(vc.validate_requirements_md(f.read()), [])
        self.assertEqual(vc.validate_state(good_state()), [])
        self.assertEqual(vc.validate_results(good_results()), [])


class StepdocTests(unittest.TestCase):
    def setUp(self):
        self.sd = fx("stepdoc_ok.json")

    def step(self, mod, idx):
        return self.sd["modules"][mod]["steps"][idx]

    def has(self, code):
        self.assertIn(code, codes(vc.validate_stepdoc(self.sd)))

    def test_v2_unknown_action(self):
        self.step(0, 0)["action"] = "teleport"
        self.has("V2")

    def test_v3_undefined_locator(self):
        self.step(0, 1)["locator"] = "LOC_nope"
        self.has("V3")

    def test_v4_duplicate_step_id(self):
        self.step(0, 1)["id"] = "MOD_login.S010"
        self.has("V4")

    def test_v5_step_not_under_module(self):
        self.step(0, 0)["id"] = "MOD_inbox.S099"
        self.has("V5")

    def test_v6_unknown_goto(self):
        self.step(0, 3)["branches"][0]["goto"] = "MOD_ghost"
        self.has("V6")

    def test_v6_valid_targets(self):
        for t in ("MOD_login.S010", "MOD_inbox", "next", "end", "abort"):
            self.step(0, 3)["branches"][0]["goto"] = t
            self.assertNotIn("V6", codes(vc.validate_stepdoc(self.sd)), t)

    def test_v7_literal_value(self):
        self.step(0, 0)["value"] = "http://real.example.org/login"
        self.has("V7")

    def test_v7_literal_true_allowed(self):
        self.step(0, 0)["value"] = "http://invented.example.org/login"
        self.step(0, 0)["literal"] = True
        self.assertNotIn("V7", codes(vc.validate_stepdoc(self.sd)))

    def test_v7_non_string_value_is_a_literal(self):
        # final review item 8: "value": 48213 passed because only strings were checked
        for v in (48213, 3.5, True, False, ["a", "b"], {"k": "v"}):
            self.step(0, 0)["value"] = v
            self.has("V7")
            self.step(0, 0)["literal"] = True
            self.assertNotIn("V7", codes(vc.validate_stepdoc(self.sd)), repr(v))
            del self.step(0, 0)["literal"]

    def test_v7_null_or_absent_value_is_not_a_literal(self):
        self.step(0, 0)["value"] = None
        self.assertNotIn("V7", codes(vc.validate_stepdoc(self.sd)))
        del self.step(0, 0)["value"]
        self.assertNotIn("V7", codes(vc.validate_stepdoc(self.sd)))

    def test_v8_flow_unknown_module(self):
        self.sd["flow"].append("MOD_ghost")
        self.has("V8")

    def test_v10_wait_without_timeout(self):
        del self.step(1, 0)["timeout_s"]
        self.has("V10")

    def test_v10_other_actions(self):
        self.step(0, 2)["action"] = "call"
        del self.step(0, 2)["locator"]
        self.has("V10")

    def test_v10_get_value_needs_output(self):
        del self.step(2, 0)["output"]
        self.has("V10")

    def test_v11_five_strategies(self):
        self.sd["locators"]["LOC_user_id"]["strategies"] = [
            {"by": "id", "value": "a%d" % i} for i in range(5)]
        self.has("V11")

    def test_v12_absolute_xpath_not_last(self):
        self.sd["locators"]["LOC_submit"]["strategies"].reverse()
        fs = vc.validate_stepdoc(self.sd)
        self.assertIn("V12", codes(fs))
        self.assertTrue(all(f.severity == "warn" for f in fs if f.code == "V12"))

    def test_v13_unknown_param_in_strategy(self):
        self.sd["locators"]["LOC_patient_name"]["strategies"][0]["value"] = "//td[@data-label='${nope}']"
        self.has("V13")

    def test_v13_output_of_same_or_later_step_not_allowed(self):
        sd = self.sd
        # patient_name is produced by the step that itself uses this locator -> not earlier
        sd["locators"]["LOC_patient_name"]["strategies"][0]["value"] = "//td[@data-label='${patient_name}']"
        self.assertIn("V13", codes(vc.validate_stepdoc(sd)))

    def test_v13_earlier_get_value_output(self):
        sd = self.sd
        sd["modules"][0]["steps"].append(
            {"id": "MOD_login.S050", "action": "get_value", "locator": "LOC_otp_code",
             "output": "token_hint", "reqs": ["REQ-002"]})
        sd["locators"]["LOC_inbox_rows"]["strategies"][0]["value"] = "tr[title='${token_hint}']"
        self.assertNotIn("V13", codes(vc.validate_stepdoc(sd)))

    def test_bad_schema(self):
        self.sd["schema"] = "af-stepdoc/2"
        self.has("V1")


class TestcaseTests(unittest.TestCase):
    def setUp(self):
        self.tc = fx("testcases_ok.json")
        self.sd = fx("stepdoc_ok.json")

    def has(self, code, stepdoc=None):
        self.assertIn(code, codes(vc.validate_testcases(self.tc, stepdoc)))

    def test_tcv1_bad_id(self):
        self.tc["cases"][0]["id"] = "TC-1"
        self.has("TCV1")

    def test_tcv2_bad_kind(self):
        self.tc["cases"][0]["kind"] = "smoke"
        self.has("TCV2")

    def test_tcv3_bad_page_state(self):
        self.tc["cases"][0]["page_states"]["LOC_inbox_rows"] = "rows:x"
        self.has("TCV3")
        self.tc["cases"][0]["page_states"]["LOC_inbox_rows"] = "error:bogus"
        self.has("TCV3")

    def test_tcv4_duplicate_id(self):
        self.tc["cases"][1]["id"] = "TC-001"
        self.has("TCV4")

    def test_tcv5_no_reqs(self):
        self.tc["cases"][0]["reqs"] = []
        self.has("TCV5")

    def test_tcv6_undefined_locator(self):
        self.tc["cases"][0]["page_states"]["LOC_missing"] = "present"
        self.has("TCV6", self.sd)
        self.assertNotIn("TCV6", codes(vc.validate_testcases(self.tc)))


class StateTests(unittest.TestCase):
    def test_st1_illegal_phase(self):
        s = good_state()
        s["phase"] = "launch"
        self.assertIn("ST1", codes(vc.validate_state(s)))

    def test_st2_auto_mode(self):
        s = good_state()
        s["gates"]["design"]["mode"] = "auto"
        self.assertIn("ST2", codes(vc.validate_state(s)))

    def test_st3_ae_scratch_unseal(self):
        s = good_state()
        s["gates"]["design"]["ae_scratch_unseal"] = True
        self.assertEqual(vc.validate_state(s), [])
        s["gates"]["design"]["ae_scratch_unseal"] = "yes"
        self.assertIn("ST3", codes(vc.validate_state(s)))
        s = good_state()
        s["gates"]["requirements"]["ae_scratch_unseal"] = True
        self.assertIn("ST3", codes(vc.validate_state(s)))
        s = good_state()
        s["ae_scratch_unseal"] = True
        self.assertIn("ST3", codes(vc.validate_state(s)))

    def test_st4_bad_target(self):
        s = good_state()
        s["target"] = "cobol"
        self.assertIn("ST4", codes(vc.validate_state(s)))


class ResultsTests(unittest.TestCase):
    def test_rs1_bad_verdict(self):
        r = good_results()
        r["verdict"] = "MAYBE"
        self.assertIn("RS1", codes(vc.validate_results(r)))

    def test_rs2_bad_case_status(self):
        r = good_results()
        r["cases"]["TC-001"] = "passed"
        self.assertIn("RS2", codes(vc.validate_results(r)))


class RequirementsTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(FIX, "requirements_ok.md"), encoding="utf-8") as f:
            self.md = f.read()

    def test_rq1_missing_section(self):
        md = self.md.replace("## 3. Gaps", "## Gaps")
        self.assertIn("RQ1", codes(vc.validate_requirements_md(md)))

    def test_rq2_duplicate_id(self):
        md = self.md.replace("| REQ-002 |", "| REQ-001 |")
        self.assertIn("RQ2", codes(vc.validate_requirements_md(md)))

    def test_rq3_bad_priority(self):
        md = self.md.replace("| P2 |", "| P9 |")
        self.assertIn("RQ3", codes(vc.validate_requirements_md(md)))


class MalformedShapeTests(unittest.TestCase):
    """Wrong-typed nodes yield findings, never exceptions."""

    def setUp(self):
        self.sd = fx("stepdoc_ok.json")

    def test_v0_non_dict_strategy(self):
        self.sd["locators"]["LOC_user_id"]["strategies"][0] = "id"
        self.assertIn("V0", codes(vc.validate_stepdoc(self.sd)))

    def test_v0_non_dict_frame(self):
        self.sd["locators"]["LOC_inbox_rows"]["frames"][0] = 7
        self.assertIn("V0", codes(vc.validate_stepdoc(self.sd)))

    def test_v0_non_dict_module(self):
        self.sd["modules"].append("MOD_x")
        self.assertIn("V0", codes(vc.validate_stepdoc(self.sd)))

    def test_v0_non_dict_step(self):
        self.sd["modules"][0]["steps"].append(None)
        self.assertIn("V0", codes(vc.validate_stepdoc(self.sd)))

    def test_v0_non_dict_branch(self):
        self.sd["modules"][0]["steps"][3]["branches"].append("next")
        self.assertIn("V0", codes(vc.validate_stepdoc(self.sd)))

    def test_v6_unhashable_goto(self):
        self.sd["modules"][0]["steps"][3]["branches"][0]["goto"] = ["MOD_inbox"]
        self.assertIn("V6", codes(vc.validate_stepdoc(self.sd)))
        self.sd["modules"][0]["steps"][3]["branches"][0]["goto"] = {"a": 1}
        self.assertIn("V6", codes(vc.validate_stepdoc(self.sd)))

    def test_v0_top_level_types(self):
        for key in ("locators", "modules", "process", "flow"):
            sd = fx("stepdoc_ok.json")
            sd[key] = 5
            self.assertIn("V0", codes(vc.validate_stepdoc(sd)), key)

    def test_v0_non_str_ids_and_fields(self):
        self.sd["modules"][0]["id"] = ["x"]
        self.sd["modules"][0]["steps"][0]["id"] = 5
        self.sd["modules"][0]["steps"][1]["action"] = ["click"]
        vc.validate_stepdoc(self.sd)  # must not raise

    def test_stepdoc_non_dict_root(self):
        self.assertIn("V1", codes(vc.validate_stepdoc([])))

    def test_tcv8_non_dict_case(self):
        tc = fx("testcases_ok.json")
        tc["cases"].append("TC-003")
        self.assertIn("TCV8", codes(vc.validate_testcases(tc)))

    def test_tcv1_unhashable_id(self):
        for bad in (["x"], {"a": 1}, 5):
            tc = fx("testcases_ok.json")
            tc["cases"][0]["id"] = bad
            self.assertIn("TCV1", codes(vc.validate_testcases(tc)), bad)

    def test_v13_unhashable_get_value_output(self):
        self.sd["modules"][2]["steps"][0]["output"] = ["patient_name"]
        vc.validate_stepdoc(self.sd)  # must not raise
        self.sd["locators"]["LOC_user_id"]["strategies"][0]["value"] = "${x}"
        self.assertIn("V13", codes(vc.validate_stepdoc(self.sd)))

    def test_tcv8_cases_not_list(self):
        tc = fx("testcases_ok.json")
        tc["cases"] = {}
        self.assertIn("TCV8", codes(vc.validate_testcases(tc)))

    def test_tcv8_page_states_not_dict(self):
        tc = fx("testcases_ok.json")
        tc["cases"][0]["page_states"] = ["x"]
        self.assertIn("TCV8", codes(vc.validate_testcases(tc)))

    def test_st6_gates_list(self):
        s = good_state()
        s["gates"] = []
        self.assertIn("ST6", codes(vc.validate_state(s)))

    def test_st6_gate_not_dict(self):
        s = good_state()
        s["gates"]["design"] = "human"
        self.assertIn("ST6", codes(vc.validate_state(s)))

    def test_rs3_style_non_dict_cases(self):
        r = good_results()
        r["cases"] = []
        self.assertIn("RS2", codes(vc.validate_results(r)))

    def test_non_dict_roots(self):
        self.assertIn("ST0", codes(vc.validate_state([])))
        self.assertIn("RS0", codes(vc.validate_results([])))
        self.assertIn("TCV0", codes(vc.validate_testcases([])))


class RuleGapTests(unittest.TestCase):
    def setUp(self):
        self.sd = fx("stepdoc_ok.json")

    def test_v6_goto_null_with_idless_step(self):
        self.sd["modules"][0]["steps"][0].pop("id")
        self.sd["modules"][0]["steps"][3]["branches"][0]["goto"] = None
        self.assertIn("V6", codes(vc.validate_stepdoc(self.sd)))

    def test_v6_missing_goto_with_idless_step(self):
        self.sd["modules"][0]["steps"][0].pop("id")
        del self.sd["modules"][0]["steps"][3]["branches"][0]["goto"]
        self.assertIn("V6", codes(vc.validate_stepdoc(self.sd)))

    def test_v9_bad_and_duplicate_module_id(self):
        self.sd["modules"][1]["id"] = "Inbox"
        self.assertIn("V9", codes(vc.validate_stepdoc(self.sd)))
        sd = fx("stepdoc_ok.json")
        sd["modules"][1]["id"] = "MOD_login"
        self.assertIn("V9", codes(vc.validate_stepdoc(sd)))

    def test_v9_call_and_loop_unknown_module(self):
        self.sd["modules"][1]["steps"][1]["body"] = "MOD_ghost"
        self.assertIn("V9", codes(vc.validate_stepdoc(self.sd)))
        sd = fx("stepdoc_ok.json")
        sd["modules"][0]["steps"][2].update({"action": "call", "module": "MOD_ghost"})
        self.assertIn("V9", codes(vc.validate_stepdoc(sd)))

    def test_v14_bad_by_and_no_strategies(self):
        self.sd["locators"]["LOC_user_id"]["strategies"][0]["by"] = "index"
        self.assertIn("V14", codes(vc.validate_stepdoc(self.sd)))
        sd = fx("stepdoc_ok.json")
        sd["locators"]["LOC_otp_code"]["strategies"] = []
        self.assertIn("V14", codes(vc.validate_stepdoc(sd)))

    def test_v14_frame_index_must_be_whole_number(self):
        # Locators.load (Java) refuses a frame index it cannot parse as an int; catch it at the contract.
        for ok in (0, 2, "0", "12"):
            sd = fx("stepdoc_ok.json")
            sd["locators"]["LOC_inbox_rows"]["frames"] = [{"by": "index", "value": ok}]
            self.assertEqual([f for f in vc.validate_stepdoc(sd) if f.code == "V14"], [], ok)
        for bad in ("x", "1.5", "-1", " 1", "", "${frame_no}", "9999999999", 1.5, -1, True, None):
            sd = fx("stepdoc_ok.json")
            sd["locators"]["LOC_inbox_rows"]["frames"] = [{"by": "id", "value": "f"}, {"by": "index", "value": bad}]
            fs = [f for f in vc.validate_stepdoc(sd) if f.code == "V14"]
            self.assertEqual([(f.severity, f.path) for f in fs], [("error", "locators.LOC_inbox_rows.frames[1]")],
                             repr(bad))

    def test_v15_owner_literal_rules(self):
        self.sd["owner_literals"] = ["Sign Out", "Logout"]
        self.assertEqual(vc.validate_stepdoc(self.sd), [])
        for bad in ("Sign Out 2", "a@b", "x" * 41, "deadbeef1234", "", 7, None, ["Sign Out"]):
            sd = fx("stepdoc_ok.json")
            sd["owner_literals"] = ["Sign Out", bad]
            fs = [f for f in vc.validate_stepdoc(sd) if f.code == "V15"]
            self.assertEqual(len(fs), 1, repr(bad))
            self.assertEqual(fs[0].severity, "error")
        sd = fx("stepdoc_ok.json")
        sd["owner_literals"] = ["x" * 40]
        self.assertEqual(vc.validate_stepdoc(sd), [])

    def test_v15_non_list_is_finding_not_crash(self):
        for bad in ("Sign Out", {"a": 1}, 5):
            sd = fx("stepdoc_ok.json")
            sd["owner_literals"] = bad
            self.assertIn("V15", codes(vc.validate_stepdoc(sd)))

    def test_tcv0_bad_schema(self):
        tc = fx("testcases_ok.json")
        tc["schema"] = "x"
        self.assertIn("TCV0", codes(vc.validate_testcases(tc)))

    def test_tcv7_priority_origin_reqid(self):
        for key, val in (("priority", "P7"), ("origin", "somewhere"), ("reqs", ["REQ-1"])):
            tc = fx("testcases_ok.json")
            tc["cases"][0][key] = val
            self.assertIn("TCV7", codes(vc.validate_testcases(tc)), key)

    def test_tcv7_status_enum(self):
        # final review item 19: status is draft or approved (a missing status counts as draft)
        for val in ("done", "Approved", "", 1, True, [], {}):
            tc = fx("testcases_ok.json")
            tc["cases"][0]["status"] = val
            self.assertIn("TCV7", codes(vc.validate_testcases(tc)), repr(val))
        for val in ("draft", "approved"):
            tc = fx("testcases_ok.json")
            tc["cases"][0]["status"] = val
            self.assertEqual(vc.validate_testcases(tc), [], val)
        tc = fx("testcases_ok.json")
        tc["cases"][0].pop("status", None)
        self.assertEqual(vc.validate_testcases(tc), [])

    def test_st0_bad_schema(self):
        s = good_state()
        s["schema"] = "af-state/9"
        self.assertIn("ST0", codes(vc.validate_state(s)))

    def test_st5_bad_iteration(self):
        for key, val in (("iteration", "0"), ("max_iterations", -1), ("iteration", True)):
            s = good_state()
            s[key] = val
            self.assertIn("ST5", codes(vc.validate_state(s)), key)

    def test_rs0_bad_schema(self):
        r = good_results()
        r["schema"] = "nope"
        self.assertIn("RS0", codes(vc.validate_results(r)))

    def test_rq4_malformed_id(self):
        with open(os.path.join(FIX, "requirements_ok.md"), encoding="utf-8") as f:
            md = f.read().replace("| REQ-003 |", "| REQ-3 |")
        self.assertIn("RQ4", codes(vc.validate_requirements_md(md)))


class CliTests(unittest.TestCase):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = vc.main(list(argv))
        return rc, buf.getvalue()

    def tmp_json(self, obj, name="x.json"):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, name)
        afcore.dump_json(p, obj)
        return p

    def test_each_schema_clean(self):
        for name in ("stepdoc_ok.json", "testcases_ok.json", "requirements_ok.md"):
            rc, out = self.run_cli(os.path.join(FIX, name))
            self.assertEqual((rc, out), (0, ""), name)
        self.assertEqual(self.run_cli(self.tmp_json(good_state()))[0], 0)
        self.assertEqual(self.run_cli(self.tmp_json(good_results()))[0], 0)

    def test_exit_1_on_error_with_file_in_path(self):
        r = good_results()
        r["verdict"] = "MAYBE"
        p = self.tmp_json(r, "results.json")
        rc, out = self.run_cli(p)
        self.assertEqual(rc, 1)
        self.assertIn("RS1 error results.json:verdict:", out)

    def test_exit_2_warnings_only(self):
        sd = fx("stepdoc_ok.json")
        sd["locators"]["LOC_submit"]["strategies"].reverse()
        rc, out = self.run_cli(self.tmp_json(sd))
        self.assertEqual(rc, 2)
        self.assertIn("V12 warn", out)

    def test_stepdoc_option(self):
        tc = fx("testcases_ok.json")
        tc["cases"][0]["page_states"]["LOC_missing"] = "present"
        p = self.tmp_json(tc)
        self.assertEqual(self.run_cli(p)[0], 0)
        rc, out = self.run_cli(p, "--stepdoc", os.path.join(FIX, "stepdoc_ok.json"))
        self.assertEqual(rc, 1)
        self.assertIn("TCV6", out)

    def test_sch1_unknown_schema(self):
        rc, out = self.run_cli(self.tmp_json({"schema": "other/1"}))
        self.assertEqual(rc, 1)
        self.assertIn("SCH1", out)

    def test_sch2_unparseable_and_missing(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        bad = os.path.join(d, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        rc, out = self.run_cli(bad)
        self.assertEqual(rc, 1)
        self.assertIn("SCH2 error bad.json", out)
        rc, out = self.run_cli(os.path.join(d, "missing.json"))
        self.assertEqual(rc, 1)
        self.assertIn("SCH2", out)

    def test_subprocess_isolated_mode(self):
        script = os.path.join(HERE, "..", "validate_contract.py")
        r = subprocess.run([sys.executable, "-I", "-B", script, os.path.join(FIX, "stepdoc_ok.json")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
