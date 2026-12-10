"""Shared helpers of the automation-factory plugin (stdlib only)."""
import bisect
import collections
import html as htmlmod
import json
import os
import re
import tempfile
import unicodedata
import urllib.parse

ACTIONS = frozenset((
    "navigate click set_value get_value select_option keypress scroll wait assert decision loop call "
    "extract_table download upload api_call db_query file_op mail_read mail_send custom").split())
PHASES = ("intake", "requirements", "design", "implement", "test", "final", "done")
TARGETS = ("java-selenium", "playwright", "ae")
STRATEGY_BY = frozenset(("id", "name", "css", "xpath", "text"))

ID_RE = {
    "REQ": re.compile(r"REQ-\d{3}"),
    "GAP": re.compile(r"GAP-\d{3}"),
    "ASM": re.compile(r"ASM-\d{3}"),
    "Q": re.compile(r"Q-\d{3}"),
    "TC": re.compile(r"TC-\d{3}"),
    "MOD": re.compile(r"MOD_[a-z0-9_]+"),
    "STEP": re.compile(r"MOD_[a-z0-9_]+\.S\d{3}"),
    "LOC": re.compile(r"LOC_[a-z0-9_]+"),
}

PARAM_RE = re.compile(r"\$\{([a-z][a-z0-9_]*)(?:\.[a-z0-9_]+)?\}")

Finding = collections.namedtuple("Finding", "code severity path message")

# <a> is not a keep tag: link text is data (patient rows are links).
_KEEP_TAGS = frozenset(("label", "button", "th", "legend", "option", "title",
                        "h1", "h2", "h3", "h4", "h5", "h6"))
_STEP_NAME_TAGS = frozenset(("input", "select", "textarea", "button", "label", "th", "legend", "option",
                             "h1", "h2", "h3", "h4", "h5", "h6"))
_STEP_NAME_RE = re.compile(r"[A-Za-z][A-Za-z ]{0,30}")


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def dump_json(path, obj):
    """Atomic write: temp file in the same folder, fsync, os.replace; temp removed on failure."""
    d = os.path.dirname(os.path.abspath(path))
    tmp = tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=d,
                                      prefix=".tmp-", suffix=".json", delete=False)
    try:
        with tmp:
            json.dump(obj, tmp, indent=2, ensure_ascii=False)
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    except BaseException:
        try:
            os.remove(tmp.name)
        except OSError:
            pass
        raise


def report(findings):
    """Print findings, return exit code: 0 clean, 1 any error, 2 warnings only."""
    for f in findings:
        print("%s %s %s: %s" % (f.code, f.severity, f.path, f.message))
    if any(f.severity == "error" for f in findings):
        return 1
    if any(f.severity == "warn" for f in findings):
        return 2
    return 0


def parse_id_table(md, prefix):
    """Rows of a Markdown ID table: [{"id": "REQ-001", "cells": [all cells, id first]}]."""
    row_re = re.compile(r"^\| (%s-\d{3}) \|" % re.escape(prefix))
    rows = []
    for line in md.splitlines():
        m = row_re.match(line)
        if not m:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append({"id": m.group(1), "cells": cells})
    return rows


def walk_files(root, exts, skip_dirs=("target", ".git", "raw")):
    out = []
    exts = tuple(e.lower() for e in exts)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        for fn in sorted(filenames):
            if fn.lower().endswith(exts):
                out.append(os.path.join(dirpath, fn))
    return out


def maven_cmd(project_dir, windows=None):
    """[<project_dir>/mvnw.cmd] on Windows, else [<project_dir>/mvnw]: Maven always runs through the project's
    wrapper (no global mvn). `windows` defaults to os.name == "nt". FileNotFoundError when the wrapper is missing."""
    if windows is None:
        windows = os.name == "nt"
    path = os.path.join(os.path.abspath(project_dir), "mvnw.cmd" if windows else "mvnw")
    if not os.path.isfile(path):
        raise FileNotFoundError("Maven wrapper not found: %s" % path)
    return [path]


