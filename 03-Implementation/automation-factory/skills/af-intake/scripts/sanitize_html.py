#!/usr/bin/env python
"""Sanitize a captured HTML page: keep only what locators need (spec section 12). Stdlib only.

Usage: python -I -B sanitize_html.py <in.html> <out.html>

Rules (one predicate each, shared with leak_check.py so the gate and the sanitizer cannot drift):
- Tags are kept. <script>/<style> elements, comments, processing instructions and CDATA are dropped; a doctype
  becomes <!DOCTYPE html>.
- Text nodes: kept where afcore.classify_text keeps them (innermost tag), every other one becomes [text].
- Attributes: only id, name, class, type, role, aria-*, data-*, title, placeholder, for, href, src, and only when
  afcore.attr_literal_kind keeps the value (text-like attributes by the text rule, role/for by their rules, no
  dynamic value); class keeps its non-dynamic tokens; href/src keep the path only (locator_rules.sanitize_url,
  dynamic segments -> {id}, query and fragment dropped); `value` is cleared to value=""; everything else is dropped.
- Safety net: a kept text or attribute value that still contains a value leak_check collects from the same page
  is replaced / dropped, so the sanitized copy always passes the gate run on the raw page.
Output is counts only; nothing from the page is printed. Exit 0 written, 1 refused or failed.
"""
import argparse
import html as htmlmod
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from locator_rules import Taint, sanitize_url  # noqa: E402
import afcore  # noqa: E402  (on sys.path via locator_rules)
import leak_check  # noqa: E402

KEEP_ATTRS = frozenset(("id", "name", "class", "type", "role", "title", "placeholder", "for", "href", "src"))
KEEP_PREFIXES = ("aria-", "data-")
URL_ATTRS = frozenset(("href", "src"))
DROP_ELEMENTS = frozenset(("script", "style"))
TEXT_MARK = "[text]"
_NAME_RE = re.compile(r"[a-z][a-z0-9_.:-]*")


class _ExactTaint:
    """Taint matched case-sensitively, as leak_check.scan matches (for sanitize_url's taint argument)."""

    def __init__(self, taint):
        self.taint = taint

    def hit(self, s, exact=True):
        return self.taint.hit(s, exact=True)


def keep_attribute(tag, name, value, taint=None):
    """The value to write for attribute `name` of `tag`, or None to drop it (spec 12, ruling 2026-11-22).

    `value` None (a bare attribute) is treated as "". `value` attributes are always cleared to "".
    """
    v = "" if value is None else value
    if name == "value":
        return ""
    if name not in KEEP_ATTRS and not name.startswith(KEEP_PREFIXES):
        return None
    if name in URL_ATTRS:
        url = sanitize_url(v, _ExactTaint(taint) if taint else None, relative=True)
        return url if url and not afcore.is_dynamic_id(url) else None
    if name == "class":
        toks = [t for t in v.split() if not afcore.is_dynamic_id(t) and not (taint and taint.hit(t, exact=True))]
        return " ".join(toks) if toks else None
    if afcore.attr_literal_kind(name, v, tag) != "keep" or afcore.is_dynamic_id(v):
        return None
    if taint and taint.hit(v, exact=True):
        return None
    return v


class _Sanitizer(leak_check.PageParser):
    """leak_check's parser (same open-element stack) writing a sanitized copy as it goes."""

    def __init__(self, taint):
        super().__init__()
        self.taint, self.out, self.skip = taint, [], 0
        self.counts = {"text_replaced": 0, "values_cleared": 0, "scripts_dropped": 0}

    def _tag(self, tag, attrs, close=""):
        if not _NAME_RE.fullmatch(tag):
            return
        parts, seen = [tag], set()
        for k, v in attrs:
            if k in seen or not _NAME_RE.fullmatch(k or ""):
                continue
            kept = keep_attribute(tag, k, v, self.taint)
            if kept is None:
                continue
            seen.add(k)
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
        elif afcore.classify_text(tag, data.strip()) == "keep" and not self.taint.hit(data, exact=True):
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
    """(sanitized html, counts {"text_replaced", "values_cleared", "scripts_dropped"})."""
    html = (html or "").lstrip("﻿")
    taint = Taint(leak_check.collect_from_html(html))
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
    print("sanitized %s: text_replaced=%d values_cleared=%d scripts_dropped=%d"
          % (name, counts["text_replaced"], counts["values_cleared"], counts["scripts_dropped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
