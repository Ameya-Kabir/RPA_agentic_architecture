#!/usr/bin/env python
"""Turn AutomationEdge recorder journeys into ONE draft Step Document (af-stepdoc/1) plus intake notes.

Usage: python -I -B journey_to_stepdoc.py <journey.json>... --project N --out <step-document.json>
           --notes <intake-notes.md> [--manifest <journeys.json>] [--merge] [--force]

Every recorded value is replaced on the way (spec section 12, rules in locator_rules.py): values become
${parameters}, text predicates that classify_text replaces become ${<locator>_text}, dynamic ids are never kept,
page URLs (scheme + host + path, dynamic segments -> {id}) go only into the notes. Nothing recorded is ever printed;
output is counts only. Exit 0 written, 1 refused or failed. Before anything is written, the step document and
the notes are searched for every value leak_check collects from the journeys, by the gate's own matching; any hit
is J4 ("output failed self-check: N values", no value named) and nothing is written. An existing output that is reviewed is refused without
--force; an output that cannot be read, or (with --merge) is not a JSON object, is refused even with --force.
"""
import argparse
import copy
import difflib
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from locator_rules import (  # noqa: E402,F401  (re-exported: the brief's interface lives here)
    Taint, _str, frame_chain, frames_of, parameterize_text, rank_strategies, sanitize_url, tag_of,
    unique as _unique)
import afcore  # noqa: E402  (on sys.path via locator_rules)
import leak_check  # noqa: E402
import validate_contract  # noqa: E402

EVENT_MAP = {"Web Click": "click", "Web Set Value": "set_value", "Web Get Value": "get_value"}
LOCATOR_FIELDS = ("id", "name", "cssSelector", "xPath", "absXPath", "allPossibleXPaths")
OVERLAY_RE = re.compile(r"(?i)overlay|loading|spinner")
SECRET_RE = re.compile(r"password|pass|pwd|otp|code|secret|token")
PW_XPATH_RE = re.compile(r"(?i)@type\s*=\s*['\"]password['\"]")
FOR_XPATH_RE = re.compile(r"@for\s*=\s*['\"]([^'\"]*)['\"]")
EVENT_NAME_RE = re.compile(r"[A-Za-z][A-Za-z ]{0,40}")
ROW_PARAM = {"type": "string", "required": False, "secret": False, "description": "row selector value"}
MAX_STEPS = 99
NEAR_DUP_RATIO = 0.6  # spec 6.1.4 (lowered from 0.8 on 2026-11-22)
STEM_SUFFIX_RE = re.compile(r"(?i)[ _.-](?:new|old|copy|v\d+|\d{6,8})$")
SIG_FIELDS = ("id", "name", "xPath", "cssSelector", "absXPath")


class JourneyError(ValueError):
    """An input could not be used. Carries only the file name, never content."""

    def __init__(self, path, reason, code="J0"):
        super().__init__("%s: %s" % (os.path.basename(path), reason))
        self.path, self.reason, self.code = path, reason, code


def _snake(s):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s or "")
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]+", "_", s)).strip("_").lower()


def _xpaths(a):
    return [x for x in [a.get("xPath")] + list(a.get("allPossibleXPaths") or []) if isinstance(x, str)]


def _css_lits(a):
    css = a.get("cssSelector")
    return list(leak_check.css_literals(css, tag_of(a))) if isinstance(css, str) else []


def _url_values(url, out, depth=0):
    if not isinstance(url, str) or depth > 3:
        return
    try:
        p = urllib.parse.urlsplit(url.strip())
        host = (p.hostname or "").lower()
    except ValueError:
        host, p = "", None
    query = p.query if p else url.partition("?")[2]
    frag = p.fragment if p else ""
    for part in (query, frag.partition("?")[2] or frag):
        for k, v in urllib.parse.parse_qsl(part):
            out.add(v)
            if k.lower() == "url" and host.endswith(leak_check.SAFELINKS_HOST):
                _url_values(v, out, depth + 1)
        out.update(x.split("=", 1)[1] for x in part.split("&") if "=" in x)


