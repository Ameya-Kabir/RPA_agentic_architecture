import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, SCRIPTS)
import tech_score  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "tech_score.py")
RUBRIC_PATH = os.path.abspath(os.path.join(SCRIPTS, "..", "references", "tech-rubric.json"))
FACTS = ("legacy_frames", "spa_async_shadow", "network_multitab_download", "mostly_non_ui",
         "ae_modules_cover_half", "must_run_on_ae_agent", "reuses_java_codebase")


def rubric():
    with open(RUBRIC_PATH, encoding="utf-8-sig") as f:
        return json.load(f)


def all_no(**yes):
    facts = {k: False for k in FACTS}
    facts.update(yes)
    return facts


class ScoreTests(unittest.TestCase):
    def test_no_facts_java_wins(self):
        r = tech_score.score({}, rubric())
        self.assertEqual(r["scores"], {"java-selenium": 3, "playwright": 2, "ae": 1})
        d = tech_score.decide({}, rubric())
        self.assertEqual((d["winner"], d["reason"]), ("java-selenium", "score"))
        d = tech_score.decide(all_no(), rubric())
        self.assertEqual(d["scores"], {"java-selenium": 3, "playwright": 2, "ae": 1})
        self.assertEqual(d["winner"], "java-selenium")

    def test_spa_playwright_wins(self):
        d = tech_score.decide(all_no(spa_async_shadow=True), rubric())
        self.assertEqual(d["scores"], {"java-selenium": 3, "playwright": 5, "ae": 1})
        self.assertEqual((d["winner"], d["reason"]), ("playwright", "score"))

    def test_ae_when_non_ui_and_modules(self):
        d = tech_score.decide(all_no(mostly_non_ui=True, ae_modules_cover_half=True), rubric())
        self.assertEqual(d["scores"], {"java-selenium": 3, "playwright": 2, "ae": 7})
        self.assertEqual((d["winner"], d["reason"]), ("ae", "score"))

    def test_must_run_on_agent_ae(self):
        d = tech_score.decide(all_no(must_run_on_ae_agent=True), rubric())
        self.assertEqual(d["scores"], {"java-selenium": 3, "playwright": 2, "ae": 5})
        self.assertEqual((d["winner"], d["reason"]), ("ae", "score"))

    def test_tie_breaks_by_priority(self):
        # legacy frames + SPA: java 3+2 = 5, playwright 2+3 = 5, ae 1+1 = 2
        d = tech_score.decide(all_no(legacy_frames=True, spa_async_shadow=True), rubric())
        self.assertEqual(d["scores"], {"java-selenium": 5, "playwright": 5, "ae": 2})
        self.assertEqual((d["winner"], d["reason"]), ("java-selenium", "tie-priority"))
        # the order comes from the rubric's data, not from the script
        r = rubric()
        r["priority"] = ["playwright", "java-selenium", "ae"]
        d = tech_score.decide(all_no(legacy_frames=True, spa_async_shadow=True), r)
        self.assertEqual((d["winner"], d["reason"]), ("playwright", "tie-priority"))

    def test_override_wins_and_reason(self):
        d = tech_score.decide(all_no(spa_async_shadow=True), rubric(), override="ae")
        self.assertEqual((d["winner"], d["reason"]), ("ae", "override"))
        self.assertEqual(d["scores"], {"java-selenium": 3, "playwright": 5, "ae": 1})  # table still shown
        self.assertEqual(d["score_winner"], "playwright")
        d = tech_score.decide(all_no(), rubric(), override="playwright", kb_target="ae")
        self.assertEqual((d["winner"], d["reason"]), ("playwright", "override"))  # owner beats KB
        with self.assertRaises(ValueError):
            tech_score.decide(all_no(), rubric(), override="selenium")

    def test_kb_target_beats_score(self):
        d = tech_score.decide(all_no(spa_async_shadow=True), rubric(), kb_target="ae")
        self.assertEqual((d["winner"], d["reason"]), ("ae", "kb"))
        self.assertEqual(d["score_winner"], "playwright")
        with self.assertRaises(ValueError):
            tech_score.decide(all_no(), rubric(), kb_target="uipath")

    def test_unknown_fact_rejected(self):
        with self.assertRaises(ValueError) as cm:
            tech_score.score({"uses_cobol": True}, rubric())
        self.assertIn("uses_cobol", str(cm.exception))
        with self.assertRaises(ValueError):
            tech_score.decide(all_no(uses_cobol=False), rubric())


