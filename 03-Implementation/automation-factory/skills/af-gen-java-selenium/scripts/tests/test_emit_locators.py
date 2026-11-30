import json
import os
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
import emit_locators  # noqa: E402
import validate_contract  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "emit_locators.py")
REPO = os.path.abspath(os.path.join(SKILL, "..", "..", "..", ".."))
SAMPLE = os.path.join(REPO, "04-Testing", "scenarios", "af-design", "workspace", "02-Design",
                      "step-document.json")


def sample():
    return afcore.load_json(SAMPLE)


class EmitLocatorsTest(unittest.TestCase):
    def test_shape_matches_locator_spec(self):
        doc = sample()
        out = emit_locators.emit(doc)
        self.assertEqual(list(out), list(doc["locators"]))
        for lid, spec in out.items():
            self.assertEqual(set(spec), {"frames", "strategies"})
            self.assertTrue(spec["strategies"])
            for e in spec["frames"] + spec["strategies"]:
                self.assertEqual(set(e), {"by", "value"})
                self.assertIsInstance(e["value"], str)

    def test_order_preserved_and_placeholders_kept(self):
        doc = sample()
        doc["locators"] = {
            "LOC_z": {"description": "d", "source": "s",
                      "frames": [{"by": "id", "value": "f1"}, {"by": "index", "value": "0"}],
                      "strategies": [{"by": "css", "value": "#a-${row}", "extra": 1},
                                     {"by": "id", "value": "a"}]},
            "LOC_a": {"strategies": [{"by": "id", "value": "b"}]},
        }
        out = emit_locators.emit(doc)
        self.assertEqual(list(out), ["LOC_z", "LOC_a"])
        self.assertEqual(out["LOC_z"]["frames"], doc["locators"]["LOC_z"]["frames"])
        self.assertEqual(out["LOC_z"]["strategies"],
                         [{"by": "css", "value": "#a-${row}"}, {"by": "id", "value": "a"}])
        self.assertEqual(out["LOC_a"]["frames"], [])

    def test_invalid_stepdoc_refused(self):
        doc = sample()
        self.assertEqual([f for f in validate_contract.validate_stepdoc(doc) if f.severity == "error"], [])
        first = next(iter(doc["locators"]))
        doc["locators"][first]["strategies"] = []
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "sd.json")
            dst = os.path.join(d, "a", "b", "locators.json")
            afcore.dump_json(src, doc)
            r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, src, dst],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1)
            self.assertIn("error", r.stdout)
            self.assertFalse(os.path.exists(dst))
            self.assertFalse(os.path.exists(os.path.dirname(dst)))

    def test_cli_writes_file(self):
        with tempfile.TemporaryDirectory() as d:
            dst = os.path.join(d, "src", "main", "resources", "locators.json")
            r = subprocess.run([sys.executable, "-I", "-B", SCRIPT, SAMPLE, dst],
                               capture_output=True, text=True, timeout=60)
            self.assertIn(r.returncode, (0, 2), r.stdout)
            self.assertEqual(afcore.load_json(dst), emit_locators.emit(sample()))


if __name__ == "__main__":
    unittest.main()
