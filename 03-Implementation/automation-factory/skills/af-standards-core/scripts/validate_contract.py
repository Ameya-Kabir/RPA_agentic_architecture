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
LOCATOR_ACTIONS = ("click", "set_value", "get_value", "select_option")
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


def _missing(step, field):
    v = step.get(field)
    return v is None or v == "" or v == []


# --------------------------------------------------------------------- stepdoc

def validate_stepdoc(doc):
    out = []
    if not isinstance(doc, dict) or doc.get("schema") != "af-stepdoc/1":
        return [_f("V1", "schema", "schema must be 'af-stepdoc/1'")]
    locators = doc.get("locators") or {}
    modules = doc.get("modules") or []
    process = doc.get("process") or {}
    params = {p.get("name") for p in (process.get("parameters") or []) if isinstance(p, dict)}

    # locators: ids, strategies
    for lid, loc in locators.items():
        base = "locators.%s" % lid
        if not ID_RE["LOC"].fullmatch(lid):
            out.append(_f("V3", base, "locator id must match LOC_<snake>"))
        if not isinstance(loc, dict):
            continue
        strategies = loc.get("strategies") or []
        if not strategies:
            out.append(_f("V14", base, "locator has no strategies"))
        if len(strategies) > 4:
            out.append(_f("V11", base, "%d strategies, at most 4 allowed" % len(strategies)))
        for i, s in enumerate(strategies):
            if s.get("by") not in afcore.STRATEGY_BY:
                out.append(_f("V14", "%s.strategies[%d]" % (base, i),
                              "strategy 'by' must be one of %s" % ", ".join(sorted(afcore.STRATEGY_BY))))
            val = s.get("value")
            if isinstance(val, str) and s.get("by") == "xpath" and val.startswith("/") \
                    and not val.startswith("//") and i != len(strategies) - 1:
                out.append(_f("V12", "%s.strategies[%d]" % (base, i),
                              "absolute XPath is allowed only as the last strategy", "warn"))
        for i, s in enumerate(loc.get("frames") or []):
            if s.get("by") not in afcore.STRATEGY_BY and s.get("by") != "index":
                out.append(_f("V14", "%s.frames[%d]" % (base, i), "frame strategy 'by' not allowed"))

    # modules / steps
    module_ids = []
    seen_steps = set()
    flow_order = [m for m in (doc.get("flow") or [])]
    by_id = {}
    for mi, m in enumerate(modules):
        mid = m.get("id", "")
        if not ID_RE["MOD"].fullmatch(mid or ""):
            out.append(_f("V9", "modules[%d]" % mi, "module id must match MOD_<snake>"))
        if mid in by_id:
            out.append(_f("V9", "modules[%d]" % mi, "duplicate module id %s" % mid))
        by_id[mid] = m
        module_ids.append(mid)
    all_step_ids = set()
    for m in modules:
        for s in m.get("steps") or []:
            all_step_ids.add(s.get("id"))

    for mi, m in enumerate(modules):
        mid = m.get("id", "")
        for si, s in enumerate(m.get("steps") or []):
            sid = s.get("id", "")
            path = sid or "modules[%d].steps[%d]" % (mi, si)
            if not ID_RE["STEP"].fullmatch(sid or "") or not sid.startswith(mid + ".S"):
                out.append(_f("V5", path, "step id must be %s.S<nnn>" % mid))
            if sid in seen_steps:
                out.append(_f("V4", path, "duplicate step id"))
            seen_steps.add(sid)
            action = s.get("action")
            if action not in afcore.ACTIONS:
                out.append(_f("V2", path, "unknown action %r" % (action,)))
                continue
            for field in REQUIRED.get(action, ()):
                if _missing(s, field):
                    out.append(_f("V10", path, "action %s requires '%s'" % (action, field)))
            loc = s.get("locator")
            if loc and loc not in locators:
                out.append(_f("V3", path, "undefined locator %s" % loc))
            for field in ("condition", "over"):
                v = s.get(field)
                if isinstance(v, str):
                    for ref in LOC_IN_TEXT_RE.findall(v):
                        if ref not in locators:
                            out.append(_f("V3", path, "%s names undefined locator %s" % (field, ref)))
            if action == "call" and s.get("module") and s["module"] not in by_id:
                out.append(_f("V9", path, "call names unknown module %s" % s["module"]))
            if action == "loop" and s.get("body") and s["body"] not in by_id:
                out.append(_f("V9", path, "loop body names unknown module %s" % s["body"]))
            if action == "decision":
                for b in s.get("branches") or []:
                    g = b.get("goto")
                    if g not in GOTO_KEYWORDS and g not in all_step_ids and g not in by_id:
                        out.append(_f("V6", path, "unknown goto target %r" % (g,)))
            v = s.get("value")
            if isinstance(v, str) and s.get("literal") is not True and not PARAM_RE.search(v):
                out.append(_f("V7", path, "value is a literal; use ${parameter} or mark \"literal\": true"))

    for fm in flow_order:
        if fm not in by_id:
            out.append(_f("V8", "flow", "flow names unknown module %s" % fm))

    out.extend(_check_v13(doc, params, by_id, flow_order))
    return out