def taint_values(journeys):
    """Recorded strings of the run: values, link text, untrusted step names, replaced XPath literals, CSS literals
    by the gate's rules (leak_check), URL query values. Ignored words (true/false/null/none) never taint."""
    out = set()
    for j in journeys:
        _url_values(j.get("URL"), out)
        for a in j.get("actions") or []:
            if not isinstance(a, dict):
                continue
            out.add(_str(a.get("value")))
            if isinstance(a.get("linkText"), str):
                out.add(leak_check.visible_text(a["linkText"]))
            step = a.get("stepName")
            if isinstance(step, str) and afcore.safe_step_name(step, a.get("tagName")) is None:
                out.add(step.strip())
            _url_values(a.get("URL"), out)
            for x in _xpaths(a) + ([a["iframeXPath"]] if isinstance(a.get("iframeXPath"), str) else []):
                for attr, ptag, lit in leak_check.xpath_attr_literals(x, tag_of(a)):  # the gate's rules
                    if (afcore.classify_text(ptag, lit) == "replace" if attr is None
                            else afcore.attr_literal_kind(attr, lit, ptag) == "data"):
                        out.add(lit)
            for attr, ctag, lit in _css_lits(a):  # NB2: mirror the gate's CSS rules
                if lit and (not leak_check.css_attr_is_stable(attr)
                            or afcore.attr_literal_kind(attr, lit, ctag) == "data"):
                    out.add(lit)
            if isinstance(a.get("cssSelector"), str):
                out.update(t for ctag, t in leak_check.css_text_args(a["cssSelector"], tag_of(a))
                           if afcore.classify_text(ctag, t) == "replace")
    return {v for v in out if isinstance(v, str) and v.strip()}


# ------------------------------------------------------------------ journeys

def load_journey(path):
    try:
        j = afcore.load_json(path)
    except OSError:
        raise JourneyError(path, "journey could not be read") from None
    except ValueError:
        raise JourneyError(path, "journey could not be parsed") from None
    if isinstance(j, list) and len(j) == 1:
        j = j[0]
    if not isinstance(j, dict) or not isinstance(j.get("actions"), list):
        raise JourneyError(path, "not a recorder journey (no actions list)")
    return j


def _has_locator(a):
    return any(a.get(f) for f in LOCATOR_FIELDS)


def _frame_key(a):
    return (_str(a.get("iframeXPath")), str(a.get("iframeIndices") or ""))


def _same_element(a, b):
    if _frame_key(a) != _frame_key(b):
        return False
    return any(_str(a.get(f)) and _str(a.get(f)) == _str(b.get(f)) for f in ("absXPath", "xPath", "id"))


def _label_for(a):
    """The `for` of a recorded LABEL: its own field, an @for XPath predicate or a CSS [for=...]."""
    if _str(a.get("for")):
        return _str(a.get("for"))
    for x in _xpaths(a):
        m = FOR_XPATH_RE.search(x)
        if m:
            return m.group(1).strip()
    return next((_str(lit) for attr, _, lit in _css_lits(a) if attr == "for" and lit), "")


def _is_password(a):
    """I3: any recorded XPath or CSS says type=password."""
    return any(PW_XPATH_RE.search(x) for x in _xpaths(a)) or any(
        attr == "type" and _str(lit).lower() == "password" for attr, _, lit in _css_lits(a))


def clean_actions(actions):
    drops = {"echo": 0, "overlay": 0, "collapsed": 0}
    kept = []
    for a in actions:
        if not isinstance(a, dict) or not a.get("eventType") or not _has_locator(a):
            drops["echo"] += 1
        elif a.get("eventType") == "Web Click" and (OVERLAY_RE.search(str(a.get("id") or ""))
                                                    or OVERLAY_RE.search(str(a.get("className") or ""))):
            drops["overlay"] += 1
        else:
            kept.append(a)
    out = []
    for a in kept:
        prev = out[-1] if out else None
        if prev is not None and prev.get("eventType") == "Web Click" and (
                (a.get("eventType") == "Web Set Value" and _same_element(prev, a))
                or (tag_of(prev) == "label" and a.get("eventType") == "Web Click" and tag_of(a) == "input"
                    and _label_for(prev) and _label_for(prev) == _str(a.get("id")))):
            out[-1] = a
            drops["collapsed"] += 1
            continue
        out.append(a)
    return out, drops


