#!/usr/bin/env python
"""Turn AutomationEdge recorder journeys into ONE draft Step Document (af-stepdoc/1) plus intake notes.

Usage: python -I -B journey_to_stepdoc.py <journey.json>... --project N --out <step-document.json>
           --notes <intake-notes.md> [--manifest <journeys.json>] [--merge] [--force]

Every recorded value is replaced on the way (spec section 12): values become ${parameters}, text predicates that
classify_text replaces become ${row_key}/${link_text}, dynamic ids are never kept, page URLs (scheme + host + path,
dynamic segments -> {id}) go only into the notes. Nothing recorded is ever printed; output is counts only.
Exit 0 written, 1 refused or failed.
"""
import argparse
import copy
import difflib
import html
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "af-standards-core",
                                "scripts"))
import afcore  # noqa: E402
import leak_check  # noqa: E402  (xpath_literals: the one XPath literal parser, shared with the checker)
import validate_contract  # noqa: E402

EVENT_MAP = {"Web Click": "click", "Web Set Value": "set_value", "Web Get Value": "get_value"}
LOCATOR_FIELDS = ("id", "name", "cssSelector", "xPath", "absXPath", "allPossibleXPaths")
OVERLAY_RE = re.compile(r"(?i)overlay|loading|spinner")
SECRET_RE = re.compile(r"password|pass|otp|code|secret|token")
STABLE_ATTRS = frozenset(("placeholder", "name", "id", "title", "type", "alt", "value", "for", "role"))
CSS_DATA_RE = re.compile(r"(?i)\[\s*(value|title|aria-label|alt|placeholder|href|src)\b|:contains\(|@")
ATTR_RE = re.compile(r"@([\w:.-]+)")
LIT_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
ANCHOR_RE = re.compile(r"(?:^|/)\s*(?:[\w-]+::)?[A-Za-z_][\w.-]*\s*(?=[\[/)\]]|$)")
EVENT_NAME_RE = re.compile(r"[A-Za-z][A-Za-z ]{0,40}")
SAFELINKS = "safelinks.protection.outlook.com"
ROW_PARAM = {"type": "string", "required": False, "secret": False, "description": "row selector value"}
MIN_TAINT = 4
MAX_STRATEGIES = 4
MAX_STEPS = 99
NEAR_DUP_RATIO = 0.6  # spec 6.1.4 (lowered from 0.8 on 2026-11-22)
STEM_SUFFIX_RE = re.compile(r"(?i)[ _.-](?:new|old|copy|v\d+|\d{6,8})$")
SIG_FIELDS = ("id", "name", "xPath", "cssSelector", "absXPath")


class JourneyError(ValueError):
    """An input could not be used. Carries only the file name, never content."""

    def __init__(self, path, reason):
        super().__init__("%s: %s" % (os.path.basename(path), reason))
        self.path, self.reason = path, reason


# ------------------------------------------------------------------ helpers

def _snake(s):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s or "")
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]+", "_", s)).strip("_").lower()


def _unique(base, used):
    if base not in used:
        return base
    n = 2
    while "%s_%d" % (base, n) in used:
        n += 1
    return "%s_%d" % (base, n)


def _tag(action):
    t = action.get("tagName")
    return t.strip().lower() if isinstance(t, str) else ""


def _str(v):
    return v.strip() if isinstance(v, str) else ""


class Taint:
    """Recorded strings of all journeys of a run: anything derived from a journey that contains one is never
    written (case-insensitive). Owner-given names (file labels, module ids) use `exact=True`, as leak_check does."""

    def __init__(self, values=()):
        self.idx = ({}, {})  # prefix of 4 -> length -> values (folded, exact)
        for v in values:
            v = v.strip()
            if len(v) >= MIN_TAINT:
                for k, w in ((0, v.lower()), (1, v)):
                    self.idx[k].setdefault(w[:4], {}).setdefault(len(w), set()).add(w)

    def hit(self, s, exact=False):
        s = (s or "") if exact else (s or "").lower()
        idx = self.idx[1 if exact else 0]
        for i in range(len(s) - MIN_TAINT + 1):
            for n, vs in idx.get(s[i:i + 4], {}).items():
                if s[i:i + n] in vs:
                    return True
        return False


def _visible(link):
    text = re.sub(r"<[^>]*>", " ", html.unescape(html.unescape(link or "")))
    return " ".join(text.split())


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
            if k.lower() == "url" and host.endswith(SAFELINKS):
                _url_values(v, out, depth + 1)
        out.update(x.split("=", 1)[1] for x in part.split("&") if "=" in x)


