"""Synthesize offline HTML fixtures (Layer B) from a validated af-stepdoc/1.

Usage: make_fixtures.py <step-document.json> <project_dir> [--sanitized-dir D]

One page per portal module is written to <project_dir>/src/test/resources/fixtures/<module_id>.html.
The page holds an element satisfying the FIRST parseable strategy of every locator the module uses.
Parseable means: locmatch.parse_simple, or the wider local parser below (css descendant/child chains
of tag, #id, .class, [attr], [attr='v']; xpath step sequences with / and // and the predicates
[@a='v'] [@a] [text()='v'] [contains(@a,'v')] [contains(text(),'v')]; by text). Ancestors are nested
so the chain really matches. Frames become nested <iframe srcdoc>; `index` frames get positional
anonymous iframes. A locator used by `loop over rows:` or `extract_table` gets 3 rows. A `${name}`
placeholder becomes the invented value `sample_<name>` (the value Layer B tests pass).

A locator used ONLY to check absence (decision present:/absent:, wait/assert absent) is rendered with
the `hidden` attribute: it still resolves by presence but is not displayed, so absent waits and
visibility probes behave like the happy path. Note a `present:` decision probe uses Waits.present
(presence, displayed or not), so `hidden` does not make that probe answer false.

A `wait` with `condition: text:<literal>` renders the literal as the element text. The tag of a "*"
element follows the most demanding action (set_value > select_option > click > the rest).

A captured page <sanitized-dir>/<module_id>.html is copied byte-for-byte instead (never parsed or
printed; no UNSYNTH warnings for such modules). Everything else is invented: only strategy literals
(ids, names, classes, owner-literal texts) and `sample_*` text are emitted, nothing from descriptions
or recorded data.

Default sanitized dir: <workspace root>/01-Resources/sanitized, where the workspace root is the
folder that holds 01-Resources and 02-Design, derived from the step document path
<root>/02-Design/step-document.json as dirname(dirname(step-document.json)). --sanitized-dir
overrides it.

Exit codes: 0 written clean, 1 step document invalid or unsafe module id (nothing written),
2 written with warnings (UNSYNTH: a locator with no parseable strategy).
"""
import argparse
import html
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
import locmatch  # noqa: E402
import validate_contract  # noqa: E402

ROWS = 3
FIXTURE_SUBDIR = os.path.join("src", "test", "resources", "fixtures")
_MODULE_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_VOID = frozenset(("input", "br", "img", "hr"))
_ACTION_RANK = {"set_value": 5, "keypress": 5, "select_option": 4, "click": 3}
_RANK_TAG = {5: "input", 4: "select", 3: "button"}
_NEED = {"td": "tr", "th": "tr", "tr": "tbody", "tbody": "table", "thead": "table", "tfoot": "table",
         "li": "ul", "option": "select"}
_TABLE_GROUP = ("tbody", "thead", "tfoot", "table")
_CONTAINERS = frozenset(("table", "tbody", "thead", "tfoot", "tr", "ul", "ol", "select"))

_LIT = r"(?:'[^']*'|\"[^\"]*\")"
_PRED = r"\[(?:[^\]'\"]|'[^']*'|\"[^\"]*\")*\]"
_PRED_RE = re.compile(r"\[((?:[^\]'\"]|'[^']*'|\"[^\"]*\")*)\]")
_PART_RES = (
    (re.compile(r"@([\w-]+)\s*=\s*(%s)" % _LIT), "attr"),
    (re.compile(r"contains\(\s*@([\w-]+)\s*,\s*(%s)\s*\)" % _LIT), "attr"),
    (re.compile(r"text\(\)\s*=\s*(%s)" % _LIT), "text"),
    (re.compile(r"contains\(\s*text\(\)\s*,\s*(%s)\s*\)" % _LIT), "text"),
    (re.compile(r"@([\w-]+)"), "exists"),
)
_AND_RE = re.compile(r"\s+and\s+")
_XSTEP_RE = re.compile(r"(//|/)([A-Za-z*][\w-]*)((?:%s)*)" % _PRED)
_COMPOUND_RE = re.compile(r"(?P<tag>[A-Za-z][\w-]*|\*)?(?P<rest>(?:#[\w-]+|\.[\w-]+|"
                          r"\[[\w-]+(?:=(?:'[^']*'|\"[^\"]*\"|[\w-]+))?\])*)")
_ITEM_RE = re.compile(r"#([\w-]+)|\.([\w-]+)|\[([\w-]+)(?:=('[^']*'|\"[^\"]*\"|[\w-]+))?\]")


def _fill(value):
    return afcore.PARAM_RE.sub(lambda m: "sample_" + m.group(1), value)


def _unq(lit):
    return lit[1:-1] if lit[:1] in "'\"" else lit


def _walk_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _walk_strings(v)


