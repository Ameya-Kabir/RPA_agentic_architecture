#!/usr/bin/env python
"""af-state/1 state machine: phases, human gates, iteration loop (stdlib only).

CLI: af_state.py <root> show | advance <phase> [--reason R] | approve <gate> [--ae-scratch-unseal]
                        | target <t> | iterate | log <event>
                        | domain-skills <a,b,...|none>
Every write validates the move: `approve requirements` only in phase requirements, `approve design` and `target` only
in phase design (go back with `advance <phase> --reason`, which resets the gates, to change them later).
Errors print 'ST-CLI error <path>: <message>' and exit 1.
"""
import argparse
import copy
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
import validate_contract  # noqa: E402

STATE_FILE = "af-state.json"
INPUT_MODES = ("journey", "html", "brd", "stepdoc")
GATES = ("requirements", "design")
GATE_PHASE = {"requirements": "requirements", "design": "design"}  # a gate is approved only in its own phase
TARGET_PHASE = "design"                                              # the target is set at the design gate


class StateError(Exception):
    pass


def _stamp(now):
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    if isinstance(now, datetime.datetime):
        if now.tzinfo is not None:
            now = now.astimezone(datetime.timezone.utc)
        return now.strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(now)


def _log(state, event, now):
    state.setdefault("history", []).append({"at": _stamp(now), "phase": state["phase"], "event": event})


def new_state(project, input_modes, kb_domain_skills=(), now=None):
    modes = list(input_modes)
    bad = [m for m in modes if m not in INPUT_MODES]
    if bad or not modes:
        raise StateError("input modes must be a non-empty subset of %s (got %s)"
                         % (", ".join(INPUT_MODES), ", ".join(bad) or "none"))
    state = {
        "schema": "af-state/1",
        "project": project,
        "input_modes": modes,
        "target": None,
        "phase": "intake",
        "gates": {g: {"status": "pending", "mode": "human"} for g in GATES},
        "iteration": 0,
        "max_iterations": 3,
        "kb": {"domain_skills": list(kb_domain_skills), "local": "02-Design/kb"},
        "history": [],
    }
    _log(state, "started", now)
    return state


def _gate_status(state, gate):
    return ((state.get("gates") or {}).get(gate) or {}).get("status")


def advance(state, to_phase, reason="", now=None):
    if to_phase not in afcore.PHASES:
        raise StateError("unknown phase '%s'" % to_phase)
    cur = state["phase"]
    ci, ni = afcore.PHASES.index(cur), afcore.PHASES.index(to_phase)
    reason = (reason or "").strip()
    if ni == ci:
        raise StateError("already in phase '%s'" % cur)
    if ni < ci:
        if cur == "test" and to_phase == "implement":
            raise StateError("test -> implement happens only through iterate")
        if not reason:
            raise StateError("moving back from %s to %s needs a non-empty reason" % (cur, to_phase))
        reset = []
        if ni <= afcore.PHASES.index("requirements"):
            reset.append("requirements")
        if ni <= afcore.PHASES.index("design"):
            reset.append("design")
        for g in reset:
            gate = state.setdefault("gates", {}).setdefault(g, {"mode": "human"})
            gate["status"] = "pending"
            if g == "design":
                gate["ae_scratch_unseal"] = False
        event = "moved back to %s: %s" % (to_phase, reason)
        if reset:
            event += "; gates reset: %s" % ", ".join(reset)
    else:
        if ni != ci + 1:
            raise StateError("cannot skip from %s to %s" % (cur, to_phase))
        if to_phase == "design" and _gate_status(state, "requirements") != "approved":
            raise StateError("requirements gate is not approved")
        if to_phase == "implement":
            if _gate_status(state, "design") != "approved":
                raise StateError("design gate is not approved")
            if not state.get("target"):
                raise StateError("target must be set before implement")
        if to_phase == "final" and not state.get("target"):
            raise StateError("target must be set before final")
        event = "advance to %s" % to_phase
    state["phase"] = to_phase
    _log(state, event, now)
    return state


def approve(state, gate, ae_scratch_unseal=False, now=None):
    if gate not in GATES:
        raise StateError("unknown gate '%s' (expected %s)" % (gate, ", ".join(GATES)))
    if ae_scratch_unseal and gate != "design":
        raise StateError("ae_scratch_unseal is valid only with the design gate")
    if state["phase"] != GATE_PHASE[gate]:
        raise StateError("the %s gate is approved only in phase '%s' (phase is '%s')"
                         % (gate, GATE_PHASE[gate], state["phase"]))
    g = state.setdefault("gates", {}).setdefault(gate, {"mode": "human"})
    g["status"] = "approved"
    g.setdefault("mode", "human")
    if gate == "design" and ae_scratch_unseal is not None:
        g["ae_scratch_unseal"] = bool(ae_scratch_unseal)
    _log(state, "approved %s gate" % gate, now)
    return state


