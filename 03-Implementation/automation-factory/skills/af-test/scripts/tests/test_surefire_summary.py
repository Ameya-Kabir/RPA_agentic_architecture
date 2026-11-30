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
import surefire_summary  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "surefire_summary.py")
FIX = os.path.join(HERE, "fixtures", "surefire")
ENV = {"maven": True, "browser": True}


def cases(*spec):
    return {"schema": "af-testcases/1",
            "cases": [{"id": "TC-%03d" % n, "priority": p} for n, p in spec]}


def suite(tmp, name, body):
    with open(os.path.join(tmp, "TEST-%s.xml" % name), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><testsuite name="%s">%s</testsuite>' % (name, body))


def tc(name, child=""):
    if not child:
        return '<testcase name="%s" classname="c.T"/>' % name
    return '<testcase name="%s" classname="c.T">%s</testcase>' % (name, child)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_(self, body, cs, env=ENV):
        suite(self.tmp, "c.T", body)
        return surefire_summary.summarize(self.tmp, cs, 1, env)

    def test_pass(self):
        r = self.run_(tc("tc001_a") + tc("tc002_b"), cases((1, "P1"), (2, "P2")))
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["cases"], {"TC-001": "pass", "TC-002": "pass"})
        self.assertEqual(r["iteration"], 1)

    def test_one_failure_fails_tc(self):
        r = self.run_(tc("tc001_a") + tc("tc001_b", "<failure type='java.lang.X'>v</failure>"),
                      cases((1, "P1")))
        self.assertEqual(r["cases"]["TC-001"], "fail")
        self.assertEqual(r["verdict"], "FAIL")

    def test_error_is_fail(self):
        r = self.run_(tc("tc001_a", "<error type='e.Boom'/>"), cases((1, "P3")))
        self.assertEqual(r["cases"]["TC-001"], "fail")

    def test_mixed_skip_and_pass_is_pass(self):
        r = self.run_(tc("tc001_a", "<skipped/>") + tc("tc001_b"), cases((1, "P1")))
        self.assertEqual(r["cases"]["TC-001"], "pass")
        self.assertEqual(r["verdict"], "PASS")

    def test_all_skipped_is_incomplete(self):
        r = self.run_(tc("tc001_a", "<skipped/>"), cases((1, "P1")))
        self.assertEqual(r["cases"]["TC-001"], "skip")
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_p3_skip_is_pass(self):
        r = self.run_(tc("tc001_a") + tc("tc002_a", "<skipped/>"), cases((1, "P1"), (2, "P3")))
        self.assertEqual(r["verdict"], "PASS")

    def test_missing_tc_counts_as_skip(self):
        r = self.run_(tc("tc001_a"), cases((1, "P1"), (2, "P2")))
        self.assertEqual(r["cases"]["TC-002"], "skip")
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_template_selftests_ignored(self):
        r = self.run_(tc("tc000_self", "<failure/>") + tc("tc001_a"), cases((1, "P1")))
        self.assertEqual(r["verdict"], "PASS")
        self.assertNotIn("TC-000", r["cases"])

    def test_output_validates(self):
        r = surefire_summary.summarize(FIX, cases((1, "P1"), (2, "P1"), (3, "P2"), (4, "P3"), (5, "P1")),
                                       2, ENV)
        self.assertEqual(validate_contract.validate_results(r), [])
        self.assertEqual(r["cases"], {"TC-001": "pass", "TC-002": "pass", "TC-003": "pass",
                                      "TC-004": "fail", "TC-005": "skip"})
        self.assertEqual(r["verdict"], "FAIL")
        self.assertEqual(list(r["cases"]), sorted(r["cases"]))

    def test_message_has_no_content(self):
        r = surefire_summary.summarize(FIX, cases((4, "P1")), 1, ENV)
        self.assertNotIn("secret", json.dumps(r))
        self.assertIn("TimeoutException", json.dumps(r))

    def test_no_maven_all_skip_no_dir(self):
        absent = os.path.join(self.tmp, "absent")
        r = surefire_summary.summarize(absent, cases((1, "P1")), 1, {"maven": False, "browser": False})
        self.assertEqual(r["cases"], {"TC-001": "skip"})
        self.assertEqual(r["verdict"], "INCOMPLETE")
        r = surefire_summary.summarize(absent, cases((1, "P3")), 1, {"maven": False})
        self.assertEqual(r["verdict"], "PASS")

    def _cli(self, *args):
        p = subprocess.run([sys.executable, "-I", "-B", SCRIPT] + list(args), capture_output=True,
                           text=True, timeout=60)
        return p.returncode, p.stdout

    def _cases_file(self, cs):
        p = os.path.join(self.tmp, "cases.json")
        afcore.dump_json(p, cs)
        return p

    def test_cli_flags_and_build_id(self):
        out = os.path.join(self.tmp, "results.json")
        rc, _ = self._cli(FIX, "--cases", self._cases_file(cases((1, "P1"))), "--iteration", "3",
                          "--out", out, "--no-browser", "--build-id", "b-12.3")
        self.assertEqual(rc, 0)
        r = afcore.load_json(out)
        self.assertEqual(r["environment"], {"maven": True, "browser": False, "build_id": "b-12.3"})
        self.assertEqual(r["iteration"], 3)

    def test_cli_no_maven(self):
        out = os.path.join(self.tmp, "results.json")
        rc, _ = self._cli(os.path.join(self.tmp, "none"), "--cases",
                          self._cases_file(cases((1, "P1"))), "--iteration", "1", "--out", out,
                          "--no-maven")
        self.assertEqual(rc, 0)
        r = afcore.load_json(out)
        self.assertEqual(r["environment"], {"maven": False, "browser": False})
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_malformed_xml_errors_nothing_written(self):
        with open(os.path.join(self.tmp, "TEST-bad.xml"), "w") as f:
            f.write("<testsuite><testcase name='tc001_x'")
        out = os.path.join(self.tmp, "results.json")
        rc, text = self._cli(self.tmp, "--cases", self._cases_file(cases((1, "P1"))), "--iteration", "1",
                             "--out", out)
        self.assertEqual(rc, 1)
        self.assertIn("TEST-bad.xml", text)
        self.assertFalse(os.path.exists(out))

    def test_missing_dir_without_no_maven_is_error(self):
        out = os.path.join(self.tmp, "results.json")
        rc, _ = self._cli(os.path.join(self.tmp, "none"), "--cases", self._cases_file(cases((1, "P1"))),
                          "--iteration", "1", "--out", out)
        self.assertEqual(rc, 1)
        self.assertFalse(os.path.exists(out))

    def test_bad_build_id(self):
        out = os.path.join(self.tmp, "results.json")
        rc, _ = self._cli(FIX, "--cases", self._cases_file(cases((1, "P1"))), "--iteration", "1",
                          "--out", out, "--build-id", "a b;c")
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