def taint_values(journeys):
    """Recorded strings of the run: values, link text, untrusted step names, replaced XPath literals, URL query."""
    out = set()
    for j in journeys:
        _url_values(j.get("URL"), out)
        for a in j.get("actions") or []:
            if not isinstance(a, dict):
                continue
            out.add(_str(a.get("value")))
            out.add(_visible(a.get("linkText")))
            step = a.get("stepName")
            if isinstance(step, str) and afcore.safe_step_name(step, a.get("tagName")) is None:
                out.add(step.strip())
            _url_values(a.get("URL"), out)
            xs = [a.get("xPath"), a.get("iframeXPath")] + list(a.get("allPossibleXPaths") or [])
            for x in xs:
                if isinstance(x, str):
                    for kind, ptag, lit in leak_check.xpath_literals(x, _tag(a) or "*"):
                        if kind == "value" or (kind == "text" and afcore.classify_text(ptag, lit) == "replace"):
                            out.add(lit)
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
                or (_tag(prev) == "label" and a.get("eventType") == "Web Click" and _tag(a) == "input")):
            out[-1] = a
            drops["collapsed"] += 1
            continue
        out.append(a)
    return out, drops


# ------------------------------------------------------------------ strategies

def _anchored(xpath):
    return bool(ANCHOR_RE.search(LIT_RE.sub("''", xpath)))


def parameterize_text(strategy, tag, used, names=None, base=None):
    """Keep, parameterize or drop an XPath strategy by its predicate literals (spec section 12, ruling 1).

    Returns (strategy or None, new step input or None). `names` (literal -> name, in memory only) shares one
    parameter per recorded literal; a new name is `base` (default row_key / link_text), suffixed on a clash.
    """
    if strategy.get("by") != "xpath":
        return strategy, None
    x = strategy.get("value") or ""
    replace, kept = [], False
    for kind, ptag, lit in leak_check.xpath_literals(x, (tag or "*").lower()):
        if kind == "value" or (kind == "text" and afcore.classify_text(ptag, lit) == "replace"):
            if lit not in [r for r, _ in replace]:
                replace.append((lit, ptag))
        elif kind == "attr":
            if afcore.is_dynamic_id(lit) or re.search(r"[@?#&=]", lit):
                return None, None
            kept = True
        else:
            kept = True
    if not replace:
        return strategy, None
    if len(replace) > 1:
        return None, None
    lit, ptag = replace[0]
    name = (names or {}).get(lit) or _unique(base or ("link_text" if ptag == "a" else "row_key"), used)
    new = x.replace("'%s'" % lit, "'${%s}'" % name).replace('"%s"' % lit, '"${%s}"' % name)
    if lit in new or (not kept and not _anchored(new)):  # not replaced in place (unterminated): fail closed
        return None, None
    used.add(name)
    if names is not None:
        names[lit] = name
    return {"by": "xpath", "value": new}, name


def _stable_xpath(x):
    if not x.startswith(("//", ".//", "(//")) or "[" not in x:
        return False
    attrs = [a.lower() for a in ATTR_RE.findall(LIT_RE.sub("''", x))]
    return all(a in STABLE_ATTRS or a.startswith("aria-") for a in attrs)


def _xpath_rank(item):
    i, x = item
    bare = LIT_RE.sub("''", x)
    return (len(ATTR_RE.findall(bare)) != 2, not re.search(r"(?:^|/)form\b", bare), i)


