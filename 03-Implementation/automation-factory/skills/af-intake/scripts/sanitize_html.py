#!/usr/bin/env python
"""Sanitize a captured HTML page: keep only what locators need (spec section 12). Stdlib only.

Usage: python -I -B sanitize_html.py <in.html> <out.html>

Rules (one predicate each, shared with leak_check.py so the gate and the sanitizer cannot drift):
- Tags are kept. <script>/<style> elements, comments, processing instructions and CDATA are dropped; a doctype
  becomes <!DOCTYPE html>.
- Text nodes: kept where afcore.classify_text keeps them (innermost tag), every other one becomes [text].
- Attributes: only id, name, class, type, role, aria-*, title, placeholder, for, the test-hook data-* attributes
  (afcore.TEST_HOOK_ATTRS), href and src, and only when afcore.attr_literal_kind keeps the value (text-like
  attributes by the text rule, role/for by their rules, no dynamic value); class keeps its non-dynamic tokens;
  href/src and `value` stay with their value cleared (=""); every other data-* and every other attribute is
  dropped (ruling 2026-11-22: free-form data-* values and URL path slugs can carry names).
- Safety net (parity): a kept text, attribute value or class token is replaced / dropped (counted as
  parity_dropped) when, for a value v the gate collects from the same raw page,
  (a) it, or its URL-decoded (unquote_plus) or HTML-unescaped form (until stable, at most 3 times), contains one of
      leak_check.search_forms(v) (raw, JSON-, HTML/XML- and URL-escaped), or
  (b) afcore.canon(v) is a substring of afcore.canon(s) or of afcore.canon(written form of s) (html.escape with
      quote=True for attributes, quote=False for text).
  leak_check.scan searches exactly (a)'s forms and (b)'s canonical form, so the sanitized copy always passes the
  gate run on the raw page.
Output is counts only; nothing from the page is printed. Exit 0 written, 1 refused or failed.
"""
import argparse
import collections
import html as htmlmod
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from locator_rules import Taint  # noqa: E402
import afcore  # noqa: E402  (on sys.path via locator_rules)
import leak_check  # noqa: E402

KEEP_ATTRS = frozenset(("id", "name", "class", "type", "role", "title", "placeholder", "for")) | afcore.TEST_HOOK_ATTRS
KEEP_PREFIXES = ("aria-",)
CLEARED_ATTRS = frozenset(("value", "href", "src"))  # kept as attribute, value always cleared
DROP_ELEMENTS = frozenset(("script", "style"))
TEXT_MARK = "[text]"
_NAME_RE = re.compile(r"[a-z][a-z0-9_.:-]*")
_MAX_UNESCAPE = 3


ParityTaint = collections.namedtuple("ParityTaint", "forms canon")


def parity_taint(raw_html):
    """ParityTaint(forms, canon) of the values the gate collects from the page: a Taint over every search form
    (leak_check.search_forms) and a Taint over every canonical form (afcore.canon)."""
    vals = leak_check.collect_from_html(raw_html or "")
    return ParityTaint(Taint({f for v in vals for f in leak_check.search_forms(v)}),
                       Taint({afcore.canon(v) for v in vals}))


def decoded_forms(s):
    """`s`, its unquote_plus form, and its html.unescape forms (until stable, at most 3), each also unquoted."""
    out = {s, urllib.parse.unquote_plus(s)}
    cur = s
    for _ in range(_MAX_UNESCAPE):
        nxt = htmlmod.unescape(cur)
        if nxt == cur:
            break
        cur = nxt
        out.update((cur, urllib.parse.unquote_plus(cur)))
    return out


def parity_hit(taint, s, quote=False):
    """True when the kept string `s` may reveal a collected value (case-sensitive): `s` or a decoded form of it
    contains a search form, or canon(s) / canon(html.escape(s, quote)) (its written form) contains a canonical
    collected value. quote=True for attribute values, False for text."""
    s = s or ""
    if any(taint.forms.hit(f, exact=True) for f in decoded_forms(s)):
        return True
    return taint.canon.hit(afcore.canon(s), exact=True) or \
        taint.canon.hit(afcore.canon(htmlmod.escape(s, quote=quote)), exact=True)


