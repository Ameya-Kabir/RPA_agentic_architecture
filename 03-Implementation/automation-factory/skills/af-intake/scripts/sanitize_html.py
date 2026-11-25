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
  A class value is checked token by token and as the whole written value; kept text is checked as the joined run
  up to the next written tag (a dropped comment, script, style or PI does not end the run).
- Final self-check (defence in depth): the output is searched for every collected value with the gate's own
  matching (leak_check.ValueMatcher: search forms, and canon(value) in canon(output), also on both rendered views
  and whitespace-free in the joined view). On a hit the page is
  sanitized again strictly (every text node [text], only id/name/type/role kept; fallback_strict=1); if that
  still hits, SanitizeError is raised and nothing is written. Only so does the sanitized copy always pass the gate
  run on the raw page.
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


def _parity_taint_of(vals):
    return ParityTaint(Taint({f for v in vals for f in leak_check.search_forms(v)}),
                       Taint({afcore.canon(v) for v in vals}))


def parity_taint(raw_html):
    """ParityTaint(forms, canon) of the values the gate collects from the page: a Taint over every search form
    (leak_check.search_forms) and a Taint over every canonical form (afcore.canon)."""
    return _parity_taint_of(leak_check.collect_from_html(raw_html or ""))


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


STRICT_ATTRS = frozenset(("id", "name", "type", "role"))  # the only attributes the strict fallback keeps


class SanitizeError(ValueError):
    """Even the strict fallback failed the self-check. Carries a count only, never a value."""

    def __init__(self, n):
        super().__init__("sanitized output failed self-check: %d values" % n)
        self.count = n


class _Sanitizer(leak_check.PageParser):
    """leak_check's parser (same open-element stack) writing a sanitized copy as it goes.

    Kept text is buffered as a run until the next tag that is written (a dropped comment, script, style, PI or
    unwritable tag does not end it), and the joined run passes the parity net as a whole. `strict`: every text
    node is [text] and only id/name/type/role are kept (the fallback after a failed self-check).
    """

    def __init__(self, taint, strict=False):
        super().__init__()
        self.taint, self.strict, self.out, self.skip, self.run = taint, strict, [], 0, []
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
            joined = " ".join(toks)
            return joined if toks and not self._tainted(joined) else None  # tokens and the whole written value
        return None if self._tainted(kept) else kept

    def _emit(self, markup):
        self.flush_text()
        self.out.append(markup)

    def flush_text(self):
        """Write the buffered run of kept text: escaped, or [text] when the joined run hits the parity net."""
        if not self.run:
            return
        joined, self.run = "".join(self.run), []
        if joined.strip() and self._tainted(joined, quote=False):
            self.counts["text_replaced"] += 1
            self.out.append(TEXT_MARK)
        else:
            self.out.append(htmlmod.escape(joined, quote=False))

    def _tag(self, tag, attrs, close=""):
        if not _NAME_RE.fullmatch(tag):
            return
        parts, seen = [tag], set()
        for k, v in attrs:
            if k in seen or not _NAME_RE.fullmatch(k or ""):
                continue
            seen.add(k)  # the first occurrence decides, whether it is kept or dropped
            if self.strict and k not in STRICT_ATTRS:
                continue
            kept = self._parity(k, keep_attribute(tag, k, v))
            if kept is None:
                continue
            if k == "value" and v:
                self.counts["values_cleared"] += 1
            parts.append('%s="%s"' % (k, htmlmod.escape(kept, quote=True)))
        self._emit("<%s%s>" % (" ".join(parts), close))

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
            self._emit("</%s>" % tag)

    def handle_data(self, data):
        tag = self.current_tag()
        if self.skip or tag in DROP_ELEMENTS:
            return
        if not data.strip():
            self.run.append(data)
        elif (not self.strict and afcore.classify_text(tag, data.strip()) == "keep"
              and not self._tainted(data, quote=False)):
            self.run.append(data)
        else:
            self.flush_text()
            self.counts["text_replaced"] += 1
            self.out.append(TEXT_MARK)

    def handle_decl(self, decl):
        if decl.lower().startswith("doctype") and not self.skip:
            self._emit("<!DOCTYPE html>")

    # comments, processing instructions and CDATA / unknown declarations are dropped (and do not end a text run)
    def handle_comment(self, data):
        pass

    def handle_pi(self, data):
        pass

    def unknown_decl(self, data):
        pass


def _sanitize(html, taint, strict):
    p = _Sanitizer(taint, strict)
    p.feed(html)
    p.close()
    p.flush_text()
    return "".join(p.out), p.counts


def sanitize_html(html):
    """(sanitized html, counts {"text_replaced", "values_cleared", "scripts_dropped", "parity_dropped",
    "fallback_strict"}).

    Final self-check: the output is searched for every value the gate collects from the page, with the gate's own
    matching (leak_check.ValueMatcher). On a hit the page is sanitized again in strict mode (fallback_strict=1);
    if that still hits, SanitizeError is raised and nothing is returned.
    """
    html = (html or "").lstrip("\ufeff")
    values = leak_check.collect_from_html(html)
    taint, matcher = _parity_taint_of(values), leak_check.ValueMatcher(values)
    out, counts = _sanitize(html, taint, False)
    counts["fallback_strict"] = 0
    if matcher.hits(out, html=True):
        out, counts = _sanitize(html, taint, True)
        counts["fallback_strict"] = 1
        n = len(matcher.hits(out, html=True))
        if n:
            raise SanitizeError(n)
    return out, counts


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
        page = leak_check.read_text(args.input)  # decoded by BOM, as the gate reads pages
    except OSError:
        print("input could not be read: %s" % name)
        return 1
    try:
        out, counts = sanitize_html(page)
    except SanitizeError as e:
        print("refused: %s: sanitized output failed self-check (%d values); nothing written" % (name, e.count))
        return 1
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
