#!/usr/bin/env python
"""Recorded-value leak checker: fail if data from raw inputs appears in any file the factory wrote.

Usage: python -I -B leak_check.py <project_root> [--raw <dir>]

Collects recorded values from raw inputs (default <root>/01-Resources/raw): journey `value`s, text literals
in xPath/allPossibleXPaths predicates that classify_text replaces, `linkText` visible text that classify_text
replaces, dynamic attribute values, unsafe `stepName`s, and HTML `value` attributes / replaced text nodes.
Then searches every text file of the project (outside raw/target/.git) for each value.
Findings name the file and `recorded value #k (length n)`; the value itself is never printed.
"""
import argparse
import html as htmlmod
import html.parser
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import afcore  # noqa: E402
from afcore import Finding  # noqa: E402

MIN_LEN = 4
_IGNORED = frozenset(("true", "false", "null", "none"))
STEPNAME_RE = re.compile(r"[A-Za-z][A-Za-z ]{0,30}")
TEXT_EXTS = (".json", ".md", ".java", ".html", ".htm", ".txt", ".xml", ".properties", ".csv",
             ".yaml", ".yml", ".psw", ".psp", ".js", ".ts", ".py")
SKIP_DIRS = ("target", ".git", "raw")
_ATTR_FIELDS = ("id", "name", "className")
_XPATH_FIELDS = ("xPath",)
_XPATH_LIST_FIELDS = ("allPossibleXPaths",)
_VOID = frozenset(("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
                   "param", "source", "track", "wbr"))
_SKIP_TEXT = frozenset(("script", "style"))

_STEP_TAG_RE = re.compile(r"([A-Za-z_*][\w.*-]*)\s*$")
_ATTR_BEFORE_RE = re.compile(r"@([\w:.-]+)\s*(?:!=|=|,)\s*$")


class RawInputError(ValueError):
    """A raw input could not be parsed. Carries only the file path, never content."""

    def __init__(self, path):
        super().__init__("raw input could not be parsed: %s" % path)
        self.path = path


def _add(out, value):
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        value = str(value)
    if not isinstance(value, str):
        return
    v = value.strip()
    if len(v) >= MIN_LEN and v.lower() not in _IGNORED:
        out.add(v)


def xpath_literals(xpath, default_tag):
    """Yield (kind, tag, literal) for each quoted literal inside a predicate of `xpath`.

    kind is "text" for text()/./normalize-space literals and @title, "attr" for other attribute literals.
    tag is the step name owning the innermost predicate; '*' or none falls back to `default_tag`.
    """
    stack, i, n = [], 0, len(xpath)
    while i < n:
        c = xpath[i]
        if c in "'\"":
            end = xpath.find(c, i + 1)
            if end < 0:
                end = n
            if stack:
                lit = xpath[i + 1:end]
                m = _ATTR_BEFORE_RE.search(xpath, 0, i)
                attr = m.group(1).lower() if m else None
                kind = "text" if attr in (None, "title") else "attr"
                yield kind, stack[-1], lit
            i = end + 1
            continue
        if c == "[":
            m = _STEP_TAG_RE.search(xpath, 0, i)
            tag = m.group(1).lower() if m else "*"
            stack.append(default_tag if tag == "*" else tag)
        elif c == "]" and stack:
            stack.pop()
        i += 1


def _collect_xpath(out, xpath, default_tag):
    if not isinstance(xpath, str):
        return
    for kind, tag, lit in xpath_literals(xpath, default_tag):
        if kind == "text":
            if afcore.classify_text(tag, lit) == "replace":
                _add(out, lit)
        elif afcore.is_dynamic_id(lit):
            _add(out, lit)


