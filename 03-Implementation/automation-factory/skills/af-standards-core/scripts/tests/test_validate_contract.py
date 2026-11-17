import os
import sys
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


if __name__ == "__main__":
    unittest.main()
