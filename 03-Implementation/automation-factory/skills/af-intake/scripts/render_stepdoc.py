#!/usr/bin/env python
"""Render the owner-facing Step Document (af-stepdoc/1 JSON) as Markdown for review at the intake gate.

Usage: python -I -B render_stepdoc.py <step-document.json> <step-document.md>

Copies only what the step document already holds and adds no validation (validate_contract.py does that).
Prints one short status line, never document content. Exit 0 written, 1 input unreadable (nothing written).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "af-standards-core",
                                "scripts"))
import afcore  # noqa: E402

BANNER = "> Generated from step-document.json \u2014 do not edit by hand."
DASH = "\u2014"


def _s(v):
    return "" if v is None else str(v)


def _cell(v):
    """One table cell: newlines collapsed, pipes escaped, so a field can never break a row."""
    return " ".join(_s(v).split()).replace("|", r"\|")


def _dicts(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return out + ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]


def _pairs(items):
    return ", ".join("%s=%s" % (_s(x.get("by")), _s(x.get("value"))) for x in _dicts(items))


def _target(step, locators):
    lid = _s(step.get("locator"))
    if not lid:
        return ""
    loc = locators.get(lid)
    return (_s(loc.get("description")) if isinstance(loc, dict) else "") or lid


def _value(step):
    """Every per-action detail the contract defines, whether or not the step has a locator."""
    parts = [_s(step.get("value"))] if step.get("value") is not None else []
    if step.get("module"):
        parts.append("call " + _s(step["module"]))
    if step.get("condition"):
        parts.append("if " + _s(step["condition"]))
    if step.get("over"):
        parts.append("over " + _s(step["over"]))
    if step.get("body"):
        parts.append("body " + _s(step["body"]))
    if step.get("max") is not None:
        parts.append("max %s" % _s(step["max"]))
    if step.get("timeout_s") is not None:
        parts.append("timeout %ss" % _s(step["timeout_s"]))
    if step.get("output"):
        parts.append("→ ${%s}" % _s(step["output"]))
    if step.get("description"):
        parts.append(_s(step["description"]))
    return " ".join(p for p in parts if p)


def _line(v):
    return " ".join(_s(v).split())


def render(doc):
    doc = doc if isinstance(doc, dict) else {}
    proc = doc.get("process") if isinstance(doc.get("process"), dict) else {}
    locators = doc.get("locators") if isinstance(doc.get("locators"), dict) else {}
    modules = _dicts(doc.get("modules"))
    names = {_s(m.get("id")): _s(m.get("name")) for m in modules}
    L = ["# %s %s Step Document" % (_line(proc.get("name")) or "Untitled", DASH), "", BANNER, ""]
    if proc.get("purpose"):
        L += ["**Purpose:** " + _line(proc["purpose"]), ""]
    if proc.get("trigger"):
        L += ["**Trigger:** " + _line(proc["trigger"]), ""]
    L += ["## Parameters", ""]
    params = _dicts(proc.get("parameters"))
    L += _table(["Name", "Type", "Required", "Description"],
                [[_s(p.get("name")) + (" \U0001f512 secret" if p.get("secret") else ""), p.get("type"),
                  "yes" if p.get("required") else "no", p.get("description")] for p in params]) \
        if params else ["None."]
    L += ["", "## Outputs", ""]
    outs = _dicts(proc.get("outputs"))
    L += _table(["Name", "Type", "Description"], [[o.get("name"), o.get("type"), o.get("description")]
                                                  for o in outs]) if outs else ["None."]
    L += ["", "## Flow", ""]
    flow = doc.get("flow") if isinstance(doc.get("flow"), list) else []
    L += ["%d. %s%s" % (i, _cell(m), (" " + DASH + " " + _cell(names[_s(m)])) if names.get(_s(m)) else "")
          for i, m in enumerate(flow, 1)] or ["None."]
    for m in modules:
        L += ["", "## %s %s %s" % (_line(m.get("id")), DASH, _line(m.get("name"))), ""]
        if m.get("description"):
            L += [" ".join(_s(m["description"]).split()), ""]
        L += _table(["Step", "Action", "Target", "Value / Output", "Reqs"],
                    [[s.get("id"), s.get("action"), _target(s, locators), _value(s),
                      ", ".join(_s(r) for r in s["reqs"]) if isinstance(s.get("reqs"), list) else ""]
                     for s in _dicts(m.get("steps"))])
    L += ["", "## Locators", ""]
    L += _table(["Locator", "Frames", "Strategies"],
                [[lid, _pairs(loc.get("frames")), _pairs(loc.get("strategies"))]
                 for lid, loc in sorted(locators.items()) if isinstance(loc, dict)]) if locators else ["None."]
    L += ["", "## Open questions", ""]
    L += ["- %s%s: %s" % (_cell(q.get("id")), " (blocking)" if q.get("blocking") else "", _cell(q.get("text")))
          for q in _dicts(doc.get("open_questions"))] or ["None."]
    return "\n".join(L) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("R0 error render_stepdoc.py: usage: render_stepdoc.py <step-document.json> <step-document.md>")
        return 1
    src, dst = argv
    try:
        doc = afcore.load_json(src)
    except OSError:
        print("R1 error %s: step document could not be read" % os.path.basename(src))
        return 1
    except ValueError:
        print("R1 error %s: step document is not valid JSON" % os.path.basename(src))
        return 1
    text = render(doc)
    try:
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except OSError:
        print("R1 error %s: output could not be written" % os.path.basename(dst))
        return 1
    print("rendered %s (%d lines)" % (os.path.basename(dst), text.count("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
