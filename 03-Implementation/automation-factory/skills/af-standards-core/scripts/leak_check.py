#!/usr/bin/env python
"""Recorded-value leak checker: fail if data from raw inputs appears in any file the factory wrote.

Usage: python -I -B leak_check.py <project_root> [--raw <dir>]

Collects recorded values (spec section 12) from raw inputs (default <root>/01-Resources/raw):
- journeys: `value`s; text and text-like attribute literals (text(), contains, @title, @aria-label, @alt,
  @placeholder) in xPath/allPossibleXPaths/iframeXPath that classify_text replaces; every @value literal; other
  dynamic attribute literals; the same literals in cssSelector, plus any CSS literal of a non-stable attribute
  (not id, name, type, placeholder, title, for, role, aria-*), dynamic CSS class/id tokens, and quoted strings and
  pseudo-class arguments outside brackets that classify_text replaces; `linkText` visible text (unescaped until
  stable) that classify_text("a", ...) replaces; dynamic id/name/className values and tokens; stepNames that
  safe_step_name rejects; URL query/fragment values (decoded and raw, Safe Links unwrapped) and dynamic path /
  route-fragment segments. Attribute literals use afcore.attr_literal_kind (@role, @for, text-like aria-*);
- HTML: replaced text nodes (also whitespace-collapsed); every attribute value afcore.attr_literal_kind calls
  data (`value`, text-like attributes the text rule replaces, @role / @for failing their rule, every data-* that
  is not a test hook (afcore.TEST_HOOK_ATTRS), any dynamic value);
  href/src URL values (query/fragment values, dynamic path segments); dynamic id / name / class / data-* tokens.
Values shorter than 4 chars and true/false/null/none (and sanitize_html's marker [text]) are ignored. Then every
file of the project that decodes as text (no NUL in its first 8 KB, or a UTF-16/UTF-32 byte-order mark; any extension
or none: .bat, .sh, .sql, .env, .log, .kt, a Dockerfile) is searched for each value, raw or
JSON/HTML/XML/URL-escaped, and in canonical form (any afcore.canon_variants of the value in any of the file
text's; ValueMatcher); for .html/.htm/.xhtml/.mhtml also in both rendered views (text joined across every tag, and
spaced at every tag), and each value's canon variant with all whitespace removed in the joined view's with all
whitespace removed (a rendering that needs a space at one tag and a join at another). Lengths are tested before
invisible characters are stripped. Files are decoded by BOM (read_text).
Only two things are skipped, by path and never by bare folder name: the raw inputs (<root>/01-Resources/raw, and an
explicit --raw folder) and the build output `target/` of a Maven project under <root>/03-Implementation (a folder
named target beside a pom.xml). A `.git`, `node_modules` or `__pycache__` folder, or a `raw`/`target` folder anywhere
else, is scanned. Known limits: values shorter than 4 characters are not searched, and a `.mhtml` body that is
quoted-printable or base64 is searched as written, not decoded.
Findings name the file and `recorded value #k (length n)`; the value itself is never printed.
LK0 unreadable input, LK1 leak, LK2 nothing to check against (warn by default, error with --raw), LK3 step
document invalid so its owner literals were ignored (warn).
Owner literals (spec 7.4) from a valid <root>/02-Design/step-document.json are exempt: a value equal to one,
exactly or in canonical form as before Task 8b (canon variant A without the full strip); in the whitespace-free
comparison also a value equal to one with all whitespace removed from both canonical forms; nothing else.
"""
import argparse
import codecs
import html as htmlmod
import html.parser
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import afcore  # noqa: E402
import validate_contract  # noqa: E402
from afcore import Finding  # noqa: E402

