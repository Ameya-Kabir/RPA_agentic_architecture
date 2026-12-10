"""Locator sanitizing rules shared by the af-intake converters (journeys now, HTML captures next). Stdlib only.

Spec section 12: recorded data never reaches a strategy. Text and @value literals are parameterized (or the
strategy is dropped), dynamic or non-allowlisted attribute literals drop the strategy, CSS candidates pass an
allowlist, and a run-wide Taint drops anything that still contains a recorded string. The literal parsers are
leak_check's own (xpath_literals, css_literals, css_tokens), so what the gate collects is what is handled here.
"""
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "af-standards-core",
                                "scripts"))
import afcore  # noqa: E402
import leak_check  # noqa: E402

# Test-hook data-* attributes are locator attributes (ruling 2026-11-22); any other data-* literal is data.
STABLE_ATTRS = frozenset(("placeholder", "name", "id", "title", "type", "alt", "value", "for",
                          "role")) | afcore.TEST_HOOK_ATTRS
# CSS: id, name, type, for, role and the test-hook data-* attributes; plus the token ARIA attributes
# (afcore.ARIA_TOKEN_ATTRS) in css_ok. No text-like attribute (afcore.is_text_attr), no other data-*. A subset of
# the gate's stable set (leak_check.css_attr_is_stable), whose literals the gate still checks.
CSS_ATTRS = frozenset(("id", "name", "type", "for", "role")) | afcore.TEST_HOOK_ATTRS
CSS_BRACKET_RE = re.compile(r"\[[^\]]*\]")
CSS_FUNC_OK_RE = re.compile(r":(?:not|nth-child)$")
ATTR_RE = re.compile(r"@([\w:.-]+)")
LIT_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
ANCHOR_RE = re.compile(r"(?:^|/)\s*(?:[\w-]+::)?[A-Za-z_][\w.-]*\s*(?=[\[/)\]]|$)")
TAG_RE = re.compile(r"[a-z][a-z0-9-]*")
DATA_CHARS_RE = re.compile(r"[@?#&=]")
MAX_STRATEGIES = 4


def _str(v):
    return v.strip() if isinstance(v, str) else ""


def unique(base, used):
    if base not in used:
        return base
    n = 2
    while "%s_%d" % (base, n) in used:
        n += 1
    return "%s_%d" % (base, n)


def tag_of(action):
    """The element tag, lower case, when it is a plain tag name; else 'el' (M4: nothing odd is written)."""
    t = _str(action.get("tagName")).lower()
    return t if TAG_RE.fullmatch(t) else "el"


class Taint:
    """Recorded strings of a run: anything derived from an input that contains one is never written
    (case-insensitive). Owner-given names (file labels, module ids) use `exact=True`, as leak_check does.
    Canon-aware (fix round 3; Task 8b fix rounds 1-2): every canon variant A, B, C of `s` (afcore.canon_variants)
    is searched for every canon variant of each recorded string, with leak_check.value_forms deciding which count
    (the length before invisible characters are stripped), as the gate does; strings shorter than MIN_LEN are
    searched plainly."""

    def __init__(self, values=()):
        # prefix of MIN_LEN -> length -> values: (folded, exact) as given, (folded, exact) canon variants,
        # (folded, exact) pre-strip forms of values that strip to nothing (leak_check.value_forms bare).
        # Strings shorter than MIN_LEN (a variant such as `Kim` from `Kim<LRM>`) are never indexed: `short` holds
        # them for a plain substring search (Task 8b fix round 2).
        self.idx = ({}, {}, {}, {}, {}, {})
        self.short = (set(), set(), set(), set(), set(), set())
        for v in values:
            w0 = v.strip()
            entries = [(0, w0)] if len(w0) >= leak_check.MIN_LEN and w0.lower() not in leak_check.IGNORED else []
            variants, bare = leak_check.value_forms(v)[:2]
            entries += [(2, c) for c in variants] + [(4, b) for b in bare]
            for base, w1 in entries:
                for k, w in ((base, w1.lower()), (base + 1, w1)):
                    if len(w) < leak_check.MIN_LEN:
                        self.short[k].add(w)
                    else:
                        self.idx[k].setdefault(w[:leak_check.MIN_LEN], {}).setdefault(len(w), set()).add(w)

    def _hit(self, slot, s):
        if any(w in s for w in self.short[slot]):
            return True
        idx, k = self.idx[slot], leak_check.MIN_LEN
        for i in range(len(s) - k + 1):
            for n, vs in idx.get(s[i:i + k], {}).items():
                if s[i:i + n] in vs:
                    return True
        return False

    def hit(self, s, exact=False):
        """True when `s` contains a recorded string, or a canon variant of `s` contains a canon variant of one."""
        s = s or ""
        e = 1 if exact else 0
        fold = (lambda x: x) if exact else str.lower
        if self._hit(e, fold(s)):
            return True
        pairs = afcore.canon_pairs(s)
        if any(self._hit(2 + e, fold(c)) for c in dict.fromkeys(v for _, v in pairs)):
            return True
        return bool(self.idx[4 + e] or self.short[4 + e]) and any(self._hit(4 + e, fold(c))
                                                                  for c in dict.fromkeys(p for p, _ in pairs))