def rank_strategies(action, used, taint=None, stats=None, names=None, base=None):
    """Up to 4 strategies, most stable first, absolute XPath last; and the new step inputs they need."""
    tag, cands = _tag(action), []
    names = {} if names is None else names
    for f in ("id", "name"):
        v = _str(action.get(f))
        if v and not afcore.is_dynamic_id(v) and not re.search(r"[@\s]", v):
            cands.append({"by": f, "value": v})
    xps = []
    for x in [action.get("xPath")] + list(action.get("allPossibleXPaths") or []):
        if isinstance(x, str) and x.strip() and x.strip() not in xps:
            xps.append(x.strip())
    for _, x in sorted(((i, x) for i, x in enumerate(xps) if _stable_xpath(x)), key=_xpath_rank):
        cands.append({"by": "xpath", "value": x})
    css = _str(action.get("cssSelector"))
    if css and "nth-of-type" not in css and not afcore.is_dynamic_id(css) and not CSS_DATA_RE.search(css):
        cands.append({"by": "css", "value": css})
    absx = _str(action.get("absXPath"))
    absx = "/" + absx if absx[:1].isalpha() else absx  # the AE recorder writes "html/body/..."
    out, abs_s = [], None
    for s in cands + ([{"by": "xpath", "value": absx, "abs": True}] if absx.startswith("/") else []):
        is_abs = s.pop("abs", False)
        s2, _ = parameterize_text(s, tag, used, names, base)
        if s2 is None or (taint is not None and taint.hit(s2["value"])):
            if stats is not None:
                stats["dropped"] += 1
            continue
        if is_abs:
            abs_s = s2
        elif s2 not in out:
            out.append(s2)
    final = out[:MAX_STRATEGIES - (abs_s is not None)] + ([abs_s] if abs_s and abs_s not in out else [])
    inputs = []
    for s in final:
        for n in afcore.PARAM_RE.findall(s["value"]):
            if n not in inputs:
                inputs.append(n)
    if stats is not None:
        stats["parameterized"] += sum(1 for s in final if "${" in s["value"])
    return final, inputs


def _split_top(s):
    parts, depth, quote, cur = [], 0, None, ""
    for c in s:
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in "[(":
            depth += 1
        elif c in "])":
            depth -= 1
        elif c == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
            continue
        cur += c
    return [p for p in parts + [cur.strip()] if p]


def _indices(v):
    if isinstance(v, bool):
        return []
    if isinstance(v, int):
        return [v] if v >= 0 else []
    items = v if isinstance(v, list) else str(v or "").split(",")
    out = []
    for t in items:
        try:
            n = int(str(t).strip())
        except ValueError:
            continue
        if n >= 0:
            out.append(n)
    return out


def frames_of(action, taint=None):
    """Frame chain, outermost first: iframeXPath (split on top-level commas) or iframeIndices per level."""
    xs = _split_top(_str(action.get("iframeXPath")))
    idx = _indices(action.get("iframeIndices"))
    frames = []
    for i in range(max(len(xs), len(idx))):
        s = None
        if i < len(xs):
            s, name = parameterize_text({"by": "xpath", "value": xs[i]}, "iframe", set())
            if name or (s is not None and taint is not None and taint.hit(s["value"])):
                s = None
        if s is None and i < len(idx):
            s = {"by": "index", "value": idx[i]}
        if s is not None:
            frames.append(s)
    return frames


def _sig_best(action, taint=None):
    """The best stable strategy for identity: the recorder's primary fields in stability order (they do not vary
    between recordings the way the length of allPossibleXPaths does), then the ranked list. Sanitized as usual."""
    for f in SIG_FIELDS:
        if action.get(f):
            st, _ = rank_strategies({"tagName": action.get("tagName"), f: action.get(f)}, set(), taint)
            if st:
                return st[0]
    st, _ = rank_strategies(action, set(), taint)
    return st[0] if st else {"by": "none", "value": _tag(action)}


def _sig(kind, frames, best):
    return re.sub(r"\$\{[^}]*\}", "${}", json.dumps([kind, frames, best], sort_keys=True))


def signature(action, taint=None):
    """Frame chain + best stable strategy (+ action kind); parameter names blanked; never a value."""
    return _sig(EVENT_MAP.get(action.get("eventType"), "custom"), frames_of(action, taint), _sig_best(action, taint))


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
    base = _snake(_tag(action))
    base = base if base and base[0].isalpha() else "element"
    n = 1
    while "%s_%d" % (base, n) in used:
        n += 1
    used.add("%s_%d" % (base, n))
    return "%s_%d" % (base, n)