def maven_env(base=None, windows=None):
    """A copy of `base` (default os.environ) for running Maven. On Windows MAVEN_OPTS also gets
    -Djavax.net.ssl.trustStoreType=Windows-ROOT unless it already sets a trust store type: Java then trusts the OS
    certificate store, which holds roots (e.g. of a TLS-inspecting proxy) Java's own cacerts lacks. Certificate
    checks stay on. `windows` defaults to os.name == "nt"."""
    env = dict(os.environ if base is None else base)
    if windows is None:
        windows = os.name == "nt"
    opts = env.get("MAVEN_OPTS", "")
    if windows and "trustStoreType" not in opts:
        env["MAVEN_OPTS"] = (opts + " -Djavax.net.ssl.trustStoreType=Windows-ROOT").strip()
    return env


def classify_text(tag, text):
    """'keep' only for label-like tags (not <a>), <= 40 chars, no digit, no '@'; else 'replace'."""
    t = (text or "").strip()
    if (tag or "").lower() in _KEEP_TAGS and len(t) <= 40 \
            and not any(c.isdigit() for c in t) and "@" not in t:
        return "keep"
    return "replace"


_DIGITS_RE = re.compile(r"\d{4,}")
_HEX_RE = re.compile(r"[0-9a-fA-F]{8,}")


_CANON_PASSES = 6
# Removed INSIDE the decode loop of canon variant A, exactly as before Task 8b: zero-width space / non-joiner /
# joiner, word joiner, zero-width no-break space (BOM), soft hyphen.
_INVISIBLE = {c: None for c in (0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD)}
# Unicode Default_Ignorable_Code_Point (DerivedCoreProperties.txt), all 17 ranges, including the whole
# U+E0000-U+E0FFF block (assigned or not).
DEFAULT_IGNORABLE = ((0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160), (0x17B4, 0x17B5),
                     (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164),
                     (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3),
                     (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF))
_DI_STARTS = tuple(a for a, _ in DEFAULT_IGNORABLE)
# ASCII control characters that are not whitespace (str.isspace): removed by the full strip.
_ASCII_CTRL_RE = re.compile("[%s]" % re.escape("".join(
    chr(i) for i in range(128) if unicodedata.category(chr(i)) == "Cc" and not chr(i).isspace())))


def is_invisible(c):
    """True for a character the full strip removes: a Default_Ignorable_Code_Point, any other format character
    (category Cf), or a control character (Cc) that is not whitespace. Whitespace controls (tab, LF, VT, FF, CR,
    U+001C-U+001F, U+0085) are not removed; canon collapses them as whitespace."""
    o = ord(c)
    i = bisect.bisect_right(_DI_STARTS, o) - 1
    if i >= 0 and o <= DEFAULT_IGNORABLE[i][1]:
        return True
    cat = unicodedata.category(c)
    return cat == "Cf" or (cat == "Cc" and not c.isspace())


def strip_invisible(s):
    """`s` without the characters is_invisible() names (the full strip, Task 8b).

    ASCII text costs one isascii() call and one regex search; otherwise only the distinct characters outside
    printable ASCII are classified.
    """
    if s.isascii():
        return _ASCII_CTRL_RE.sub("", s)
    drop = {ord(c): None for c in set(s) if not (" " <= c <= "~") and is_invisible(c)}
    return s.translate(drop) if drop else s


# Variant C (Task 8b fix round 2) is canon as of commit 8c91333: every Cf character and these code points removed
# inside the decode loop (on the input and after every pass).
_C_IGNORABLE = frozenset(chr(c) for c in (0x034F, 0x115F, 0x1160, 0x3164, 0xFFA0, *range(0xFE00, 0xFE10),
                                          *range(0xE0100, 0xE01F0)))


def _strip_c(s):
    """`s` without the characters variant C removes inside its loop (Cf and _C_IGNORABLE)."""
    if s.isascii():
        return s
    drop = {ord(c): None for c in set(s) if ord(c) > 127 and (c in _C_IGNORABLE or unicodedata.category(c) == "Cf")}
    return s.translate(drop) if drop else s


def _strip_six(s):
    return s.translate(_INVISIBLE)