# ------------------------------------------------------------------ XPath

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
    for attr, ptag, lit in leak_check.xpath_attr_literals(x, (tag or "*").lower()):
        if attr is None:
            data = afcore.classify_text(ptag, lit) == "replace"
        else:
            data = afcore.attr_literal_kind(attr, lit, ptag) == "data"
        if attr is None or attr == "value" or afcore.is_text_attr(attr):  # text-like data is parameterized
            if not data:
                kept = True
            elif lit not in [r for r, _ in replace]:
                replace.append((lit, ptag))
        elif data or DATA_CHARS_RE.search(lit):  # other attributes (incl. @role, @for): data drops the strategy
            return None, None
        else:
            kept = True
    if not replace:
        return strategy, None
    if len(replace) > 1:
        return None, None
    lit, ptag = replace[0]
    name = (names or {}).get(lit) or unique(base or ("link_text" if ptag == "a" else "row_key"), used)
    new = x.replace("'%s'" % lit, "'${%s}'" % name).replace('"%s"' % lit, '"${%s}"' % name)
    if lit in new or (not kept and not _anchored(new)):  # not replaced in place (unterminated): fail closed
        return None, None
    used.add(name)
    if names is not None:
        names[lit] = name
    return {"by": "xpath", "value": new}, name


def _attrs_allowed(x):
    attrs = [a.lower() for a in ATTR_RE.findall(LIT_RE.sub("''", x))]
    return all(a in STABLE_ATTRS or a.startswith("aria-") for a in attrs)


def _stable_xpath(x):
    return x.startswith(("//", ".//", "(//")) and "[" in x and _attrs_allowed(x)


def _xpath_rank(item):
    i, x = item
    bare = LIT_RE.sub("''", x)
    return (len(ATTR_RE.findall(bare)) != 2, not re.search(r"(?:^|/)form\b", bare), i)


# ------------------------------------------------------------------ CSS

def css_ok(css, tag, taint=None):
    """An allowlist (C1): every [attr] is in CSS_ATTRS (id, name, type, for, role, a test-hook data-*) or
    afcore.ARIA_TOKEN_ATTRS, and afcore.attr_literal_kind keeps its literal (no data characters, not tainted;
    test-hook values without whitespace); every class/id token neither
    dynamic nor tainted; no nth-of-type; fully parsed; outside brackets no quote and no function other than
    :not( / :nth-child( (OOS1: :has-text, :-soup-contains)."""
    if not css or "nth-of-type" in css or ":contains(" in css or afcore.is_dynamic_id(css):
        return False
    lits = list(leak_check.css_literals(css, tag or "*"))
    if len(lits) != css.count("[") or css.count("]") != css.count("["):
        return False
    for attr, ctag, lit in lits:
        if not (attr in CSS_ATTRS or attr in afcore.ARIA_TOKEN_ATTRS):
            return False
        if lit is not None and (afcore.attr_literal_kind(attr, lit, ctag) != "keep" or DATA_CHARS_RE.search(lit)
                                or (taint is not None and taint.hit(lit))):
            return False
    bare = CSS_BRACKET_RE.sub(" ", css)
    if "'" in bare or '"' in bare or any(not CSS_FUNC_OK_RE.search(bare[:i]) for i, c in enumerate(bare) if c == "("):
        return False
    for tok in leak_check.css_tokens(css):
        if afcore.is_dynamic_id(tok) or (taint is not None and taint.hit(tok)):
            return False
    return not (taint is not None and taint.hit(css))


