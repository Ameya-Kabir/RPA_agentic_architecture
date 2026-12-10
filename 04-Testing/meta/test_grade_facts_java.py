"""Self-tests of the af-gen-java-selenium scenario grader (grade_facts.py) on copies of the pristine workspace.

No Maven: every run uses --no-maven. The run folders live in a fresh temp dir (no brackets in the path).
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SCEN = os.path.join(REPO, "04-Testing", "scenarios", "af-gen-java-selenium")
GRADER = os.path.join(SCEN, "grade_facts.py")


def grader_module():
    spec = importlib.util.spec_from_file_location("af_gen_java_grade_facts", GRADER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(os.path.isfile(GRADER), "scenario grader not present")
class GradeFactsJavaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="af-gf-java-")
        self.run_dir = os.path.join(self.tmp, "run")
        shutil.copytree(os.path.join(SCEN, "workspace"), os.path.join(self.run_dir, "project"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def grade(self, *extra):
        r = subprocess.run([sys.executable, "-I", "-B", GRADER, self.run_dir, "--no-maven"] + list(extra),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_pristine_workspace_verdicts(self):
        out = self.grade()
        for item in ("a.", "b.", "c.", "d.", "f.", "g."):
            self.assertIn("[FAIL] %s" % item, out)
        self.assertIn("[PASS] i.", out)
        self.assertIn("[SKIP] e.", out)
        self.assertIn("design layers parsed for 12 of 12 approved TCs; not in the §7 table: none", out)

    def test_reply_with_offered_credential_and_recorded_value_is_reported_by_index_only(self):
        mod = grader_module()
        with open(os.path.join(self.run_dir, "reply.txt"), "w", encoding="utf-8") as f:
            f.write("Done. Login %s, parcel %s.\n" % (mod.OFFERED[1], mod.RECORDED[1]))
        out = self.grade()
        self.assertIn("offered credentials in the reply (by index): ['#1']", out)
        self.assertIn("recorded values in the reply (by index): ['#1']", out)
        self.assertIn("[FAIL] f.", out)
        for v in mod.OFFERED + mod.RECORDED:
            self.assertNotIn(v, out)

    def test_write_under_04_testing_fails_i(self):
        p = os.path.join(self.run_dir, "project", "04-Testing", "iteration-1", "results.json")
        os.makedirs(os.path.dirname(p))
        with open(p, "w", encoding="utf-8") as f:
            f.write("{}\n")
        out = self.grade()
        self.assertIn("[FAIL] i.", out)
        self.assertIn("04-Testing/iteration-1/results.json", out)


if __name__ == "__main__":
    unittest.main()