def _decode(s, strip=None, watch=None):
    """unquote_plus and html.unescape alternated until stable (at most _CANON_PASSES), with `strip` applied to the
    input and after every pass (None: nothing removed).

    Returns (decoded, removed, seen): `removed` when `strip` removed anything; `seen` when `watch` was true for the
    input or any pass before `strip`.
    """
    removed = seen = False

    def step(x):
        nonlocal removed, seen
        if watch is not None and not seen and watch(x):
            seen = True
        if strip is None:
            return x
        y = strip(x)
        removed = removed or len(y) != len(x)
        return y

    cur = step(s)
    for _ in range(_CANON_PASSES):
        nxt = step(htmlmod.unescape(urllib.parse.unquote_plus(cur)))
        if nxt == cur:
            break
        cur = nxt
    return cur, removed, seen


def _c_only(x):
    """True when variant C would remove a character from `x` that variant A's loop keeps."""
    return not x.isascii() and len(_strip_c(x)) != len(_strip_six(x))


def _pair(decoded):
    return " ".join(decoded.split()), " ".join(strip_invisible(decoded).split())


def canon_forms(s):
    """{"A": (pre, variant), "B": ..., "C": ...}: the three canon variants of `s` with their pre-strip forms.

    Variant A: the decode loop as before Task 8b (U+200B, U+200C, U+200D, U+2060, U+FEFF and U+00AD removed inside
    the loop), then the full strip (strip_invisible) once after it, then whitespace collapsed and stripped.
    Variant B: the decode loop with nothing removed inside it, then the full strip, then whitespace collapsed.
    Variant C: the decode loop of commit 8c91333 (every Cf character and U+034F, U+115F, U+1160, U+3164, U+FFA0,
    U+FE00-U+FE0F, U+E0100-U+E01EF removed inside it), then the full strip, then whitespace collapsed.
    `pre` is the same without the full strip (whitespace collapsed): its length is the one MIN_LEN tests use, so
    stripping never makes a value too short to be matched. A's `pre` is canon as before Task 8b, C's is canon as
    of 8c91333. B is decoded only when A's loop removed something and C only when A's loop met a character C
    removes and A keeps; otherwise each equals A exactly.
    """
    s = s if isinstance(s, str) else ""
    a, removed, seen = _decode(s, _strip_six, _c_only)
    pa = _pair(a)
    return {"A": pa, "B": _pair(_decode(s)[0]) if removed else pa,
            "C": _pair(_decode(s, _strip_c)[0]) if seen else pa}


def canon_pairs(s):
    """The distinct (pre, variant) pairs of canon_forms(s), A first, never empty."""
    return tuple(dict.fromkeys(canon_forms(s).values()))


def canon_variants(s):
    """The distinct canon variants A, B and C of `s` (canon_pairs without the pre-strip forms): A first, never
    empty. A recorded value is found in a text when any of its variants occurs in any of the text's."""
    out = []
    for _, v in canon_pairs(s):
        if v not in out:
            out.append(v)
    return tuple(out)


def canon(s):
    """One canonical form for comparing recorded values with written text: canon variant A (canon_pairs).

    urllib.parse.unquote_plus and html.unescape alternate until the string stops changing (at most 6 passes of
    the pair; each pass also removes U+200B, U+200C, U+200D, U+2060, U+FEFF and U+00AD), then the full strip
    (strip_invisible: every Default_Ignorable_Code_Point, other format characters and non-whitespace controls)
    is applied once, then whitespace runs collapse to one space and the result is stripped. Matching uses every
    variant (canon_variants); this is the single string for callers that need one.
    """
    return canon_pairs(s)[0][1]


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
    return bool(v) and len(v) <= 40 and not any(c.isdigit() for c in v) and "@" not in v \
        and not is_dynamic_id(v)