# ------------------------------------------------------------------ ranking

def rank_strategies(action, used, taint=None, stats=None, names=None, base=None):
    """Up to 4 strategies, most stable first, absolute XPath last; and the new step inputs they need.

    `stats` counts candidates dropped by the rules ("dropped") and by the taint guard ("taint").
    """
    tag, cands = tag_of(action), []
    names = {} if names is None else names

    def drop(key):
        if stats is not None:
            stats[key] = stats.get(key, 0) + 1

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
    if css:
        if css_ok(css, tag):
            cands.append({"by": "css", "value": css})
        else:
            drop("dropped")
    absx = _str(action.get("absXPath"))
    absx = "/" + absx if absx[:1].isalpha() else absx  # the AE recorder writes "html/body/..."
    out, abs_s = [], None
    for s in cands + ([{"by": "xpath", "value": absx, "abs": True}] if absx.startswith("/") else []):
        is_abs = s.pop("abs", False)
        s2, _ = parameterize_text(s, tag, used, names, base)
        if s2 is None:
            drop("dropped")
            continue
        if taint is not None and taint.hit(s2["value"]):
            drop("taint")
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
        stats["parameterized"] = stats.get("parameterized", 0) + sum(1 for s in final if "${" in s["value"])
    return final, inputs


# ------------------------------------------------------------------ frames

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


def frame_chain(action, taint=None):
    """(frames, unresolved): frames outermost first from iframeXPath (split on top-level commas) or
    iframeIndices; a level whose XPath needs a parameter, is dynamic or tainted falls back to its index.
    `unresolved` is the 1-based level that has neither, else None; frames then stop before it (I2)."""
    xs = _split_top(_str(action.get("iframeXPath")))
    idx = _indices(action.get("iframeIndices"))
    frames = []
    for i in range(max(len(xs), len(idx))):
        s = None
        if i < len(xs) and _attrs_allowed(xs[i]):  # OOS2: the element XPath attribute allowlist
            s, name = parameterize_text({"by": "xpath", "value": xs[i]}, "iframe", set())
            if name or (s is not None and taint is not None and taint.hit(s["value"])):
                s = None
        if s is None and i < len(idx):
            s = {"by": "index", "value": idx[i]}
        if s is None:
            return frames, i + 1
        frames.append(s)
    return frames, None


def frames_of(action, taint=None):
    """The full frame chain, or None when a level cannot be identified safely (never a shorter chain)."""
    frames, unresolved = frame_chain(action, taint)
    return None if unresolved else frames


# ------------------------------------------------------------------ URLs

def sanitize_url(url, taint=None, _depth=0):
    """Scheme + host + path; matrix parameters (;...) removed; dynamic (or recorded) path segments -> {id};
    Safe Links unwrapped; '' if unusable.

    When the result still contains a recorded string (a Safe Links or return-url value is a whole URL), path
    segments are replaced by {id} from the end until it does not; if even scheme + host does, ''.
    """
    try:
        p = urllib.parse.urlsplit((url or "").strip())
        host, port = (p.hostname or "").lower(), p.port
    except (ValueError, AttributeError):
        return ""
    sl = leak_check.SAFELINKS_HOST
    if host == sl or host.endswith("." + sl):
        inner = [v for k, v in urllib.parse.parse_qsl(p.query) if k.lower() == "url"]
        return sanitize_url(inner[0], taint, _depth + 1) if inner and _depth < 3 else ""
    if not p.scheme or not host:
        return ""
    segs = []
    for seg in p.path.split("/"):
        seg = seg.split(";", 1)[0]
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