def keep_attribute(tag, name, value):
    """The value to write for attribute `name` of `tag`, or None to drop it (spec 12, ruling 2026-11-22).

    Rules only (the parity safety net is applied by the caller). `value` None (a bare attribute) is treated as "".
    """
    v = "" if value is None else value
    if name in CLEARED_ATTRS:
        return ""
    if name not in KEEP_ATTRS and not name.startswith(KEEP_PREFIXES):
        return None
    if name == "class":
        toks = [t for t in v.split() if not afcore.is_dynamic_id(t)]
        return " ".join(toks) if toks else None
    if afcore.attr_literal_kind(name, v, tag) != "keep" or afcore.is_dynamic_id(v):
        return None
    return v


class _Sanitizer(leak_check.PageParser):
    """leak_check's parser (same open-element stack) writing a sanitized copy as it goes."""

    def __init__(self, taint):
        super().__init__()
        self.taint, self.out, self.skip = taint, [], 0
        self.counts = {"text_replaced": 0, "values_cleared": 0, "scripts_dropped": 0, "parity_dropped": 0}

    def _tainted(self, s, quote=True):
        if parity_hit(self.taint, s, quote):
            self.counts["parity_dropped"] += 1
            return True
        return False

    def _parity(self, name, kept):
        """`kept` after the parity safety net (None when nothing is left)."""
        if not kept:
            return kept
        if name == "class":
            toks = [t for t in kept.split() if not self._tainted(t)]
            return " ".join(toks) if toks else None
        return None if self._tainted(kept) else kept

    def _tag(self, tag, attrs, close=""):
        if not _NAME_RE.fullmatch(tag):
            return
        parts, seen = [tag], set()
        for k, v in attrs:
            if k in seen or not _NAME_RE.fullmatch(k or ""):
                continue
            seen.add(k)  # the first occurrence decides, whether it is kept or dropped
            kept = self._parity(k, keep_attribute(tag, k, v))
            if kept is None:
                continue
            if k == "value" and v:
                self.counts["values_cleared"] += 1
            parts.append('%s="%s"' % (k, htmlmod.escape(kept, quote=True)))
        self.out.append("<%s%s>" % (" ".join(parts), close))

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag in DROP_ELEMENTS:
            self.counts["scripts_dropped"] += tag == "script"
            self.skip += 1
        elif not self.skip:
            self._tag(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        super().handle_startendtag(tag, attrs)
        if tag in DROP_ELEMENTS:
            self.counts["scripts_dropped"] += tag == "script"
        elif not self.skip:
            self._tag(tag, attrs, "/")

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag in DROP_ELEMENTS:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and _NAME_RE.fullmatch(tag):
            self.out.append("</%s>" % tag)

    def handle_data(self, data):
        tag = self.current_tag()
        if self.skip or tag in DROP_ELEMENTS:
            return
        if not data.strip():
            self.out.append(data)
        elif afcore.classify_text(tag, data.strip()) == "keep" and not self._tainted(data, quote=False):
            self.out.append(htmlmod.escape(data, quote=False))
        else:
            self.counts["text_replaced"] += 1
            self.out.append(TEXT_MARK)

    def handle_decl(self, decl):
        if decl.lower().startswith("doctype") and not self.skip:
            self.out.append("<!DOCTYPE html>")

    # comments, processing instructions and CDATA / unknown declarations are dropped
    def handle_comment(self, data):
        pass

    def handle_pi(self, data):
        pass

    def unknown_decl(self, data):
        pass


def sanitize_html(html):
    """(sanitized html, counts {"text_replaced", "values_cleared", "scripts_dropped", "parity_dropped"})."""
    html = (html or "").lstrip("\ufeff")
    taint = parity_taint(html)
    p = _Sanitizer(taint)
    p.feed(html)
    p.close()
    return "".join(p.out), p.counts


def _same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def main(argv):
    ap = argparse.ArgumentParser(prog="sanitize_html.py")
    ap.add_argument("input")
    ap.add_argument("output")
    args = ap.parse_args(argv[1:])
    name = os.path.basename(args.input)
    if _same_file(args.input, args.output):
        print("refused: output is the input file %s" % name)
        return 1
    try:
        with open(args.input, "r", encoding="utf-8-sig", errors="replace") as f:
            page = f.read()
    except OSError:
        print("input could not be read: %s" % name)
        return 1
    out, counts = sanitize_html(page)
    try:
        d = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(d, exist_ok=True)
        with open(args.output, "w", encoding="utf-8", newline="\n") as f:
            f.write(out)
    except OSError:
        print("output could not be written: %s" % os.path.basename(args.output))
        return 1
    print("sanitized %s: %s" % (name, " ".join("%s=%d" % kv for kv in counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
