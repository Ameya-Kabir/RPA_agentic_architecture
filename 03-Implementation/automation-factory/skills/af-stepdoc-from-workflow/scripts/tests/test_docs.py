"""Docs guards for af-stepdoc-from-workflow: SKILL.md is lean, routes and states the discipline; the docs do not
seed any scenario workspace's answers or the scenario's invented sentinels."""
import importlib.util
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


def squash(text):
    """One line, single spaces: a needle must not depend on how a document wraps its lines."""
    return " ".join(text.split())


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
    return terms


def all_docs():
    text = read(os.path.join(SKILL, "SKILL.md"))
    with os.scandir(REFS) as it:
        for e in sorted(it, key=lambda e: e.name):
            if e.name.endswith(".md"):
                text += read(e.path)
    return text


def scenario_sentinels():
    p = os.path.join(SCENARIOS, "af-stepdoc-from-workflow", "grade_facts.py")
    if not os.path.isfile(p):
        return ()
    spec = importlib.util.spec_from_file_location("sdw_grader_for_docs", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return tuple(m.SENTINELS)


class DocsTests(unittest.TestCase):
    def test_skill_md_is_lean_and_states_the_discipline(self):
        text = read(os.path.join(SKILL, "SKILL.md"))
        self.assertLessEqual(len(text.splitlines()), 120)
        self.assertTrue(text.startswith("---\nname: af-stepdoc-from-workflow\ndescription: Use when "))
        self.assertTrue(os.path.isfile(os.path.join(REFS, "reverse-mapping.md")))
        self.assertIn("references/reverse-mapping.md", text)
        for needle in ("af-standards-core", "psw_to_stepdoc.py", "PW1", "unseal_copy.py", "02-Design/step-document.json",
                       "02-Design/step-document.md", "validate_contract.py", "defaults", "secret", "custom", "Q-",
                       "af-orchestrator", "mode\n   `stepdoc`", "af-state.json", "delete"):
            self.assertIn(needle, text, needle)

    def test_offers_the_orchestrator_in_mode_stepdoc(self):
        self.assertIn("af-orchestrator` with mode `stepdoc`", squash(read(os.path.join(SKILL, "SKILL.md"))))

    def test_description_names_the_triggers(self):
        head = read(os.path.join(SKILL, "SKILL.md")).split("---", 2)[1].lower()
        for word in (".psw", ".psp", "step document", "sealed", "defaults", "bytes", "open questions"):
            self.assertIn(word, head, word)

    def test_reverse_mapping_states_the_output_location(self):
        text = read(os.path.join(REFS, "reverse-mapping.md"))
        self.assertIn("--out 02-Design/step-document.json", text)

    def test_reverse_mapping_states_the_flow_rules(self):
        text = squash(read(os.path.join(REFS, "reverse-mapping.md")))
        for needle in ("explicit jump", "`always`", "`failed:<step id>`", "blocking `Q-`", "never a silent layout",
                       "fans out", "jumps back", "split of a long module", "30 s"):
            self.assertIn(needle, text, needle)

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

    def test_docs_hold_no_scenario_sentinel(self):
        text = all_docs()
        self.assertEqual([i for i, s in enumerate(scenario_sentinels()) if s in text], [])


if __name__ == "__main__":
    unittest.main()
