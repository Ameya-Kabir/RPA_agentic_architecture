"""Tests for ae_cases_bridge.py. All data is synthetic and invented."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, ".."))
SKILL = os.path.abspath(os.path.join(SCRIPTS, ".."))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(SKILL, "..", "af-standards-core", "scripts"))
import afcore  # noqa: E402
import validate_contract  # noqa: E402
import ae_cases_bridge as bridge  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "ae_cases_bridge.py")


def loc(value):
    return {"strategies": [{"by": "id", "value": value}]}


STEPDOC = {
    "schema": "af-stepdoc/1",
    "process": {"parameters": [{"name": "portal_url"}, {"name": "user_name"}]},
    "locators": {"LOC_user": loc("user"), "LOC_inbox_rows": loc("rows"), "LOC_otp_code": loc("otp")},
    "flow": ["MOD_login", "MOD_inbox", "MOD_row"],
    "modules": [
        {"id": "MOD_login", "steps": [
            {"id": "MOD_login.S010", "action": "set_value", "locator": "LOC_user", "value": "${user_name}"},
            {"id": "MOD_login.S020", "action": "get_value", "locator": "LOC_otp_code", "output": "otp_text"}]},
        {"id": "MOD_inbox", "steps": [
            {"id": "MOD_inbox.S010", "action": "extract_table", "locator": "LOC_inbox_rows", "output": "inbox_rows"},
            {"id": "MOD_inbox.S020", "action": "loop", "over": "LOC_inbox_rows", "body": "MOD_row", "max": 50}]},
        {"id": "MOD_row", "steps": [
            {"id": "MOD_row.S010", "action": "custom", "description": "handle one row"}]},
    ],
}
STEP_MAP = {"MOD_login.S020": "WF_Login::WC_ReadOtp", "MOD_inbox.S010": "WF_Inbox::DSR_ReadInbox"}


def case(n, inputs=None, states=None, prio="P1"):
    return {"id": "TC-%03d" % n, "title": "synthetic case %d" % n, "reqs": ["REQ-001"], "kind": "happy",
            "priority": prio, "origin": "requirements", "inputs": inputs or {}, "page_states": states or {},
            "expected": "synthetic", "status": "approved"}


def tcs(*cases):
    return {"schema": "af-testcases/1", "cases": list(cases)}


def by_name(sim):
    return {c["name"]: c for c in sim["cases"]}


def sim_report(rows, section_verdict="PASS", findings=(), scripts=True):
    """A report in the simulator's format (ps-workflow-standards/references/simulation.md), rows invented."""
    lines = ["# Back-end simulation report", "",
             "Model of Process Studio, not Process Studio. Scripts: %s. Web UI, database, REST, mail and file steps "
             "are stubs that succeed." % ("run in Process Studio's Rhino engine" if scripts else "NOT run (--no-js)"), "",
             "| Project / module | Verdict | Cases | Findings |", "|---|---|---|---|",
             "| Synthetic_Proj / PR_Synthetic | %s | %d | 0 |" % (section_verdict, len(rows)), "",
             "## Synthetic_Proj / PR_Synthetic: %s" % section_verdict, "",
             "%d test cases | steps reached 5 of 5 | decisions covered 2 of 2" % len(rows), "",
             "| # | Case | Result | Steps | Errors | Warnings |", "|---|---|---|---|---|---|"]
    for i, (name, result, errs, warns) in enumerate(rows, 1):
        lines.append("| %d | %s | %s | 7 | %d | %d |" % (i, name, result, errs, warns))
    lines.append("")
    if findings:
        lines += ["### Findings", "", "| Sev | Code | Where | What | First seen in |", "|---|---|---|---|---|"]
        lines += list(findings) + [""]
    return "\n".join(lines) + "\n"