def _check_v13(doc, params, by_id, flow_order):
    """${name} in a strategy value: a process parameter or the output of an earlier get_value."""
    locators = doc.get("locators") or {}
    order = [m for m in flow_order if m in by_id]
    order += [m for m in by_id if m not in order]
    seq = []  # (module, step) in flow order
    for mid in order:
        for s in by_id[mid].get("steps") or []:
            seq.append(s)
    first_use = {}
    for i, s in enumerate(seq):
        if s.get("locator") and s["locator"] not in first_use:
            first_use[s["locator"]] = i
    out = []
    for lid, loc in locators.items():
        if not isinstance(loc, dict):
            continue
        limit = first_use.get(lid, len(seq))
        earlier = {s.get("output") for s in seq[:limit]
                   if s.get("action") == "get_value" and s.get("output")}
        for group in ("frames", "strategies"):
            for i, s in enumerate(loc.get(group) or []):
                val = s.get("value")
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
    locators = (stepdoc or {}).get("locators") or {}
    for i, c in enumerate(doc.get("cases") or []):
        cid = c.get("id", "")
        path = cid if isinstance(cid, str) and cid else "cases[%d]" % i
        if not ID_RE["TC"].fullmatch(cid or ""):
            out.append(_f("TCV1", path, "test case id must match TC-nnn"))
        if cid in seen:
            out.append(_f("TCV4", path, "duplicate test case id"))
        seen.add(cid)
        if c.get("kind") not in KINDS:
            out.append(_f("TCV2", path, "kind must be one of %s" % ", ".join(KINDS)))
        reqs = c.get("reqs")
        if not reqs:
            out.append(_f("TCV5", path, "test case traces to no requirement"))
        else:
            for r in reqs:
                if not ID_RE["REQ"].fullmatch(str(r)):
                    out.append(_f("TCV7", path, "bad requirement id %r" % (r,)))
        if c.get("priority") not in PRIORITIES:
            out.append(_f("TCV7", path, "priority must be P1, P2 or P3"))
        if not ORIGIN_RE.fullmatch(str(c.get("origin", ""))):
            out.append(_f("TCV7", path, "origin must be 'requirements' or 'test-iteration-<n>'"))
        for loc, state in (c.get("page_states") or {}).items():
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
    if doc.get("phase") not in afcore.PHASES:
        out.append(_f("ST1", "phase", "phase must be one of %s" % ", ".join(afcore.PHASES)))
    if doc.get("target") is not None and doc.get("target") not in afcore.TARGETS:
        out.append(_f("ST4", "target", "target must be null or one of %s" % ", ".join(afcore.TARGETS)))
    for k in ("iteration", "max_iterations"):
        v = doc.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            out.append(_f("ST5", k, "%s must be a non-negative integer" % k))
    gates = doc.get("gates") or {}
    for name, g in gates.items():
        if not isinstance(g, dict):
            out.append(_f("ST0", "gates.%s" % name, "gate must be an object"))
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
    if doc.get("verdict") not in VERDICTS:
        out.append(_f("RS1", "verdict", "verdict must be one of %s" % ", ".join(VERDICTS)))
    cases = doc.get("cases")
    if not isinstance(cases, dict):
        out.append(_f("RS2", "cases", "cases must be an object of TC id -> pass|fail|skip"))
    else:
        for tc, st in cases.items():
            if st not in CASE_STATUSES:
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
    findings = [Finding(f.code, f.severity, "%s:%s" % (name, f.path), f.message) for f in findings]
    return afcore.report(findings)


if __name__ == "__main__":
    sys.exit(main())
