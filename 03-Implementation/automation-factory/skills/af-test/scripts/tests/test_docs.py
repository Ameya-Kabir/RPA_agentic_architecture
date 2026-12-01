"""Docs guards for af-test: SKILL.md is lean and routes; docs do not seed any scenario workspace's answers."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(SKILL, "..", "af-standards-core", "scripts"))
import afcore  # noqa: E402

REFS = os.path.join(SKILL, "references")
REPO = os.path.abspath(os.path.join(SKILL, "..", "..", "..", ".."))
SCENARIOS = os.path.join(REPO, "04-Testing", "scenarios")
SPEC_EXAMPLE_NAMES = frozenset(("portal_url", "portal_credentials"))


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def design_dirs():
    out = []
    if os.path.isdir(SCENARIOS):
        with os.scandir(SCENARIOS) as it:
            for e in sorted(it, key=lambda e: e.name):
                d = os.path.join(e.path, "workspace", "02-Design")
                if e.is_dir() and os.path.isdir(d):
                    out.append(d)
    return out


def terms_of(design):
    terms = set()
    sd = os.path.join(design, "step-document.json")
    if os.path.isfile(sd):
        doc = afcore.load_json(sd)
        locators = doc.get("locators") or {}
        terms |= set(locators)
        proc = doc.get("process") or {}
        terms |= {p["name"] for p in proc.get("parameters") or [] if isinstance(p.get("name"), str)}
        terms |= {o["name"] for o in proc.get("outputs") or [] if isinstance(o.get("name"), str)}
        for loc in locators.values():
            terms |= {str(s["value"]) for s in (loc.get("strategies") or []) + (loc.get("frames") or [])}
        for m in doc.get("modules") or []:
            terms.add(m["id"])
            terms |= {s["output"] for s in m.get("steps") or [] if isinstance(s.get("output"), str)}
    tc = os.path.join(design, "test-cases.json")
    if os.path.isfile(tc):
        for c in afcore.load_json(tc).get("cases") or []:
            terms |= {str(v) for v in (c.get("inputs") or {}).values()}
    return terms


class DocsTests(unittest.TestCase):
    def test_skill_md_is_lean_and_routes(self):
        text = read(os.path.join(SKILL, "SKILL.md"))
        self.assertLessEqual(len(text.splitlines()), 250)
        self.assertTrue(text.startswith("---\nname: af-test\n"))
        for needle in ("references/test-loop.md", "references/layers.md", "references/case-heuristics.md",
                       "af-standards-core", "04-Testing/iteration-N/", "surefire_summary.py", "make_fixtures.py",
                       "trace_check.py", "leak_check.py", "`iterate`", "`advance final`", "draft", "Does not prove"):
            self.assertIn(needle, text)
        for name in ("test-loop.md", "layers.md", "case-heuristics.md"):
            self.assertTrue(os.path.isfile(os.path.join(REFS, name)), name)

    def test_references_state_the_rules(self):
        loop = read(os.path.join(REFS, "test-loop.md"))
        for needle in ("--iteration N", "--build-id", "--no-browser", "--no-maven", "`methods`", "`failures`",
                       "TR6", "state.iteration + 1", "origin:\ntest-iteration-N", "iterate"):
            self.assertIn(needle, loop.replace("`origin: test-iteration-N`", "origin:\ntest-iteration-N"))
        layers = read(os.path.join(REFS, "layers.md"))
        self.assertIn("that the real portal matches the fixtures", layers)
        self.assertIn("anything about real pages", layers)
        heur = read(os.path.join(REFS, "case-heuristics.md"))
        self.assertIn("Empty list, no note", heur)
        self.assertIn("Distinct from the note path", heur)

    @unittest.skipUnless(design_dirs(), "no scenario workspace present")
    def test_docs_do_not_seed_scenario_answers(self):
        terms = set()
        for d in design_dirs():
            terms |= terms_of(d)
        terms -= SPEC_EXAMPLE_NAMES
        text = read(os.path.join(SKILL, "SKILL.md"))
        for name in ("test-loop.md", "layers.md", "case-heuristics.md"):
            text += read(os.path.join(REFS, name))
        hits = [t for t in terms if len(t) >= 4
                and re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(t), text)]
        self.assertEqual(sorted(hits), [])


if __name__ == "__main__":
    unittest.main()