def _add_class(attrs, cls):
    attrs["class"] = (attrs["class"] + " " + cls) if attrs.get("class") else cls


def _xpath_chain(val):
    pos, out = 0, []
    while pos < len(val):
        m = _XSTEP_RE.match(val, pos)
        if not m:
            return None
        step = {"tag": m.group(2), "attrs": {}, "text": None}
        for pm in _PRED_RE.finditer(m.group(3)):
            body, p = pm.group(1).strip(), 0
            while True:
                for rx, kind in _PART_RES:
                    pm2 = rx.match(body, p)
                    if pm2:
                        break
                else:
                    return None
                if kind == "attr":
                    k, v = pm2.group(1), _unq(pm2.group(2))
                    if k == "class":
                        _add_class(step["attrs"], v)
                    else:
                        step["attrs"][k] = v
                elif kind == "text":
                    step["text"] = _unq(pm2.group(1))
                else:
                    step["attrs"].setdefault(pm2.group(1), "")
                p = pm2.end()
                if p >= len(body):
                    break
                am = _AND_RE.match(body, p)
                if not am:
                    return None
                p = am.end()
        out.append(step)
        pos = m.end()
    return out or None


def _css_tokens(val):
    toks, cur, depth, quote = [], "", 0, None
    for ch in val.strip():
        if quote:
            cur += ch
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
            cur += ch
        elif ch == "[":
            depth += 1
            cur += ch
        elif ch == "]":
            depth -= 1
            cur += ch
        elif depth == 0 and (ch.isspace() or ch == ">"):
            if cur:
                toks.append(cur)
                cur = ""
        elif depth == 0 and ch in "+~,:":
            return None
        else:
            cur += ch
    if quote or depth:
        return None
    if cur:
        toks.append(cur)
    return toks


def _css_chain(val):
    toks = _css_tokens(val)
    if not toks:
        return None
    out = []
    for t in toks:
        m = _COMPOUND_RE.fullmatch(t)
        if not m:
            return None
        step = {"tag": m.group("tag") or "*", "attrs": {}, "text": None}
        for im in _ITEM_RE.finditer(m.group("rest")):
            if im.group(1):
                step["attrs"]["id"] = im.group(1)
            elif im.group(2):
                _add_class(step["attrs"], im.group(2))
            else:
                v = _unq(im.group(4)) if im.group(4) is not None else ""
                if im.group(3) == "class" and v:
                    _add_class(step["attrs"], v)
                else:
                    step["attrs"][im.group(3)] = v
        out.append(step)
    return out


def _local_chain(strategy):
    """Chain of {tag, attrs, text} steps (ancestor first) for one strategy, or None."""
    by, val = strategy.get("by"), strategy.get("value")
    if not isinstance(val, str) or not val.strip():
        return None
    val = _fill(val)
    if by in ("id", "name"):
        return [{"tag": "*", "attrs": {by: val}, "text": None}]
    if by == "text":
        return [{"tag": "*", "attrs": {}, "text": val}]
    if by == "css":
        return _css_chain(val)
    if by == "xpath":
        return _xpath_chain(val.strip())
    return None


def _parse_strategy(strategy):
    """locmatch's narrow parse first (shared semantics), then the wider local parser."""
    s = dict(strategy)
    if isinstance(s.get("value"), str):
        s["value"] = _fill(s["value"])
    p = locmatch.parse_simple(s)
    if p:
        chain = []
        if p["scope"]:
            chain.append({"tag": p["scope"]["tag"], "attrs": dict(p["scope"]["attrs"]), "text": None})
        chain.append({"tag": p["tag"], "attrs": dict(p["attrs"]), "text": None})
        return chain
    return _local_chain(s)


def _first_chain(loc):
    for st in loc.get("strategies") or []:
        if isinstance(st, dict):
            c = _parse_strategy(st)
            if c:
                return c
    return None


def _step_refs(step, locators):
    """[(locator_id, negative)] for one step. Negative = only checks absence (decision
    present:/absent:, wait/assert absent); everything else needs the element visible."""
    action, refs = step.get("action"), []
    for s in _walk_strings(step):
        for c in [s] + ([s.split(":", 1)[1]] if ":" in s else []):
            if c in locators:
                neg = ((action == "decision" and s.split(":", 1)[0] in ("present", "absent"))
                       or (action in ("wait", "assert") and step.get("condition") == "absent"
                           and s == step.get("locator")))
                refs.append((c, bool(neg)))
    return refs


