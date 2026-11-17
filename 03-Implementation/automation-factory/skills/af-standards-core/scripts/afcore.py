"""Shared helpers of the automation-factory plugin (stdlib only)."""
import collections
import json
import os
import re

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

_KEEP_TAGS = frozenset(("label", "button", "th", "legend", "option", "title",
                        "h1", "h2", "h3", "h4", "h5", "h6", "a"))


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def dump_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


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
    """'keep' only for label-like tags, <= 40 chars, no digit, no '@'; else 'replace'."""
    t = (text or "").strip()
    if (tag or "").lower() in _KEEP_TAGS and len(t) <= 40 \
            and not any(c.isdigit() for c in t) and "@" not in t:
        return "keep"
    return "replace"


_DIGITS_RE = re.compile(r"\d{4,}")
_HEX_RE = re.compile(r"[0-9a-fA-F]{8,}")


def is_dynamic_id(value):
    """True for >= 4 consecutive digits, or a hex run >= 8 chars containing a digit."""
    v = value or ""
    if _DIGITS_RE.search(v):
        return True
    return any(any(c.isdigit() for c in m.group(0)) for m in _HEX_RE.finditer(v))