class _TextParser(html.parser.HTMLParser):
    """Collect (innermost tag, text) for text nodes and every `value` attribute; skip script/style/comments."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.texts, self.values = [], [], []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k == "value" and v is not None:
                self.values.append(v)
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        for k, v in attrs:
            if k == "value" and v is not None:
                self.values.append(v)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass

    def handle_data(self, data):
        tag = self.stack[-1] if self.stack else ""
        if tag in _SKIP_TEXT or not data.strip():
            return
        self.texts.append((tag, data.strip()))


def _parse_html(text):
    p = _TextParser()
    p.feed(text)
    p.close()
    return p


def _visible_text(markup):
    p = _parse_html(htmlmod.unescape(markup))
    return " ".join(" ".join(t for _, t in p.texts).split())


def collect_from_journey(journey):
    """Recorded values of one AE recorder journey (dict with an `actions` list)."""
    out = set()
    if not isinstance(journey, dict):
        return out
    actions = journey.get("actions")
    if not isinstance(actions, list):
        return out
    for ev in actions:
        if not isinstance(ev, dict):
            continue
        _add(out, ev.get("value"))
        tag_name = ev.get("tagName")
        default_tag = tag_name.lower() if isinstance(tag_name, str) and tag_name.strip() else "*"
        for f in _XPATH_FIELDS:
            _collect_xpath(out, ev.get(f), default_tag)
        for f in _XPATH_LIST_FIELDS:
            xs = ev.get(f)
            if isinstance(xs, list):
                for x in xs:
                    _collect_xpath(out, x, default_tag)
        link = ev.get("linkText")
        if isinstance(link, str):
            text = _visible_text(link)
            if afcore.classify_text("a", text) == "replace":
                _add(out, text)
        for f in _ATTR_FIELDS:
            v = ev.get(f)
            if isinstance(v, str) and afcore.is_dynamic_id(v):
                _add(out, v)
        step = ev.get("stepName")
        if isinstance(step, str) and not STEPNAME_RE.fullmatch(step):
            _add(out, step)
    return out


def collect_from_html(text):
    """Recorded values of one captured HTML page: `value` attributes and text nodes classify_text replaces."""
    out = set()
    p = _parse_html(text)
    for v in p.values:
        _add(out, v)
    for tag, t in p.texts:
        if afcore.classify_text(tag, t) == "replace":
            _add(out, t)
    return out


def collect_recorded_values(raw_dir):
    """Union of recorded values over every .json journey and .html/.htm page under `raw_dir`.

    Raises RawInputError (naming only the file) when a .json input cannot be parsed: fail closed.
    """
    out = set()
    if not os.path.isdir(raw_dir):
        return out
    for path in afcore.walk_files(raw_dir, (".json", ".html", ".htm"), skip_dirs=()):
        if path.lower().endswith(".json"):
            try:
                data = afcore.load_json(path)
            except (ValueError, OSError):
                raise RawInputError(path) from None
            for j in (data if isinstance(data, list) else [data]):
                out |= collect_from_journey(j)
        else:
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                out |= collect_from_html(f.read())
    return out


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def scan(project_root, values, exclude=()):
    """LK1 error per (file, value) pair found in a text file outside raw/target/.git and `exclude` dirs."""
    ordered = sorted(values)
    excl = [_norm(os.path.join(project_root, "01-Resources", "raw"))] + [_norm(e) for e in exclude]
    findings = []
    if not ordered:
        return findings
    for path in afcore.walk_files(project_root, TEXT_EXTS, skip_dirs=SKIP_DIRS):
        np = _norm(path)
        if any(np == e or np.startswith(e + os.sep) for e in excl):
            continue
        rel = os.path.relpath(path, project_root).replace(os.sep, "/")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            findings.append(Finding("LK0", "error", rel, "file could not be read"))
            continue
        for k, v in enumerate(ordered, 1):
            if v in text:
                findings.append(Finding("LK1", "error", rel, "recorded value #%d (length %d) found" % (k, len(v))))
    return findings


def main(argv):
    ap = argparse.ArgumentParser(prog="leak_check.py")
    ap.add_argument("project_root")
    ap.add_argument("--raw", help="raw input folder (default <project_root>/01-Resources/raw)")
    args = ap.parse_args(argv[1:])
    raw = args.raw or os.path.join(args.project_root, "01-Resources", "raw")
    try:
        values = collect_recorded_values(raw)
    except RawInputError as e:
        return afcore.report([Finding("LK0", "error", e.path, "raw input could not be parsed")])
    return afcore.report(scan(args.project_root, values, exclude=(raw,)))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