def _module_usage(module, locators):
    """(ordered ids, row ids, best action per id, negative-only ids, explicit text per id)."""
    used, rows, best, pos, texts = [], set(), {}, set(), {}
    for st in module.get("steps") or []:
        if not isinstance(st, dict):
            continue
        act = st.get("action")
        for lid, neg in _step_refs(st, locators):
            if lid not in used:
                used.append(lid)
            if not neg:
                pos.add(lid)
            if _ACTION_RANK.get(act, 1) > _ACTION_RANK.get(best.get(lid), 0):
                best[lid] = act
            if act == "extract_table" and st.get("locator") == lid:
                rows.add(lid)
            if act == "loop" and st.get("over") == "rows:" + lid:
                rows.add(lid)
        cond = st.get("condition")
        if act == "wait" and isinstance(cond, str) and cond.startswith("text:") \
                and st.get("locator") in locators:
            texts.setdefault(st["locator"], cond[5:])
    return used, rows, best, {l for l in used if l not in pos}, texts


class _Node:
    def __init__(self, tag, attrs):
        self.tag, self.attrs = tag, attrs
        self.kids, self.count, self.visible = [], 1, False
        self.text, self.default_text = None, None


class _Frame:
    def __init__(self, attrs=None):
        self.attrs = attrs or {}
        self.frames = []
        self.roots = []

    def add(self, chain, count, visible, text, default_text):
        level, node = self.roots, None
        for st in chain:
            attrs = dict(st["attrs"])
            for n in level:
                if n.tag == st["tag"] and n.attrs == attrs:
                    node = n
                    break
            else:
                node = _Node(st["tag"], attrs)
                level.append(node)
            if visible:
                node.visible = True
            if st.get("text") and not node.text:
                node.text = st["text"]
            level = node.kids
        node.count = max(node.count, count)
        if text and not node.text:
            node.text = text
        node.default_text = node.default_text or default_text


def _frame_for(node, fr):
    """Child frame designated by the first usable strategy of one frame entry, or None."""
    for st in fr if isinstance(fr, list) else [fr]:
        if not isinstance(st, dict):
            continue
        if st.get("by") == "index":
            try:
                n = int(st.get("value"))
            except (TypeError, ValueError):
                continue
            if n < 0 or n > 50:
                continue
            while len(node.frames) <= n:
                node.frames.append(_Frame())
            return node.frames[n]
        c = _parse_strategy(st)
        if c and len(c) == 1 and c[0]["tag"] in ("*", "iframe") and not c[0]["text"] and c[0]["attrs"]:
            for ch in node.frames:
                if ch.attrs == c[0]["attrs"]:
                    return ch
            ch = _Frame(dict(c[0]["attrs"]))
            node.frames.append(ch)
            return ch
    return None


def _has_index(loc):
    return any(isinstance(f, dict) and f.get("by") == "index" for f in loc.get("frames") or [])


def _attr_html(attrs):
    return "".join(' %s="%s"' % (k, html.escape(str(v), quote=True)) for k, v in attrs.items())


def _wrappers(tag, parent, anc):
    """Ancestors (outermost first) a table/list/select child needs to be valid HTML."""
    out, cur = [], tag
    while cur in _NEED:
        need = _NEED[cur]
        if parent == need or (cur == "tr" and parent in _TABLE_GROUP) or (need == "table" and "table" in anc):
            break
        out.insert(0, need)
        cur = need
    return out


def _node_html(n, parent, anc):
    attrs = dict(n.attrs)
    if not n.visible:
        attrs["hidden"] = ""
    text = n.text if n.text else (None if (n.kids or n.tag in _CONTAINERS) else n.default_text)
    if n.tag == "button" and "type" not in attrs:
        attrs["type"] = "button"
    if n.tag == "input":
        if "value" not in attrs and (n.text or n.default_text):
            attrs["value"] = n.text or n.default_text
        one = "<input%s>" % _attr_html(attrs)
    elif n.tag in _VOID:
        one = "<%s%s>" % (n.tag, _attr_html(attrs))
    else:
        inner = html.escape(text or "")
        inner += "".join(_node_html(k, n.tag, anc | {n.tag}) for k in n.kids)
        if n.tag == "select" and not n.kids:
            inner = "<option>%s</option>" % html.escape(n.text or n.default_text or "")
        if n.tag == "tr" and not n.kids:
            inner = "<td>%s</td>" % html.escape(n.text or n.default_text or "")
        one = "<%s%s>%s</%s>" % (n.tag, _attr_html(attrs), inner, n.tag)
    wrap = _wrappers(n.tag, parent, anc)
    per_copy = []
    if n.tag in ("td", "th") and wrap and wrap[-1] == "tr":
        per_copy, wrap = ["tr"], wrap[:-1]
    body = ""
    for _ in range(n.count):
        c = one
        for w in per_copy:
            c = "<%s>%s</%s>" % (w, c, w)
        body += c
    for w in reversed(wrap):
        body = "<%s>%s</%s>" % (w, body, w)
    return body + "\n"


