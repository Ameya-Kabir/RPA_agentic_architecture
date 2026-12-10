"""Docs guards for af-orchestrator: SKILL.md is lean and routes; docs do not seed any scenario workspace's answers."""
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


REFNAMES = ("phases.md", "gates.md", "final.md")


def all_docs():
    text = read(os.path.join(SKILL, "SKILL.md"))
    for n in REFNAMES:
        text += read(os.path.join(REFS, n))
    return text


class DocsTests(unittest.TestCase):
    def test_skill_md_is_lean_and_routes(self):
        text = read(os.path.join(SKILL, "SKILL.md"))
        self.assertLessEqual(len(text.splitlines()), 250)
        self.assertTrue(text.startswith("---\nname: af-orchestrator\n"))
        for n in REFNAMES:
            self.assertIn("references/" + n, text)
            self.assertTrue(os.path.isfile(os.path.join(REFS, n)), n)
        for needle in ("af-standards-core", "af_state.py", "init_workspace.py", "package_final.py", "af-intake",
                       "af-requirements", "af-design", "af-gen-java-selenium", "af-gen-playwright",
                       "ae-automation-designer", "ae-workflow-gen", "af-test", "domain skills", "kb.domain_skills",
                       "max_iterations", "the last", "01-Resources/raw/", "Never print"):
            self.assertIn(needle, text)

    def test_references_state_the_rules(self):
        self.assertIn("PF5", read(os.path.join(REFS, "final.md")))
        self.assertIn("explicit", read(os.path.join(REFS, "gates.md")))
        self.assertIn("`intake, requirements, design, implement, test, final, done`", read(os.path.join(REFS, "phases.md")))

    @unittest.skipUnless(design_dirs(), "no scenario workspace present")
    def test_docs_do_not_seed_scenario_answers(self):
        terms = set()
        for d in design_dirs():
            terms |= terms_of(d)
        terms -= SPEC_EXAMPLE_NAMES
        text = all_docs()
        hits = [t for t in terms if len(t) >= 4
                and re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(t), text)]
        self.assertEqual(sorted(hits), [])


if __name__ == "__main__":
    unittest.main()
