"""Validate the automation-factory contracts (stdlib only).

Usage: python -I -B validate_contract.py <file> [--stepdoc <file>]
Dispatches on the document's `schema` (or on a `.md` extension for requirements.md).
Exit 0 clean, 1 any error, 2 warnings only.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import afcore  # noqa: E402
from afcore import Finding, ID_RE, PARAM_RE  # noqa: E402

LOC_IN_TEXT_RE = re.compile(r"LOC_[a-z0-9_]+")
KINDS = ("happy", "negative", "edge", "corner", "regression")
ERROR_TYPES = ("timeout", "stale", "not_clickable", "session_expired")
PRIORITIES = ("P1", "P2", "P3")
VERDICTS = ("PASS", "FAIL", "INCOMPLETE")
CASE_STATUSES = ("pass", "fail", "skip")
GOTO_KEYWORDS = ("next", "end", "abort")
TC_STATUSES = ("draft", "approved")  # a test case is born draft; a missing status counts as draft
ORIGIN_RE = re.compile(r"requirements|test-iteration-\d+")

# action -> required fields (V10)
REQUIRED = {
    "wait": ("condition", "timeout_s"),
    "loop": ("over", "body", "max"),
    "call": ("module",),
    "decision": ("condition", "branches"),
    "click": ("locator",),
    "set_value": ("locator",),
    "get_value": ("locator", "output"),
    "select_option": ("locator",),
    "custom": ("description",),
}


def _f(code, path, msg, sev="error"):
    return Finding(code, sev, path, msg)


def _frame_index_ok(v):
    """A frame `index` value Locators.load (Java Integer.parseInt) accepts: an int >= 0 or a digit string."""
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return 0 <= v <= 999999999
    return isinstance(v, str) and re.fullmatch(r"[0-9]{1,9}", v) is not None


def _missing(step, field):
    v = step.get(field)
    return v is None or v == "" or v == []


# --------------------------------------------------------------------- stepdoc

def validate_stepdoc(doc):
    out = []
    if not isinstance(doc, dict) or doc.get("schema") != "af-stepdoc/1":
        return [_f("V1", "schema", "schema must be 'af-stepdoc/1'")]
    locators = doc.get("locators") if doc.get("locators") is not None else {}
    modules = doc.get("modules") if doc.get("modules") is not None else []
    process = doc.get("process") if doc.get("process") is not None else {}
    if not isinstance(locators, dict):
        out.append(_f("V0", "locators", "locators must be an object"))
        locators = {}
    if not isinstance(modules, list):
        out.append(_f("V0", "modules", "modules must be a list"))
        modules = []
    if not isinstance(process, dict):
        out.append(_f("V0", "process", "process must be an object"))
        process = {}
    plist = process.get("parameters") or []
    if not isinstance(plist, list):
        out.append(_f("V0", "process.parameters", "parameters must be a list"))
        plist = []
    params = {p.get("name") for p in plist if isinstance(p, dict) and isinstance(p.get("name"), str)}
    modules_ok = []
    for mi, m in enumerate(modules):
        if not isinstance(m, dict):
            out.append(_f("V0", "modules[%d]" % mi, "module must be an object"))
        else:
            modules_ok.append((mi, m))

    # locators: ids, strategies
    for lid, loc in locators.items():
        base = "locators.%s" % lid
        if not isinstance(lid, str) or not ID_RE["LOC"].fullmatch(lid):
            out.append(_f("V3", base, "locator id must match LOC_<snake>"))
        if not isinstance(loc, dict):
            continue
        strategies = loc.get("strategies") or []
        frames = loc.get("frames") or []
        if not isinstance(strategies, list):
            out.append(_f("V0", base + ".strategies", "strategies must be a list"))
            strategies = []
        if not isinstance(frames, list):
            out.append(_f("V0", base + ".frames", "frames must be a list"))
            frames = []
        if not strategies:
            out.append(_f("V14", base, "locator has no strategies"))
        if len(strategies) > 4:
            out.append(_f("V11", base, "%d strategies, at most 4 allowed" % len(strategies)))
        for i, s in enumerate(strategies):
            if not isinstance(s, dict):
                out.append(_f("V0", "%s.strategies[%d]" % (base, i), "strategy must be an object"))
                continue
            if not isinstance(s.get("by"), str) or s.get("by") not in afcore.STRATEGY_BY:
                out.append(_f("V14", "%s.strategies[%d]" % (base, i),
                              "strategy 'by' must be one of %s" % ", ".join(sorted(afcore.STRATEGY_BY))))
            val = s.get("value")
            if isinstance(val, str) and s.get("by") == "xpath" and val.startswith("/") \
                    and not val.startswith("//") and i != len(strategies) - 1:
                out.append(_f("V12", "%s.strategies[%d]" % (base, i),
                              "absolute XPath is allowed only as the last strategy", "warn"))
        for i, s in enumerate(frames):
            if not isinstance(s, dict):
                out.append(_f("V0", "%s.frames[%d]" % (base, i), "frame must be an object"))
                continue
            if not isinstance(s.get("by"), str) or (
                    s.get("by") not in afcore.STRATEGY_BY and s.get("by") != "index"):
                out.append(_f("V14", "%s.frames[%d]" % (base, i), "frame strategy 'by' not allowed"))
            elif s.get("by") == "index" and not _frame_index_ok(s.get("value")):
                out.append(_f("V14", "%s.frames[%d]" % (base, i),
                              "frame index must be a whole number (0 or more, at most 9 digits)"))

    # modules / steps
    seen_steps = set()
    flow_order = doc.get("flow") if doc.get("flow") is not None else []
    if not isinstance(flow_order, list):
        out.append(_f("V0", "flow", "flow must be a list"))
        flow_order = []
    by_id = {}
    for mi, m in modules_ok:
        mid = m.get("id", "")
        if not isinstance(mid, str):
            mid = ""
        if not ID_RE["MOD"].fullmatch(mid):
            out.append(_f("V9", "modules[%d]" % mi, "module id must match MOD_<snake>"))
        if mid in by_id:
            out.append(_f("V9", "modules[%d]" % mi, "duplicate module id %s" % mid))
        by_id[mid] = m
    all_step_ids = set()
    steps_of = {}
    for mi, m in modules_ok:
        st = m.get("steps") or []
        if not isinstance(st, list):
            out.append(_f("V0", "modules[%d].steps" % mi, "steps must be a list"))
            st = []
        steps_of[mi] = st
        for s in st:
            if isinstance(s, dict) and isinstance(s.get("id"), str):
                all_step_ids.add(s["id"])

    for mi, m in modules_ok:
        mid = m.get("id", "")
        if not isinstance(mid, str):
            mid = ""
        for si, s in enumerate(steps_of[mi]):
            if not isinstance(s, dict):
                out.append(_f("V0", "modules[%d].steps[%d]" % (mi, si), "step must be an object"))
                continue
            sid = s.get("id", "")
            if not isinstance(sid, str):
                sid = ""
            path = sid or "modules[%d].steps[%d]" % (mi, si)
            if not ID_RE["STEP"].fullmatch(sid) or not sid.startswith(mid + ".S"):
                out.append(_f("V5", path, "step id must be %s.S<nnn>" % mid))
            if sid in seen_steps:
                out.append(_f("V4", path, "duplicate step id"))
            seen_steps.add(sid)
            action = s.get("action")
            if not isinstance(action, str) or action not in afcore.ACTIONS:
                out.append(_f("V2", path, "unknown action %r" % (action,)))
                continue
            for field in REQUIRED.get(action, ()):
                if _missing(s, field):
                    out.append(_f("V10", path, "action %s requires '%s'" % (action, field)))
            loc = s.get("locator")
            if isinstance(loc, str) and loc and loc not in locators:
                out.append(_f("V3", path, "undefined locator %s" % loc))
            for field in ("condition", "over"):
                v = s.get(field)
                if isinstance(v, str):
                    for ref in LOC_IN_TEXT_RE.findall(v):
                        if ref not in locators:
                            out.append(_f("V3", path, "%s names undefined locator %s" % (field, ref)))
            if action == "call" and isinstance(s.get("module"), str) and s["module"] not in by_id:
                out.append(_f("V9", path, "call names unknown module %s" % s["module"]))
            if action == "loop" and isinstance(s.get("body"), str) and s["body"] not in by_id:
                out.append(_f("V9", path, "loop body names unknown module %s" % s["body"]))
            if action == "decision":
                branches = s.get("branches") or []
                if not isinstance(branches, list):
                    out.append(_f("V0", path, "branches must be a list"))
                    branches = []
                for b in branches:
                    if not isinstance(b, dict):
                        out.append(_f("V0", path, "branch must be an object"))
                        continue
                    g = b.get("goto")
                    if not isinstance(g, str) or (
                            g not in GOTO_KEYWORDS and g not in all_step_ids and g not in by_id):
                        out.append(_f("V6", path, "unknown goto target %r" % (g,)))
            v = s.get("value")
            if s.get("literal") is not True:
                if isinstance(v, str):
                    if not PARAM_RE.search(v):
                        out.append(_f("V7", path, "value is a literal; use ${parameter} or mark \"literal\": true"))
                elif v is not None:  # a number, boolean, list or object is a literal too
                    out.append(_f("V7", path, "value is a literal; use a ${parameter} string or mark \"literal\": true"))

    for fm in flow_order:
        if not isinstance(fm, str) or fm not in by_id:
            out.append(_f("V8", "flow", "flow names unknown module %s" % fm))

    out.extend(_check_v13(doc, params, by_id, flow_order))
    out.extend(_check_owner_literals(doc))
    return out


def _check_owner_literals(doc):
    lits = doc.get("owner_literals")
    if lits is None:
        return []
    if not isinstance(lits, list):
        return [_f("V15", "owner_literals", "owner_literals must be a list of strings")]
    out = []
    for i, lit in enumerate(lits):
        path = "owner_literals[%d]" % i
        if not afcore.is_valid_owner_literal(lit):
            out.append(_f("V15", path, "owner literal must be a non-empty string of at most 40 characters "
                                       "with no digit, no '@' and not a dynamic id"))
    return out


def _check_v13(doc, params, by_id, flow_order):
    """${name} in a strategy value: a process parameter or the output of an earlier get_value."""
    locators = doc.get("locators")
    if not isinstance(locators, dict):
        return []
    order = [m for m in flow_order if isinstance(m, str) and m in by_id]
    order += [m for m in by_id if m not in order]
    seq = []  # steps in flow order
    for mid in order:
        st = by_id[mid].get("steps")
        for s in (st if isinstance(st, list) else []):
            if isinstance(s, dict):
                seq.append(s)
    first_use = {}
    for i, s in enumerate(seq):
        if isinstance(s.get("locator"), str) and s["locator"] not in first_use:
            first_use[s["locator"]] = i
    out = []
    for lid, loc in locators.items():
        if not isinstance(loc, dict):
            continue
        limit = first_use.get(lid, len(seq))
        earlier = {s["output"] for s in seq[:limit]
                   if s.get("action") == "get_value" and isinstance(s.get("output"), str)}
        for group in ("frames", "strategies"):
            items = loc.get(group)
            for i, s in enumerate(items if isinstance(items, list) else []):
                val = s.get("value") if isinstance(s, dict) else None
                if not isinstance(val, str):
                    continue
                for name in PARAM_RE.findall(val):
                    if name not in params and name not in earlier:
                        out.append(_f("V13", "locators.%s.%s[%d]" % (lid, group, i),
                                      "${%s} is neither a process parameter nor an output of an "
                                      "earlier get_value step" % name))
    return out


# ------------------------------------------------------------------- testcases

def _page_state_ok(v):
    if not isinstance(v, str):
        return False
    if v in ("present", "absent"):
        return True
    if re.fullmatch(r"rows:\d+", v):
        return True
    if re.fullmatch(r"value:.+", v):
        return True
    m = re.fullmatch(r"error:(.+)", v)
    return bool(m and m.group(1) in ERROR_TYPES)


def validate_testcases(doc, stepdoc=None):
    out = []
    if not isinstance(doc, dict) or doc.get("schema") != "af-testcases/1":
        return [_f("TCV0", "schema", "schema must be 'af-testcases/1'")]
    seen = set()
    locators = stepdoc.get("locators") if isinstance(stepdoc, dict) else None
    if not isinstance(locators, dict):
        locators = {}
    cases = doc.get("cases") if doc.get("cases") is not None else []
    if not isinstance(cases, list):
        return [_f("TCV8", "cases", "cases must be a list")]
    for i, c in enumerate(cases):
        if not isinstance(c, dict):
            out.append(_f("TCV8", "cases[%d]" % i, "case must be an object"))
            continue
        cid = c.get("id", "")
        path = cid if isinstance(cid, str) and cid else "cases[%d]" % i
        if not isinstance(cid, str) or not ID_RE["TC"].fullmatch(cid):
            out.append(_f("TCV1", path, "test case id must match TC-nnn"))
        if isinstance(cid, str) and cid in seen:
            out.append(_f("TCV4", path, "duplicate test case id"))
        if isinstance(cid, str):
            seen.add(cid)
        if not isinstance(c.get("kind"), str) or c.get("kind") not in KINDS:
            out.append(_f("TCV2", path, "kind must be one of %s" % ", ".join(KINDS)))
        reqs = c.get("reqs")
        if reqs and not isinstance(reqs, list):
            out.append(_f("TCV8", path, "reqs must be a list"))
        elif not reqs:
            out.append(_f("TCV5", path, "test case traces to no requirement"))
        else:
            for r in reqs:
                if not ID_RE["REQ"].fullmatch(str(r)):
                    out.append(_f("TCV7", path, "bad requirement id %r" % (r,)))
        if not isinstance(c.get("priority"), str) or c.get("priority") not in PRIORITIES:
            out.append(_f("TCV7", path, "priority must be P1, P2 or P3"))
        if c.get("status") is not None and (not isinstance(c.get("status"), str)
                                            or c.get("status") not in TC_STATUSES):
            out.append(_f("TCV7", path, "status must be 'draft' or 'approved'"))
        if not ORIGIN_RE.fullmatch(str(c.get("origin", ""))):
            out.append(_f("TCV7", path, "origin must be 'requirements' or 'test-iteration-<n>'"))
        ps = c.get("page_states") or {}
        if not isinstance(ps, dict):
            out.append(_f("TCV8", path, "page_states must be an object"))
            ps = {}
        for loc, state in ps.items():
            if not _page_state_ok(state):
                out.append(_f("TCV3", path, "bad page_state for %s" % loc))
            if stepdoc is not None and loc not in locators:
                out.append(_f("TCV6", path, "page_state names undefined locator %s" % loc))
    return out


# ----------------------------------------------------------------------- state

def validate_state(doc):
    out = []
    if not isinstance(doc, dict) or doc.get("schema") != "af-state/1":
        return [_f("ST0", "schema", "schema must be 'af-state/1'")]
    if not isinstance(doc.get("phase"), str) or doc.get("phase") not in afcore.PHASES:
        out.append(_f("ST1", "phase", "phase must be one of %s" % ", ".join(afcore.PHASES)))
    if doc.get("target") is not None and (not isinstance(doc.get("target"), str)
                                          or doc.get("target") not in afcore.TARGETS):
        out.append(_f("ST4", "target", "target must be null or one of %s" % ", ".join(afcore.TARGETS)))
    for k in ("iteration", "max_iterations"):
        v = doc.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            out.append(_f("ST5", k, "%s must be a non-negative integer" % k))
    gates = doc.get("gates") if doc.get("gates") is not None else {}
    if not isinstance(gates, dict):
        out.append(_f("ST6", "gates", "gates must be an object"))
        gates = {}
    for name, g in gates.items():
        if not isinstance(g, dict):
            out.append(_f("ST6", "gates.%s" % name, "gate must be an object"))
            continue
        if g.get("mode") != "human":
            out.append(_f("ST2", "gates.%s.mode" % name, "mode must be 'human' in this release"))
        if "ae_scratch_unseal" in g:
            if name != "design" or not isinstance(g["ae_scratch_unseal"], bool):
                out.append(_f("ST3", "gates.%s.ae_scratch_unseal" % name,
                              "ae_scratch_unseal is allowed only as a boolean under gates.design"))
    if "ae_scratch_unseal" in doc:
        out.append(_f("ST3", "ae_scratch_unseal",
                      "ae_scratch_unseal is allowed only as a boolean under gates.design"))
    return out


# --------------------------------------------------------------------- results

def validate_results(doc):
    out = []
    if not isinstance(doc, dict) or doc.get("schema") != "af-results/1":
        return [_f("RS0", "schema", "schema must be 'af-results/1'")]
    if not isinstance(doc.get("verdict"), str) or doc.get("verdict") not in VERDICTS:
        out.append(_f("RS1", "verdict", "verdict must be one of %s" % ", ".join(VERDICTS)))
    cases = doc.get("cases")
    if not isinstance(cases, dict):
        out.append(_f("RS2", "cases", "cases must be an object of TC id -> pass|fail|skip"))
    else:
        for tc, st in cases.items():
            if not isinstance(st, str) or st not in CASE_STATUSES:
                out.append(_f("RS2", "cases.%s" % tc, "status must be one of %s" % ", ".join(CASE_STATUSES)))
    return out


# ---------------------------------------------------------------- requirements

SECTIONS = (("1", "Scope"), ("2", "Requirements"), ("3", "Gaps"), ("4", "Assumptions"),
            ("5", "Corner cases"), ("6", "Open questions"))


def validate_requirements_md(text):
    out = []
    for num, title in SECTIONS:
        if not re.search(r"^## %s\. %s\s*$" % (num, re.escape(title)), text, re.M):
            out.append(_f("RQ1", "requirements.md", "missing section '## %s. %s'" % (num, title)))
    for prefix in ("REQ", "GAP", "ASM", "Q"):
        seen = set()
        for row in afcore.parse_id_table(text, prefix):
            if row["id"] in seen:
                out.append(_f("RQ2", row["id"], "duplicate id"))
            seen.add(row["id"])
            if prefix == "REQ":
                cells = row["cells"]
                if len(cells) < 4 or cells[3] not in PRIORITIES:
                    out.append(_f("RQ3", row["id"], "priority must be P1, P2 or P3"))
        for m in re.finditer(r"^\| (%s-\S*) \|" % prefix, text, re.M):
            if not ID_RE[prefix].fullmatch(m.group(1)):
                out.append(_f("RQ4", m.group(1), "malformed id (expected %s-nnn)" % prefix))
    return out


# ------------------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--stepdoc")
    args = ap.parse_args(argv)
    name = os.path.basename(args.file)
    try:
        findings = _dispatch(args)
    except (OSError, ValueError) as e:
        return afcore.report([_f("SCH2", name, "cannot parse %s (%s)" % (name, type(e).__name__))])
    findings = [Finding(f.code, f.severity, "%s:%s" % (name, f.path), f.message) for f in findings]
    return afcore.report(findings)


def _dispatch(args):
    if args.file.lower().endswith(".md"):
        with open(args.file, "r", encoding="utf-8-sig") as f:
            findings = validate_requirements_md(f.read())
    else:
        doc = afcore.load_json(args.file)
        schema = doc.get("schema") if isinstance(doc, dict) else None
        if schema == "af-stepdoc/1":
            findings = validate_stepdoc(doc)
        elif schema == "af-testcases/1":
            sd = afcore.load_json(args.stepdoc) if args.stepdoc else None
            findings = validate_testcases(doc, sd)
        elif schema == "af-state/1":
            findings = validate_state(doc)
        elif schema == "af-results/1":
            findings = validate_results(doc)
        else:
            findings = [_f("SCH1", "schema", "unknown schema %r" % (schema,))]
    return findings


if __name__ == "__main__":
    sys.exit(main())