# ------------------------------------------------------------------ signatures and names

def _sig_best(action, taint=None):
    """The best stable strategy for identity: the recorder's primary fields in stability order (they do not vary
    between recordings the way the length of allPossibleXPaths does), then the ranked list. Sanitized as usual."""
    for f in SIG_FIELDS:
        if action.get(f):
            st, _ = rank_strategies({"tagName": action.get("tagName"), f: action.get(f)}, set(), taint)
            if st:
                return st[0]
    st, _ = rank_strategies(action, set(), taint)
    return st[0] if st else {"by": "none", "value": tag_of(action)}


def _sig(kind, frames, best):
    return re.sub(r"\$\{[^}]*\}", "${}", json.dumps([kind, frames, best], sort_keys=True))


def signature(action, taint=None):
    """Frame chain + best stable strategy (+ action kind); parameter names blanked; never a value."""
    frames, unresolved = frame_chain(action, taint)
    frames = frames + ([{"by": "unresolved"}] if unresolved else [])
    return _sig(EVENT_MAP.get(action.get("eventType"), "custom"), frames, _sig_best(action, taint))


def placeholder_name(action, used, taint=None):
    """snake_case of the trusted step name -> id (not dynamic) -> name -> <tag>_<n>; suffix _2... when used."""
    cands = [afcore.safe_step_name(action.get("stepName"), action.get("tagName"))]
    cands += [v for v in (_str(action.get("id")), _str(action.get("name"))) if not afcore.is_dynamic_id(v)]
    for c in cands:
        n = _snake(c)
        if c and n and n[0].isalpha() and "@" not in c and not (taint and (taint.hit(c) or taint.hit(n))):
            name = _unique(n, used)
            used.add(name)
            return name
    base = _snake(tag_of(action)) or "el"
    n = 1
    while "%s_%d" % (base, n) in used:
        n += 1
    used.add("%s_%d" % (base, n))
    return "%s_%d" % (base, n)


# ------------------------------------------------------------------ modules

def _describe(action, taint):
    safe = afcore.safe_step_name(action.get("stepName"), action.get("tagName"))
    tag = tag_of(action)
    return "%s (%s)" % (safe, tag) if safe and not (taint and taint.hit(safe)) else "%s element" % tag


