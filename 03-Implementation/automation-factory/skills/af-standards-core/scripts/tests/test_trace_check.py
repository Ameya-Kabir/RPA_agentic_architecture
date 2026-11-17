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

    def codes(self):
        return [f.code for f in trace_check.trace(self.root)]

    def test_clean_fixture(self):
        self.assertEqual(trace_check.trace(self.root), [])

    def test_bracket_path(self):
        self.assertIn("[", self.root)
        self.assertEqual(trace_check.trace(self.root), [])

    def test_req_without_tc(self):
        tc = json.loads(self.read("test-cases.json"))
        tc["cases"] = [c for c in tc["cases"] if c["id"] != "TC-002"]
        self.write("test-cases.json", json.dumps(tc))
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR1"]
        self.assertEqual(len(fs), 1)
        self.assertIn("REQ-002", fs[0].message)
        self.assertEqual(fs[0].severity, "error")

    def test_req_without_step(self):
        sd = json.loads(self.read("step-document.json"))
        sd["modules"][1]["steps"][0]["reqs"] = []
        self.write("step-document.json", json.dumps(sd))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR2"]
        self.assertEqual(len(fs), 1)
        self.assertIn("REQ-002", fs[0].message)

    def test_tc_without_test(self):
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR3"]
        self.assertEqual(len(fs), 1)
        self.assertIn("TC-002", fs[0].message)

    def test_unapproved_tc_needs_no_test(self):
        tc = json.loads(self.read("test-cases.json"))
        tc["cases"][1]["status"] = "draft"
        self.write("test-cases.json", json.dumps(tc))
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        self.assertEqual(self.codes(), [])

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
        self.write("04-Testing/iteration-1/results.json",
                   json.dumps({"cases": {"TC-001": "fail", "TC-002": "pass"}}))
        self.assertIn("TR5", self.codes())
        self.write("04-Testing/iteration-2/results.json",
                   json.dumps({"cases": {"TC-001": "pass", "TC-002": "pass"}}))
        self.assertNotIn("TR5", self.codes())

    def test_iteration_numeric_order(self):
        self.write("04-Testing/iteration-9/results.json", json.dumps({"cases": {"TC-001": "pass"}}))
        self.write("04-Testing/iteration-10/results.json", json.dumps({"cases": {"TC-001": "fail"}}))
        fs = [f for f in trace_check.trace(self.root) if f.code == "TR5"]
        self.assertEqual(len(fs), 1)
        self.assertIn("TC-001", fs[0].message)

    def test_ae_tc_map_counts_as_test(self):
        self.write(JAVA, self.read(JAVA).replace("tc002_readRows", "other"))
        self.write("04-Testing/iteration-1/tc-map.json", json.dumps({"TC-002": "WF_read"}))
        self.assertEqual(self.codes(), [])

    def test_missing_inputs_give_tr0(self):
        os.remove(self.p("test-cases.json"))
        fs = trace_check.trace(self.root)
        self.assertEqual([f.code for f in fs], ["TR0"])
        self.assertIn("test-cases.json", fs[0].message)


if __name__ == "__main__":
    unittest.main()
