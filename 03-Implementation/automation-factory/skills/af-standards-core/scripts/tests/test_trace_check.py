import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import trace_check  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "trace_project")
# the committed scenario workspace: <repo>/04-Testing/scenarios/af-standards-core/workspace
SCENARIO_WS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", "..", "04-Testing", "scenarios",
                                            "af-standards-core", "workspace"))
DESIGN = ("requirements.md", "test-cases.json", "step-document.json")
JAVA = os.path.join("03-Implementation", "sample", "src", "test", "java", "demo", "SampleTest.java")


class TraceTests(unittest.TestCase):
    def setUp(self):
        # a bracketed root, like the real repo path
        self.tmp = tempfile.mkdtemp(prefix="trace[x] ")
        self.root = os.path.join(self.tmp, "proj")
        shutil.copytree(FIX, self.root)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def p(self, *parts):
        return os.path.join(self.root, *parts)

    def read(self, rel):
        with open(self.p(rel), encoding="utf-8") as f:
            return f.read()

    def write(self, rel, text):
        path = self.p(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def results(self, n, cases):
        verdict = "FAIL" if "fail" in cases.values() else "PASS"
        self.write("04-Testing/iteration-%d/results.json" % n, json.dumps(
            {"schema": "af-results/1", "iteration": n, "environment": {"maven": True, "browser": True},
             "cases": cases, "verdict": verdict}))

    def codes(self):
        return [f.code for f in trace_check.trace(self.root)]

    def test_clean_fixture(self):
        self.assertEqual(trace_check.trace(self.root), [])

    def test_bracket_path(self):
        self.assertIn("[", self.root)
        self.assertEqual(trace_check.trace(self.root), [])

    def test_req_without_tc(self):
        tc = json.loads(self.read("02-Design/test-cases.json"))
        tc["cases"] = [c for c in tc["cases"] if c["id"] != "TC-002"]
        self.write("02-Design/test-cases.json", json.dumps(tc))
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR1"]
        self.assertEqual(len(fs), 1)
        self.assertIn("REQ-002", fs[0].message)
        self.assertEqual(fs[0].severity, "error")

    def test_req_without_step(self):
        sd = json.loads(self.read("02-Design/step-document.json"))
        sd["modules"][1]["steps"][0]["reqs"] = []
        self.write("02-Design/step-document.json", json.dumps(sd))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR2"]
        self.assertEqual(len(fs), 1)
        self.assertIn("REQ-002", fs[0].message)

    def test_tc_without_test(self):
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR3"]
        self.assertEqual(len(fs), 1)
        self.assertIn("TC-002", fs[0].message)

    def test_unapproved_tc_needs_no_test(self):
        tc = json.loads(self.read("02-Design/test-cases.json"))
        tc["cases"][1]["status"] = "draft"
        self.write("02-Design/test-cases.json", json.dumps(tc))
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        # no TR3 for a draft; the draft itself is reported as TR6
        self.assertEqual(self.codes(), ["TR6"])

    def test_tr6_draft_case_warns(self):
        tc = json.loads(self.read("02-Design/test-cases.json"))
        tc["cases"][0]["status"] = "draft"
        del tc["cases"][1]["status"]  # no status at all counts as draft
        self.write("02-Design/test-cases.json", json.dumps(tc))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR6"]
        self.assertEqual(len(fs), 2)
        self.assertEqual({f.severity for f in fs}, {"warn"})
        self.assertIn("TC-001", fs[0].message)
        self.assertIn("TC-002", fs[1].message)
        self.assertEqual(trace_check.afcore.report(trace_check.trace(self.root)), 2)

    def test_tr6_absent_when_all_approved(self):
        self.assertNotIn("TR6", self.codes())
        self.assertEqual(trace_check.afcore.report(trace_check.trace(self.root)), 0)

    def test_orphan_test_method(self):
        self.write(JAVA, self.read(JAVA).rstrip().rstrip("}") + "    void tc009_ghost() {}\n}\n")
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR4"]
        self.assertEqual(len(fs), 1)
        self.assertIn("TC-009", fs[0].message)

    def test_template_selftests_ignored(self):
        # tc000_ is in the clean fixture and must not raise TR4
        self.assertIn("tc000_", self.read(JAVA))
        self.assertNotIn("TR4", self.codes())

    def test_latest_iteration_wins(self):
        self.results(1, {"TC-001": "fail", "TC-002": "pass"})
        self.assertIn("TR5", self.codes())
        self.results(2, {"TC-001": "pass", "TC-002": "pass"})
        self.assertNotIn("TR5", self.codes())

    def test_iteration_numeric_order(self):
        self.results(9, {"TC-001": "pass"})
        self.results(10, {"TC-001": "fail"})
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR5"]
        self.assertEqual(len(fs), 1)
        self.assertIn("TC-001", fs[0].message)

    def state(self, target):
        self.write("af-state.json", json.dumps({"schema": "af-state/1", "phase": "test", "target": target}))

    def test_only_the_target_project_counts_as_coverage(self):
        # final review item 9: a stale project left after a gate-2 target change is not coverage
        self.state("playwright")
        self.assertEqual(self.codes().count("TR3"), 2)   # `sample` is not the target: both approved TCs uncovered
        for tid in ("tc001_signIn", "tc002_readRows"):
            self.assertIn(tid, self.read(JAVA))
        shutil.copytree(self.p("03-Implementation", "sample"), self.p("03-Implementation", "playwright"))
        self.assertEqual(self.codes(), [])

    def test_stale_project_methods_are_not_orphans_of_the_target(self):
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "tc099_stale"))
        self.assertIn("TR4", self.codes())                # no state: every project is scanned, as before
        self.state("playwright")
        self.assertNotIn("TR4", self.codes())             # the stale project is out of the picture

    def test_state_without_a_target_scans_every_project(self):
        self.state(None)
        self.assertEqual(self.codes(), [])
        self.write("af-state.json", "not json")
        self.assertEqual(self.codes(), [])

    def test_ae_target_tc_map_unchanged(self):
        self.state("ae")
        self.assertEqual(self.codes().count("TR3"), 2)
        self.write("04-Testing/iteration-1/tc-map.json", json.dumps({"TC-001": "simulate_flow:TC-001",
                                                                     "TC-002": "simulate_flow:TC-002"}))
        self.assertEqual(self.codes(), [])

    def test_java_package_named_target_or_raw_is_scanned(self):
        self.state("sample")                              # not a real target name: falls back to every project
        for pkg in ("target", "raw"):
            src = self.p("03-Implementation", "sample", "src", "test", "java", "demo", pkg, "SampleTest.java")
            os.makedirs(os.path.dirname(src), exist_ok=True)
            shutil.move(self.p(JAVA), src)
            self.assertEqual(self.codes(), [], pkg)
            shutil.move(src, self.p(JAVA))

    def test_ae_tc_map_counts_as_test(self):
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        self.write("04-Testing/iteration-1/tc-map.json", json.dumps({"TC-002": "WF_read"}))
        self.assertEqual(self.codes(), [])

    def test_missing_inputs_give_tr0(self):
        os.remove(self.p("02-Design", "test-cases.json"))
        fs = trace_check.trace(self.root)
        self.assertEqual([f.code for f in fs], ["TR0"])
        self.assertIn("test-cases.json", fs[0].message)

    def test_reads_from_02_design(self):
        # contracts only at the project root (the old layout) are not found: spec 7.1 puts them in 02-Design/
        for n in DESIGN:
            shutil.move(self.p("02-Design", n), self.p(n))
        fs = trace_check.trace(self.root)
        self.assertEqual([f.code for f in fs], ["TR0"] * 3)
        self.assertEqual(sorted(f.path for f in fs), sorted("02-Design/" + n for n in DESIGN))
        self.assertEqual(sorted(f.message for f in fs), sorted("missing required file 02-Design/" + n for n in DESIGN))

    def test_finding_paths_are_relative(self):
        self.write(JAVA, self.read(JAVA).rstrip().rstrip("}") + "    void tc009_ghost() {}\n}\n")
        self.results(1, {"TC-001": "fail", "TC-002": "pass"})
        tc = json.loads(self.read("02-Design/test-cases.json"))
        tc["cases"][0]["status"] = "draft"
        self.write("02-Design/test-cases.json", json.dumps(tc))
        got = {f.code: f.path for f in trace_check.trace(self.root)}
        self.assertEqual(got, {"TR4": JAVA.replace(os.sep, "/"),
                               "TR5": "04-Testing/iteration-1/results.json",
                               "TR6": "02-Design/test-cases.json"})

    def test_scenario_workspace_traces_clean(self):
        self.assertTrue(os.path.isdir(SCENARIO_WS), SCENARIO_WS)
        fs = trace_check.trace(SCENARIO_WS)
        # Exactly what that workspace should yield. It is in phase `requirements`:
        # - REQ-003 (empty in-basket) deliberately has no test case yet; adding one is the scenario's task -> TR1.
        # - TC-001 and TC-002 are approved but no tests are generated before phase 3 -> TR3 each.
        # Every REQ has a step, and no case is draft, so there is no TR2 and no TR6. No TR0: the contracts are
        # found in 02-Design/ and are valid.
        self.assertEqual(sorted((f.code, f.severity, f.path, f.message) for f in fs), [
            ("TR1", "error", "02-Design/requirements.md", "REQ-003 has no test case"),
            ("TR3", "error", "02-Design/test-cases.json", "TC-001 is approved but has no automated test"),
            ("TR3", "error", "02-Design/test-cases.json", "TC-002 is approved but has no automated test"),
        ])

    def tr0(self):
        return [f for f in trace_check.trace(self.root) if f.code == "TR0"]

    def test_list_top_level_is_tr0(self):
        self.write("02-Design/test-cases.json", "[]")
        self.write("02-Design/step-document.json", "[]")
        fs = self.tr0()
        self.assertEqual(len(fs), 2)
        self.assertEqual(set(f.code for f in trace_check.trace(self.root)), {"TR0"})

    def test_non_dict_step_is_tr0(self):
        sd = json.loads(self.read("02-Design/step-document.json"))
        sd["modules"][0]["steps"] = ["oops"]
        self.write("02-Design/step-document.json", json.dumps(sd))
        fs = self.tr0()
        self.assertEqual(len(fs), 1)
        self.assertIn("step-document.json", fs[0].message)

    def test_string_reqs_is_tr0(self):
        sd = json.loads(self.read("02-Design/step-document.json"))
        sd["modules"][0]["steps"][0]["reqs"] = "REQ-001"
        self.write("02-Design/step-document.json", json.dumps(sd))
        self.assertEqual(len(self.tr0()), 1)

    def test_non_dict_results_cases_is_tr0(self):
        self.write("04-Testing/iteration-1/results.json", json.dumps(
            {"schema": "af-results/1", "iteration": 1, "cases": [], "verdict": "PASS"}))
        self.assertEqual(len(self.tr0()), 1)

    def test_list_results_is_tr0(self):
        self.write("04-Testing/iteration-1/results.json", "[]")
        self.assertEqual(len(self.tr0()), 1)

    def test_unparseable_tc_map_is_tr0(self):
        self.write("04-Testing/iteration-1/tc-map.json", "{not json")
        self.assertEqual(len(self.tr0()), 1)

    def test_list_tc_map_is_tr0(self):
        self.write("04-Testing/iteration-1/tc-map.json", "[]")
        self.assertEqual(len(self.tr0()), 1)


if __name__ == "__main__":
    unittest.main()
