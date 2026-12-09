import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import af_state  # noqa: E402
from af_state import StateError  # noqa: E402

T = "2026-11-17T10:00:00Z"


def at_design_approved():
    s = af_state.new_state("P", ["journey"])
    af_state.advance(s, "requirements", now=T)
    af_state.approve(s, "requirements", now=T)
    af_state.advance(s, "design", now=T)
    af_state.approve(s, "design", now=T)
    return s


def at_test():
    s = at_design_approved()
    af_state.set_target(s, "ae", now=T)
    af_state.advance(s, "implement", now=T)
    af_state.advance(s, "test", now=T)
    return s


class StateTests(unittest.TestCase):
    def test_new_state_valid(self):
        s = af_state.new_state("P", ["journey", "html"], ["epic-referral-bots"])
        self.assertEqual(s["phase"], "intake")
        self.assertEqual(s["max_iterations"], 3)
        self.assertEqual(s["kb"], {"domain_skills": ["epic-referral-bots"], "local": "02-Design/kb"})
        self.assertEqual(s["history"][0]["event"], "started")
        with self.assertRaises(StateError):
            af_state.new_state("P", ["bogus"])

    def test_forward_path(self):
        s = at_design_approved()
        af_state.set_target(s, "playwright", now=T)
        for p in ("implement", "test", "final", "done"):
            af_state.advance(s, p, now=T)
            self.assertEqual(s["phase"], p)
        self.assertEqual(s["history"][-1], {"at": T, "phase": "done", "event": "advance to done"})

    def test_design_gate_required(self):
        s = af_state.new_state("P", ["journey"])
        af_state.advance(s, "requirements", now=T)
        af_state.approve(s, "requirements", now=T)
        af_state.advance(s, "design", now=T)
        af_state.set_target(s, "ae", now=T)
        with self.assertRaises(StateError):
            af_state.advance(s, "implement", now=T)
        self.assertEqual(s["phase"], "design")

    def test_design_needs_target(self):
        s = at_design_approved()
        with self.assertRaises(StateError):
            af_state.advance(s, "implement", now=T)

    def test_requirements_gate_required(self):
        s = af_state.new_state("P", ["journey"])
        af_state.advance(s, "requirements", now=T)
        with self.assertRaises(StateError):
            af_state.advance(s, "design", now=T)

    def test_iterate_until_max(self):
        s = at_test()
        for i in (1, 2, 3):
            af_state.iterate(s, now=T)
            self.assertEqual((s["phase"], s["iteration"]), ("implement", i))
            af_state.advance(s, "test", now=T)
        with self.assertRaises(StateError):
            af_state.iterate(s, now=T)
        self.assertEqual(s["iteration"], 3)

    def test_iterate_only_from_test(self):
        s = af_state.new_state("P", ["journey"])
        with self.assertRaises(StateError):
            af_state.iterate(s)

    def test_backward_move_logged(self):
        s = at_design_approved()
        with self.assertRaises(StateError):
            af_state.advance(s, "requirements", now=T)
        af_state.advance(s, "requirements", reason="owner changed scope", now=T)
        self.assertEqual(s["phase"], "requirements")
        self.assertIn("owner changed scope", s["history"][-1]["event"])

    def test_backward_to_requirements_resets_both_gates(self):
        s = at_design_approved()
        af_state.set_target(s, "ae", now=T)
        af_state.advance(s, "requirements", reason="scope", now=T)
        self.assertEqual(s["gates"]["requirements"]["status"], "pending")
        self.assertEqual(s["gates"]["design"]["status"], "pending")
        self.assertEqual(s["target"], "ae")
        self.assertEqual(s["history"][-1]["event"],
                         "moved back to requirements: scope; gates reset: requirements, design")
        s2 = at_design_approved()
        af_state.advance(s2, "intake", reason="redo", now=T)
        self.assertEqual(s2["gates"]["requirements"]["status"], "pending")
        self.assertEqual(s2["gates"]["design"]["status"], "pending")

    def test_backward_to_design_resets_design_gate_and_unseal_flag(self):
        s = at_design_approved()
        af_state.approve(s, "design", ae_scratch_unseal=True, now=T)
        af_state.set_target(s, "ae", now=T)
        af_state.advance(s, "implement", now=T)
        af_state.advance(s, "design", reason="rework", now=T)
        self.assertEqual(s["gates"]["design"]["status"], "pending")
        self.assertIs(s["gates"]["design"]["ae_scratch_unseal"], False)
        self.assertEqual(s["gates"]["requirements"]["status"], "approved")
        self.assertTrue(s["history"][-1]["event"].endswith("gates reset: design"))
        with self.assertRaises(StateError):
            af_state.advance(s, "implement", now=T)

    def test_iterate_does_not_reset_gates(self):
        s = at_test()
        af_state.iterate(s, now=T)
        self.assertEqual(s["gates"]["requirements"]["status"], "approved")
        self.assertEqual(s["gates"]["design"]["status"], "approved")
        self.assertNotIn("reset", s["history"][-1]["event"])

    def test_test_to_implement_only_via_iterate(self):
        s = at_test()
        with self.assertRaises(StateError):
            af_state.advance(s, "implement", reason="x", now=T)

    def test_skip_phase_rejected(self):
        s = af_state.new_state("P", ["journey"])
        with self.assertRaises(StateError):
            af_state.advance(s, "design", now=T)
        with self.assertRaises(StateError):
            af_state.advance(s, "nowhere", now=T)

    def test_auto_gate_rejected(self):
        s = af_state.new_state("P", ["journey"])
        s["gates"]["design"]["mode"] = "auto"
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(StateError):
                af_state.save(d, s)
            self.assertFalse(os.path.exists(os.path.join(d, "af-state.json")))
        with self.assertRaises(StateError):
            af_state.approve(af_state.new_state("P", ["journey"]), "nogate")

    def test_target_must_be_known(self):
        s = af_state.new_state("P", ["journey"])
        af_state.advance(s, "requirements", now=T)
        af_state.approve(s, "requirements", now=T)
        af_state.advance(s, "design", now=T)   # the phase in which a target may be set
        with self.assertRaises(StateError) as cm:
            af_state.set_target(s, "cobol", now=T)
        self.assertIn("unknown target", str(cm.exception))

    def test_final_requires_target(self):
        s = at_test()
        s["target"] = None
        with self.assertRaises(StateError):
            af_state.advance(s, "final", now=T)
        s2 = af_state.new_state("P", ["journey"])
        with self.assertRaises(StateError):
            af_state.advance(s2, "final", now=T)

    def test_done_only_from_final(self):
        s = af_state.new_state("P", ["journey"])
        with self.assertRaises(StateError):
            af_state.advance(s, "done", now=T)

    def test_ae_scratch_unseal_flag_only_with_design_gate(self):
        s = af_state.new_state("P", ["journey"])
        af_state.advance(s, "requirements", now=T)
        with self.assertRaises(StateError) as cm:
            af_state.approve(s, "requirements", ae_scratch_unseal=True, now=T)
        self.assertIn("ae_scratch_unseal", str(cm.exception))
        self.assertNotIn("ae_scratch_unseal", s["gates"]["requirements"])
        af_state.approve(s, "requirements", now=T)
        af_state.advance(s, "design", now=T)
        af_state.approve(s, "design", ae_scratch_unseal=True, now=T)
        self.assertIs(s["gates"]["design"]["ae_scratch_unseal"], True)
        af_state.approve(s, "design", ae_scratch_unseal=False, now=T)
        self.assertIs(s["gates"]["design"]["ae_scratch_unseal"], False)
        with tempfile.TemporaryDirectory() as d:
            af_state.save(d, s)
            self.assertEqual(af_state.load(d)["gates"]["design"]["status"], "approved")

    # final review item 2: a gate is approved, and the target set, only in the phase that owns it

    def test_approve_requirements_only_in_requirements_phase(self):
        s = af_state.new_state("P", ["journey"])
        for phase in ("intake", "design", "implement", "test", "final", "done"):
            s["phase"] = phase
            before = dict(s["gates"]["requirements"])
            with self.assertRaises(StateError) as cm:
                af_state.approve(s, "requirements", now=T)
            self.assertIn("requirements", str(cm.exception))
            self.assertEqual(s["gates"]["requirements"], before)
        s["phase"] = "requirements"
        af_state.approve(s, "requirements", now=T)
        self.assertEqual(s["gates"]["requirements"]["status"], "approved")

    def test_approve_design_only_in_design_phase(self):
        s = af_state.new_state("P", ["journey"])
        for phase in ("intake", "requirements", "implement", "test", "final", "done"):
            s["phase"] = phase
            with self.assertRaises(StateError):
                af_state.approve(s, "design", now=T)
            with self.assertRaises(StateError):
                af_state.approve(s, "design", ae_scratch_unseal=True, now=T)
            self.assertEqual(s["gates"]["design"], {"status": "pending", "mode": "human"})
        s["phase"] = "design"
        af_state.approve(s, "design", now=T)
        self.assertEqual(s["gates"]["design"]["status"], "approved")

    def test_target_only_in_design_phase(self):
        s = af_state.new_state("P", ["journey"])
        for phase in ("intake", "requirements", "implement", "test", "final", "done"):
            s["phase"] = phase
            with self.assertRaises(StateError):
                af_state.set_target(s, "ae", now=T)
            self.assertIsNone(s["target"])
        s["phase"] = "design"
        af_state.set_target(s, "ae", now=T)
        self.assertEqual(s["target"], "ae")

    def test_rejected_write_adds_no_history(self):
        s = af_state.new_state("P", ["journey"])
        n = len(s["history"])
        for call in (lambda: af_state.approve(s, "design", now=T), lambda: af_state.set_target(s, "ae", now=T)):
            with self.assertRaises(StateError):
                call()
        self.assertEqual(len(s["history"]), n)

    def test_cli_reviewer_sequence_in_requirements_phase(self):
        # approve design / target succeeded in phase requirements, then advance design + implement walked on
        with tempfile.TemporaryDirectory() as d:
            af_state.save(d, af_state.new_state("P", ["journey"]))
            self.assertEqual(af_state.main([d, "advance", "requirements"]), 0)
            before = af_state.load(d)
            self.assertEqual(af_state.main([d, "approve", "design"]), 1)
            self.assertEqual(af_state.main([d, "target", "java-selenium"]), 1)
            self.assertEqual(af_state.main([d, "advance", "design"]), 1)    # requirements gate still pending
            self.assertEqual(af_state.main([d, "advance", "implement"]), 1)
            self.assertEqual(af_state.load(d), before)                       # nothing written
            self.assertEqual(af_state.main([d, "approve", "requirements"]), 0)
            self.assertEqual(af_state.main([d, "advance", "design"]), 0)
            self.assertEqual(af_state.main([d, "target", "java-selenium"]), 0)
            self.assertEqual(af_state.main([d, "approve", "design"]), 0)
            self.assertEqual(af_state.main([d, "advance", "implement"]), 0)
            self.assertEqual(af_state.main([d, "target", "ae"]), 1)          # not any more once in implement
            self.assertEqual(af_state.load(d)["target"], "java-selenium")

    def test_back_to_design_allows_a_new_target_and_approval(self):
        s = at_design_approved()
        af_state.set_target(s, "playwright", now=T)
        af_state.advance(s, "implement", now=T)
        af_state.advance(s, "design", reason="owner switched technology", now=T)
        af_state.set_target(s, "java-selenium", now=T)
        af_state.approve(s, "design", now=T)
        af_state.advance(s, "implement", now=T)
        self.assertEqual(s["target"], "java-selenium")

    def test_load_rejects_corrupt(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "af-state.json")
            s = af_state.new_state("P", ["journey"])
            del s["phase"]
            json.dump(s, open(p, "w"))
            with self.assertRaises(StateError):
                af_state.load(d)
            self.assertEqual(af_state.main([d, "show"]), 1)
            s = af_state.new_state("P", ["journey"])
            s["gates"] = []
            json.dump(s, open(p, "w"))
            with self.assertRaises(StateError):
                af_state.load(d)
            self.assertEqual(af_state.main([d, "iterate"]), 1)
            open(p, "w").write("{not json")
            self.assertEqual(af_state.main([d, "advance", "requirements"]), 1)

    def test_bracket_path(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "[x]")
            os.makedirs(root)
            s = af_state.new_state("P", ["journey"])
            af_state.save(root, s)
            self.assertEqual(af_state.load(root), s)

    def test_save_refuses_invalid(self):
        s = af_state.new_state("P", ["journey"])
        s["phase"] = "bogus"
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(StateError):
                af_state.save(d, s)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            af_state.save(d, af_state.new_state("P", ["journey"]))
            self.assertEqual(af_state.main([d, "show"]), 0)
            self.assertEqual(af_state.main([d, "advance", "requirements"]), 0)
            self.assertEqual(af_state.main([d, "advance", "design"]), 1)
            self.assertEqual(af_state.main([d, "approve", "requirements"]), 0)
            self.assertEqual(af_state.main([d, "target", "bad"]), 1)
            self.assertEqual(af_state.main([d, "log", "note"]), 0)
            self.assertEqual(af_state.main([d, "advance", "intake"]), 1)
            self.assertEqual(af_state.main([d, "advance", "intake", "--reason", "redo"]), 0)
            self.assertEqual(af_state.main([os.path.join(d, "none"), "show"]), 1)


class DomainSkillsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="af-ds-")
        for n in ("dom-a", "dom-b"):
            os.makedirs(os.path.join(self.tmp, "skills", n))
            with open(os.path.join(self.tmp, "skills", n, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write("---" + chr(10) + "name: %s" % n + chr(10) + "---" + chr(10))
        os.makedirs(os.path.join(self.tmp, "skills", "no-skill-md"))
        self.old = os.environ.get("AF_SKILLS_HOME")
        os.environ["AF_SKILLS_HOME"] = os.path.join(self.tmp, "skills")
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        af_state.save(self.root, af_state.new_state("P", ["journey"]))

    def tearDown(self):
        if self.old is None:
            os.environ.pop("AF_SKILLS_HOME", None)
        else:
            os.environ["AF_SKILLS_HOME"] = self.old
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_installed_lists_folders_with_skill_md_only(self):
        names = af_state.installed_skills()
        self.assertIn("dom-a", names)
        self.assertNotIn("no-skill-md", names)
        self.assertIn("af-orchestrator", names)   # the plugin's own skills dir

    def test_valid_names_are_set_and_logged(self):
        self.assertEqual(af_state.main([self.root, "domain-skills", "dom-a, dom-b"]), 0)
        s = af_state.load(self.root)
        self.assertEqual(s["kb"]["domain_skills"], ["dom-a", "dom-b"])
        self.assertIn("domain skills set: dom-a, dom-b", s["history"][-1]["event"])

    def test_unknown_name_rejected_state_unchanged(self):
        before = af_state.load(self.root)
        self.assertEqual(af_state.main([self.root, "domain-skills", "dom-a,nope"]), 1)
        self.assertEqual(af_state.load(self.root), before)

    def test_af_skill_is_not_a_domain_skill(self):
        self.assertEqual(af_state.main([self.root, "domain-skills", "af-test"]), 1)

    def test_none_clears(self):
        af_state.main([self.root, "domain-skills", "dom-a"])
        self.assertEqual(af_state.main([self.root, "domain-skills", "none"]), 0)
        s = af_state.load(self.root)
        self.assertEqual(s["kb"]["domain_skills"], [])
        self.assertIn("none", s["history"][-1]["event"])


if __name__ == "__main__":
    unittest.main()