class MoreScoreTests(unittest.TestCase):
    def test_rows_follow_rubric_order_with_awarded_points(self):
        r = tech_score.score(all_no(legacy_frames=True), rubric())
        self.assertEqual([row["fact"] for row in r["rows"]], list(FACTS))
        first = r["rows"][0]
        self.assertEqual(first["value"], True)
        self.assertEqual(first["points"], {"java-selenium": 2, "playwright": 0, "ae": 1})
        self.assertEqual(r["rows"][1]["points"], {"java-selenium": 0, "playwright": 0, "ae": 0})
        self.assertEqual(r["base"], {"java-selenium": 3, "playwright": 2, "ae": 1})
        self.assertEqual(r["scores"], {"java-selenium": 5, "playwright": 2, "ae": 2})

    def test_non_bool_value_rejected(self):
        for bad in ("yes", 1, None):
            with self.assertRaises(ValueError):
                tech_score.score({"legacy_frames": bad}, rubric())
        with self.assertRaises(ValueError):
            tech_score.score(["legacy_frames"], rubric())

    def test_rubric_matches_spec_section_8(self):
        r = rubric()
        self.assertEqual(r["priority"], ["java-selenium", "playwright", "ae"])
        self.assertEqual(r["base"]["points"], {"java-selenium": 3, "playwright": 2, "ae": 1})
        got = {k: v["points"] for k, v in r["facts"].items()}
        self.assertEqual(list(got), list(FACTS))
        self.assertEqual(got, {
            "legacy_frames": {"java-selenium": 2, "ae": 1},
            "spa_async_shadow": {"playwright": 3},
            "network_multitab_download": {"playwright": 2},
            "mostly_non_ui": {"ae": 3},
            "ae_modules_cover_half": {"ae": 3},
            "must_run_on_ae_agent": {"ae": 4},
            "reuses_java_codebase": {"java-selenium": 2},
        })
        tech_score.check_rubric(r)  # the shipped rubric is valid

    def test_bad_rubric_rejected(self):
        for mutate in (lambda r: r["priority"].pop(),
                       lambda r: r["priority"].__setitem__(0, "uipath"),
                       lambda r: r["base"]["points"].__setitem__("uipath", 1),
                       lambda r: r["facts"]["legacy_frames"]["points"].__setitem__("ae", "1"),
                       lambda r: r["facts"]["legacy_frames"]["points"].__setitem__("ae", -1),
                       lambda r: r.__setitem__("schema", "other/1")):
            r = copy.deepcopy(rubric())
            mutate(r)
            with self.assertRaises(ValueError):
                tech_score.score({}, r)


def run_cli(*args):
    p = subprocess.run([sys.executable, "-I", "-B", SCRIPT] + list(args), capture_output=True, text=True,
                       encoding="utf-8")
    return p.returncode, p.stdout


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, obj, name="facts.json", raw=None):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8-sig" if raw is None else "utf-8") as f:
            f.write(raw if raw is not None else json.dumps(obj))
        return path

    def test_cli_table_and_winner(self):
        code, out = run_cli(self.write(all_no(legacy_frames=True)))
        self.assertEqual(code, 0, out)
        self.assertIn("winner=java-selenium reason=score", out)
        self.assertIn("legacy_frames", out)

    def test_cli_md_table_with_evidence(self):
        facts = {"facts": all_no(legacy_frames=True),
                 "evidence": {"legacy_frames": "locators name frames navFrame and mainFrame"}}
        code, out = run_cli(self.write(facts), "--md", "--override", "ae")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("| Fact | Value | Java+Selenium | Playwright | AE |"), out)
        self.assertIn("| Base priority (owner's order) | – | +3 | +2 | +1 |", out)
        self.assertIn("locators name frames navFrame and mainFrame", out)
        self.assertIn("| **Total** | | **5** | **2** | **2** |", out)
        self.assertIn("Winner: **ae** (reason: override; score alone: java-selenium)", out)

    def test_cli_missing_fact_warns(self):
        code, out = run_cli(self.write({"legacy_frames": True}))
        self.assertEqual(code, 2, out)
        self.assertIn("TS2 warn", out)
        self.assertIn("spa_async_shadow", out)
        self.assertIn("winner=java-selenium", out)

    def test_cli_errors(self):
        code, out = run_cli(self.write({"uses_cobol": True}))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"^TS1 error .*facts\.json: unknown fact 'uses_cobol'")
        self.assertNotIn("winner=", out)
        code, out = run_cli(self.write(None, raw="{not json"))
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("TS0 error "), out)
        code, out = run_cli(self.write(all_no()), "--override", "selenium")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("TS3 error "), out)
        code, out = run_cli(self.write({"facts": all_no(), "notes": "x"}))
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("TS1 error "), out)
        code, out = run_cli()
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
