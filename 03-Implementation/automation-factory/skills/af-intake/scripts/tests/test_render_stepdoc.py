import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "af-standards-core", "scripts"))
import render_stepdoc  # noqa: E402

BANNER = "> Generated from step-document.json \u2014 do not edit by hand."


def doc():
    return {
        "schema": "af-stepdoc/1",
        "meta": {"project": "Demo", "status": "draft", "sources": []},
        "process": {
            "name": "Demo Intake", "purpose": "p", "trigger": "schedule",
            "parameters": [
                {"name": "portal_url", "type": "string", "required": True, "secret": False, "description": "Login page"},
                {"name": "portal_credentials", "type": "credential", "required": True, "secret": True,
                 "description": "Portal user"}],
            "outputs": [{"name": "item_name", "type": "string", "description": "Name of one item"}]},
        "locators": {
            "LOC_b": {"description": "B field", "frames": [{"by": "index", "value": "0"}],
                      "strategies": [{"by": "id", "value": "b1"}, {"by": "css", "value": "td.b"}]},
            "LOC_a": {"description": "A | button", "frames": [],
                      "strategies": [{"by": "id", "value": "a1"}]}},
        "modules": [
            {"id": "MOD_login", "name": "Login", "steps": [
                {"id": "MOD_login.S010", "action": "navigate", "value": "${portal_url}", "reqs": ["REQ-001"]},
                {"id": "MOD_login.S020", "action": "set_value", "locator": "LOC_b",
                 "value": "${portal_credentials.username}", "reqs": ["REQ-001", "REQ-002"]},
                {"id": "MOD_login.S030", "action": "click", "locator": "LOC_a", "reqs": []}]},
            {"id": "MOD_read", "name": "Read", "steps": [
                {"id": "MOD_read.S010", "action": "get_value", "locator": "LOC_b", "output": "item_name",
                 "reqs": []},
                {"id": "MOD_read.S020", "action": "call", "module": "MOD_login", "reqs": []}]}],
        "flow": ["MOD_login", "MOD_read"],
        "open_questions": [{"id": "Q-001", "text": "Which frame?", "blocking": True}]}


class RenderTests(unittest.TestCase):
    def test_sections_present(self):
        md = render_stepdoc.render(doc())
        for h in ("# Demo Intake \u2014 Step Document", "## Parameters", "## Outputs", "## Flow",
                  "## MOD_login \u2014 Login", "## MOD_read \u2014 Read", "## Locators", "## Open questions",
                  "| Step | Action | Target | Value / Output | Reqs |", "| Locator | Frames | Strategies |"):
            self.assertIn(h, md)
        self.assertIn("Q-001", md)
        self.assertTrue(md.endswith("\n"))

    def test_row_per_step(self):
        md = render_stepdoc.render(doc())
        for sid in ("MOD_login.S010", "MOD_login.S020", "MOD_login.S030", "MOD_read.S010", "MOD_read.S020"):
            self.assertEqual(sum(1 for l in md.splitlines() if l.startswith("| " + sid + " ")), 1)
        self.assertIn("B field", md)  # Target is the locator description
        self.assertIn("MOD_login", [l for l in md.splitlines() if l.startswith("| MOD_read.S020")][0])

    def test_secret_marked(self):
        md = render_stepdoc.render(doc())
        rows = {l.split("|")[1].split()[0]: l for l in md.splitlines() if l.startswith("| portal_")}
        self.assertIn("\U0001f512 secret", rows["portal_credentials"])
        self.assertNotIn("secret", rows["portal_url"])

    def test_generated_banner(self):
        lines = render_stepdoc.render(doc()).splitlines()
        self.assertTrue(lines[0].startswith("# "))
        self.assertEqual(next(l for l in lines[1:] if l), BANNER)

    def test_cells_escaped(self):
        d = doc()
        d["modules"][0]["steps"][0]["value"] = "a|b\nc"
        md = render_stepdoc.render(d)
        row = next(l for l in md.splitlines() if l.startswith("| MOD_login.S010"))
        self.assertIn(r"a\|b c", row)
        loc = next(l for l in md.splitlines() if l.startswith("| LOC_a"))
        self.assertEqual(loc.replace(r"\|", "").count("|"), 4)
    def _row(self, step):
        d = doc()
        d["modules"][1]["steps"] = [step]
        md = render_stepdoc.render(d)
        return next(l for l in md.splitlines() if l.startswith("| " + step["id"]))

    def test_wait_keeps_condition_with_and_without_locator(self):
        for loc in ({}, {"locator": "LOC_a"}):
            row = self._row(dict({"id": "MOD_read.S010", "action": "wait", "condition": "visible:LOC_b",
                                  "timeout_s": 30, "reqs": []}, **loc))
            self.assertIn("visible:LOC_b", row)
            self.assertIn("timeout 30s", row)

    def test_decision_loop_call_keep_details_with_locator(self):
        row = self._row({"id": "MOD_read.S010", "action": "decision", "locator": "LOC_a",
                         "condition": "present:LOC_b", "reqs": []})
        self.assertIn("present:LOC_b", row)
        self.assertIn(r"A \| button", row)
        row = self._row({"id": "MOD_read.S010", "action": "loop", "locator": "LOC_a", "over": "rows:LOC_b",
                         "body": "MOD_login", "max": 5, "reqs": []})
        for w in ("rows:LOC_b", "MOD_login", "max 5"):
            self.assertIn(w, row)

    def test_deterministic_and_tolerant(self):
        self.assertEqual(render_stepdoc.render(doc()), render_stepdoc.render(doc()))
        md = render_stepdoc.render({"schema": "af-stepdoc/1"})
        self.assertIn("## Outputs", md)
        self.assertIn("None.", md)
        locs = [l for l in render_stepdoc.render(doc()).splitlines() if l.startswith("| LOC_")]
        self.assertEqual([l.split("|")[1].strip() for l in locs], ["LOC_a", "LOC_b"])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = render_stepdoc.main(list(args))
        return code, out.getvalue()

    def test_writes_file_prints_no_content(self):
        src, dst = os.path.join(self.tmp, "s.json"), os.path.join(self.tmp, "o", "s.md")
        with open(src, "w", encoding="utf-8-sig") as f:
            json.dump(doc(), f)
        code, out = self.run_cli(src, dst)
        self.assertEqual(code, 0)
        with open(dst, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"## Locators", raw)
        for word in ("portal_url", "Login page", "B field"):
            self.assertNotIn(word, out)
        self.assertLess(len(out), 200)

    def test_unwritable_output_is_error_line(self):
        src = os.path.join(self.tmp, "s.json")
        with open(src, "w", encoding="utf-8") as f:
            json.dump(doc(), f)
        code, out = self.run_cli(src, self.tmp)  # a directory cannot be written as a file
        self.assertEqual(code, 1)
        self.assertRegex(out, r"^R1 error ")

    def test_bad_input_error_line_writes_nothing(self):
        src, dst = os.path.join(self.tmp, "bad.json"), os.path.join(self.tmp, "x.md")
        with open(src, "w") as f:
            f.write("{not json")
        code, out = self.run_cli(src, dst)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"^R1 error bad\.json: ")
        self.assertFalse(os.path.exists(dst))
        code, out = self.run_cli(os.path.join(self.tmp, "missing.json"), dst)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(dst))


if __name__ == "__main__":
    unittest.main()
