import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..")
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", "..", ".."))
SRC = os.path.join(REPO, "04-Testing", "scenarios", "af-test", "workspace")
sys.path.insert(0, SCRIPTS)
import af_state  # noqa: E402
import package_final  # noqa: E402

POM = ("<project xmlns=\"http://maven.apache.org/POM/4.0.0\"><modelVersion>4.0.0</modelVersion>"
       "<groupId>com.example</groupId><artifactId>seedbank-arrivals</artifactId><version>0.1.0</version></project>")


def codes(findings):
    return sorted(f.code for f in findings)


def read_json(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def write_json(p, obj):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


class PackageBase(unittest.TestCase):
    """A synthetic project in phase final: the af-test scenario's design files and test sources, a state, a PASS
    results.json for iteration 2 (an older FAIL one in iteration 1), a shaded jar next to an original-* jar."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="af-pf-")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.root, "03-Implementation", "java-selenium", "target"))
        shutil.copytree(os.path.join(SRC, "02-Design"), os.path.join(self.root, "02-Design"))
        jav = os.path.join("03-Implementation", "java-selenium")
        shutil.copytree(os.path.join(SRC, jav, "src", "test"), os.path.join(self.root, jav, "src", "test"))
        self.java = os.path.join(self.root, jav)
        with open(os.path.join(self.java, "pom.xml"), "w", encoding="utf-8") as f:
            f.write(POM)
        tgt = os.path.join(self.java, "target")
        for n, b in (("seedbank-arrivals-0.1.0.jar", b"SHADED"), ("original-seedbank-arrivals-0.1.0.jar", b"ORIG")):
            with open(os.path.join(tgt, n), "wb") as f:
                f.write(b)
        cases = read_json(os.path.join(self.root, "02-Design", "test-cases.json"))["cases"]
        self.tc_ids = [c["id"] for c in cases]
        os.makedirs(os.path.join(self.root, "05-Final_Solution"), exist_ok=True)
        # leak_check needs recorded values to check against; this one is synthetic and appears nowhere else
        os.makedirs(os.path.join(self.root, "01-Resources", "raw"))
        write_json(os.path.join(self.root, "01-Resources", "raw", "j.json"),
                   {"actions": [{"eventType": "Web Set Value", "tagName": "INPUT", "id": "u", "value": "mango-umber-2208"}]})
        self.results(1, "FAIL", "fail")
        self.results(2, "PASS", "pass")
        state = af_state.new_state("Demo_Seedbank_Arrivals", ["html", "brd"])
        state["phase"] = "final"
        state["target"] = "java-selenium"
        for g in af_state.GATES:
            state["gates"][g]["status"] = "approved"
        state["iteration"] = 1
        af_state.save(self.root, state)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def results(self, n, verdict, status, environment=None):
        d = os.path.join(self.root, "04-Testing", "iteration-%d" % n)
        os.makedirs(d, exist_ok=True)
        doc = {"schema": "af-results/1", "iteration": n, "verdict": verdict,
               "cases": {t: status for t in self.tc_ids}}
        if environment is not None:
            doc["environment"] = environment
        write_json(os.path.join(d, "results.json"), doc)

    def final(self, name=""):
        return os.path.join(self.root, "05-Final_Solution", name)

    def final_files(self):
        out = []
        for dp, _, fns in os.walk(self.final()):
            out += [os.path.relpath(os.path.join(dp, f), self.final()).replace(os.sep, "/") for f in fns]
        return sorted(out)

    def set_target_ae(self):
        """target ae, as the AE test loop leaves it: the bridge's tc-map.json is the coverage (no Java tests count)."""
        s = af_state.load(self.root)
        s["target"] = "ae"
        af_state.save(self.root, s)
        write_json(os.path.join(self.root, "04-Testing", "iteration-2", "tc-map.json"),
                   {t: "simulate_flow:%s" % t for t in self.tc_ids})

    def set_phase(self, phase):
        s = af_state.load(self.root)
        s["phase"] = phase
        af_state.save(self.root, s)


class PackageTests(PackageBase):
    def test_pf1_wrong_phase(self):
        self.set_phase("test")
        self.assertEqual(codes(package_final.package(self.root)), ["PF1"])
        self.assertEqual(self.final_files(), [])

    def test_pf1_no_state(self):
        os.remove(os.path.join(self.root, "af-state.json"))
        self.assertEqual(codes(package_final.package(self.root)), ["PF1"])

    def test_pf2_verdict_not_pass(self):
        self.results(2, "INCOMPLETE", "skip")
        self.assertEqual(codes(package_final.package(self.root)), ["PF2"])
        self.assertEqual(self.final_files(), [])

    def test_pf2_latest_iteration_decides_not_an_older_pass(self):
        self.results(1, "PASS", "pass")
        self.results(2, "FAIL", "pass")
        self.assertEqual(codes(package_final.package(self.root)), ["PF2"])

    def test_pf2_no_results(self):
        shutil.rmtree(os.path.join(self.root, "04-Testing"))
        self.assertIn("PF2", codes(package_final.package(self.root)))

    def test_pf3_trace_findings_incl_draft_warning(self):
        p = os.path.join(self.root, "02-Design", "test-cases.json")
        doc = read_json(p)
        doc["cases"][-1]["status"] = "draft"   # TR6 is a warning, still blocks the final package
        write_json(p, doc)
        f = package_final.package(self.root)
        self.assertEqual(codes(f), ["PF3"])
        self.assertIn("TR6", f[0].message)
        self.assertEqual(self.final_files(), [])

    def test_pf4_leak_findings_report_codes_only(self):
        raw = os.path.join(self.root, "01-Resources", "raw")
        secret = "zebra-quokka-4471"
        write_json(os.path.join(raw, "j.json"), {"actions": [{"eventType": "Web Set Value", "tagName": "INPUT",
                                                              "id": "u", "value": secret}]})
        with open(os.path.join(self.root, "02-Design", "intake-notes.md"), "a", encoding="utf-8") as f:
            f.write("\nNote: %s\n" % secret)
        f = package_final.package(self.root)
        self.assertEqual(codes(f), ["PF4"])
        self.assertNotIn(secret, " ".join(x.message + x.path for x in f))
        self.assertEqual(self.final_files(), [])

    def test_pf4_nothing_to_check_against_is_a_finding(self):
        shutil.rmtree(os.path.join(self.root, "01-Resources", "raw"))
        f = package_final.package(self.root)
        self.assertEqual(codes(f), ["PF4"])
        self.assertIn("LK2", f[0].message)

    def test_pf5_no_artefact(self):
        shutil.rmtree(os.path.join(self.java, "target"))
        self.assertEqual(codes(package_final.package(self.root)), ["PF5"])
        self.assertEqual(self.final_files(), [])

    def test_pf5_only_original_jar_is_no_artefact(self):
        os.remove(os.path.join(self.java, "target", "seedbank-arrivals-0.1.0.jar"))
        self.assertEqual(codes(package_final.package(self.root)), ["PF5"])

    def test_success_writes_three_reports(self):
        self.assertEqual(package_final.package(self.root), [])
        files = self.final_files()
        for n in ("final-report.md", "traceability.md", "kb-proposals.md"):
            self.assertIn(n, files)
        self.assertIn("seedbank-arrivals-0.1.0.jar", files)
        self.assertNotIn("original-seedbank-arrivals-0.1.0.jar", files)
        with open(self.final("seedbank-arrivals-0.1.0.jar"), "rb") as f:
            self.assertEqual(f.read(), b"SHADED")
        rep = open(self.final("final-report.md"), encoding="utf-8").read()
        for h in ("Summary", "Technology decision", "Modules", "Test cases", "Does not prove", "How to run",
                  "Open items"):
            self.assertIn("## " + h, rep)
        self.assertNotIn("{{", rep)
        self.assertIn("TC-005", rep)
        self.assertIn("Nothing here ran against the real system", rep)
        self.assertIn("java -jar seedbank-arrivals-0.1.0.jar --config", rep)
        self.assertIn("### From AE", rep)
        self.assertIn("Layer A", rep)
        tr = open(self.final("traceability.md"), encoding="utf-8").read()
        self.assertIn("| REQ-008 | TC-005 |", tr)
        self.assertRegex(tr, r"ArrivalsSearchFlowTest\.tc005_")
        self.assertIn("| pass |", tr)
        kb = open(self.final("kb-proposals.md"), encoding="utf-8").read()
        for h in ("New locators", "Quirks", "Reusable modules", "Corner cases"):
            self.assertIn("## " + h, kb)
        self.assertEqual(af_state.load(self.root)["phase"], "final")   # package() never moves the state

    def test_lk2_blocks_in_journey_mode_but_not_for_brd_only(self):
        shutil.rmtree(os.path.join(self.root, "01-Resources", "raw"))
        self.assertEqual(codes(package_final.package(self.root)), ["PF4"])   # modes html, brd
        s = af_state.load(self.root)
        s["input_modes"] = ["brd"]
        af_state.save(self.root, s)
        self.assertEqual(package_final.package(self.root), [])
        rep = open(self.final("final-report.md"), encoding="utf-8").read()
        self.assertIn("Leak check: nothing checked (no journey or page)", rep)

    def test_brd_only_still_blocked_by_a_real_leak(self):
        s = af_state.load(self.root)
        s["input_modes"] = ["brd", "stepdoc"]
        af_state.save(self.root, s)
        with open(os.path.join(self.root, "02-Design", "intake-notes.md"), "a", encoding="utf-8") as f:
            f.write(chr(10) + "Note: mango-umber-2208" + chr(10))
        self.assertEqual(codes(package_final.package(self.root)), ["PF4"])

    def test_does_not_prove_drops_the_other_targets_row(self):
        package_final.package(self.root)
        rep = open(self.final("final-report.md"), encoding="utf-8").read()
        self.assertNotIn("| AE |", rep)
        self.assertNotIn("simulate_flow", rep)

    def report(self, environment, target=None):
        if target == "ae":
            self.set_target_ae()
        self.results(2, "PASS", "pass", environment)
        self.assertEqual(package_final.package(self.root), [])
        return open(self.final("final-report.md"), encoding="utf-8").read()

    def test_report_shows_the_environment(self):
        rep = self.report({"maven": True, "browser": True, "build_id": "b-7"})
        self.assertIn("## Environment", rep)
        for line in ("- maven: true", "- browser: true", "- build_id: b-7"):
            self.assertIn(line, rep)
        self.assertIn("Layer A: flow logic", rep)
        self.assertIn("Layer B: fixture pages", rep)

    def test_report_without_environment_says_so(self):
        rep = self.report(None)
        self.assertIn("Not recorded in results.json", rep)
        self.assertIn("Layer B: fixture pages", rep)

    def test_report_layer_b_row_only_when_layer_b_ran(self):
        rep = self.report({"maven": True, "browser": False})
        self.assertIn("- browser: false", rep)
        self.assertIn("Layer A: flow logic", rep)
        self.assertNotIn("Layer B: fixture pages", rep)
        self.assertIn("Layer B did not run", rep)

    def test_report_no_layer_rows_when_maven_did_not_run(self):
        rep = self.report({"maven": False, "browser": False})
        self.assertNotIn("Layer A: flow logic", rep)
        self.assertNotIn("Layer B: fixture pages", rep)
        self.assertIn("No test layer ran", rep)

    def test_report_ae_row_only_when_the_simulator_ran(self):
        ae = os.path.join(self.root, "03-Implementation", "ae")
        os.makedirs(ae)
        with open(os.path.join(ae, "PR_Main.psp"), "w", encoding="utf-8") as f:
            f.write("<process/>")
        rep = self.report({"maven": False, "browser": False, "ae_simulation": True, "scripts_run": True}, "ae")
        self.assertIn("| AE |", rep)
        self.assertIn("- scripts_run: true", rep)
        rep = self.report({"maven": False, "browser": False, "ae_simulation": False, "scripts_run": False})
        self.assertNotIn("| AE |", rep)
        self.assertIn("- ae_simulation: false", rep)

    def test_traceability_ignores_a_stale_project_of_another_target(self):
        stale = os.path.join(self.root, "03-Implementation", "playwright", "src", "test", "java", "old")
        os.makedirs(stale)
        with open(os.path.join(stale, "StaleFlowTest.java"), "w", encoding="utf-8") as f:
            f.write("class StaleFlowTest { void tc005_stale() {} void tc098_orphan() {} }")
        self.assertEqual(package_final.package(self.root), [])   # the orphan tc098 is not a TR4 of the target
        tr = open(self.final("traceability.md"), encoding="utf-8").read()
        self.assertNotIn("StaleFlowTest", tr)
        self.assertRegex(tr, r"ArrivalsSearchFlowTest\.tc005_")

    def test_tests_jar_is_not_the_artefact(self):
        tgt = os.path.join(self.java, "target")
        os.remove(os.path.join(tgt, "seedbank-arrivals-0.1.0.jar"))
        with open(os.path.join(tgt, "seedbank-arrivals-0.1.0-tests.jar"), "wb") as f:
            f.write(b"T")
        self.assertEqual(codes(package_final.package(self.root)), ["PF5"])

    def test_rerun_removes_a_stale_jar_of_another_name(self):
        with open(self.final("old-name-0.0.1.jar"), "wb") as f:
            f.write(b"OLD")
        self.assertEqual(package_final.package(self.root), [])
        self.assertNotIn("old-name-0.0.1.jar", self.final_files())
        self.assertIn("seedbank-arrivals-0.1.0.jar", self.final_files())

    def test_shaded_all_jar_fallback(self):
        tgt = os.path.join(self.java, "target")
        os.remove(os.path.join(tgt, "seedbank-arrivals-0.1.0.jar"))
        with open(os.path.join(tgt, "seedbank-arrivals-all.jar"), "wb") as f:
            f.write(b"ALL")
        self.assertEqual(package_final.package(self.root), [])
        self.assertIn("seedbank-arrivals-all.jar", self.final_files())

    def test_ae_target_copies_project_folder(self):
        self.set_target_ae()
        ae = os.path.join(self.root, "03-Implementation", "ae")
        os.makedirs(os.path.join(ae, "Utilities"))
        with open(os.path.join(ae, "PR_Main.psp"), "w", encoding="utf-8") as f:
            f.write("<process/>")
        with open(os.path.join(ae, "Utilities", "WF_X.psw"), "w", encoding="utf-8") as f:
            f.write("<workflow/>")
        self.assertEqual(package_final.package(self.root), [])
        files = self.final_files()
        self.assertIn("ae/PR_Main.psp", files)
        self.assertIn("ae/Utilities/WF_X.psw", files)
        rep = open(self.final("final-report.md"), encoding="utf-8").read()
        self.assertIn("simulate_flow", rep)

    def test_ae_target_without_folder_is_pf5(self):
        self.set_target_ae()
        self.assertEqual(codes(package_final.package(self.root)), ["PF5"])


class CliTests(PackageBase):
    def run_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = package_final.main([self.root])
        return rc, out.getvalue()

    def test_success_advances_state_to_done(self):
        rc, out = self.run_cli()
        self.assertEqual(rc, 0, out)
        self.assertEqual(af_state.load(self.root)["phase"], "done")
        self.assertIn("done", af_state.load(self.root)["history"][-1]["event"])

    def test_finding_exits_one_and_leaves_state_and_folder(self):
        self.results(2, "FAIL", "fail")
        rc, out = self.run_cli()
        self.assertEqual(rc, 1)
        self.assertIn("PF2", out)
        self.assertEqual(af_state.load(self.root)["phase"], "final")
        self.assertEqual(self.final_files(), [])

    def test_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(package_final.main([]), 1)


if __name__ == "__main__":
    unittest.main()
