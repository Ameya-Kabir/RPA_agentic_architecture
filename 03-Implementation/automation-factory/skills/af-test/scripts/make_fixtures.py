"""Synthesize offline HTML fixtures (Layer B) from a validated af-stepdoc/1.

Usage: make_fixtures.py <step-document.json> <project_dir> [--sanitized-dir D]

One page per portal module is written to <project_dir>/src/test/resources/fixtures/<module_id>.html.
The page holds an element satisfying the FIRST parseable strategy (locmatch.parse_simple) of every
locator the module uses. Frames become nested <iframe srcdoc>; `index` frames get positional
anonymous iframes. A locator used by `loop over rows:` or `extract_table` gets 3 rows. A
`${name}` placeholder becomes the invented value `sample_<name>` (the value Layer B tests pass).
A captured page <sanitized-dir>/<module_id>.html is copied byte-for-byte instead (never parsed
or printed). Everything else is invented: only strategy literals (ids, names, classes) and
`sample_*` text are emitted, nothing from descriptions or recorded data.

Default sanitized dir: <workspace root>/01-Resources/sanitized, where the workspace root is the
folder that holds 01-Resources and 02-Design, derived from the step document path
<root>/02-Design/step-document.json as dirname(dirname(step-document.json)). --sanitized-dir
overrides it.

Exit codes: 0 written clean, 1 step document invalid (nothing written),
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
_ACTION_TAG = {"set_value": "input", "keypress": "input", "select_option": "select", "click": "button"}
_CHAIN = {"tr": ["table", "tbody"], "td": ["table", "tbody"], "th": ["table", "tbody"],
          "tbody": ["table"], "thead": ["table"], "li": ["ul"], "option": ["select"]}


def _fill(value):
    return afcore.PARAM_RE.sub(lambda m: "sample_" + m.group(1), value)


def _walk_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _walk_strings(v)


def _used_locators(module, locators):
    """(ordered locator ids, ids needing rows, first action per locator)."""
    used, rows, action = [], set(), {}
    for st in module.get("steps") or []:
        if not isinstance(st, dict):
            continue
        for s in _walk_strings(st):
            cands = [s] + ([s.split(":", 1)[1]] if ":" in s else [])
            for c in cands:
                if c in locators:
                    if c not in used:
                        used.append(c)
                    action.setdefault(c, st.get("action"))
                    if st.get("action") == "extract_table" and st.get("locator") == c:
                        rows.add(c)
                    if st.get("action") == "loop" and s == "rows:" + c:
                        rows.add(c)
    return used, rows, action


def _parse_strategy(strategy):
    s = dict(strategy)
    if isinstance(s.get("value"), str):
        s["value"] = _fill(s["value"])
    return locmatch.parse_simple(s)


def _first_parsed(loc):
    for st in loc.get("strategies") or []:
        if isinstance(st, dict):
            p = _parse_strategy(st)
            if p:
                return p
    return None


class _Frame:
    def __init__(self, attrs=None):
        self.attrs = attrs or {}
        self.frames = []
        self.items = []          # ("scope", key, scope_dict, [elements]) or ("el", element)
        self.scopes = {}

    def add(self, element):
        sc = element["scope"]
        if sc is None:
            self.items.append(("el", element))
            return
        key = (sc["tag"], tuple(sorted(sc["attrs"].items())))
        if key not in self.scopes:
            self.scopes[key] = (sc, [])
            self.items.append(("scope", key))
        self.scopes[key][1].append(element)


def _frame_for(node, fr):
    """Child frame designated by the first parseable strategy of one frame entry, or None."""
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
        p = _parse_strategy(st)
        if p and p["tag"] in ("*", "iframe"):
            for ch in node.frames:
                if locmatch.matches("iframe", ch.attrs, p) and ch.attrs:
                    return ch
            ch = _Frame(dict(p["attrs"]))
            node.frames.append(ch)
            return ch
    return None


def _has_index(loc):
    return any(isinstance(f, dict) and f.get("by") == "index" for f in loc.get("frames") or [])


def _attr_html(attrs):
    return "".join(' %s="%s"' % (k, html.escape(str(v), quote=True)) for k, v in attrs.items())


def _element_html(el):
    tag, attrs, text = el["tag"], dict(el["attrs"]), el["text"]
    if tag == "button" and "type" not in attrs:
        attrs["type"] = "button"
    if tag == "input" and "value" not in attrs:
        attrs["value"] = text
    if tag in _VOID:
        one = "<%s%s>" % (tag, _attr_html(attrs))
    elif tag == "select":
        one = "<select%s><option>%s</option></select>" % (_attr_html(attrs), html.escape(text))
    else:
        one = "<%s%s>%s</%s>" % (tag, _attr_html(attrs), html.escape(text), tag)
    if tag in ("td", "th"):
        body = "".join("<tr>%s</tr>" % one for _ in range(el["count"]))
    else:
        body = one * el["count"]
    chain = list(_CHAIN.get(tag, []))
    sc = el["scope"]
    if sc and sc["tag"] in chain:
        chain = chain[chain.index(sc["tag"]) + 1:]
    for c in reversed(chain):
        body = "<%s>%s</%s>" % (c, body, c)
    return body + "\n"


def _render(node):
    out = []
    for item in node.items:
        if item[0] == "el":
            out.append(_element_html(item[1]))
        else:
            sc, els = node.scopes[item[1]]
            tag = "div" if sc["tag"] == "*" else sc["tag"]
            out.append("<%s%s>\n%s</%s>\n" % (tag, _attr_html(sc["attrs"]),
                                             "".join(_element_html(e) for e in els), tag))
    for ch in node.frames:
        inner = _page(ch)
        out.append('<iframe%s srcdoc="%s"></iframe>\n' % (_attr_html(ch.attrs),
                                                          html.escape(inner, quote=True)))
    return "".join(out)


def _page(node):
    return ('<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>Synthetic fixture</title>'
            '</head>\n<body>\n%s</body></html>\n' % _render(node))


def synthesize(stepdoc):
    """({module_id: html}, [Finding UNSYNTH warn]) for every portal module of the step document."""
    locators = stepdoc.get("locators") or {}
    pages, findings = {}, []
    for mod in stepdoc.get("modules") or []:
        if not isinstance(mod, dict) or mod.get("role") != "portal":
            continue
        mid = mod.get("id")
        used, rows, action = _used_locators(mod, locators)
        used = sorted(used, key=lambda l: not _has_index(locators[l]) if isinstance(locators[l], dict)
                      else True)  # index frames claim their positions first (stable sort)
        root = _Frame()
        for lid in used:
            loc = locators[lid]
            parsed = _first_parsed(loc) if isinstance(loc, dict) else None
            node = root
            if parsed:
                for fr in loc.get("frames") or []:
                    node = _frame_for(node, fr)
                    if node is None:
                        break
            if not parsed or node is None:
                findings.append(afcore.Finding(
                    "UNSYNTH", "warn", "%s:%s" % (mid, lid),
                    "no parseable strategy%s for %s; no fixture element synthesized"
                    % ("/frame" if parsed else "", lid)))
                continue
            tag = parsed["tag"]
            if tag == "*":
                tag = _ACTION_TAG.get(action.get(lid), "span")
            node.add({"scope": parsed["scope"], "tag": tag, "attrs": parsed["attrs"],
                      "count": ROWS if lid in rows else 1,
                      "text": "sample_" + (lid[4:] if lid.startswith("LOC_") else lid)})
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
    pages, unsynth = synthesize(doc)
    findings.extend(unsynth)
    san = args.sanitized_dir
    if san is None:
        root = os.path.dirname(os.path.dirname(os.path.abspath(args.stepdoc)))
        san = os.path.join(root, "01-Resources", "sanitized")
    code = afcore.report(findings)
    for p in write_fixtures(args.project_dir, pages, san):
        print("wrote %s" % p)
    return code


if __name__ == "__main__":
    sys.exit(main())
