#!/usr/bin/env python
"""Technology scorer of af-design (spec section 8), stdlib only.

CLI: tech_score.py <facts.json> [--override T] [--kb-target T] [--md] [--rubric PATH]

The facts file is either a flat object {fact: true|false} or {"facts": {fact: true|false},
"evidence": {fact: "why"}}. Fact keys come from the rubric (references/tech-rubric.json); a fact not given is
scored as no and reported as a warning. The points and the tie order live in the rubric, not here.

Order of decision: --override (the owner's explicit choice) -> --kb-target (the project knowledge layer declares
a target) -> score; a tie on the top score breaks by the rubric's priority order.

Output: the table (plain text, or Markdown for design.md with --md) and the winner with its reason
(override | kb | score | tie-priority). Findings print as '<CODE> <severity> <path>: <message>':
TS0 error unreadable facts or rubric file, TS1 error bad facts (unknown key, non-boolean value, bad shape),
TS2 warn fact not given, TS3 error unknown target, TS4 error invalid rubric.
Exit 0 clean, 1 any error (nothing else printed), 2 warnings only (table still printed).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
from afcore import Finding  # noqa: E402

RUBRIC_SCHEMA = "af-tech-rubric/1"
DEFAULT_RUBRIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "tech-rubric.json")
REASONS = ("override", "kb", "score", "tie-priority")
MD_NAMES = {"java-selenium": "Java+Selenium", "playwright": "Playwright", "ae": "AE"}


class RubricError(ValueError):
    pass


class TargetError(ValueError):
    pass


def _points(obj, where, require_all=False):
    if not isinstance(obj, dict):
        raise RubricError("%s: points must be an object" % where)
    bad = [k for k in obj if k not in afcore.TARGETS]
    if bad:
        raise RubricError("%s: unknown target %s" % (where, ", ".join(sorted(bad))))
    for k, v in obj.items():
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise RubricError("%s: points for %s must be a non-negative integer" % (where, k))
    if require_all and set(obj) != set(afcore.TARGETS):
        raise RubricError("%s: needs points for every target (%s)" % (where, ", ".join(afcore.TARGETS)))
    return {t: obj.get(t, 0) for t in afcore.TARGETS}


def check_rubric(rubric):
    """Raise RubricError unless `rubric` is a valid af-tech-rubric/1 document."""
    if not isinstance(rubric, dict) or rubric.get("schema") != RUBRIC_SCHEMA:
        raise RubricError("rubric schema must be %s" % RUBRIC_SCHEMA)
    prio = rubric.get("priority")
    if not isinstance(prio, list) or sorted(prio) != sorted(afcore.TARGETS):
        raise RubricError("priority must list each target exactly once (%s)" % ", ".join(afcore.TARGETS))
    base = rubric.get("base")
    if not isinstance(base, dict):
        raise RubricError("base must be an object with points")
    _points(base.get("points"), "base", require_all=True)
    facts = rubric.get("facts")
    if not isinstance(facts, dict) or not facts:
        raise RubricError("facts must be a non-empty object")
    for key, row in facts.items():
        if not isinstance(row, dict):
            raise RubricError("fact %s must be an object" % key)
        _points(row.get("points"), "fact %s" % key)


def _check_facts(facts, rubric):
    if not isinstance(facts, dict):
        raise ValueError("facts must be an object of fact -> true/false")
    unknown = [k for k in facts if k not in rubric["facts"]]
    if unknown:
        raise ValueError("unknown fact %s (known: %s)" % (", ".join("'%s'" % k for k in unknown),
                                                          ", ".join(rubric["facts"])))
    for k, v in facts.items():
        if not isinstance(v, bool):
            raise ValueError("fact '%s' must be true or false" % k)


def score(facts, rubric):
    """{"base", "scores", "rows"}: base points, totals per target, one row per rubric fact (rubric order).

    A fact missing from `facts` counts as no. Raises ValueError on an unknown fact key or a non-boolean value,
    RubricError (a ValueError) on an invalid rubric.
    """
    check_rubric(rubric)
    _check_facts(facts, rubric)
    base = _points(rubric["base"]["points"], "base")
    scores = dict(base)
    rows = []
    for key, row in rubric["facts"].items():
        value = facts.get(key, False)
        pts = _points(row["points"], key)
        awarded = {t: (pts[t] if value else 0) for t in afcore.TARGETS}
        for t in afcore.TARGETS:
            scores[t] += awarded[t]
        rows.append({"fact": key, "value": value, "points": awarded})
    return {"base": base, "scores": scores, "rows": rows}


def _target(value, what):
    if value is not None and value not in afcore.TARGETS:
        raise TargetError("unknown %s target '%s' (expected %s)" % (what, value, ", ".join(afcore.TARGETS)))
    return value


def decide(facts, rubric, override=None, kb_target=None):
    """score() plus "winner", "reason" (override | kb | score | tie-priority) and "score_winner"."""
    _target(override, "override")
    _target(kb_target, "kb")
    out = score(facts, rubric)
    top = max(out["scores"].values())
    best = [t for t in rubric["priority"] if out["scores"][t] == top]
    out["score_winner"] = best[0]
    if override:
        out["winner"], out["reason"] = override, "override"
    elif kb_target:
        out["winner"], out["reason"] = kb_target, "kb"
    else:
        out["winner"], out["reason"] = best[0], ("score" if len(best) == 1 else "tie-priority")
    return out


def _winner_note(d):
    if d["reason"] in ("override", "kb"):
        return "reason: %s; score alone: %s" % (d["reason"], d["score_winner"])
    return "reason: %s" % d["reason"]


def render_md(d, rubric, evidence=None):
    evidence = evidence or {}
    with_ev = bool(evidence)
    head = ["Fact", "Value"] + [MD_NAMES[t] for t in afcore.TARGETS] + (["Evidence"] if with_ev else [])
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]

    def row(cells):
        lines.append("|" + "|".join(" %s " % c if c else " " for c in cells) + "|")

    row([rubric["base"].get("label", "Base priority"), "–"] + ["+%d" % d["base"][t] for t in afcore.TARGETS]
        + ([""] if with_ev else []))
    for r in d["rows"]:
        label = rubric["facts"][r["fact"]].get("label", r["fact"])
        cells = ["%s (`%s`)" % (label, r["fact"]), "yes" if r["value"] else "no"]
        cells += ["+%d" % r["points"][t] if r["points"][t] else "" for t in afcore.TARGETS]
        if with_ev:
            cells.append(str(evidence.get(r["fact"], "")).replace("|", "/").replace("\n", " "))
        row(cells)
    row(["**Total**", ""] + ["**%d**" % d["scores"][t] for t in afcore.TARGETS] + ([""] if with_ev else []))
    lines.append("")
    lines.append("Winner: **%s** (%s)" % (d["winner"], _winner_note(d)))
    return "\n".join(lines)


def render_text(d):
    w = max([len("fact")] + [len(r["fact"]) for r in d["rows"]])
    cols = "  ".join("%-13s" % t for t in afcore.TARGETS)
    lines = [("%-*s  %-5s  %s" % (w, "fact", "value", cols)).rstrip()]

    def line(name, value, pts):
        lines.append(("%-*s  %-5s  %s" % (w, name, value, "  ".join("%-13d" % pts[t] for t in afcore.TARGETS)))
                     .rstrip())

    line("base", "-", d["base"])
    for r in d["rows"]:
        line(r["fact"], "yes" if r["value"] else "no", r["points"])
    line("total", "", d["scores"])
    extra = "" if d["reason"] not in ("override", "kb") else " score_winner=%s" % d["score_winner"]
    lines.append("winner=%s reason=%s%s" % (d["winner"], d["reason"], extra))
    return "\n".join(lines)


def _split_facts(doc):
    """(facts, evidence) from a flat or wrapped facts document; ValueError on a bad shape."""
    if isinstance(doc, dict) and "facts" in doc:
        extra = [k for k in doc if k not in ("facts", "evidence")]
        if extra:
            raise ValueError("unknown top-level key %s (allowed: facts, evidence)"
                             % ", ".join("'%s'" % k for k in extra))
        ev = doc.get("evidence", {})
        if not isinstance(ev, dict):
            raise ValueError("evidence must be an object of fact -> text")
        return doc["facts"], ev
    return doc, {}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tech_score.py")
    ap.add_argument("facts")
    ap.add_argument("--override", help="the owner's explicit technology choice")
    ap.add_argument("--kb-target", help="target declared by the project knowledge layer")
    ap.add_argument("--md", action="store_true", help="print the Markdown table for design.md")
    ap.add_argument("--rubric", default=DEFAULT_RUBRIC)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    try:
        rubric = afcore.load_json(args.rubric)
    except (OSError, ValueError) as e:
        return afcore.report([Finding("TS0", "error", args.rubric, "cannot read rubric: %s" % e)])
    try:
        check_rubric(rubric)
    except RubricError as e:
        return afcore.report([Finding("TS4", "error", args.rubric, str(e))])
    try:
        doc = afcore.load_json(args.facts)
    except (OSError, ValueError) as e:
        return afcore.report([Finding("TS0", "error", args.facts, "cannot read facts: %s" % e)])
    try:
        facts, evidence = _split_facts(doc)
        d = decide(facts, rubric, override=args.override, kb_target=args.kb_target)
    except TargetError as e:
        return afcore.report([Finding("TS3", "error", args.facts, str(e))])
    except ValueError as e:
        return afcore.report([Finding("TS1", "error", args.facts, str(e))])
    bad_ev = [k for k in evidence if k not in rubric["facts"]]
    if bad_ev:
        return afcore.report([Finding("TS1", "error", args.facts, "evidence for unknown fact %s"
                                      % ", ".join("'%s'" % k for k in bad_ev))])
    warns = [Finding("TS2", "warn", args.facts, "fact '%s' not given; scored as no" % k)
             for k in rubric["facts"] if k not in facts]
    print(render_md(d, rubric, evidence) if args.md else render_text(d))
    return afcore.report(warns)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
