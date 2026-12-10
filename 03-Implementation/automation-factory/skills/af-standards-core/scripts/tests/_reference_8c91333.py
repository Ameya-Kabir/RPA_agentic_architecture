"""TEST-ONLY frozen copy of the gate's matching as it was after the first Task 8b commit (commit 8c91333).

Used only by the differential tests (Task 8b fix rounds 1-2) to assert that the current
leak_check.ValueMatcher and locator_rules.Taint never lose a match this logic finds. Never imported by
plugin code; do not change it. Generated verbatim from `git show 8c91333` (afcore.py, leak_check.py,
locator_rules.Taint), with the `afcore.` / `leak_check.` prefixes dropped.
"""
import html as htmlmod
import html.parser
import json
import re
import unicodedata
import urllib.parse


_DIGITS_RE = re.compile(r"\d{4,}")


_HEX_RE = re.compile(r"[0-9a-fA-F]{8,}")


_CANON_PASSES = 6


_IGNORABLE = frozenset(chr(c) for c in (0x034F, 0x115F, 0x1160, 0x3164, 0xFFA0, *range(0xFE00, 0xFE10),
                                        *range(0xE0100, 0xE01F0)))


def strip_invisible(s):
    """`s` without format characters (category Cf) and the _IGNORABLE default-ignorable code points.

    Only the distinct non-ASCII characters of `s` are classified, so ASCII text costs one isascii() call.
    """
    if s.isascii():
        return s
    drop = {ord(c): None for c in set(s)
            if ord(c) > 127 and (c in _IGNORABLE or unicodedata.category(c) == "Cf")}
    return s.translate(drop) if drop else s


def canon(s):
    """One canonical form for comparing recorded values with written text (ruling 2026-11-22, fix round 2).

    urllib.parse.unquote_plus and html.unescape alternate until the string stops changing (at most 6 passes of
    the pair; each pass also removes every format character, category Cf, and the default-ignorable code points
    U+034F, U+115F, U+1160, U+3164, U+FFA0, U+FE00-U+FE0F and U+E0100-U+E01EF: strip_invisible), then whitespace
    runs collapse to one space and the result is stripped.
    """
    cur = strip_invisible(s if isinstance(s, str) else "")
    for _ in range(_CANON_PASSES):
        nxt = strip_invisible(htmlmod.unescape(urllib.parse.unquote_plus(cur)))
        if nxt == cur:
            break
        cur = nxt
    return " ".join(cur.split())


def is_dynamic_id(value):
    """True for >= 4 consecutive digits, or a hex run >= 8 chars containing a digit."""
    v = value or ""
    if _DIGITS_RE.search(v):
        return True
    return any(any(c.isdigit() for c in m.group(0)) for m in _HEX_RE.finditer(v))


def is_valid_owner_literal(value):
    """V15 rule, defined once: a non-empty string of at most 40 chars after strip(), no digit, no '@', not dynamic."""
    if not isinstance(value, str):
        return False
    v = value.strip()
    return bool(v) and len(v) <= 40 and not any(c.isdigit() for c in v) and "@" not in v         and not is_dynamic_id(v)


MIN_LEN = 4


_IGNORED = frozenset(("true", "false", "null", "none", "[text]"))


_VOID = frozenset(("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
                   "param", "source", "track", "wbr"))


_SKIP_TEXT = frozenset(("script", "style"))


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


def rendered_text(html):
    """(view J, view S) of `html`, each through afcore.canon: J joins the text across every tag with no
    separator, S puts one space at every tag boundary. Comments, script and style contribute nothing."""
    p = _RenderParser()
    p.feed(html or "")
    p.close()
    return (canon("".join(x for x in p.parts if x is not None)),
            canon("".join(" " if x is None else x for x in p.parts)))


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