def journey_to_module(journey, module_id, source, used, taint=None):
    """One module candidate from one journey -> (module, locators, parameters, drop counts)."""
    actions = journey.get("actions") if isinstance(journey, dict) else None
    actions = actions if isinstance(actions, list) else []
    index = {id(a): i for i, a in enumerate(actions)}
    kept, drops = clean_actions(actions)
    drops.update(parameterized=0, dropped=0, taint=0, custom=0)
    locators, params, steps, outputs, by_key = {}, [], [], [], {}
    lit_names, row_params = {}, set()  # spec 6.1.5: recorded literal -> one parameter; in memory, never written
    for a in kept:
        kind = EVENT_MAP.get(a.get("eventType"), "custom")
        frames, unresolved = frame_chain(a, taint)
        name = placeholder_name(a, used, taint)  # the locator's short name; new literals become <name>_text
        if unresolved:  # I2: never a shorter frame chain; the owner names the frame
            steps.append({"id": "", "action": "custom", "reqs": [], "_frameq": (unresolved, "LOC_" + name),
                          "description": "frame level %d unresolved for LOC_%s" % (unresolved, name),
                          "_sig": _sig(kind, frames + [{"by": "unresolved"}], _sig_best(a, taint))})
            drops["custom"] += 1
            continue
        strategies, new_inputs = rank_strategies(a, used, taint, drops, lit_names, name + "_text")
        step, lid, fresh = {"id": "", "action": kind}, None, True
        if strategies:
            key = json.dumps([frames, strategies], sort_keys=True)
            lid = by_key.get(key)
            if lid is None:
                lid = by_key[key] = "LOC_" + name
                locators[lid] = {"description": _describe(a, taint), "frames": frames, "strategies": strategies,
                                 "source": "journey:%s#%d" % (source, index[id(a)])}
                params.extend(dict({"name": n}, **ROW_PARAM) for n in new_inputs if n not in row_params)
                row_params.update(new_inputs)
                fresh = False
            step["locator"] = lid
        if fresh and not (strategies and kind in ("set_value", "get_value")):
            used.discard(name)  # reused locator or no locator: the name was not needed
        if kind in ("set_value", "get_value") and strategies:
            pname = name
            if kind == "set_value":
                secret = bool(SECRET_RE.search(pname)) or _is_password(a)
                step["value"] = "${%s}" % pname
                params.append({"name": pname, "type": "credential" if secret else "string", "required": True,
                               "secret": secret, "description": "typed input; recorded value removed"})
            else:
                step["output"] = pname
                outputs.append(pname)
        elif kind == "custom" or not strategies:
            ev = _str(a.get("eventType"))
            desc = ("unmapped eventType %s" % (ev if EVENT_NAME_RE.fullmatch(ev) else "(not a plain name)")
                    if kind == "custom" else "%s without a safe locator; strategies dropped at intake" % kind)
            step = {"id": "", "action": "custom", "description": desc}
            if lid:
                step["locator"] = lid
            drops["custom"] += 1
        step["reqs"] = []
        step["_sig"] = _sig(kind, frames, _sig_best(a, taint))
        steps.append(step)
    module = {"id": module_id, "name": module_id[4:].replace("_", " "), "role": "portal",
              "description": "recorded journey %s" % source, "inputs": [], "outputs": outputs,
              "on_error": "abort", "steps": steps}
    return module, locators, params, drops


def _tok(step):
    return "call:" + step["module"] if step.get("action") == "call" else step.get("_sig", "")


def _find(seq, sub):
    n = len(sub)
    for i in range(len(seq) - n + 1):
        if seq[i] == sub[0] and seq[i:i + n] == sub:
            return i
    return -1


def remove_overlaps(modules):
    """Spec 6.1 step 3: a run equal to an earlier module's whole signature sequence becomes `call` (>= 2 steps)."""
    notes, done = [], []
    for m in modules:
        changed = True
        while changed:
            changed = False
            toks = [_tok(s) for s in m["steps"]]
            for pmid, ptoks in sorted(done, key=lambda t: -len(t[1])):
                pos = _find(toks, ptoks) if len(ptoks) >= 2 else -1
                if pos >= 0:
                    m["steps"][pos:pos + len(ptoks)] = [{"id": "", "action": "call", "module": pmid, "reqs": []}]
                    notes.append("%s: %d recorded steps replaced by call %s" % (m["id"], len(ptoks), pmid))
                    changed = True
                    break
        done.append((m["id"], [_tok(s) for s in m["steps"]]))
    return modules, notes


def near_duplicates(modules, threshold=NEAR_DUP_RATIO, stems=None):
    """Spec 6.1.4: module pairs whose signature sequences are >= threshold equal (difflib), or whose file stems
    (`stems`: module id -> stem) are suffix twins; as (id_a, id_b, ratio)."""
    stems = stems or {}
    seqs = [(m["id"], [s["_sig"] for s in m.get("steps", []) if "_sig" in s]) for m in modules]
    out = []
    for i, (ida, a) in enumerate(seqs):
        for idb, b in seqs[i + 1:]:
            twins = suffix_twins(stems.get(ida, ""), stems.get(idb, ""))
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            if twins or (a and b and sm.quick_ratio() >= threshold and sm.ratio() >= threshold):
                out.append((ida, idb, round(sm.ratio(), 2)))
    return out


def suffix_twins(a, b):
    """True when two file stems differ only by a suffix (_new, _old, _copy, _v<n>, a 6-8 digit date)."""
    base = [STEM_SUFFIX_RE.sub("", s).lower() for s in (a, b)]
    return bool(a and b) and a.lower() != b.lower() and base[0] == base[1]


