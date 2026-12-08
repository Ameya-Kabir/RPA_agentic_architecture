"""Tests of check_golden.py on hand-made mini run dirs (G1-G6; G7 is exercised by the golden run itself).

The base run dir is the af-test scenario workspace (synthetic, already clean) plus a PASS results.json, a final
report and a raw journey; each test breaks exactly one thing.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(REPO, "04-Testing", "scenarios", "af-test", "workspace")
sys.path.insert(0, HERE)
import check_golden  # noqa: E402

SECRET_VALUE = "mango-umber-2208"  # synthetic; appears only in raw/ of the mini run dir


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def read_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def codes(findings):
    return sorted(f.code for f in findings)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="af-golden-")
        self.run = os.path.join(self.tmp, "run-test")
        for d in ("01-Resources", "02-Design", "03-Implementation"):
            shutil.copytree(os.path.join(SRC, d), os.path.join(self.run, d))
        shutil.copyfile(os.path.join(SRC, "af-state.json"), os.path.join(self.run, "af-state.json"))
        write_json(os.path.join(self.run, "01-Resources", "raw", "j.json"),
                   {"actions": [{"eventType": "Web Set Value", "tagName": "INPUT", "id": "u",
                                 "value": SECRET_VALUE}]})
        cases = read_json(os.path.join(self.run, "02-Design", "test-cases.json"))["cases"]
        self.tc_ids = [c["id"] for c in cases]
        self.results(1, "PASS", "pass")
        os.makedirs(os.path.join(self.run, "05-Final_Solution"))
        self.write("05-Final_Solution/final-report.md", "# Final report\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, rel):
        return os.path.join(self.run, *rel.split("/"))

    def write(self, rel, text):
        with open(self.path(rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def results(self, n, verdict, status):
        d = self.path("04-Testing/iteration-%d" % n)
        os.makedirs(d, exist_ok=True)
        write_json(os.path.join(d, "results.json"),
                   {"schema": "af-results/1", "iteration": n, "verdict": verdict,
                    "cases": {t: status for t in self.tc_ids}})

    def check(self):
        return check_golden.check(self.run, live=False)


class GoldenChecks(Base):
    def test_clean_run_has_no_findings(self):
        self.assertEqual(codes(self.check()), [])

    def test_g1_step_document_invalid(self):
        doc = read_json(self.path("02-Design/step-document.json"))
        doc["modules"][0]["id"] = "bad id"
        write_json(self.path("02-Design/step-document.json"), doc)
        self.assertIn("G1", codes(self.check()))

    def test_g1_wrong_schema(self):
        write_json(self.path("02-Design/step-document.json"), {"schema": "other/1"})
        self.assertIn("G1", codes(self.check()))

    def test_g1_step_document_missing(self):
        os.remove(self.path("02-Design/step-document.json"))
        self.assertIn("G1", codes(self.check()))

    def test_g2_trace_findings(self):
        shutil.rmtree(self.path("03-Implementation/java-selenium/src/test"))
        self.assertEqual(codes(self.check()), ["G2"])

    def test_g3_leak_findings(self):
        self.write("02-Design/notes.md", "The account was %s.\n" % SECRET_VALUE)
        found = self.check()
        self.assertEqual(codes(found), ["G3"])
        for f in found:
            self.assertNotIn(SECRET_VALUE, f.message + f.path)

    def test_g3_no_raw_is_a_finding(self):
        shutil.rmtree(self.path("01-Resources/raw"))
        self.assertIn("G3", codes(self.check()))

    def test_g4_verdict_not_pass(self):
        self.results(1, "FAIL", "pass")
        self.assertIn("G4", codes(self.check()))

    def test_g4_no_results(self):
        shutil.rmtree(self.path("04-Testing"))
        self.assertIn("G4", codes(self.check()))

    def test_g4_latest_iteration_decides(self):
        self.results(2, "FAIL", "pass")
        self.assertIn("G4", codes(self.check()))

    def test_g5_java_lint_errors(self):
        flow = self.path("03-Implementation/java-selenium/src/main/java/com/example/seedbank/flows/MainFlow.java")
        with open(flow, "a", encoding="utf-8") as f:
            f.write("\nclass Pause { void p() throws Exception { Thread.sleep(5); } }\n")
        self.assertEqual(codes(self.check()), ["G5"])

    def test_g5_no_java_project(self):
        shutil.rmtree(self.path("03-Implementation"))
        self.assertIn("G5", codes(self.check()))

    # -- G5 follows the run's target (af-state.json) to its project folder

    def set_target(self, target):
        state = read_json(self.path("af-state.json"))
        if target is None:
            state.pop("target", None)
        else:
            state["target"] = target
        write_json(self.path("af-state.json"), state)

    def as_playwright(self):
        os.rename(self.path("03-Implementation/java-selenium"), self.path("03-Implementation/playwright"))
        self.set_target("playwright")

    def test_g5_playwright_target_lints_the_playwright_folder(self):
        self.as_playwright()
        self.assertEqual(codes(self.check()), [])

    def test_g5_playwright_lint_error_names_the_playwright_folder(self):
        self.as_playwright()
        flow = self.path("03-Implementation/playwright/src/main/java/com/example/seedbank/flows/MainFlow.java")
        with open(flow, "a", encoding="utf-8") as f:
            f.write("\nclass Pause { void p(Object page) { page.waitForTimeout(5); } }\n")
        found = self.check()
        self.assertEqual(codes(found), ["G5"])
        self.assertEqual(found[0].path, "03-Implementation/playwright")
        self.assertIn("J3", found[0].message)

    def test_g5_playwright_target_does_not_fall_back_to_the_selenium_folder(self):
        self.set_target("playwright")           # the project is still under java-selenium
        found = [f for f in self.check() if f.code == "G5"]
        self.assertEqual([f.path for f in found], ["03-Implementation/playwright"])

    def test_g5_selenium_target_ignores_a_playwright_folder(self):
        shutil.copytree(self.path("03-Implementation/java-selenium"), self.path("03-Implementation/playwright"))
        flow = self.path("03-Implementation/playwright/src/main/java/com/example/seedbank/flows/MainFlow.java")
        with open(flow, "a", encoding="utf-8") as f:
            f.write("\nclass Pause { void p() throws Exception { Thread.sleep(5); } }\n")
        self.assertNotIn("G5", codes(self.check()))

    def test_g5_unknown_or_missing_target_is_a_finding_not_a_crash(self):
        for target in ("cobol", "ae", None, 7):
            self.set_target(target)
            found = [f for f in self.check() if f.code == "G5"]
            self.assertEqual(len(found), 1, target)
            self.assertEqual(found[0].severity, "error")
            self.assertEqual(found[0].path, "af-state.json")
            self.assertIn("target", found[0].message)
            if isinstance(target, str):
                self.assertIn(target, found[0].message)

    def test_g5_missing_or_unreadable_state_is_a_finding(self):
        os.remove(self.path("af-state.json"))
        self.assertIn("G5", codes(self.check()))
        self.write("af-state.json", "{ not json")
        found = [f for f in self.check() if f.code == "G5"]
        self.assertEqual(len(found), 1)

    def test_g6_no_final_report(self):
        os.remove(self.path("05-Final_Solution/final-report.md"))
        self.assertEqual(codes(self.check()), ["G6"])

    def test_g7_without_jar_is_a_finding_when_live(self):
        found = check_golden.check(self.run, live=True)
        self.assertEqual(codes(found), ["G7"])

    def test_g7_skipped(self):
        self.assertEqual(codes(check_golden.check(self.run, live=False)), [])

    def test_findings_are_errors(self):
        os.remove(self.path("05-Final_Solution/final-report.md"))
        self.assertTrue(all(f.severity == "error" for f in self.check()))


class Cli(Base):
    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = check_golden.main(list(args))
        return rc, out.getvalue()

    def test_exit_0_when_clean(self):
        rc, _ = self.run_cli(self.run, "--skip-live")
        self.assertEqual(rc, 0)

    def test_exit_1_and_house_format(self):
        os.remove(self.path("05-Final_Solution/final-report.md"))
        rc, out = self.run_cli(self.run, "--skip-live")
        self.assertEqual(rc, 1)
        self.assertTrue(out.startswith("G6 error "), out)

    def test_live_runs_without_skip_flag(self):
        rc, out = self.run_cli(self.run)
        self.assertEqual(rc, 1)
        self.assertIn("G7 error", out)


class PortalFiles(unittest.TestCase):
    def test_sample_portal_is_complete_and_offline(self):
        portal = os.path.join(HERE, "sample-portal")
        names = sorted(e.name for e in os.scandir(portal))
        for need in ("index.html", "login.html", "otp.html", "inbox.html", "inbox-list.html", "detail.html",
                     "empty.html"):
            self.assertIn(need, names)
        for n in names:
            with open(os.path.join(portal, n), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("http://", text.replace("http-equiv", ""), n)
            self.assertNotIn("https://", text, n)

    def test_journeys_have_actions_and_event_types(self):
        d = os.path.join(HERE, "inputs")
        n = 0
        for e in os.scandir(d):
            if e.name == "journeys.json":
                continue
            doc = read_json(e.path)
            self.assertTrue(doc["actions"], e.name)
            self.assertTrue(all(a["eventType"] for a in doc["actions"]), e.name)
            n += 1
        self.assertEqual(n, 4)


if __name__ == "__main__":
    unittest.main()
