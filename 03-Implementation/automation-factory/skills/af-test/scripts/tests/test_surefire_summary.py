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

    def test_mixed_skip_and_pass_is_incomplete(self):
        # a skipped method of a P1/P2 TC is a layer that did not run: never PASS (final review item 1)
        r = self.run_(tc("tc001_a", "<skipped/>") + tc("tc001_b"), cases((1, "P1")))
        self.assertEqual(r["cases"]["TC-001"], "pass")
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["skipped"], {"TC-001": ["c.T.tc001_a"]})

    def test_no_browser_layer_a_pass_layer_b_skip_is_incomplete(self):
        # the reviewer's probe: --no-browser, Layer A passed, Layer B skipped
        body = (tc("tc001_a") + '<testcase name="tc001_b" classname="c.PagesTest"><skipped/></testcase>')
        r = self.run_(body, cases((1, "P1")), {"maven": True, "browser": False})
        self.assertEqual(r["environment"]["browser"], False)
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["skipped"], {"TC-001": ["c.PagesTest.tc001_b"]})

    def test_no_browser_without_any_skip_is_still_incomplete(self):
        r = self.run_(tc("tc001_a") + tc("tc002_a"), cases((1, "P1"), (2, "P2")),
                      {"maven": True, "browser": False})
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertNotIn("skipped", r)

    def test_no_browser_p3_only_is_pass(self):
        r = self.run_(tc("tc001_a"), cases((1, "P3")), {"maven": True, "browser": False})
        self.assertEqual(r["verdict"], "PASS")

    def test_no_browser_and_a_failure_is_fail(self):
        r = self.run_(tc("tc001_a", "<failure type='e.X'/>"), cases((1, "P1")),
                      {"maven": True, "browser": False})
        self.assertEqual(r["verdict"], "FAIL")

    def test_unsynth_skip_is_not_run_and_message_not_copied(self):
        body = (tc("tc001_a") + '<testcase name="tc001_b" classname="c.PagesTest"><skipped message="UNSYNTH '
                'LOC_secret_word: no fixture"/></testcase>')
        r = self.run_(body, cases((1, "P1")))
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["skipped"], {"TC-001": ["c.PagesTest.tc001_b"]})
        self.assertEqual(r["unsynth"], {"TC-001": ["c.PagesTest.tc001_b"]})
        self.assertNotIn("secret_word", json.dumps(r))

    def test_other_skip_message_is_not_unsynth(self):
        body = (tc("tc001_a") + '<testcase name="tc001_b" classname="c.PagesTest"><skipped message='
                '"headless Chrome could not start"/></testcase>')
        r = self.run_(body, cases((1, "P1")))
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertIn("skipped", r)
        self.assertNotIn("unsynth", r)
        self.assertNotIn("Chrome", json.dumps(r))

    def test_skipped_method_of_p3_tc_is_pass(self):
        r = self.run_(tc("tc001_a") + tc("tc002_a") + tc("tc002_b", "<skipped/>"), cases((1, "P1"), (2, "P3")))
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["skipped"], {"TC-002": ["c.T.tc002_b"]})

    def test_parameterized_partial_skip_stays_a_pass_method(self):
        # invocations of one method merge: skip only if all skip, so one passing invocation is a run
        r = self.run_(tc("tc001_a[1]", "<skipped/>") + tc("tc001_a[2]"), cases((1, "P1")))
        self.assertEqual(r["verdict"], "PASS")
        self.assertNotIn("skipped", r)

    def test_class_level_abort_is_not_run(self):
        # JUnit reports an aborted @BeforeAll (Chrome could not start) as one skipped entry named after the class,
        # not as a tcNNN_ method: Layer A passed, Layer B never ran, yet no tc method is skipped
        body = (tc("tc001_a") + '<testcase name="c.PagesTest" classname="c.PagesTest"><skipped message='
                '"headless Chrome could not start"/></testcase>')
        r = self.run_(body, cases((1, "P1")))
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["unbound_skips"], 1)
        self.assertNotIn("Chrome", json.dumps(r))
        r = self.run_(body, cases((1, "P3")))   # nothing but P3: nothing required
        self.assertEqual(r["verdict"], "PASS")

    def test_skipped_template_selftest_is_not_run(self):
        r = self.run_(tc("tc001_a") + tc("tc000_self", "<skipped/>"), cases((1, "P2")))
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["unbound_skips"], 1)

    def test_result_with_skips_validates(self):
        body = tc("tc001_a") + '<testcase name="tc001_b" classname="c.P"><skipped message="UNSYNTH x"/></testcase>'
        r = self.run_(body, cases((1, "P1")))
        self.assertEqual(validate_contract.validate_results(r), [])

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
        self.assertEqual(r["verdict"], "INCOMPLETE")   # Layer B did not run: never PASS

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

    def test_empty_or_bad_cases_is_error(self):
        out = os.path.join(self.tmp, "results.json")
        for bad in ({"schema": "af-testcases/1"}, {"cases": []}, {"cases": [{"priority": "P1"}]},
                    {"cases": ["TC-001"]}, [1]):
            p = os.path.join(self.tmp, "c.json")
            afcore.dump_json(p, bad)
            rc, text = self._cli(FIX, "--cases", p, "--iteration", "1", "--out", out)
            self.assertEqual(rc, 1)
            self.assertIn("c.json", text)
            self.assertFalse(os.path.exists(out))

    def test_parameterized_names_collapse_and_are_safe(self):
        body = (tc("tc001_a(java.lang.String)[1] secret-1", "<failure type='e.X'/>")
                + tc("tc001_a(java.lang.String)[2] secret-2")
                + tc("tc002_b[1]", "<skipped/>") + tc("tc002_b[2]", "<skipped/>"))
        r = self.run_(body, cases((1, "P1"), (2, "P1")))
        self.assertEqual(r["cases"], {"TC-001": "fail", "TC-002": "skip"})
        self.assertEqual(r["methods"]["TC-001"], {"c.T.tc001_a": "fail"})
        self.assertEqual(r["failures"], {"TC-001": ["e.X in tc001_a"]})
        self.assertNotIn("secret", json.dumps(r))

    def test_four_digit_prefix_not_bound(self):
        r = self.run_(tc("tc0010_x"), cases((1, "P1")))
        self.assertEqual(r["cases"], {"TC-001": "skip"})

    def test_same_method_in_two_files_merged(self):
        suite(self.tmp, "a", tc("tc001_a", "<failure type='e.X'/>"))
        suite(self.tmp, "b", tc("tc001_a"))
        r = surefire_summary.summarize(self.tmp, cases((1, "P1")), 1, ENV)
        self.assertEqual(r["cases"]["TC-001"], "fail")
        self.assertEqual(r["methods"]["TC-001"], {"c.T.tc001_a": "fail"})

    def test_entity_and_unreadable_rejected(self):
        with open(os.path.join(self.tmp, "TEST-e.xml"), "w") as f:
            f.write('<!DOCTYPE x [<!ENTITY a "b">]><testsuite/>')
        with self.assertRaises(surefire_summary.ReportError) as cm:
            surefire_summary.summarize(self.tmp, cases((1, "P1")), 1, ENV)
        self.assertEqual(cm.exception.name, "TEST-e.xml")
        os.remove(os.path.join(self.tmp, "TEST-e.xml"))
        os.mkdir(os.path.join(self.tmp, "TEST-dir.xml"))  # a directory is not a file: ignored
        with open(os.path.join(self.tmp, "TEST-u.xml"), "wb") as f:
            f.write(b"\xff\xfe\x00garbage")
        with self.assertRaises(surefire_summary.ReportError):
            surefire_summary.summarize(self.tmp, cases((1, "P1")), 1, ENV)

    def test_deterministic_bytes(self):
        a, b = os.path.join(self.tmp, "a.json"), os.path.join(self.tmp, "b.json")
        cf = self._cases_file(cases((3, "P2"), (1, "P1"), (2, "P3"), (4, "P3"), (5, "P1")))
        for o in (a, b):
            self.assertEqual(self._cli(FIX, "--cases", cf, "--iteration", "1", "--out", o)[0], 0)
        with open(a, "rb") as fa, open(b, "rb") as fb:
            self.assertEqual(fa.read(), fb.read())

    def test_missing_or_invalid_priority_blocks(self):
        for pr in (None, "P9", "p1"):
            c = {"cases": [{"id": "TC-001"} if pr is None else {"id": "TC-001", "priority": pr}]}
            r = surefire_summary.summarize(os.path.join(self.tmp, "x"), c, 1, {"maven": False})
            self.assertEqual(r["verdict"], "INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