def _overlap_pairs(modules):
    """(called, caller) for every `call` that overlap removal created (before part chaining)."""
    return {(s["module"], m["id"]) for m in modules for s in m["steps"] if s.get("action") == "call"}


def _split_long(modules):
    """Step ids are S010..S990: a module over 99 steps is chained into <id>_part_<n> modules via `call`."""
    out, notes, ids = [], [], {m["id"] for m in modules}
    for m in modules:
        steps, cur, n = m["steps"], m, 1
        while len(steps) > MAX_STEPS:
            n += 1
            pid = _unique("%s_part_%d" % (m["id"], n), ids)
            ids.add(pid)
            cur["steps"] = steps[:MAX_STEPS - 1] + [{"id": "", "action": "call", "module": pid, "reqs": []}]
            out.append(cur)
            steps = steps[MAX_STEPS - 1:]
            cur = dict(m, id=pid, name="%s part %d" % (m["name"], n), description="continues %s" % m["id"])
        cur["steps"] = steps
        out.append(cur)
        if n > 1:
            notes.append("%s: over %d steps, chained into %d parts" % (m["id"], MAX_STEPS, n))
    return out, notes


def _load_manifest_file(path):
    try:
        doc = afcore.load_json(path)
    except (OSError, ValueError):
        raise JourneyError(path, "manifest could not be read") from None
    order = doc.get("order") if isinstance(doc, dict) else None
    ok = isinstance(order, list) and all(
        isinstance(e, dict) and _str(e.get("file")) and (
            e.get("module") is None or (isinstance(e["module"], str) and afcore.ID_RE["MOD"].fullmatch(e["module"])))
        for e in order)
    if not ok:
        raise JourneyError(path, "manifest invalid: expected {\"order\": [{\"file\": ..., \"module\": \"MOD_x\"}]}")
    return [dict(e) for e in order]


def read_manifest(raw_dir):
    path = os.path.join(raw_dir, "journeys.json")
    return _load_manifest_file(path) if os.path.isfile(path) else None


# ------------------------------------------------------------------ step document

def _refs(text):
    return afcore.PARAM_RE.findall(text) if isinstance(text, str) else []


def _order(items, manifest, taint):
    """[(label, journey, module_id)] in manifest order, then the rest; and whether to ask for the order."""
    by_base = {}
    for it in items:
        by_base.setdefault(it[0].lower(), it)
    chosen, taken = [], set()
    for e in manifest or []:
        it = by_base.get(os.path.basename(e["file"]).lower())
        if it is not None and it[0] not in taken:
            chosen.append((it, e.get("module")))
            taken.add(it[0])
    rest = [(it, None) for it in items if it[0] not in taken]
    out, mids = [], set()
    for k, ((label, j), mid) in enumerate(chosen + rest):
        if not mid:
            mid = "MOD_" + (_snake(os.path.splitext(label)[0]) or "journey_%d" % (k + 1))
            if taint.hit(mid, exact=True):
                mid = "MOD_journey_%d" % (k + 1)
        mid = _unique(mid, mids)
        mids.add(mid)
        out.append((label, j, mid))
    return out, manifest is None or bool(rest)


def build_stepdoc(paths, project, manifest=None, reserved=None):
    """One draft step document for all `paths` and the intake-notes Markdown."""
    items, seen, names = [], set(), set()
    for p in paths:
        key = os.path.normcase(os.path.abspath(p))
        if key in seen:
            continue
        seen.add(key)
        base = os.path.basename(p)
        if manifest is not None and base.lower() in names:
            raise JourneyError(p, "two inputs share this file name; journeys.json cannot tell them apart", "J1")
        names.add(base.lower())
        items.append((base, load_journey(p)))
    return build_stepdoc_from_journeys(items, project, manifest, reserved)