class ValueMatcher:
    """The gate's matching, defined once (scan, sanitize_html's and journey_to_stepdoc's self-checks use it).

    A value is found in a text when any of its search_forms occurs in the text, or its canonical form
    (afcore.canon, at least MIN_LEN chars, not an ignored word) occurs in canon(text). A value equal to a valid
    owner literal, exactly or in canonical form (canon(value) == canon(literal)), is exempt. `values` lists the
    checked values in report order (sorted); hits(text) returns their indices.
    For HTML (hits(..., html=True)) the rendered views are matched too, and the whitespace-free form
    no_space(canon(value)) (at least MIN_LEN chars, not an ignored word) is searched in no_space(view J); in that
    comparison a value whose whitespace-free form equals an owner literal's no_space(canon(literal)) is exempt too.
    """

    def __init__(self, values, owner_literals=frozenset()):
        owned = frozenset(l.strip() for l in owner_literals if is_valid_owner_literal(l))
        owned_canon = frozenset(canon(l) for l in owned)
        self.values = sorted(v for v in values if v not in owned and canon(v) not in owned_canon)
        self.forms = [search_forms(v) for v in self.values]
        canons = [canon(v) for v in self.values]
        self.canons = [c if len(c) >= MIN_LEN and c.lower() not in _IGNORED else None for c in canons]
        owned_flat = frozenset(no_space(c) for c in owned_canon)
        flats = [no_space(c) for c in canons]
        self.flats = [f if len(f) >= MIN_LEN and f.lower() not in _IGNORED and f not in owned_flat else None
                      for f in flats]
        self._idx = None
        if sum(len(fs) for fs in self.forms) > _INDEX_MIN_FORMS:
            self._idx = (_index((f, k) for k, fs in enumerate(self.forms) for f in fs),
                         _index((c, k) for k, c in enumerate(self.canons) if c is not None),
                         _index((f, k) for k, f in enumerate(self.flats) if f is not None))

    def _hits(self, text, ctext):
        if self._idx is not None:
            return _find(self._idx[0], text) | _find(self._idx[1], ctext)
        return {k for k, (fs, cv) in enumerate(zip(self.forms, self.canons))
                if any(f in text for f in fs) or (cv is not None and cv in ctext)}

    def _flat_hits(self, flat):
        if self._idx is not None:
            return _find(self._idx[2], flat)
        return {k for k, f in enumerate(self.flats) if f is not None and f in flat}

    def hits(self, text, html=False):
        """Sorted indices (into self.values) of the values found in `text`. With html=True both rendered views
        (rendered_text: J joined across every tag, S spaced at every tag) are matched by the same rules too, and
        each value's whitespace-free form (self.flats) is searched in view J with all whitespace removed: a
        rendering that needs a space at one tag boundary and a join at another is in neither view."""
        found = self._hits(text, canon(text))
        if html:
            j, sp = rendered_text(text)
            found |= self._hits(j, j) | self._hits(sp, sp) | self._flat_hits(no_space(j))
        return sorted(found)


class Taint:
    """Recorded strings of a run: anything derived from an input that contains one is never written
    (case-insensitive). Owner-given names (file labels, module ids) use `exact=True`, as leak_check does.
    Canon-aware (fix round 3): canon(s) is also searched for afcore.canon of each recorded string, as the gate does."""

    def __init__(self, values=()):
        # prefix of MIN_LEN -> length -> values: (folded, exact) as given, then (folded, exact) canonical forms
        self.idx = ({}, {}, {}, {})
        for v in values:
            for base, w0 in ((0, v.strip()), (2, canon(v))):
                if len(w0) >= MIN_LEN and w0.lower() not in _IGNORED:
                    for k, w in ((base, w0.lower()), (base + 1, w0)):
                        self.idx[k].setdefault(w[:MIN_LEN], {}).setdefault(len(w), set()).add(w)

    @staticmethod
    def _hit(idx, s):
        k = MIN_LEN
        for i in range(len(s) - k + 1):
            for n, vs in idx.get(s[i:i + k], {}).items():
                if s[i:i + n] in vs:
                    return True
        return False

    def hit(self, s, exact=False):
        """True when `s` contains a recorded string, or canon(s) contains a recorded string's canonical form."""
        s = s or ""
        c = canon(s)
        if exact:
            return self._hit(self.idx[1], s) or self._hit(self.idx[3], c)
        return self._hit(self.idx[0], s.lower()) or self._hit(self.idx[2], c.lower())
