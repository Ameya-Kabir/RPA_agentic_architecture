import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import af_state  # noqa: E402
import init_workspace as iw  # noqa: E402

DIRS = ["01-Resources/raw", "01-Resources/sanitized", "02-Design/kb", "03-Implementation",
        "04-Testing", "05-Final_Solution"]
IGNORE = ["01-Resources/raw/", "**/target/", "**/*.log", "**/screenshots/"]


class InitTests(unittest.TestCase):
    def test_creates_layout(self):
        with tempfile.TemporaryDirectory() as d:
            iw.init_workspace(d, "Proj", ["journey", "html"])
            for p in DIRS:
                self.assertTrue(os.path.isdir(os.path.join(d, p)), p)
            with open(os.path.join(d, ".gitignore"), encoding="utf-8") as f:
                self.assertEqual(f.read().splitlines(), IGNORE)
            s = af_state.load(d)
            self.assertEqual((s["phase"], s["project"], s["input_modes"]), ("intake", "Proj", ["journey", "html"]))

    def test_refuses_existing(self):
        with tempfile.TemporaryDirectory() as d:
            iw.init_workspace(d, "Proj", ["journey"])
            with open(os.path.join(d, ".gitignore"), "a") as f:
                f.write("# mine\n")
            with self.assertRaises(af_state.StateError):
                iw.init_workspace(d, "Other", ["journey"])
            self.assertEqual(af_state.load(d)["project"], "Proj")
            self.assertEqual(iw.main([d, "--name", "X", "--modes", "journey"]), 1)

    def test_keeps_existing_gitignore(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, ".gitignore"), "w") as f:
                f.write("mine\n**/*.log\n")
            iw.init_workspace(d, "P", ["journey"])
            with open(os.path.join(d, ".gitignore")) as f:
                lines = f.read().splitlines()
            self.assertEqual(lines[0], "mine")
            for l in IGNORE:
                self.assertEqual(lines.count(l), 1)

    def test_bad_modes_no_changes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(iw.main([d, "--name", "X", "--modes", "journey,pdf"]), 1)
            self.assertEqual(os.listdir(d), [])

    def test_bracket_path(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "[x]", "proj")
            self.assertEqual(iw.main([root, "--name", "X", "--modes", "brd,stepdoc"]), 0)
            self.assertEqual(af_state.load(root)["input_modes"], ["brd", "stepdoc"])


if __name__ == "__main__":
    unittest.main()