def build_stepdoc_from_journeys(items, project, manifest=None, reserved=None):
    taint = Taint(taint_values([j for _, j in items]))
    order, ask_order = _order(items, manifest, taint)
    used = {"portal_url"} | set(reserved or ())
    modules, locators, params, rows, urls, loc_keys, stems = [], {}, [], [], [], {}, {}
    for k, (label, j, mid) in enumerate(order):
        stems[mid] = os.path.splitext(label)[0]  # compared in memory only (suffix twins)
        label = label if not taint.hit(label, exact=True) else "journey file %d" % (k + 1)
        m, locs, ps, drops = journey_to_module(j, mid, label, used, taint)
        for lid, loc in locs.items():
            key = json.dumps([loc["frames"], loc["strategies"]], sort_keys=True)
            if key in loc_keys:
                for s in m["steps"]:
                    if s.get("locator") == lid:
                        s["locator"] = loc_keys[key]
            else:
                loc_keys[key] = lid
                locators[lid] = loc
        modules.append(m)
        params.extend(ps)
        rows.append((label, mid, len(j.get("actions") or []), drops))
        for u in [j.get("URL")] + [a.get("URL") for a in j["actions"] if isinstance(a, dict)]:
            su = sanitize_url(u, taint) if isinstance(u, str) else ""
            if su and (label, su) not in urls:
                urls.append((label, su))
    near = near_duplicates(modules, stems=stems)
    modules, overlap_notes = remove_overlaps(modules)
    resolved = _overlap_pairs(modules)  # I1: containment already became a call
    near = [(a, b, r) for a, b, r in near if suffix_twins(stems.get(a, ""), stems.get(b, ""))
            or ((a, b) not in resolved and (b, a) not in resolved)]
    if modules:
        modules[0]["steps"].insert(0, {"id": "", "action": "navigate", "value": "${portal_url}", "reqs": []})
    modules, split_notes = _split_long(modules)
    overlap_notes += split_notes
    frame_qs = []
    for m in modules:
        for n, s in enumerate(m["steps"], 1):
            s.pop("_sig", None)
            s["id"] = "%s.S%03d" % (m["id"], n * 10)
            if "_frameq" in s:
                level, lid = s.pop("_frameq")
                frame_qs.append("%s: frame level %d of %s could not be identified safely (no usable XPath or "
                                "index); which frame is it?" % (s["id"], level, lid))
    live = {s["locator"] for m in modules for s in m["steps"] if s.get("locator")}
    locators = {k: v for k, v in locators.items() if k in live}
    outputs = []
    for m in modules:
        refs = []
        for s in m["steps"]:
            loc = locators.get(s.get("locator"), {})
            for t in [s.get("value")] + [x["value"] for x in loc.get("strategies", []) + loc.get("frames", [])
                                         if isinstance(x.get("value"), str)]:
                refs += [r for r in _refs(t) if r not in refs]
        m["inputs"] = refs
        m["outputs"] = [s["output"] for s in m["steps"] if s["action"] == "get_value"]
        outputs += m["outputs"]
    referenced = {r for m in modules for r in m["inputs"]}
    plist = [{"name": "portal_url", "type": "string", "required": True, "secret": False,
              "description": "portal start page (no default)"}]
    plist += [p for p in params if p["name"] in referenced and p["name"] not in {q["name"] for q in plist}]
    called = {s["module"] for m in modules for s in m["steps"] if s["action"] == "call"}
    questions = []  # (text, blocking)
    if ask_order:
        how = ("as given on the command line" if manifest is None
               else "by journeys.json, then the journeys it does not list")
        questions.append(("Journeys were ordered %s (%s); confirm the run order or add them to journeys.json."
                          % (how, ", ".join(m["id"] for m in modules)), False))
    for a, b, r in near:
        questions.append(("%s and %s may record the same journey (%s); which one is current?"
                          % (a, b, _near_reason(a, b, r, stems)), True))
    questions += [(t, True) for t in frame_qs]
    oq = [{"id": "Q-%03d" % (i + 1), "text": t, "blocking": b} for i, (t, b) in enumerate(questions)]
    doc = {"schema": "af-stepdoc/1",
           "meta": {"project": project, "status": "draft",
                    "sources": [{"kind": "journey", "file": label} for label, _, _, _ in rows]},
           "process": {"name": project, "purpose": "draft from recorded journeys", "trigger": "to confirm",
                       "parameters": plist,
                       "outputs": [{"name": o, "type": "string", "description": "read from the page"}
                                   for o in outputs]},
           "locators": locators, "modules": modules,
           "flow": [m["id"] for m in modules if m["id"] not in called], "open_questions": oq}
    notes = _notes(project, rows, urls, overlap_notes, near, modules, oq, stems)
    _self_check([j for _, j in items], doc, notes)
    return doc, notes