MIN_LEN = 4
# "[text]" is sanitize_html's marker for a replaced text node: never recorded data (a re-sanitized page holds it).
_IGNORED = frozenset(("true", "false", "null", "none", "[text]"))
IGNORED = _IGNORED
HTML_EXTS = (".html", ".htm", ".xhtml", ".mhtml")  # also matched in their rendered views
TEXT_PROBE = 8192  # a file with a NUL in its first TEXT_PROBE bytes (and no UTF-16/32 BOM) is binary
_WIDE_BOMS = (codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
_ATTR_FIELDS = ("id", "name", "className")
_XPATH_FIELDS = ("xPath", "iframeXPath")
_XPATH_LIST_FIELDS = ("allPossibleXPaths",)
_URL_FIELDS = ("URL",)
_URL_ATTRS = frozenset(("href", "src"))
_TOKEN_ATTRS = frozenset(("id", "name", "class"))  # dynamic whitespace-separated tokens collected
SAFELINKS_HOST = "safelinks.protection.outlook.com"
_SAFELINKS_HOST = SAFELINKS_HOST
# The same set XPath strategies may use (spec 12), the test-hook data-* attributes, and aria-*.
_CSS_STABLE_ATTRS = frozenset(("id", "name", "type", "placeholder", "title", "for", "role")) | afcore.TEST_HOOK_ATTRS
_CSS_STRUCTURAL_PSEUDO = frozenset(("not", "nth-child"))
_CSS_PSEUDO_RE = re.compile(r":(-?[\w-]+)\(")
_CSS_ATTR_RE = re.compile(r"""\[\s*([\w:-]+)\s*(?:[~|^$*]?=\s*(?:'([^']*)'|"([^"]*)"|([^\]\s'"]+)))?\s*[iIsS]?\s*\]""")
_CSS_OPEN_RE = re.compile(r"\[[^\]]*$")
_CSS_TOKEN_RE = re.compile(r"[.#](-?[_A-Za-z0-9][\w-]*)")
_MAX_UNWRAP = 3
_VOID = frozenset(("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
                   "param", "source", "track", "wbr"))
_SKIP_TEXT = frozenset(("script", "style"))

_STEP_TAG_RE = re.compile(r"([A-Za-z_*][\w.*-]*)\s*$")
_ATTR_BEFORE_RE = re.compile(r"@([\w:.-]+)\s*(?:!=|=|,)\s*$")


class RawInputError(ValueError):
    """A raw input could not be read or parsed. Carries only the file path, never content."""

    def __init__(self, path, reason):
        super().__init__("raw input could not be %s: %s" % (reason, path))
        self.path, self.reason = path, reason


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


def _add_dynamic(out, value, whole=True):
    """The whole value (if `whole`) and each whitespace-separated token, when is_dynamic_id."""
    if not isinstance(value, str):
        return
    if whole and afcore.is_dynamic_id(value):
        _add(out, value)
    for tok in value.split():
        if afcore.is_dynamic_id(tok):
            _add(out, tok)


# ---------------------------------------------------------------- XPath literals

def xpath_literals(xpath, default_tag):
    """Yield (kind, tag, literal) for each quoted literal inside a predicate of `xpath`.

    kind: "text" for text()/./normalize-space literals and text-like attributes (afcore.is_text_attr); "value" for
    @value; "attr" for other attribute literals.
    tag is the step name owning the innermost predicate; '*' or none falls back to `default_tag`.
    """
    for attr, tag, lit in xpath_attr_literals(xpath, default_tag):
        kind = "text" if attr is None or afcore.is_text_attr(attr) else ("value" if attr == "value" else "attr")
        yield kind, tag, lit


def xpath_attr_literals(xpath, default_tag):
    """Yield (attribute or None, tag, literal) for each quoted literal inside a predicate of `xpath`.

    The attribute is the one compared with the literal (lower case), None for text()/./normalize-space literals.
    """
    stack, i, n = [], 0, len(xpath)
    while i < n:
        c = xpath[i]
        if c in "'\"":
            end = xpath.find(c, i + 1)
            if end < 0:
                end = n
            if stack:
                m = _ATTR_BEFORE_RE.search(xpath, 0, i)
                yield (m.group(1).lower() if m else None), stack[-1], xpath[i + 1:end]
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
    for attr, tag, lit in xpath_attr_literals(xpath, default_tag):
        if attr is None:
            if afcore.classify_text(tag, lit) == "replace":
                _add(out, lit)
        elif afcore.attr_literal_kind(attr, lit, tag) == "data":
            _add(out, lit)


# ---------------------------------------------------------------- CSS literals

def css_literals(css, default_tag):
    """Yield (attr, tag, literal or None) for each `[attr op literal]` of a CSS selector.

    tag is the element name of the compound selector holding the bracket; none falls back to `default_tag`.
    """
    for m in _CSS_ATTR_RE.finditer(css):
        seg = re.split(r"[\s>+~,(]", css[:m.start()])[-1]
        t = re.match(r"[A-Za-z][\w-]*", seg)
        lit = next((g for g in m.groups()[1:] if g is not None), None)
        yield m.group(1).lower(), (t.group(0).lower() if t else default_tag), lit


def css_tokens(css):
    """Class and id tokens of a CSS selector, outside attribute brackets and quotes."""
    bare = re.sub(r"'[^']*'|\"[^\"]*\"", "", _CSS_ATTR_RE.sub(" ", css))
    return _CSS_TOKEN_RE.findall(bare)


def css_attr_is_stable(attr):
    """Stable locator attributes of a CSS selector (spec 12, the XPath set): id, name, type, placeholder, title,
    for, role, the test-hook data-* attributes (afcore.TEST_HOOK_ATTRS) and every aria-*. Their literals are still
    checked by afcore.attr_literal_kind: text-like ones (placeholder, title, aria-* not in afcore.ARIA_TOKEN_ATTRS)
    by the text rule, the others only when dynamic. Any other attribute's literal is collected."""
    return attr in _CSS_STABLE_ATTRS or attr.startswith("aria-")


def _pseudo_arg(bare, start):
    """The argument of the pseudo-class whose '(' is at `start` (balanced parentheses, quotes respected)."""
    depth, quote = 0, None
    for i in range(start, len(bare)):
        c = bare[i]
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return bare[start + 1:i]
    return bare[start + 1:]


def css_text_args(css, default_tag):
    """Yield (tag, text) for quoted strings and pseudo-class arguments outside attribute brackets
    (`:has-text('...')`, `:-soup-contains(...)`); the structural :not(...) and :nth-child(...) are skipped."""
    bare = _CSS_ATTR_RE.sub(" ", css)
    for m in _CSS_PSEUDO_RE.finditer(bare):
        if m.group(1).lower() in _CSS_STRUCTURAL_PSEUDO:
            continue
        seg = re.split(r"[\s>+~,(]", bare[:m.start()])[-1]
        t = re.match(r"[A-Za-z][\w-]*", seg)
        yield (t.group(0).lower() if t else default_tag), _pseudo_arg(bare, m.end() - 1).strip().strip("'\"")
    for m in re.finditer(r"'([^']*)'|\"([^\"]*)\"", bare):
        yield default_tag, m.group(1) if m.group(1) is not None else m.group(2)


def _collect_css(out, css, default_tag):
    """Attribute literals by the XPath rules, any literal of a non-stable attribute, dynamic class/id tokens;
    the tail of an unterminated bracket is collected as a whole (fail closed)."""
    if not isinstance(css, str):
        return
    for attr, tag, lit in css_literals(css, default_tag):
        if lit is None:
            continue
        if not css_attr_is_stable(attr) or afcore.attr_literal_kind(attr, lit, tag) == "data":
            _add(out, lit)
    for tok in css_tokens(css):
        if afcore.is_dynamic_id(tok):
            _add(out, tok)
    for tag, text in css_text_args(css, default_tag):
        if afcore.classify_text(tag, text) == "replace":
            _add(out, text)
    m = _CSS_OPEN_RE.search(css)
    if m:
        _add(out, m.group(0)[1:].split("=", 1)[-1].strip().strip("'\""))


# ---------------------------------------------------------------- URLs

def _url_parts(url):
    """(host, path, query, fragment); falls back to plain splitting when urlsplit rejects the URL."""
    try:
        parts = urllib.parse.urlsplit(url)
        return (parts.hostname or "").lower(), parts.path, parts.query, parts.fragment
    except ValueError:
        rest, _, frag = url.partition("#")
        path, _, query = rest.partition("?")
        return "", path, query, frag


def _collect_query(out, query, safelinks, depth):
    for key, val in urllib.parse.parse_qsl(query, keep_blank_values=False):
        _add(out, val)
        if safelinks and key.lower() == "url":
            _collect_url(out, val, depth + 1)
    for pair in query.split("&"):
        if "=" in pair:
            _add(out, pair.split("=", 1)[1])  # raw, as written


def _collect_segments(out, path):
    for seg in path.split("/"):
        if seg and afcore.is_dynamic_id(seg):
            _add(out, seg)
            dec = urllib.parse.unquote(seg)
            if afcore.is_dynamic_id(dec):
                _add(out, dec)


def _collect_url(out, url, depth=0):
    """Query/fragment parameter values (decoded and raw), dynamic path and route-fragment segments.

    A Safe Links `url` parameter is unwrapped and collected the same way.
    """
    if not isinstance(url, str) or depth > _MAX_UNWRAP:
        return
    host, path, query, fragment = _url_parts(url.strip())
    safelinks = host == _SAFELINKS_HOST or host.endswith("." + _SAFELINKS_HOST)
    _collect_segments(out, path)
    _collect_query(out, query, safelinks, depth)
    route, sep, frag_query = fragment.partition("?")
    if sep:
        _collect_segments(out, route)
        _collect_query(out, frag_query, safelinks, depth)
    elif "=" in route:
        _collect_query(out, route, safelinks, depth)
    else:
        _collect_segments(out, route)


# ---------------------------------------------------------------- HTML

class PageParser(html.parser.HTMLParser):
    """Collect (innermost tag, text) for text nodes and (tag, attrs) per element; skip script/style/comments.

    Public so sanitize_html.py subclasses it: the open-element stack (and so the tag a text node belongs to) is
    the same for the gate and the sanitizer, also on malformed HTML.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.texts, self.elements = [], [], []

    def current_tag(self):
        """The innermost open element ('' at top level): the tag classify_text sees for a text node."""
        return self.stack[-1] if self.stack else ""

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, attrs))
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.elements.append((tag, attrs))

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass

    def handle_data(self, data):
        tag = self.current_tag()
        if tag in _SKIP_TEXT or not data.strip():
            return
        self.texts.append((tag, data.strip()))


_PageParser = PageParser


def _parse_html(text):
    p = PageParser()
    p.feed(text)
    p.close()
    return p


def visible_text(markup):
    """Visible text of (HTML-escaped, possibly several times) markup, whitespace collapsed: what a recorder
    linkText shows. Unescaped until stable, at most 3 passes."""
    for _ in range(3):
        un = htmlmod.unescape(markup)
        if un == markup:
            break
        markup = un
    p = _parse_html(markup)
    return " ".join(" ".join(t for _, t in p.texts).split())


_visible_text = visible_text

# Rendered views of a page (fix round 5): no tag list. Every tag boundary (start, end or self-closing tag,
# including <br> and </br>) is matched both ways: joined with no separator (view J) and as one space (view S).
# Comments, processing instructions, declarations, script and style contribute nothing.
class _RenderParser(PageParser):
    """PageParser collecting text pieces, with None at every tag boundary."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def _boundary(self, tag):
        if tag not in _SKIP_TEXT:
            self.parts.append(None)

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        self._boundary(tag)

    def handle_startendtag(self, tag, attrs):
        super().handle_startendtag(tag, attrs)
        self._boundary(tag)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        self._boundary(tag)

    def handle_data(self, data):
        if self.current_tag() not in _SKIP_TEXT:
            self.parts.append(data)


def rendered_raw(html):
    """(view J, view S) of `html` before canonicalization: J joins the text across every tag with no separator,
    S puts one space at every tag boundary. Comments, script and style contribute nothing."""
    p = _RenderParser()
    p.feed(html or "")
    p.close()
    return ("".join(x for x in p.parts if x is not None), "".join(" " if x is None else x for x in p.parts))


def rendered_text(html):
    """(view J, view S) of `html` (rendered_raw), each through afcore.canon. ValueMatcher matches every canon
    variant of both views (afcore.canon_variants)."""
    j, sp = rendered_raw(html)
    return afcore.canon(j), afcore.canon(sp)


# ---------------------------------------------------------------- collectors

def collect_from_journey(journey):
    """Recorded values of one AE recorder journey (dict with an `actions` list)."""
    out = set()
    if not isinstance(journey, dict):
        return out
    for f in _URL_FIELDS:
        _collect_url(out, journey.get(f))
    actions = journey.get("actions")
    if not isinstance(actions, list):
        return out
    for ev in actions:
        if not isinstance(ev, dict):
            continue
        _add(out, ev.get("value"))
        for f in _URL_FIELDS:
            _collect_url(out, ev.get(f))
        tag_name = ev.get("tagName")
        default_tag = tag_name.lower() if isinstance(tag_name, str) and tag_name.strip() else "*"
        for f in _XPATH_FIELDS:
            _collect_xpath(out, ev.get(f), default_tag)
        _collect_css(out, ev.get("cssSelector"), default_tag)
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
            _add_dynamic(out, ev.get(f))
        step = ev.get("stepName")
        if isinstance(step, str) and afcore.safe_step_name(step, tag_name) is None:
            _add(out, step)
    return out


def collect_from_html(text):
    """Recorded values of one captured HTML page (see module docstring)."""
    out = set()
    p = _parse_html(text)
    for tag, attrs in p.elements:
        for k, v in attrs:
            if v is None:
                continue
            # one predicate for every attribute (ruling 2026-11-22): @value, text-like attributes the text rule
            # replaces, @role / @for that fail their rule, and any dynamic value are recorded data
            if afcore.attr_literal_kind(k, v, tag) == "data":
                _add(out, v)
            if k in _URL_ATTRS:
                _collect_url(out, v)
            elif k in _TOKEN_ATTRS or k.startswith("data-"):
                _add_dynamic(out, v, whole=False)
    for tag, t in p.texts:
        if afcore.classify_text(tag, t) == "replace":
            _add(out, t)
            _add(out, " ".join(t.split()))
    return out


def collect_recorded_values(raw_dir):
    """Union of recorded values over every .json journey and .html/.htm page under `raw_dir`.

    Raises RawInputError (naming only the file) when an input cannot be read or parsed: fail closed.
    """
    out = set()
    if not os.path.isdir(raw_dir):
        return out
    for path in afcore.walk_files(raw_dir, (".json", ".html", ".htm"), skip_dirs=()):
        if path.lower().endswith(".json"):
            try:
                data = afcore.load_json(path)
            except OSError:
                raise RawInputError(path, "read") from None
            except ValueError:
                raise RawInputError(path, "parsed") from None
            for j in (data if isinstance(data, list) else [data]):
                out |= collect_from_journey(j)
        else:
            try:
                page = read_text(path)  # decoded by BOM, like every scanned file
            except OSError:
                raise RawInputError(path, "read") from None
            out |= collect_from_html(page)
    return out


# ---------------------------------------------------------------- scan

def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def _is_within(path, parent):
    """True when `path` equals `parent` or lies below it (normalized)."""
    np, pp = _norm(path), _norm(parent)
    return np == pp or np.startswith(pp if pp.endswith(os.sep) else pp + os.sep)


def search_forms(value):
    """The value plus its JSON-escaped (ASCII and non-ASCII), HTML/XML-escaped and URL-encoded forms."""
    esc = htmlmod.escape(value, quote=True)
    forms = {value,
             json.dumps(value)[1:-1],
             json.dumps(value, ensure_ascii=False)[1:-1],
             esc,
             esc.replace("&#x27;", "&apos;"),
             esc.replace("&#x27;", "&#39;"),
             htmlmod.escape(value, quote=False),
             urllib.parse.quote(value, safe=""),
             urllib.parse.quote_plus(value, safe="")}
    return sorted(forms, key=lambda f: (f != value, f))


def read_text(path):
    """Decode a scanned file: UTF-32/UTF-16 by BOM, else UTF-8 (BOM optional); undecodable bytes replaced."""
    with open(path, "rb") as f:
        data = f.read()
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return data.decode("utf-32", errors="replace")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


_INDEX_MIN_FORMS = 2000  # above this many search forms, ValueMatcher uses a prefix index (same results)


def _index(entries):
    """{prefix of MIN_LEN: {length: {form: {k}}}} for (form, k) entries."""
    idx = {}
    for f, k in entries:
        idx.setdefault(f[:MIN_LEN], {}).setdefault(len(f), {}).setdefault(f, set()).add(k)
    return idx


_FIND_BY_PREFIX = 256  # at most this many distinct prefixes: locate them with str.find (same results, faster)


def _find(idx, text):
    """Indices of every indexed form occurring in `text`: each candidate position is a prefix occurrence."""
    found = set()

    def at(i, by_len):
        for n, forms in by_len.items():
            ks = forms.get(text[i:i + n])
            if ks:
                found.update(ks)

    if len(idx) <= _FIND_BY_PREFIX:
        for pre, by_len in idx.items():
            i = text.find(pre)
            while i >= 0:
                at(i, by_len)
                i = text.find(pre, i + 1)
        return found
    for i in range(len(text) - MIN_LEN + 1):
        by_len = idx.get(text[i:i + MIN_LEN])
        if by_len:
            at(i, by_len)
    return found


def no_space(s):
    """`s` with all whitespace removed (the whitespace-free form of the rendered-text comparison, Task 8b)."""
    return "".join(s.split())


def _eligible(pre):
    return len(pre) >= MIN_LEN and pre.lower() not in _IGNORED


def value_forms(value):
    """(variants, bare, flats, c_flat): the canonical forms a recorded value is matched by (Task 8b fix rounds 1-2).

    For each canon variant (afcore.canon_forms: A, B, C) whose pre-strip form is at least MIN_LEN long and not an
    ignored word (the length before the full strip counts, so stripping never drops a value): the variant goes to
    `variants`, or, when stripping leaves nothing, the pre-strip form goes to `bare` (matched against the text's
    pre-strip forms, as before Task 8b). `flats`: no_space(variant) for each variant whose no_space(pre) passes the
    same test, when not empty. `c_flat`: no_space of C's pre-strip form (canon as of 8c91333) when it passes, else
    None: the whitespace-free form of commit 8c91333, kept so no match of it is lost.
    """
    variants, bare, flats = [], [], []
    forms = afcore.canon_forms(value)
    for pre, post in forms.values():
        if _eligible(pre):
            (variants if post else bare).append(post or pre)
        f = no_space(post)
        if f and _eligible(no_space(pre)):
            flats.append(f)
    cf = no_space(forms["C"][0])
    return (tuple(dict.fromkeys(variants)), tuple(dict.fromkeys(bare)), tuple(dict.fromkeys(flats)),
            cf if _eligible(cf) else None)


class _Texts:
    """The forms of one text a ValueMatcher compares against: `posts` (its canon variants), `pres` (their
    pre-strip forms) and `c_pre` (variant C's pre-strip form)."""

    def __init__(self, forms):
        self.pres = tuple(dict.fromkeys(p for p, _ in forms.values()))
        self.posts = tuple(dict.fromkeys(v for _, v in forms.values()))
        self.c_pre = forms["C"][0]


class _Entries:
    """Per-value search strings of one kind. With `indexed`, those at least MIN_LEN long go into a prefix index
    and the shorter ones (a 2- or 3-character variant such as `Kim` from `Kim<LRM>`) are kept for a plain
    substring search; without, every string is searched plainly."""

    def __init__(self, per_value, indexed):
        self.per_value = per_value
        self.idx = None
        if indexed:
            self.idx = _index((e, k) for k, es in enumerate(per_value) for e in es if len(e) >= MIN_LEN)
            self.short = [(k, tuple(e for e in es if e and len(e) < MIN_LEN)) for k, es in enumerate(per_value)]
            self.short = [(k, es) for k, es in self.short if es]

    def find(self, texts):
        """Indices k with any per_value[k] string in any of `texts`."""
        if self.idx is None:
            return {k for k, es in enumerate(self.per_value) if any(e in t for e in es for t in texts)}
        found = set()
        for t in texts:
            found |= _find(self.idx, t)
        found.update(k for k, es in self.short if any(e in t for e in es for t in texts))
        return found


class ValueMatcher:
    """The gate's matching, defined once (scan, sanitize_html's and journey_to_stepdoc's self-checks use it).

    A value is found in a text when any of its search_forms occurs in the raw text, or any of its canon variants
    (value_forms: afcore canon variants A, B and C whose pre-strip form is at least MIN_LEN chars and not an
    ignored word) occurs in any canon variant of the text; this holds for every file type. A value equal to a
    valid owner literal, exactly or in canonical form as before Task 8b (variant A's pre-strip form), is exempt.
    `values` lists the checked values in report order (sorted); hits(text) returns their indices.
    For HTML (hits(..., html=True)) both rendered views are matched the same way (search forms in every canon
    variant and pre-strip form of the view), and each value's whitespace-free forms (value_forms flats) are
    searched in no_space of every canon variant of view J; in that comparison a value whose whitespace-free form
    equals no_space of an owner literal's canon variant is exempt too (and 8c91333's own flat form by its own
    rule). Strings shorter than MIN_LEN are never indexed: they are searched plainly, in either mode.
    """

    def __init__(self, values, owner_literals=frozenset()):
        owned = frozenset(l.strip() for l in owner_literals if afcore.is_valid_owner_literal(l))
        owned_forms = [afcore.canon_forms(l) for l in owned]
        owned_pre = frozenset(f["A"][0] for f in owned_forms)  # canon as before Task 8b
        owned_flat = frozenset(no_space(v) for f in owned_forms for _, v in f.values())
        owned_c_flat = frozenset(no_space(f["C"][0]) for f in owned_forms)  # 8c91333's rule
        self.values = sorted(v for v in values if v not in owned and afcore.canon_forms(v)["A"][0] not in owned_pre)
        self.forms = [search_forms(v) for v in self.values]
        vf = [value_forms(v) for v in self.values]
        self.variants = [f[0] for f in vf]
        self.bare = {k: f[1] for k, f in enumerate(vf) if f[1]}
        self.flats = [tuple(dict.fromkeys([x for x in f[2] if x not in owned_flat] +
                                          ([f[3]] if f[3] is not None and f[3] not in owned_c_flat else [])))
                      for f in vf]
        indexed = sum(len(fs) for fs in self.forms) > _INDEX_MIN_FORMS
        self._idx = indexed or None
        self._entries = (_Entries(self.forms, indexed), _Entries(self.variants, indexed),
                         _Entries(self.flats, indexed))

    def _match(self, form_texts, t):
        found = self._entries[0].find(form_texts) | self._entries[1].find(t.posts)
        if self.bare:
            found |= {k for k, bs in self.bare.items() if any(b in p for b in bs for p in t.pres)}
        return found

    def hits(self, text, html=False):
        """Sorted indices (into self.values) of the values found in `text`. With html=True both rendered views
        (rendered_raw: J joined across every tag, S spaced at every tag) are matched by the same rules too, and
        each value's whitespace-free forms are searched in view J with all whitespace removed: a rendering that
        needs a space at one tag boundary and a join at another is in neither view."""
        found = self._match((text,), _Texts(afcore.canon_forms(text)))
        if html:
            jt, st = (_Texts(afcore.canon_forms(v)) for v in rendered_raw(text))
            for t in (jt, st):
                found |= self._match(tuple(dict.fromkeys(t.pres + t.posts)), t)
            flat_texts = tuple(dict.fromkeys(no_space(v) for v in jt.posts + (jt.c_pre,)))
            found |= self._entries[2].find(flat_texts)
        return sorted(found)


_read_text = read_text


def is_text_file(path):
    """True when `path` decodes as text: a UTF-16/UTF-32 BOM, or no NUL in the first TEXT_PROBE bytes. An unreadable
    file counts as text so that the scan reports it (LK0) instead of skipping it."""
    try:
        with open(path, "rb") as f:
            head = f.read(TEXT_PROBE)
    except OSError:
        return True
    return head.startswith(_WIDE_BOMS) or b"\x00" not in head


def text_files(project_root, exclude=()):
    """Every text file under `project_root`, sorted, except the raw inputs and a Maven project's build output.

    Skipped, by path (never by a bare folder name): <root>/01-Resources/raw, any `exclude` folder, and `target/` beside
    a pom.xml anywhere under <root>/03-Implementation. Files that are not text (see is_text_file) are left out.
    """
    root = os.path.abspath(project_root)
    skip = [os.path.join(root, "01-Resources", "raw")] + [e for e in exclude if e]
    impl = os.path.join(root, "03-Implementation")
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        keep = []
        for d in sorted(dirnames):
            full = os.path.join(dirpath, d)
            if any(_is_within(full, e) for e in skip):
                continue
            if d == "target" and _is_within(full, impl) and os.path.isfile(os.path.join(dirpath, "pom.xml")):
                continue
            keep.append(d)
        dirnames[:] = keep
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            if not any(_is_within(path, e) for e in skip) and is_text_file(path):
                out.append(path)
    return out


def scan(project_root, values, owner_literals=frozenset(), exclude=()):
    """LK1 error per (file, value) pair found (ValueMatcher), in a text file (text_files: all but raw and build output).

    The canon variants of the file text (and of its rendered views) are computed once per file, the value forms
    and indexes once per scan; each (file, value) pair is reported once. A value equal to an
    owner literal, exactly or in canonical form, is dropped; nothing else is.
    """
    m = ValueMatcher(values, owner_literals)
    findings = []
    if not m.values:
        return findings
    for path in text_files(project_root, exclude):
        rel = os.path.relpath(path, project_root).replace(os.sep, "/")
        try:
            text = read_text(path)
        except OSError:
            findings.append(Finding("LK0", "error", rel, "file could not be read"))
            continue
        for k in m.hits(text, html=path.lower().endswith(HTML_EXTS)):
            findings.append(Finding("LK1", "error", rel, "recorded value #%d (length %d) found"
                                    % (k + 1, len(m.values[k]))))
    return findings


# ---------------------------------------------------------------- driver

def _relative(path, base):
    """`path` relative to `base` with '/' separators; the base name when no relative path exists."""
    try:
        return os.path.relpath(os.path.abspath(path), os.path.abspath(base)).replace(os.sep, "/")
    except ValueError:  # different drive
        return os.path.basename(os.path.normpath(path))


def _display_input(path, root, raw):
    """A raw input file relative to the project root when inside it, else relative to the raw dir."""
    return _relative(path, root if _is_within(path, root) else raw)


def _owner_literals(project_root):
    """(literals, findings) from <root>/02-Design/step-document.json; none when missing or invalid."""
    path = os.path.join(project_root, "02-Design", "step-document.json")
    if not os.path.isfile(path):
        return frozenset(), []
    shown = _relative(path, project_root)
    try:
        doc = afcore.load_json(path)
        ok = not any(f.severity == "error" for f in validate_contract.validate_stepdoc(doc))
    except Exception:  # noqa: BLE001 - any failure to load or validate means no literals; the scan still runs
        ok = False
    if not ok:
        return frozenset(), [Finding("LK3", "warn", shown, "step document invalid, owner literals ignored")]
    lits = doc.get("owner_literals") or []
    return frozenset(l.strip() for l in lits if afcore.is_valid_owner_literal(l)), []


def check(project_root, raw_dir=None):
    """All findings for `project_root`. LK2 (warn, or error when `raw_dir` is given) when nothing can be checked."""
    explicit = raw_dir is not None
    raw = raw_dir if explicit else os.path.join(project_root, "01-Resources", "raw")
    sev = "error" if explicit else "warn"
    shown = _relative(raw, project_root)
    if not os.path.isdir(raw):
        return [Finding("LK2", sev, shown, "raw input folder not found or not a folder")]
    if _is_within(project_root, raw):
        return [Finding("LK2", sev, shown, "raw input folder contains the project root")]
    try:
        values = collect_recorded_values(raw)
    except RawInputError as e:
        return [Finding("LK0", "error", _display_input(e.path, project_root, raw),
                        "raw input could not be %s" % e.reason)]
    if not values:
        return [Finding("LK2", sev, shown, "no recorded values collected from raw input folder")]
    lits, extra = _owner_literals(project_root)
    return scan(project_root, values, exclude=(raw,), owner_literals=lits) + extra


def main(argv):
    ap = argparse.ArgumentParser(prog="leak_check.py")
    ap.add_argument("project_root")
    ap.add_argument("--raw", help="raw input folder (default <project_root>/01-Resources/raw)")
    args = ap.parse_args(argv[1:])
    return afcore.report(check(args.project_root, args.raw))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