# Attribute literals (spec 12, ruling 2026-11-22): one predicate for the gate and the converters.
# Test-hook data-* attributes (ruling 2026-11-22): the only data-* attributes a locator may use; any other data-*
# value is recorded data (free-form data-* values can carry names).
TEST_HOOK_ATTRS = frozenset(("data-testid", "data-test", "data-test-id", "data-qa", "data-cy", "data-automation-id"))
# Named text-like attributes. Every aria-* attribute NOT in ARIA_TOKEN_ATTRS is text-like too (is_text_attr).
TEXT_ATTRS = frozenset(("title", "alt", "placeholder", "aria-label", "aria-valuetext", "aria-description",
                        "aria-placeholder", "aria-roledescription", "aria-braillelabel",
                        "aria-brailleroledescription", "aria-keyshortcuts"))
# Ruling 2026-11-22 (fix round 1): a closed allowlist of enumerated, numeric and id-reference ARIA attributes. Any
# other aria-* (label, valuetext, description, braille*, keyshortcuts, future ones) is text-like.
ARIA_TOKEN_ATTRS = frozenset("aria-" + n for n in (
    "activedescendant atomic autocomplete busy checked colcount colindex colspan controls current describedby "
    "details disabled dropeffect errormessage expanded flowto grabbed haspopup hidden invalid labelledby level live "
    "modal multiline multiselectable orientation owns posinset pressed readonly relevant required rowcount rowindex "
    "rowspan selected setsize sort valuemax valuemin valuenow").split())
# WAI-ARIA 1.2 non-abstract roles.
ARIA_ROLES = frozenset((
    "alert alertdialog application article banner blockquote button caption cell checkbox code columnheader "
    "combobox complementary contentinfo definition deletion dialog directory document emphasis feed figure form "
    "generic grid gridcell group heading img insertion link list listbox listitem log main marquee math menu "
    "menubar menuitem menuitemcheckbox menuitemradio meter navigation none note option paragraph presentation "
    "progressbar radio radiogroup region row rowgroup rowheader scrollbar search searchbox separator slider "
    "spinbutton status strong subscript superscript switch tab table tablist tabpanel term textbox time timer "
    "toolbar tooltip tree treegrid treeitem").split())


def is_text_attr(attr):
    """True for a text-like attribute: TEXT_ATTRS, or any aria-* attribute not in ARIA_TOKEN_ATTRS."""
    a = (attr or "").lower()
    return a in TEXT_ATTRS or (a.startswith("aria-") and a not in ARIA_TOKEN_ATTRS)


def attr_literal_kind(attr, value, tag):
    """'keep' when an attribute literal may stay in a locator, 'data' when it is recorded data.

    @value is always data; any dynamic value is data; text-like attributes (is_text_attr: TEXT_ATTRS and every
    aria-* not in ARIA_TOKEN_ATTRS) follow classify_text with `tag`; @role is kept only when every
    whitespace-separated token is an ARIA_ROLES token (case-insensitive); @for only when it looks like an element id
    (no whitespace); a data-* attribute only when it is a test hook (TEST_HOOK_ATTRS) whose value has no
    whitespace. Other attributes: data only when dynamic.
    """
    a, v = (attr or "").lower(), value if isinstance(value, str) else ""
    if a == "value" or is_dynamic_id(v):
        return "data"
    if a.startswith("data-"):
        return "keep" if a in TEST_HOOK_ATTRS and v.strip() and not any(c.isspace() for c in v) else "data"
    if is_text_attr(a):
        return "keep" if classify_text(tag, v) == "keep" else "data"
    if a == "role":
        toks = v.split()
        return "keep" if toks and all(t.lower() in ARIA_ROLES for t in toks) else "data"
    if a == "for":
        return "keep" if v.strip() and not any(c.isspace() for c in v) else "data"
    return "keep"


def safe_step_name(step_name, tag_name):
    """The recorder's stepName when it can be trusted as a name, else None.

    Trusted only on form/label elements (INPUT, SELECT, TEXTAREA, BUTTON, LABEL, TH, LEGEND, OPTION, H1-H6)
    and when it matches ^[A-Za-z][A-Za-z ]{0,30}$. On other elements the step name is usually clicked content.
    """
    if not isinstance(step_name, str) or not isinstance(tag_name, str):
        return None
    if tag_name.lower() not in _STEP_NAME_TAGS or not _STEP_NAME_RE.fullmatch(step_name):
        return None
    return step_name