def _self_check(journeys, doc, notes):
    """J4 when the step document (as dump_json writes it) or the notes hold a value the gate collects from the
    journeys, by the gate's own matching (leak_check.ValueMatcher). Names no value; nothing is written."""
    values = set()
    for j in journeys:
        values |= leak_check.collect_from_journey(j)
    m = leak_check.ValueMatcher(values)
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n" + notes
    n = len(m.hits(text))
    if n:
        raise JourneyError("output", "output failed self-check: %d values" % n, "J4")


def _near_reason(a, b, r, stems):
    twin = suffix_twins(stems.get(a, ""), stems.get(b, ""))
    return "%d%% equal%s" % (round(r * 100), "; names differ only by a suffix" if twin else "")


def _notes(project, rows, urls, overlaps, near, modules, oq, stems):
    L = ["# Intake notes: %s" % project, "",
         "Draft step document from recorded journeys (journey_to_stepdoc.py). Every recorded value was "
         "replaced by a parameter; nothing recorded is kept here.", "", "## Sources", "",
         "| Module | File | Recorded actions |", "|---|---|---|"]
    L += ["| %s | %s | %d |" % (mid, label, n) for label, mid, n, _ in rows]
    L += ["", "## Page URLs (scheme, host and path only)", ""]
    L += ["- %s: %s" % (label, u) for label, u in urls] or ["- none"]
    L += ["", "## Dropped events", "", "| Module | Echo | Overlay | Collapsed |", "|---|---|---|---|"]
    L += ["| %s | %d | %d | %d |" % (mid, d["echo"], d["overlay"], d["collapsed"]) for _, mid, _, d in rows]
    L += ["", "## Strategies", "", "Dropped: by the locator rules; Tainted: contained a recorded string.", "",
          "| Module | Parameterized | Dropped | Tainted |", "|---|---|---|---|"]
    L += ["| %s | %d | %d | %d |" % (mid, d["parameterized"], d["dropped"], d["taint"]) for _, mid, _, d in rows]
    L += ["", "## Overlaps replaced by calls", ""] + (["- " + n for n in overlaps] or ["- none"])
    L += ["", "## Near-duplicates", ""]
    L += ["- %s / %s: %s" % (a, b, _near_reason(a, b, r, stems)) for a, b, r in near] or ["- none"]
    L += ["", "## Custom steps", ""]
    L += ["- %s: %s" % (s["id"], s["description"]) for m in modules for s in m["steps"]
          if s["action"] == "custom"] or ["- none"]
    L += ["", "## Open questions", "", "| ID | Question | Blocking |", "|---|---|---|"]
    L += ["| %s | %s | %s |" % (q["id"], q["text"], "yes" if q["blocking"] else "no") for q in oq]
    return "\n".join(L) + "\n"


