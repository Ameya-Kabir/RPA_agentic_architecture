"""Summarize surefire reports into an af-results/1 document (stdlib only).

Usage: surefire_summary.py <target/surefire-reports> --cases <test-cases.json> --iteration N
           --out <results.json> [--no-browser] [--no-maven] [--build-id ID]

Rules (spec 7.7). Methods bind to a test case by name `tcNNN_<title>` -> TC-NNN; `tc000_` (template
self-tests) and any method not matching are ignored, as are methods of TCs absent from the cases file.
A TC may have several methods (Layer A and B, several classes). A TC is `fail` if any method has a
<failure> or <error>; `skip` if it has no method or every method skipped; otherwise `pass`.
Verdict: FAIL if any TC failed; else INCOMPLETE if any TC with priority other than P3 (P1/P2, or a
missing priority) is `skip`; else PASS.

environment (always {"maven": bool, "browser": bool}, plus "build_id" when given):
  default        maven true, browser true
  --no-browser   browser false (Layer B could not run; its methods are expected to be skipped)
  --no-maven     maven false AND browser false (nothing ran: Maven did not run, so neither layer did).
                 The reports folder is not read and may be absent; every TC counts as skip, so the
                 verdict is INCOMPLETE unless no P1/P2 TC exists.
  --build-id ID  stored as environment.build_id (1-64 chars of A-Z a-z 0-9 . _ -). validate_results
                 does not restrict extra keys in `environment`, so the schema is unchanged.
Without --no-maven a missing reports folder is an error.

Output is deterministic: cases sorted by id; "methods" maps each TC to {"<class>.<method>": status}
sorted by key; "failures" maps a failing TC to sorted "<ExceptionType> in <method>" strings. No
message text, stack trace or other report content is copied (secrets/PHI never in reports).

A cases file without a non-empty `cases` list of objects with ids is an error (SUM1), nothing written.
Method keys keep only Class.tcNNN_name (any "(...)", "[n]" or display-name suffix is dropped, and
parameterized invocations merge: fail if any fails, skip only if all skip).
A malformed or unreadable report XML (or one declaring entities) gives an error finding that names
the file only, exit 1, and nothing is written. Exit 0 clean, 1 error.
"""
import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
from afcore import Finding  # noqa: E402

METHOD_RE = re.compile(r"tc(\d{3})_")
TYPE_RE = re.compile(r"[A-Za-z_$][A-Za-z0-9_$.]{0,150}")
NAME_RE = re.compile(r"[A-Za-z0-9_$]+")
BUILD_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_RANK = {"fail": 2, "pass": 1, "skip": 0}


class ReportError(Exception):
    def __init__(self, name):
        Exception.__init__(self, name)
        self.name = name


class CasesError(Exception):
    pass


def _cases_ok(cs):
    return (isinstance(cs, list) and len(cs) > 0
            and all(isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"] for c in cs))


def _read_suite(path, name):
    try:
        with open(path, "rb") as f:
            data = f.read()
        if b"<!ENTITY" in data:
            raise ValueError("entity declaration")
        root = ET.fromstring(data)
    except (OSError, ValueError, ET.ParseError):
        raise ReportError(name)
    out = []
    for el in root.iter("testcase"):
        method = el.get("name") or ""
        m = METHOD_RE.match(method)
        if not m or m.group(1) == "000":
            continue
        status, etype = "pass", None
        kids = [c.tag for c in el]
        if "failure" in kids or "error" in kids:
            status = "fail"
            bad = next(c for c in el if c.tag in ("failure", "error"))
            t = bad.get("type") or ""
            etype = t if TYPE_RE.fullmatch(t) else ("Error" if bad.tag == "error" else "Failure")
        elif "skipped" in kids:
            status = "skip"
        # keep only Class.tcNNN_name: drop any "(...)" / "[n]" / display-name suffix
        cls = re.match(r"[A-Za-z0-9_$.]*", el.get("classname") or "").group()
        out.append(("TC-" + m.group(1), cls + "." + NAME_RE.match(method).group(), status, etype))
    return out


def summarize(reports_dir, testcases, iteration, environment):
    """Build the af-results/1 dict. Raises ReportError(file name) on an unreadable report."""
    cs = testcases.get("cases") if isinstance(testcases, dict) else None
    if not _cases_ok(cs):
        raise CasesError()
    prio = {c["id"]: c.get("priority") for c in (cs or []) if isinstance(c, dict) and "id" in c}
    methods = {tc: {} for tc in prio}
    failures = {}
    if environment.get("maven") is not False and reports_dir and os.path.isdir(reports_dir):
        names = sorted(e.name for e in os.scandir(reports_dir)
                       if e.is_file() and e.name.startswith("TEST-") and e.name.endswith(".xml"))
        for n in names:
            for tc, key, status, etype in _read_suite(os.path.join(reports_dir, n), n):
                if tc not in methods:
                    continue
                prev = methods[tc].get(key)
                if prev is None or _RANK[status] > _RANK[prev]:
                    methods[tc][key] = status
                if status == "fail":
                    failures.setdefault(tc, set()).add("%s in %s" % (etype, key.rsplit(".", 1)[-1]))
    result = {}
    for tc in sorted(prio):
        sts = set(methods[tc].values())
        result[tc] = "fail" if "fail" in sts else ("pass" if "pass" in sts else "skip")
    if "fail" in result.values():
        verdict = "FAIL"
    elif any(s == "skip" and prio[tc] != "P3" for tc, s in result.items()):
        verdict = "INCOMPLETE"
    else:
        verdict = "PASS"
    doc = {"schema": "af-results/1", "iteration": iteration, "environment": dict(environment),
           "cases": result, "verdict": verdict}
    doc["methods"] = {tc: dict(sorted(m.items())) for tc, m in sorted(methods.items()) if m}
    if failures:
        doc["failures"] = {tc: sorted(v) for tc, v in sorted(failures.items())}
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("reports_dir")
    ap.add_argument("--cases", required=True)
    ap.add_argument("--iteration", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-maven", action="store_true")
    ap.add_argument("--build-id")
    a = ap.parse_args(argv)
    err = lambda code, path, msg: afcore.report([Finding(code, "error", path, msg)])  # noqa: E731
    if a.build_id is not None and not BUILD_RE.fullmatch(a.build_id):
        return err("SUM3", "--build-id", "build id must be 1-64 characters of A-Z a-z 0-9 . _ -")
    try:
        cases = afcore.load_json(a.cases)
    except (OSError, ValueError):
        return err("SUM1", os.path.basename(a.cases), "cannot read test cases")
    if not a.no_maven and not os.path.isdir(a.reports_dir):
        return err("SUM2", "reports_dir", "reports folder not found (use --no-maven if Maven did not run)")
    env = {"maven": not a.no_maven, "browser": not (a.no_browser or a.no_maven)}
    if a.build_id is not None:
        env["build_id"] = a.build_id
    try:
        doc = summarize(a.reports_dir, cases, a.iteration, env)
    except CasesError:
        return err("SUM1", os.path.basename(a.cases), "test cases file has no non-empty 'cases' list of entries with ids")
    except ReportError as e:
        return err("SUM4", e.name, "malformed or unreadable surefire report")
    afcore.dump_json(a.out, doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
