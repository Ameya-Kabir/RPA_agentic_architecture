"""Shared helpers of the automation-factory plugin (stdlib only)."""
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
# Invisible characters removed by canon (Task 8b): every format character (unicodedata category "Cf": zero-width
# space / joiners, word joiner, BOM, soft hyphen, bidi marks and embeddings/isolates, invisible operators, U+180E,
# tag characters, ...) and these default-ignorable code points: combining grapheme joiner, Hangul fillers,
# variation selectors.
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