class BridgeTests(unittest.TestCase):
    def test_inputs_to_params(self):
        doc = tcs(case(1, inputs={"portal_url": "http://localhost/fixture/login.html", "user_name": "synthetic_user"}))
        sim = bridge.to_sim_cases(doc, STEP_MAP, STEPDOC)
        self.assertEqual(len(sim["cases"]), 1)
        c = sim["cases"][0]
        self.assertEqual(c["name"], "TC-001")
        self.assertEqual(c["params"], {"portal_url": "http://localhost/fixture/login.html",
                                       "user_name": "synthetic_user"})
        self.assertEqual(c["stubs"], {})
        self.assertEqual(c["forced"], {})
        self.assertEqual(c["expect"], "success")
        self.assertEqual(sim["findings"], [])

    def test_input_types(self):
        sim = bridge.to_sim_cases(tcs(case(1, inputs={"flag": True, "off": False, "count": 3})), STEP_MAP, STEPDOC)
        self.assertEqual(sim["cases"][0]["params"], {"count": "3", "flag": "true", "off": "false"})
        sim = bridge.to_sim_cases(tcs(case(1, inputs={"bad": ["x"]})), STEP_MAP, STEPDOC)
        self.assertEqual([(f.code, f.severity, f.path) for f in sim["findings"]], [("AEB0", "error", "TC-001")])

    def test_rows_state_to_stub(self):
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_inbox_rows": "rows:3"})), STEP_MAP, STEPDOC)
        stub = sim["cases"][0]["stubs"]
        self.assertEqual(list(stub), ["WF_Inbox::DSR_ReadInbox"])
        rows = stub["WF_Inbox::DSR_ReadInbox"]["rows"]
        self.assertEqual(len(rows), 3)
        for r in rows:
            self.assertTrue(all(str(v).startswith("SYNTHETIC-") for v in r.values()), r)
        self.assertEqual(sim["findings"], [])

    def test_absent_state_empty_rows(self):
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_inbox_rows": "absent", "LOC_otp_code": "absent"})),
                                  STEP_MAP, STEPDOC)
        self.assertEqual(sim["cases"][0]["stubs"], {"WF_Inbox::DSR_ReadInbox": {"rows": []},
                                                    "WF_Login::WC_ReadOtp": {"rows": []}})

    def test_unmapped_locator_reported(self):
        # LOC_user is used only by a set_value step with no map entry: the state cannot be applied.
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_user": "absent"}), case(2)), STEP_MAP, STEPDOC)
        codes = [(f.code, f.path) for f in sim["findings"]]
        self.assertIn(("AEB1", "TC-001"), codes)
        self.assertEqual([c["name"] for c in sim["cases"]], ["TC-002"])  # not simulated: becomes skip, not pass
        self.assertEqual(sim["skipped"], ["TC-001"])
        self.assertEqual([(f.code, f.severity) for f in sim["findings"]], [("AEB1", "warn")])
        # a locator the step document does not use at all is reported too
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_nowhere": "rows:2"})), STEP_MAP, STEPDOC)
        self.assertEqual([f.code for f in sim["findings"]], ["AEB1"])

    def test_present_state_needs_no_stub(self):
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_inbox_rows": "present", "LOC_user": "present"})),
                                  STEP_MAP, STEPDOC)
        self.assertEqual(sim["cases"][0]["stubs"], {})
        self.assertEqual([f.severity for f in sim["findings"]], ["warn"])  # LOC_user unmapped, still reported
        self.assertEqual(len(sim["cases"]), 1)

    def test_value_state(self):
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_otp_code": "value:synthetic-otp"})), STEP_MAP, STEPDOC)
        self.assertEqual(sim["cases"][0]["stubs"]["WF_Login::WC_ReadOtp"]["rows"], [{"otp_text": "synthetic-otp"}])

    def test_error_state_forces_error_hop(self):
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_inbox_rows": "error:timeout"})), STEP_MAP, STEPDOC)
        self.assertEqual([c["name"] for c in sim["cases"]], ["TC-001"])
        self.assertEqual(sim["cases"][0]["forced"], {"WF_Inbox::DSR_ReadInbox": "error"})
        self.assertEqual(sim["cases"][0]["stubs"], {})
        self.assertEqual(sim["findings"], [])

    def test_error_state_on_interaction_step(self):
        smap = dict(STEP_MAP, **{"MOD_login.S010": "WF_Login::WC_SetUser"})
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_user": "error:not_clickable"})), smap, STEPDOC)
        self.assertEqual(sim["cases"][0]["forced"], {"WF_Login::WC_SetUser": "error"})
        self.assertEqual(sim["findings"], [])

    def test_absent_on_click_style_step_forces_error(self):
        smap = dict(STEP_MAP, **{"MOD_login.S010": "WF_Login::WC_SetUser"})
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_user": "absent"})), smap, STEPDOC)
        self.assertEqual(sim["cases"][0]["forced"], {"WF_Login::WC_SetUser": "error"})
        self.assertEqual(sim["cases"][0]["stubs"], {})

    def test_error_state_unmapped_is_skipped_and_reported(self):
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_user": "error:timeout"})), STEP_MAP, STEPDOC)
        self.assertEqual(sim["cases"], [])
        self.assertEqual(sim["skipped"], ["TC-001"])
        self.assertEqual([(f.code, f.severity) for f in sim["findings"]], [("AEB1", "warn")])

    def test_control_step_is_not_stubbed(self):
        # a stub on a loop/decision step is ignored by the simulator (native handler): report it, do not apply it
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_inbox_rows": "rows:3"})),
                                  {"MOD_inbox.S020": "WF_Inbox::LOOP_Rows"}, STEPDOC)
        self.assertEqual(sorted(f.code for f in sim["findings"]), ["AEB1", "AEB5"])
        self.assertEqual(sim["cases"], [])

    def test_stub_collision_reported(self):
        smap = {"MOD_login.S020": "WF_X::SHARED", "MOD_inbox.S010": "WF_X::SHARED"}
        sim = bridge.to_sim_cases(tcs(case(1, states={"LOC_otp_code": "absent", "LOC_inbox_rows": "rows:2"})),
                                  smap, STEPDOC)
        self.assertEqual([(f.code, f.severity, f.path) for f in sim["findings"]], [("AEB6", "warn", "TC-001")])

    def test_expected_outcome_rule(self):
        self.assertEqual(bridge.expected_outcome({"expected": "Flow ends Diverted, no rows"}), "success")
        self.assertEqual(bridge.expected_outcome({"expected": "Flow ends with Failure after the retry"}), "failure")
        self.assertEqual(bridge.expected_outcome({"expected": "no failure here"}), "success")
        self.assertEqual(bridge.expected_outcome({}), "success")
        doc = tcs(dict(case(1), expected="ends with Failure"), case(2))
        sim = bridge.to_sim_cases(doc, STEP_MAP, STEPDOC)
        self.assertEqual([c["expect"] for c in sim["cases"]], ["failure", "success"])

    def test_bad_step_map_value(self):
        sim = bridge.to_sim_cases(tcs(case(1)), {"MOD_inbox.S010": "no_separator", "nonsense": "WF_A::B"}, STEPDOC)
        self.assertEqual(sorted(f.code for f in sim["findings"]), ["AEB2", "AEB2"])
        self.assertTrue(all(f.severity == "error" for f in sim["findings"]))

    def test_results_verdicts_mapped(self):
        rep = sim_report([("TC-001", "success", 0, 1), ("TC-002", "failure (step failed)", 0, 0),
                          ("TC-003", "success", 2, 0)])
        r = bridge.results_from_report(rep, ["TC-001", "TC-002", "TC-003", "TC-004"], iteration=2)
        self.assertEqual(r["cases"], {"TC-001": "pass", "TC-002": "fail", "TC-003": "fail", "TC-004": "skip"})
        self.assertEqual(r["verdict"], "FAIL")
        self.assertEqual(r["schema"], "af-results/1")
        self.assertEqual(r["iteration"], 2)
        self.assertEqual(validate_contract.validate_results(r), [])
        self.assertIs(r["environment"]["maven"], False)
        self.assertIs(r["environment"]["browser"], False)

    def test_results_pass_and_incomplete(self):
        rep = sim_report([("TC-001", "success", 0, 0), ("TC-002", "success", 0, 0)])
        self.assertEqual(bridge.results_from_report(rep, ["TC-001", "TC-002"])["verdict"], "PASS")
        r = bridge.results_from_report(rep, ["TC-001", "TC-002", "TC-003"])
        self.assertEqual((r["cases"]["TC-003"], r["verdict"]), ("skip", "INCOMPLETE"))
        r = bridge.results_from_report(rep, ["TC-001", "TC-003"], priorities={"TC-001": "P1", "TC-003": "P3"})
        self.assertEqual(r["verdict"], "PASS")  # only a P3 case skipped
        r = bridge.results_from_report(rep, ["TC-001", "TC-003"], priorities={"TC-003": "P2"})
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_results_expected_failure_passes_both_directions(self):
        rep = sim_report([("TC-001", "failure (SetWorkflowResult x = false)", 0, 0), ("TC-002", "success", 0, 0),
                          ("TC-003", "failure", 0, 0)])
        r = bridge.results_from_report(rep, ["TC-001", "TC-002", "TC-003"],
                                       expects={"TC-001": "failure", "TC-002": "failure"})
        # TC-001 expected failure, failed: pass. TC-002 expected failure but succeeded: fail.
        # TC-003 expected success (default) but failed: fail.
        self.assertEqual(r["cases"], {"TC-001": "pass", "TC-002": "fail", "TC-003": "fail"})

    def test_results_expected_failure_with_r2_error(self):
        # a step that fails with no error hop is the failure itself (R2 error); another error is not tolerated
        f = ["| error | R2 | WF_A::S | step fails and has no error hop | TC-001 |"]
        rep = sim_report([("TC-001", "failure (S failed)", 1, 0)], "FAIL", f)
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"], expects={"TC-001": "failure"})["cases"],
                         {"TC-001": "pass"})
        rep = sim_report([("TC-001", "failure (S failed)", 2, 0)], "FAIL", f)
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"], expects={"TC-001": "failure"})["cases"],
                         {"TC-001": "fail"})
        rep = sim_report([("TC-001", "failure (S failed)", 1, 0)], "FAIL")
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"], expects={"TC-001": "failure"})["cases"],
                         {"TC-001": "fail"})

    def test_nothing_ran_is_never_pass(self):
        r = bridge.results_not_run(["TC-001"], priorities={"TC-001": "P3"})
        self.assertEqual(r["verdict"], "INCOMPLETE")
        rep = sim_report([])  # a report with no case rows at all
        r = bridge.results_from_report(rep, ["TC-001", "TC-002"], priorities={"TC-001": "P3", "TC-002": "P3"})
        self.assertEqual(r["cases"], {"TC-001": "skip", "TC-002": "skip"})
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(bridge.results_from_report(rep, [])["verdict"], "INCOMPLETE")
        # one executed case beside skipped P3 cases still passes
        rep = sim_report([("TC-001", "success", 0, 0)])
        r = bridge.results_from_report(rep, ["TC-001", "TC-002"], priorities={"TC-002": "P3"})
        self.assertEqual(r["verdict"], "PASS")

    def test_case_row_with_pipes_in_reason(self):
        rep = sim_report([("TC-001", "failure (a | b | 9 | 8 | 7)", 3, 0)])
        r = bridge.results_from_report(rep, ["TC-001"])
        self.assertEqual(r["cases"], {"TC-001": "fail"})
        rep = sim_report([("TC-001", "success (x | y)", 0, 0)])
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"])["cases"], {"TC-001": "pass"})

    def test_unparseable_case_row_is_an_error_not_a_skip(self):
        rep = sim_report([("TC-001", "success", 0, 0)]).replace("| 7 | 0 | 0 |", "| seven | 0 |")
        with self.assertRaises(bridge.BridgeError) as cm:
            bridge.results_from_report(rep, ["TC-001"])
        self.assertEqual((cm.exception.finding.code, cm.exception.finding.severity), ("AEB4", "error"))
        self.assertIn("TC-001", cm.exception.finding.message)

    def test_scripts_not_run_is_incomplete_when_a_p1_p2_case_exists(self):
        # final review item 3: the simulator ran without the script engine, so P1/P2 results are placeholders
        rep = sim_report([("TC-001", "success", 0, 0), ("TC-002", "success", 0, 0)], scripts=False)
        r = bridge.results_from_report(rep, ["TC-001", "TC-002"], priorities={"TC-001": "P1", "TC-002": "P3"})
        self.assertEqual(r["cases"], {"TC-001": "pass", "TC-002": "pass"})
        self.assertIs(r["environment"]["scripts_run"], False)
        self.assertEqual(r["verdict"], "INCOMPLETE")
        r = bridge.results_from_report(rep, ["TC-001", "TC-002"], priorities={"TC-001": "P2"})
        self.assertEqual(r["verdict"], "INCOMPLETE")
        # no priorities given: a case is not known to be P3
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"])["verdict"], "INCOMPLETE")
        # only P3 cases: nothing required
        r = bridge.results_from_report(rep, ["TC-001", "TC-002"], priorities={"TC-001": "P3", "TC-002": "P3"})
        self.assertEqual(r["verdict"], "PASS")
        # a failure is still FAIL
        rep = sim_report([("TC-001", "failure", 0, 0)], scripts=False)
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"], priorities={"TC-001": "P1"})["verdict"], "FAIL")
        # scripts run: unchanged
        rep = sim_report([("TC-001", "success", 0, 0)])
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"], priorities={"TC-001": "P1"})["verdict"], "PASS")

    def test_report_flags(self):
        self.assertEqual(bridge.report_flags(sim_report([("TC-001", "success", 0, 0)])), [])
        fl = bridge.report_flags(sim_report([("TC-001", "success", 0, 0)], scripts=False))
        self.assertEqual([(f.code, f.severity) for f in fl], [("AEB7", "warn")])
        rep = sim_report([]).replace("| Project", "Not read (sealed or invalid): WF_A.psw\n\n| Project", 1)
        self.assertEqual([f.code for f in bridge.report_flags(rep)], ["AEB9"])
        self.assertNotIn("WF_A", " ".join(f.message for f in bridge.report_flags(rep)))

    def test_results_static_error_fails_all_cases(self):
        rep = sim_report([("TC-001", "success", 0, 0), ("TC-002", "success", 0, 0)], "FAIL",
                         ["| error | R1 | WF_Inbox::JS_Count | script does not compile | static check |"])
        r = bridge.results_from_report(rep, ["TC-001", "TC-002"])
        self.assertEqual(r["cases"], {"TC-001": "fail", "TC-002": "fail"})

    def test_results_case_in_two_sections_worst_wins(self):
        rep = sim_report([("TC-001", "success", 0, 0)]) + sim_report([("TC-001", "failure", 0, 0)])
        self.assertEqual(bridge.results_from_report(rep, ["TC-001"])["cases"], {"TC-001": "fail"})

    def test_not_a_report(self):
        with self.assertRaises(bridge.BridgeError):
            bridge.results_from_report("hello", ["TC-001"])

    def test_results_not_run(self):
        r = bridge.results_not_run(["TC-001", "TC-002"], iteration=1)
        self.assertEqual(r["cases"], {"TC-001": "skip", "TC-002": "skip"})
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(validate_contract.validate_results(r), [])

    def test_write_tc_map(self):
        with tempfile.TemporaryDirectory() as d:
            p = bridge.write_tc_map(d, tcs(case(1), case(2)))
            self.assertEqual(p, os.path.join(d, "tc-map.json"))
            data = afcore.load_json(p)
            self.assertEqual(sorted(data), ["TC-001", "TC-002"])
            self.assertTrue(all(data.values()))
            with open(p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertTrue(raw.endswith(b"\n"))

    def test_fixture_documents_are_valid(self):
        self.assertEqual(validate_contract.validate_stepdoc(STEPDOC), [])
        self.assertEqual(validate_contract.validate_testcases(
            tcs(case(1, states={"LOC_inbox_rows": "rows:3"})), STEPDOC), [])


class CliTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base, True)
        self.tmp = os.path.join(base, "proj [x]")  # brackets in the path, like the repo root
        os.makedirs(os.path.join(self.tmp, "04-Testing", "iteration-1"))
        self.iter = os.path.join(self.tmp, "04-Testing", "iteration-1")

    def put(self, name, obj, bom=False):
        p = os.path.join(self.tmp, name)
        with open(p, "w", encoding="utf-8-sig" if bom else "utf-8") as f:
            json.dump(obj, f)
        return p

    def cli(self, *args):
        r = subprocess.run([sys.executable, "-I", "-B", SCRIPT] + list(args), capture_output=True, text=True,
                           encoding="utf-8")
        return r.returncode, r.stdout

    def inputs(self, cases):
        return (self.put("test-cases.json", cases, bom=True), self.put("af-step-map.json", STEP_MAP),
                self.put("step-document.json", STEPDOC))

    def test_to_cases_cli(self):
        tcp, smp, sdp = self.inputs(tcs(case(1, {"user_name": "synthetic_user"}, {"LOC_inbox_rows": "rows:2"}),
                                        case(2, states={"LOC_inbox_rows": "absent"})))
        out = os.path.join(self.tmp, "sim", "cases.json")
        code, text = self.cli("to-cases", "--cases", tcp, "--step-map", smp, "--stepdoc", sdp, "--out", out,
                              "--iteration-dir", self.iter)
        self.assertEqual((code, text), (0, ""))
        sim = afcore.load_json(out)
        self.assertIsInstance(sim, list)  # the simulator's --cases file is a list of cases
        self.assertEqual([c["name"] for c in sim], ["TC-001", "TC-002"])
        self.assertEqual(sim[0]["params"], {"user_name": "synthetic_user"})
        self.assertEqual(len(sim[0]["stubs"]["WF_Inbox::DSR_ReadInbox"]["rows"]), 2)
        self.assertEqual(sim[1]["stubs"]["WF_Inbox::DSR_ReadInbox"]["rows"], [])
        self.assertEqual(sorted(afcore.load_json(os.path.join(self.iter, "tc-map.json"))), ["TC-001", "TC-002"])

    def test_to_cases_cli_unmapped_is_a_warning_and_not_mapped(self):
        tcp, smp, sdp = self.inputs(tcs(case(1, states={"LOC_user": "absent"}), case(2)))
        out = os.path.join(self.tmp, "cases.json")
        code, text = self.cli("to-cases", "--cases", tcp, "--step-map", smp, "--stepdoc", sdp, "--out", out,
                              "--iteration-dir", self.iter)
        self.assertEqual(code, 2)
        self.assertIn("AEB1 warn TC-001:", text)
        self.assertEqual([c["name"] for c in afcore.load_json(out)], ["TC-002"])
        self.assertEqual(list(afcore.load_json(os.path.join(self.iter, "tc-map.json"))), ["TC-002"])

    def test_to_cases_cli_bad_input(self):
        tcp, smp, sdp = self.inputs(tcs(case(1)))
        os.remove(smp)
        out = os.path.join(self.tmp, "cases.json")
        code, text = self.cli("to-cases", "--cases", tcp, "--step-map", smp, "--stepdoc", sdp, "--out", out)
        self.assertEqual(code, 1)
        self.assertIn("AEB0 error", text)
        self.assertFalse(os.path.exists(out))

    def test_results_cli(self):
        tcp, _, _ = self.inputs(tcs(case(1), case(2), case(3, prio="P3")))
        rp = os.path.join(self.tmp, "simulation_report.md")
        with open(rp, "w", encoding="utf-8") as f:
            f.write(sim_report([("TC-001", "success", 0, 0), ("TC-002", "success", 0, 0)]))
        out = os.path.join(self.iter, "results.json")
        code, text = self.cli("results", "--report", rp, "--cases", tcp, "--iteration", "1", "--out", out)
        self.assertEqual((code, text), (0, ""))
        doc = afcore.load_json(out)
        self.assertEqual(doc["cases"], {"TC-001": "pass", "TC-002": "pass", "TC-003": "skip"})
        self.assertEqual(doc["verdict"], "PASS")  # TC-003 is P3
        self.assertEqual(validate_contract.main([out]), 0)

    def test_results_cli_expected_outcome_from_cases(self):
        neg = dict(case(2), expected="Flow ends with Failure")
        tcp, _, _ = self.inputs(tcs(case(1), neg))
        rp = os.path.join(self.tmp, "simulation_report.md")
        with open(rp, "w", encoding="utf-8") as f:
            f.write(sim_report([("TC-001", "success", 0, 0), ("TC-002", "failure (SetWorkflowResult x = false)", 0, 0)]))
        out = os.path.join(self.iter, "results.json")
        code, text = self.cli("results", "--report", rp, "--cases", tcp, "--iteration", "1", "--out", out)
        self.assertEqual((code, text), (0, ""))
        self.assertEqual(afcore.load_json(out)["cases"], {"TC-001": "pass", "TC-002": "pass"})

    def test_results_cli_scripts_not_run_is_a_warning(self):
        tcp, _, _ = self.inputs(tcs(case(1)))
        rp = os.path.join(self.tmp, "simulation_report.md")
        with open(rp, "w", encoding="utf-8") as f:
            f.write(sim_report([("TC-001", "success", 0, 0)], scripts=False))
        out = os.path.join(self.iter, "results.json")
        code, text = self.cli("results", "--report", rp, "--cases", tcp, "--iteration", "1", "--out", out)
        self.assertEqual(code, 2)
        self.assertIn("AEB7 warn", text)
        doc = afcore.load_json(out)
        self.assertEqual(doc["environment"]["scripts_run"], False)
        self.assertEqual(doc["cases"], {"TC-001": "pass"})
        self.assertEqual(doc["verdict"], "INCOMPLETE")  # script results were placeholders: never PASS

    def test_empty_case_list_rejected(self):
        tcp = self.put("test-cases.json", tcs())
        out = os.path.join(self.iter, "results.json")
        code, text = self.cli("results", "--not-run", "--cases", tcp, "--iteration", "1", "--out", out)
        self.assertEqual(code, 1)
        self.assertIn("AEB0 error", text)
        self.assertFalse(os.path.exists(out))

    def test_results_cli_not_run(self):
        tcp, _, _ = self.inputs(tcs(case(1), case(2)))
        out = os.path.join(self.iter, "results.json")
        code, _ = self.cli("results", "--not-run", "--cases", tcp, "--iteration", "1", "--out", out)
        self.assertEqual(code, 0)
        doc = afcore.load_json(out)
        self.assertEqual((doc["verdict"], doc["cases"]), ("INCOMPLETE", {"TC-001": "skip", "TC-002": "skip"}))

    def test_results_cli_not_a_report(self):
        tcp, _, _ = self.inputs(tcs(case(1)))
        rp = os.path.join(self.tmp, "x.md")
        with open(rp, "w", encoding="utf-8") as f:
            f.write("nothing here\n")
        out = os.path.join(self.iter, "results.json")
        code, text = self.cli("results", "--report", rp, "--cases", tcp, "--iteration", "1", "--out", out)
        self.assertEqual(code, 1)
        self.assertIn("AEB4 error", text)
        self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