def set_target(state, target, now=None):
    if target not in afcore.TARGETS:
        raise StateError("unknown target '%s' (expected %s)" % (target, ", ".join(afcore.TARGETS)))
    if state["phase"] != TARGET_PHASE:
        raise StateError("the target is set only in phase '%s' (phase is '%s')" % (TARGET_PHASE, state["phase"]))
    state["target"] = target
    _log(state, "target set to %s" % target, now)
    return state


def iterate(state, now=None):
    if state["phase"] != "test":
        raise StateError("iterate is only possible from phase 'test'")
    if state["iteration"] >= state["max_iterations"]:
        raise StateError("max_iterations (%d) reached" % state["max_iterations"])
    state["iteration"] += 1
    state["phase"] = "implement"
    _log(state, "iteration %d" % state["iteration"], now)
    return state


def log_event(state, event, now=None):
    if not (event or "").strip():
        raise StateError("event text is empty")
    _log(state, event.strip(), now)
    return state


def installed_skills():
    """Sorted names (folder names only, never content) of the skills that hold a SKILL.md: the plugin's skills dir
    and AF_SKILLS_HOME (default ~/.claude/skills)."""
    here = os.path.dirname(os.path.abspath(__file__))
    dirs = [os.path.join(here, "..", ".."),
            os.environ.get("AF_SKILLS_HOME") or os.path.join(os.path.expanduser("~"), ".claude", "skills")]
    names = set()
    for d in dirs:
        if os.path.isdir(d):
            with os.scandir(d) as it:
                names.update(e.name for e in it if e.is_dir() and os.path.isfile(os.path.join(e.path, "SKILL.md")))
    return sorted(names)


def set_domain_skills(state, names, installed=None, now=None):
    """Set kb.domain_skills to the owner's choice. `names` is a list; [] clears. Every name must be installed
    and not an af- skill (those are the factory itself)."""
    names = list(dict.fromkeys(n.strip() for n in names if n.strip()))
    have = installed_skills() if installed is None else installed
    bad = [n for n in names if n not in have or n.startswith("af-")]
    if bad:
        raise StateError("not an installed domain skill: %s" % ", ".join(bad))
    state.setdefault("kb", {})["domain_skills"] = names
    _log(state, "domain skills set: %s" % (", ".join(names) or "none"), now)
    return state


def _path(root):
    return os.path.join(root, STATE_FILE)


def load(root):
    try:
        state = afcore.load_json(_path(root))
    except (OSError, ValueError) as e:
        raise StateError("cannot read %s: %s" % (STATE_FILE, e))
    errs = [f for f in validate_contract.validate_state(state) if f.severity == "error"]
    if not errs and not isinstance(state.get("history", []), list):
        raise StateError("%s is invalid: history" % STATE_FILE)
    if errs:
        raise StateError("%s is invalid: %s" % (STATE_FILE, ", ".join(sorted({f.code for f in errs}))))
    return state


def save(root, state):
    errs = [f for f in validate_contract.validate_state(state) if f.severity == "error"]
    if errs:
        raise StateError("; ".join("%s %s: %s" % (f.code, f.path, f.message) for f in errs))
    afcore.dump_json(_path(root), state)


def summary(state):
    gates = state.get("gates", {})
    parts = ["phase=%s" % state["phase"], "target=%s" % (state.get("target") or "-")]
    parts += ["%s=%s" % (g, (gates.get(g) or {}).get("status", "?")) for g in GATES]
    parts.append("iteration=%d/%d" % (state["iteration"], state["max_iterations"]))
    return " ".join(parts)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="af_state.py")
    ap.add_argument("root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    p = sub.add_parser("advance")
    p.add_argument("phase")
    p.add_argument("--reason", default="")
    p = sub.add_parser("approve")
    p.add_argument("gate")
    p.add_argument("--ae-scratch-unseal", action="store_true")
    p = sub.add_parser("target")
    p.add_argument("target")
    sub.add_parser("iterate")
    p = sub.add_parser("domain-skills")
    p.add_argument("names", help="comma separated installed skill names, or 'none'")
    p = sub.add_parser("log")
    p.add_argument("event")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    try:
        state = load(args.root)
        if args.cmd != "show":
            before = copy.deepcopy(state)
            if args.cmd == "advance":
                advance(state, args.phase, args.reason)
            elif args.cmd == "approve":
                approve(state, args.gate, args.ae_scratch_unseal)
            elif args.cmd == "target":
                set_target(state, args.target)
            elif args.cmd == "iterate":
                iterate(state)
            elif args.cmd == "domain-skills":
                raw = args.names.strip()
                set_domain_skills(state, [] if raw.lower() == "none" else raw.split(","))
            elif args.cmd == "log":
                log_event(state, args.event)
            if state != before:
                save(args.root, state)
        print(summary(state))
        return 0
    except (StateError, OSError) as e:
        print("ST-CLI error %s: %s" % (_path(args.root), e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