def _render(frame):
    out = [_node_html(n, None, frozenset()) for n in frame.roots]
    for ch in frame.frames:
        out.append('<iframe%s srcdoc="%s"></iframe>\n' % (_attr_html(ch.attrs),
                                                          html.escape(_page(ch), quote=True)))
    return "".join(out)


def _page(frame):
    return ('<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>Synthetic fixture</title>'
            '</head>\n<body>\n%s</body></html>\n' % _render(frame))


def synthesize(stepdoc, skip_unsynth=()):
    """({module_id: html}, [Finding UNSYNTH warn]) for every portal module of the step document.

    `skip_unsynth`: module ids whose captured page is used, so no UNSYNTH warnings for them.
    """
    locators = stepdoc.get("locators") or {}
    pages, findings = {}, []
    for mod in stepdoc.get("modules") or []:
        if not isinstance(mod, dict) or mod.get("role") != "portal":
            continue
        mid = mod.get("id")
        used, rows, best, negative, texts = _module_usage(mod, locators)
        used = sorted(used, key=lambda l: not (isinstance(locators[l], dict) and _has_index(locators[l])))
        root = _Frame()
        for lid in used:
            loc = locators[lid]
            chain = _first_chain(loc) if isinstance(loc, dict) else None
            node = root
            if chain:
                for fr in loc.get("frames") or []:
                    node = _frame_for(node, fr)
                    if node is None:
                        break
            if not chain or node is None:
                if mid not in skip_unsynth:
                    findings.append(afcore.Finding(
                        "UNSYNTH", "warn", "%s:%s" % (mid, lid),
                        "no parseable %s for %s; no fixture element synthesized"
                        % ("strategy" if not chain else "frame", lid)))
                continue
            chain = [dict(s, attrs=dict(s["attrs"])) for s in chain]
            for i, st in enumerate(chain):
                if st["tag"] == "*":
                    st["tag"] = ("div" if i < len(chain) - 1
                                 else _RANK_TAG.get(_ACTION_RANK.get(best.get(lid), 0), "span"))
            node.add(chain, ROWS if lid in rows else 1, lid not in negative, texts.get(lid),
                     "sample_" + (lid[4:] if lid.startswith("LOC_") else lid))
        pages[mid] = _page(root)
    return pages, findings


def write_fixtures(project_dir, fixtures, sanitized_dir=None):
    """Write fixtures/<module_id>.html under project_dir; a captured page wins. Returns paths."""
    dest = os.path.join(project_dir, FIXTURE_SUBDIR)
    for mid in fixtures:
        if not _MODULE_ID_RE.fullmatch(mid or ""):
            raise ValueError("unsafe module id: %r" % (mid,))
    os.makedirs(dest, exist_ok=True)
    written = []
    for mid, page in fixtures.items():
        target = os.path.join(dest, mid + ".html")
        captured = os.path.join(sanitized_dir, mid + ".html") if sanitized_dir else None
        if captured and os.path.isfile(captured):
            shutil.copyfile(captured, target)
        else:
            with open(target, "w", encoding="utf-8", newline="") as f:
                f.write(page)
        written.append(target)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(prog="make_fixtures.py")
    ap.add_argument("stepdoc")
    ap.add_argument("project_dir")
    ap.add_argument("--sanitized-dir", default=None)
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    name = os.path.basename(args.stepdoc)
    try:
        doc = afcore.load_json(args.stepdoc)
    except (OSError, ValueError) as e:
        return afcore.report([validate_contract._f("SCH2", name, "cannot parse %s (%s)" % (name, type(e).__name__))])
    if not isinstance(doc, dict) or doc.get("schema") != "af-stepdoc/1":
        return afcore.report([validate_contract._f("SCH1", name, "not an af-stepdoc/1 document")])
    findings = [afcore.Finding(f.code, f.severity, "%s:%s" % (name, f.path), f.message)
                for f in validate_contract.validate_stepdoc(doc)]
    if any(f.severity == "error" for f in findings):
        return afcore.report(findings)
    san = args.sanitized_dir
    if san is None:
        root = os.path.dirname(os.path.dirname(os.path.abspath(args.stepdoc)))
        san = os.path.join(root, "01-Resources", "sanitized")
    captured = {m["id"] for m in doc.get("modules") or []
                if isinstance(m, dict) and isinstance(m.get("id"), str)
                and os.path.isfile(os.path.join(san, m["id"] + ".html"))}
    pages, unsynth = synthesize(doc, skip_unsynth=captured)
    findings.extend(unsynth)
    try:
        written = write_fixtures(args.project_dir, pages, san)
    except ValueError as e:
        findings.append(afcore.Finding("FIX1", "error", name, str(e)))
        return afcore.report(findings)
    code = afcore.report(findings)
    for p in written:
        print("wrote %s" % p)
    return code


if __name__ == "__main__":
    sys.exit(main())
