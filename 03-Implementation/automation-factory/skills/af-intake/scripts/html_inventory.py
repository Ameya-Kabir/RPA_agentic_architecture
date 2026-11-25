#!/usr/bin/env python
"""Inventory of the interactive elements of a SANITIZED page, with proposed locators; and a check of a Step
Document's locators against the page. Stdlib only.

Usage: python -I -B html_inventory.py <page.html> [--stepdoc <step-document.json> --module <MOD_id>] [--allow-raw]

- inventory(html): input, button, a, select, textarea, iframe, frame, table and [role=button] elements with their
  (sanitized) attributes and up to 4 suggested strategies. Suggestions follow the locator rules (locator_rules:
  allowlist, css_ok; afcore.attr_literal_kind on every literal): no recorded data is ever proposed, a test-hook
  data-* attribute becomes a CSS strategy, link text is always the parameter ${link_text}, frames also get their
  index. href/src values are cleared by the sanitizer, so no strategy uses them.
- check_locators(stepdoc, html, module_id): HL1 warn when none of a locator's checkable strategies matches an
  element (a ${param} value matches any element that has the attribute); HL2 info for a strategy locmatch cannot
  parse; HL0 error for an unknown module or an undefined locator. Frames are not followed: the page given is the
  only document checked, so check each frame's own captured (sanitized) document separately.
Both always work on sanitize_html(html), so even a raw page yields only sanitized attributes.
The CLI refuses a page that is not under a `sanitized/` folder unless --allow-raw is given, and then prints counts
only. Exit codes: afcore.report (0 clean, 1 error, 2 warnings only); 1 when refused or unreadable.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from locator_rules import DATA_CHARS_RE, MAX_STRATEGIES, STABLE_ATTRS, css_ok  # noqa: E402
from sanitize_html import TEXT_MARK, SanitizeError, parity_hit, parity_taint, sanitize_html  # noqa: E402,F401
import afcore  # noqa: E402  (on sys.path via locator_rules)
import leak_check  # noqa: E402
import locmatch  # noqa: E402
from afcore import Finding  # noqa: E402

INTERACTIVE = frozenset(("input", "button", "a", "select", "textarea", "iframe", "frame", "table"))
FRAME_TAGS = frozenset(("iframe", "frame"))
LABEL_ATTRS = ("placeholder", "title", "aria-label")  # first one present gives an XPath strategy
TYPE_TAGS = frozenset(("input", "button"))
LINK_STRATEGY = {"by": "xpath", "value": "//a[text()='${link_text}']"}
CSS_IDENT_RE = re.compile(r"-?[_A-Za-z][\w-]*")
UNSAFE_RE = re.compile(r"[@\s'\"]")


def _role_button(attrs):
    return "button" in (attrs.get("role") or "").split()


class _Page(leak_check.PageParser):
    """Every element with its attributes (first occurrence), ancestors and direct text."""

    def __init__(self):
        super().__init__()
        self.nodes, self.open = [], []  # open: node per entry of self.stack

    def handle_starttag(self, tag, attrs):
        depth = len(self.stack)
        super().handle_starttag(tag, attrs)
        node = self._node(tag, attrs)
        if len(self.stack) > depth:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        super().handle_startendtag(tag, attrs)
        self._node(tag, attrs)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        del self.open[len(self.stack):]

    def handle_data(self, data):
        super().handle_data(data)
        if self.open and self.open[-1]["tag"] == self.current_tag():
            self.open[-1]["text"].append(data)

    def _node(self, tag, attrs):
        a = {}
        for k, v in attrs:
            a.setdefault(k, "" if v is None else v)
        node = {"tag": tag, "attrs": a, "text": [], "ancestors": [(n["tag"], n["attrs"]) for n in self.open]}
        self.nodes.append(node)
        return node


def _parse(html):
    p = _Page()
    p.feed(html)
    p.close()
    return p.nodes


# ------------------------------------------------------------------ suggestions

def _literal_ok(attr, lit, tag):
    """A literal may stay in a proposed XPath: a whole ${param}, kept text, or a kept allowlisted attribute."""
    if afcore.PARAM_RE.fullmatch(lit):
        return True
    if attr is None:
        return afcore.classify_text(tag, lit) == "keep" and lit != TEXT_MARK
    allowed = (attr in STABLE_ATTRS or attr.startswith("aria-")) and attr != "value"
    return allowed and afcore.attr_literal_kind(attr, lit, tag) == "keep" and not DATA_CHARS_RE.search(lit)


def strategy_ok(strategy, tag, taint=None):
    """True when a proposed strategy carries no recorded data (the converters' rules, checked again here).

    `taint` is sanitize_html.parity_taint of the input page; parity_hit also catches encoded and canonical forms.
    """
    by, v = strategy.get("by"), strategy.get("value")
    if by == "index":
        return tag in FRAME_TAGS and isinstance(v, int) and v >= 0
    if not isinstance(v, str) or not v or (taint is not None and parity_hit(taint, v, quote=True)):
        return False
    if by in ("id", "name"):
        return (afcore.attr_literal_kind(by, v, tag) == "keep" and not UNSAFE_RE.search(v)
                and not DATA_CHARS_RE.search(v))
    if by == "css":
        return css_ok(v, tag)
    if by == "xpath":
        lits = list(leak_check.xpath_attr_literals(v, tag))
        return v.count("'") == 2 * len(lits) and all(_literal_ok(a, lit, t) for a, t, lit in lits)
    return False


def _xp(tag, attr, value):
    if not value or "'" in value or '"' in value:
        return None
    if attr is None:
        return {"by": "xpath", "value": "//%s[text()='%s']" % (tag, value)}
    return {"by": "xpath", "value": "//%s[@%s='%s']" % (tag, attr, value)}


def suggest(tag, attrs, text="", frame_index=None, taint=None):
    """Up to 4 strategies, most specific first; a frame's index always last."""
    cands = [{"by": f, "value": attrs[f]} for f in ("id", "name") if attrs.get(f)]
    hook = next((a for a in sorted(afcore.TEST_HOOK_ATTRS) if attrs.get(a)), None)
    if hook and "'" not in attrs[hook]:
        cands.append({"by": "css", "value": "%s[%s='%s']" % (tag, hook, attrs[hook])})
    cands.append(next((_xp(tag, a, attrs[a]) for a in LABEL_ATTRS if attrs.get(a)), None))
    button_like = tag == "button" or _role_button(attrs)
    if _role_button(attrs):
        cands.append(_xp(tag, "role", attrs["role"]))
    if button_like and text:
        cands.append(_xp(tag, None, text))
    if tag == "a":
        cands.append(dict(LINK_STRATEGY))
    cls = next((t for t in (attrs.get("class") or "").split() if CSS_IDENT_RE.fullmatch(t)), None)
    if cls:
        cands.append({"by": "css", "value": "%s.%s" % (tag, cls)})
    if tag in TYPE_TAGS:
        cands.append(_xp(tag, "type", attrs.get("type")))
    out = []
    for s in cands:
        if s and s not in out and strategy_ok(s, tag, taint):
            out.append(s)
    out = out[:MAX_STRATEGIES - (frame_index is not None)]
    if frame_index is not None:
        out.append({"by": "index", "value": frame_index})
    return out


def inventory(html):
    """[{"tag", "attrs", "suggested"}] for the interactive elements of sanitize_html(html), in document order."""
    clean, _ = sanitize_html(html)
    taint = parity_taint(html)
    out, frames = [], 0
    for n in _parse(clean):
        tag, attrs = n["tag"], n["attrs"]
        if tag not in INTERACTIVE and not _role_button(attrs):
            continue
        idx = None
        if tag in FRAME_TAGS:
            idx, frames = frames, frames + 1
        text = " ".join("".join(n["text"]).split())
        out.append({"tag": tag, "attrs": dict(attrs), "suggested": suggest(tag, attrs, text, idx, taint)})
    return out


# ------------------------------------------------------------------ checks

def _matches(tag, attrs, parsed):
    """locmatch.matches, where a value holding ${param} only requires the attribute to be present."""
    fixed = {k: v for k, v in parsed["attrs"].items() if "${" not in v}
    if any(k not in attrs for k, v in parsed["attrs"].items() if "${" in v):
        return False
    return locmatch.matches(tag, attrs, {"tag": parsed["tag"], "attrs": fixed})


def _found(nodes, parsed):
    scope = parsed.get("scope")
    for n in nodes:
        if _matches(n["tag"], n["attrs"], parsed) and (
                scope is None or any(_matches(t, a, scope) for t, a in n["ancestors"])):
            return True
    return False


def _module_locators(module):
    refs = []
    for s in module.get("steps") or []:
        if not isinstance(s, dict):
            continue
        found = [s["locator"]] if isinstance(s.get("locator"), str) and s["locator"] else []
        for field in ("condition", "over"):
            if isinstance(s.get(field), str):
                found += afcore.ID_RE["LOC"].findall(s[field])
        for r in found:
            if r not in refs:
                refs.append(r)
    return refs


def check_locators(stepdoc, html, module_id):
    """Findings for the locators the steps of `module_id` use, matched against sanitize_html(html)."""
    doc = stepdoc if isinstance(stepdoc, dict) else {}
    mods = [m for m in (doc.get("modules") or []) if isinstance(m, dict) and m.get("id") == module_id]
    if not mods:
        return [Finding("HL0", "error", str(module_id), "module not found in step document")]
    locators = doc.get("locators") if isinstance(doc.get("locators"), dict) else {}
    nodes = _parse(sanitize_html(html)[0])
    out = []
    for lid in _module_locators(mods[0]):
        path = "locators.%s" % lid
        loc = locators.get(lid)
        if not isinstance(loc, dict):
            out.append(Finding("HL0", "error", path, "locator is not defined"))
            continue
        strategies = loc.get("strategies") if isinstance(loc.get("strategies"), list) else []
        checked = matched = False
        for i, s in enumerate(strategies):
            parsed = locmatch.parse_simple(s) if isinstance(s, dict) else None
            if parsed is None:
                out.append(Finding("HL2", "info", "%s.strategies[%d]" % (path, i),
                                   "strategy cannot be checked against the page (not a simple id/name/css/xpath)"))
                continue
            checked = True
            matched = matched or _found(nodes, parsed)
        if checked and not matched:
            out.append(Finding("HL1", "warn", path, "no strategy matches an element of the page"))
    return out


# ------------------------------------------------------------------ CLI

def _under_sanitized(path):
    """Under a sanitized/ folder and not under (or holding) any raw/ folder."""
    parts = os.path.normcase(os.path.dirname(os.path.abspath(path))).replace("\\", "/").split("/")
    return "sanitized" in parts and "raw" not in parts


def _exit_code(findings):
    sev = {f.severity for f in findings}
    return 1 if "error" in sev else 2 if "warn" in sev else 0


def main(argv):
    ap = argparse.ArgumentParser(
        prog="html_inventory.py",
        description="Inventory and locator check of a sanitized page. Frames are not followed: check each "
                    "frame's own captured (sanitized) document with its own run.")
    ap.add_argument("html")
    ap.add_argument("--stepdoc")
    ap.add_argument("--module")
    ap.add_argument("--allow-raw", action="store_true", help="read a page outside sanitized/ (counts only)")
    args = ap.parse_args(argv[1:])
    name = os.path.basename(args.html)
    raw = not _under_sanitized(args.html)
    if raw and not args.allow_raw:
        print("refused: %s is not under a sanitized/ folder; run sanitize_html.py first "
              "(or --allow-raw for counts only)" % name)
        return 1
    if bool(args.stepdoc) != bool(args.module):
        print("--stepdoc and --module go together")
        return 1
    try:
        with open(args.html, "r", encoding="utf-8-sig", errors="replace") as f:
            page = f.read()
    except OSError:
        print("input could not be read: %s" % name)
        return 1
    doc = None
    if args.stepdoc:
        try:
            doc = afcore.load_json(args.stepdoc)
        except (OSError, ValueError):
            print("step document could not be read: %s" % os.path.basename(args.stepdoc))
            return 1
    try:
        findings = check_locators(doc, page, args.module) if doc is not None else []
        inv = inventory(page)
    except SanitizeError as e:
        print("refused: %s: sanitized page failed self-check (%d values); nothing printed" % (name, e.count))
        return 1
    if raw:
        tags = collections.Counter(e["tag"] for e in inv)
        print("elements=%d %s" % (len(inv), " ".join("%s=%d" % kv for kv in sorted(tags.items()))))
        if doc is not None:
            codes = collections.Counter(f.code for f in findings)
            print(" ".join("%s=%d" % (c, codes.get(c, 0)) for c in ("HL0", "HL1", "HL2")))
        return _exit_code(findings)
    if doc is not None:
        return afcore.report(findings)
    print(json.dumps(inv, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