def sanitize_url(url, taint=None, _depth=0):
    """Scheme + host + path; dynamic (or recorded) path segments -> {id}; Safe Links unwrapped; '' if unusable.

    When the result still contains a recorded string (a Safe Links or return-url value is a whole URL), path
    segments are replaced by {id} from the end until it does not; if even scheme + host does, ''.
    """
    try:
        p = urllib.parse.urlsplit((url or "").strip())
        host, port = (p.hostname or "").lower(), p.port
    except (ValueError, AttributeError):
        return ""
    if host == SAFELINKS or host.endswith("." + SAFELINKS):
        inner = [v for k, v in urllib.parse.parse_qsl(p.query) if k.lower() == "url"]
        return sanitize_url(inner[0], taint, _depth + 1) if inner and _depth < 3 else ""
    if not p.scheme or not host:
        return ""
    segs = []
    for seg in p.path.split("/"):
        dec = urllib.parse.unquote(seg)
        bad = afcore.is_dynamic_id(seg) or afcore.is_dynamic_id(dec) or "@" in dec or (taint and taint.hit(dec))
        segs.append("{id}" if seg and bad else seg)
    netloc = ("[%s]" % host if ":" in host else host) + (":%d" % port if port else "")
    out = "%s://%s%s" % (p.scheme.lower(), netloc, "/".join(segs))
    for i in range(len(segs) - 1, -1, -1):
        if not (taint and taint.hit(out)):
            return out
        if segs[i] and segs[i] != "{id}":
            segs[i] = "{id}"
            out = "%s://%s%s" % (p.scheme.lower(), netloc, "/".join(segs))
    return "" if taint and taint.hit(out) else out


# ------------------------------------------------------------------ modules

def _describe(action, taint):
    safe = afcore.safe_step_name(action.get("stepName"), action.get("tagName"))
    tag = _tag(action) or "page"
    return "%s (%s)" % (safe, tag) if safe and not (taint and taint.hit(safe)) else "%s element" % tag


def journey_to_module(journey, module_id, source, used, taint=None):
    """One module candidate from one journey -> (module, locators, parameters, drop counts)."""
    actions = journey.get("actions") if isinstance(journey, dict) else None
    actions = actions if isinstance(actions, list) else []
    index = {id(a): i for i, a in enumerate(actions)}
    kept, drops = clean_actions(actions)
    drops.update(parameterized=0, dropped=0, custom=0)
    locators, params, steps, outputs, by_key = {}, [], [], [], {}
    lit_names, row_params = {}, set()  # spec 6.1.5: recorded literal -> one parameter; in memory, never written
    for a in kept:
        kind = EVENT_MAP.get(a.get("eventType"), "custom")
        frames = frames_of(a, taint)
        name = placeholder_name(a, used, taint)  # the locator's short name; new literals become <name>_text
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
                secret = bool(SECRET_RE.search(pname))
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
    items, seen = [], set()
    for p in paths:
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen:
            seen.add(key)
            items.append((os.path.basename(p), load_journey(p)))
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
    if modules:
        modules[0]["steps"].insert(0, {"id": "", "action": "navigate", "value": "${portal_url}", "reqs": []})
    modules, split_notes = _split_long(modules)
    overlap_notes += split_notes
    for m in modules:
        for n, s in enumerate(m["steps"], 1):
            s.pop("_sig", None)
            s["id"] = "%s.S%03d" % (m["id"], n * 10)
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
    questions = []
    if ask_order:
        how = ("as given on the command line" if manifest is None
               else "by journeys.json, then the journeys it does not list")
        questions.append("Journeys were ordered %s (%s); confirm the run order or add them to journeys.json."
                         % (how, ", ".join(m["id"] for m in modules)))
    for a, b, r in near:
        questions.append("%s and %s may record the same journey (%s); which one is current?"
                         % (a, b, _near_reason(a, b, r, stems)))
    oq = [{"id": "Q-%03d" % (i + 1), "text": t, "blocking": i > 0 or not ask_order}
          for i, t in enumerate(questions)]
    doc = {"schema": "af-stepdoc/1",
           "meta": {"project": project, "status": "draft",
                    "sources": [{"kind": "journey", "file": label} for label, _, _, _ in rows]},
           "process": {"name": project, "purpose": "draft from recorded journeys", "trigger": "to confirm",
                       "parameters": plist,
                       "outputs": [{"name": o, "type": "string", "description": "read from the page"}
                                   for o in outputs]},
           "locators": locators, "modules": modules,
           "flow": [m["id"] for m in modules if m["id"] not in called], "open_questions": oq}
    return doc, _notes(project, rows, urls, overlap_notes, near, modules, oq, stems)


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
    L += ["", "## Strategies", "", "| Module | Parameterized | Dropped |", "|---|---|---|"]
    L += ["| %s | %d | %d |" % (mid, d["parameterized"], d["dropped"]) for _, mid, _, d in rows]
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
            return _err("J1", a.out, "existing step document could not be read")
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
        return _err("J0", e.path, e.reason)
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