def merge_docs(existing, new):
    """Add the modules of `new` whose id is new (with their locators, parameters, outputs); keep the rest."""
    out = copy.deepcopy(existing)
    have = {m.get("id") for m in out.get("modules") or [] if isinstance(m, dict)}
    add = [m for m in new["modules"] if m["id"] not in have]
    if not add:
        return out, 0
    out.setdefault("modules", []).extend(add)
    locs = out.setdefault("locators", {})
    for m in add:
        for s in m["steps"]:
            if s.get("locator"):
                locs.setdefault(s["locator"], new["locators"][s["locator"]])
    proc = out.setdefault("process", {})
    names = {p.get("name") for p in proc.setdefault("parameters", [])}
    need = {r for m in add for r in m["inputs"]}
    proc["parameters"] += [p for p in new["process"]["parameters"] if p["name"] in need and p["name"] not in names]
    outs = {o for m in add for o in m["outputs"]}
    proc.setdefault("outputs", []).extend(o for o in new["process"]["outputs"] if o["name"] in outs)
    out.setdefault("flow", []).extend(m["id"] for m in add if m["id"] in new["flow"])
    qs = out.setdefault("open_questions", [])
    top = max([int(q["id"][2:]) for q in qs if isinstance(q, dict) and afcore.ID_RE["Q"].fullmatch(
        str(q.get("id")))] + [0])
    for i, q in enumerate(new["open_questions"], 1):
        qs.append(dict(q, id="Q-%03d" % (top + i)))
    meta = out.setdefault("meta", {})
    meta["status"] = "draft"
    labels = {s.get("file") for s in meta.setdefault("sources", []) if isinstance(s, dict)}
    meta["sources"] += [s for s in new["meta"]["sources"] if s["file"] not in labels]
    return out, len(add)


def _reserved(doc):
    proc = doc.get("process") or {}
    names = {p.get("name") for p in (proc.get("parameters") or []) + (proc.get("outputs") or [])
             if isinstance(p, dict)}
    names |= {lid[4:] for lid in (doc.get("locators") or {}) if isinstance(lid, str)}
    return {n for n in names if isinstance(n, str)}


# ------------------------------------------------------------------ CLI

def _err(code, path, msg):
    print("%s error %s: %s" % (code, os.path.basename(path), msg))
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="journey_to_stepdoc.py")
    ap.add_argument("journeys", nargs="+")
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--notes", required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    paths = [p for p in a.journeys if os.path.basename(p).lower() != "journeys.json"]
    existing = None
    if os.path.exists(a.out):
        try:
            existing = afcore.load_json(a.out)
        except (OSError, ValueError):
            return _err("J1", a.out, "existing step document could not be read; --force does not overwrite it "
                                     "(move it away first)")
        if a.merge and not isinstance(existing, dict):
            return _err("J1", a.out, "existing step document is not a JSON object; refusing to merge")
        meta = existing.get("meta") if isinstance(existing, dict) else None
        if isinstance(meta, dict) and meta.get("status") == "reviewed" and not a.force:
            return _err("J2", a.out, "step document is reviewed; refusing to overwrite (use --force)")
    try:
        manifest = (_load_manifest_file(a.manifest) if a.manifest
                    else read_manifest(os.path.dirname(os.path.abspath(paths[0]))) if paths else None)
        if not paths:
            return _err("J0", a.out, "no journey files given")
        reserved = _reserved(existing) if a.merge and isinstance(existing, dict) else None
        doc, notes = build_stepdoc(paths, a.project, manifest, reserved)
    except JourneyError as e:
        return _err(e.code, e.path, e.reason)
    added = len(doc["modules"])
    if a.merge and isinstance(existing, dict):
        doc, added = merge_docs(existing, doc)
    bad = [f for f in validate_contract.validate_stepdoc(doc) if f.severity == "error"]
    if bad:
        afcore.report(bad)
        return _err("J3", a.out, "generated step document is invalid; nothing written")
    for p in (a.out, a.notes):
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    afcore.dump_json(a.out, doc)
    mode = "a" if a.merge and os.path.exists(a.notes) else "w"
    with open(a.notes, mode, encoding="utf-8", newline="\n") as f:
        f.write(("\n" if mode == "a" else "") + notes)
    steps = [s for m in doc["modules"] for s in m["steps"]]
    print("modules=%d added=%d steps=%d locators=%d parameters=%d outputs=%d calls=%d custom=%d questions=%d"
          % (len(doc["modules"]), added, len(steps), len(doc["locators"]), len(doc["process"]["parameters"]),
             len(doc["process"]["outputs"]), sum(s["action"] == "call" for s in steps),
             sum(s["action"] == "custom" for s in steps), len(doc["open_questions"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
