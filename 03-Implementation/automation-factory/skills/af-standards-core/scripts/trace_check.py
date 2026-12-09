"""Traceability checker (stdlib only).

Usage: python -I -B trace_check.py <project_root>
Reads <project_root>/02-Design/{requirements.md,test-cases.json,step-document.json} (spec 7.1), the test sources
under 03-Implementation/<target>/src/test/java (target from af-state.json; every project when there is no state or
target) and 04-Testing/iteration-N/. Finding paths are relative to <project_root>.
Codes (all errors): TR0 missing input, TR1 REQ without TC, TR2 REQ without step,
TR3 approved TC without test, TR4 test method for an unknown TC, TR5 TC failing in the latest iteration.
TR6 (warn) TC still draft: not approved by the owner (a missing status counts as draft).
Exit 0 clean, 1 any error, 2 warnings only.
A tc-map.json in ANY iteration folder counts as coverage for the TCs it lists (AE mapping is cumulative).
Input documents are validated with validate_contract first; an invalid one gives a single TR0 and is not traced.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import afcore  # noqa: E402
import validate_contract  # noqa: E402
from afcore import Finding  # noqa: E402

METHOD_RE = re.compile(r"void tc(\d{3})_")
ITER_RE = re.compile(r"iteration-(\d+)$")


def _err(code, path, msg):
    return Finding(code, "error", path, msg)


def _read_json(path):
    try:
        return afcore.load_json(path), None
    except (OSError, ValueError) as e:
        return None, str(e)


def _invalid(path, name, validator, doc):
    """TR0 finding when doc fails its contract validator, else None."""
    errs = [f for f in validator(doc) if f.severity == "error"]
    if errs:
        return _err("TR0", path, "invalid contract (%d errors) - run validate_contract.py %s" % (len(errs), name))
    return None


def _iterations(root):
    """[(n, dir)] of 04-Testing/iteration-N, sorted by N numerically."""
    base = os.path.join(root, "04-Testing")
    out = []
    if os.path.isdir(base):
        with os.scandir(base) as it:
            for e in it:
                m = ITER_RE.match(e.name)
                if m and e.is_dir():
                    out.append((int(m.group(1)), e.path))
    return sorted(out)


def state_target(root):
    """`target` of <root>/af-state.json when it is a known target; None when the state is missing, unreadable or has none."""
    data, err = _read_json(os.path.join(root, "af-state.json"))
    target = data.get("target") if isinstance(data, dict) and not err else None
    return target if isinstance(target, str) and target in afcore.TARGETS else None


def test_projects(root, target=None):
    """The project folders under 03-Implementation whose tests count: only 03-Implementation/<target> when the target
    is known (a stale project left after a gate-2 target change is not coverage), else every folder."""
    impl = os.path.join(root, "03-Implementation")
    if not os.path.isdir(impl):
        return []
    if target:
        path = os.path.join(impl, target)
        return [path] if os.path.isdir(path) else []
    with os.scandir(impl) as it:
        return sorted(e.path for e in it if e.is_dir())


def _java_methods(root):
    """{'TC-001': [file, ...]} for tcNNN_ methods in the target's src/test/java (tc000 ignored). The target comes from
    af-state.json; without one every project under 03-Implementation is scanned."""
    found = {}
    for proj in test_projects(root, state_target(root)):
        tdir = os.path.join(proj, "src", "test", "java")
        if not os.path.isdir(tdir):
            continue
        # skip_dirs=(): a Java package may be called `target` or `raw`
        for path in afcore.walk_files(tdir, (".java",), skip_dirs=()):
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
            for m in METHOD_RE.finditer(text):
                if m.group(1) == "000":
                    continue
                found.setdefault("TC-" + m.group(1), []).append(path)
    return found


DESIGN_DIR = "02-Design"


def _relative(path, root):
    """`path` relative to `root` with forward slashes; unchanged when it is not under `root`."""
    try:
        rel = os.path.relpath(path, root)
    except ValueError:  # other drive on Windows
        return path
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        return path
    return rel.replace(os.sep, "/")


def trace(project_root):
    """All findings for `project_root`, each path relative to it."""
    root = os.path.abspath(project_root)
    return [f._replace(path=_relative(f.path, root)) for f in _trace(root)]


def _trace(root):
    paths = {n: os.path.join(root, DESIGN_DIR, n) for n in ("requirements.md", "test-cases.json", "step-document.json")}
    missing = [n for n, p in paths.items() if not os.path.isfile(p)]
    if missing:
        return [_err("TR0", paths[n], "missing required file %s/%s" % (DESIGN_DIR, n)) for n in missing]

    findings = []
    with open(paths["requirements.md"], "r", encoding="utf-8-sig") as f:
        req_ids = [r["id"] for r in afcore.parse_id_table(f.read(), "REQ")]
    tcdoc, e1 = _read_json(paths["test-cases.json"])
    sdoc, e2 = _read_json(paths["step-document.json"])
    for name, err in (("test-cases.json", e1), ("step-document.json", e2)):
        if err:
            findings.append(_err("TR0", paths[name], "cannot read %s: %s" % (name, err)))
    if not findings:
        for name, doc, val in (("test-cases.json", tcdoc, validate_contract.validate_testcases),
                               ("step-document.json", sdoc, validate_contract.validate_stepdoc)):
            bad = _invalid(paths[name], name, val, doc)
            if bad:
                findings.append(bad)
    if findings:
        return findings

    cases = [c for c in (tcdoc.get("cases") or []) if isinstance(c, dict)]
    tc_ids = set(c.get("id") for c in cases)
    covered_by_tc = set(r for c in cases for r in (c.get("reqs") or []))
    covered_by_step = set()
    for mod in sdoc.get("modules") or []:
        for st in mod.get("steps") or []:
            sreqs = st.get("reqs") or []
            if not isinstance(sreqs, list):  # validate_stepdoc does not type-check step reqs
                return [_err("TR0", paths["step-document.json"],
                             "invalid contract (1 errors) - step %s: reqs must be a list" % st.get("id"))]
            covered_by_step.update(sreqs)

    for rid in req_ids:
        if rid not in covered_by_tc:
            findings.append(_err("TR1", paths["requirements.md"], "%s has no test case" % rid))
        if rid not in covered_by_step:
            findings.append(_err("TR2", paths["step-document.json"], "%s has no step" % rid))

    java = _java_methods(root)
    iters = _iterations(root)
    mapped = set()
    for _, d in iters:
        mp = os.path.join(d, "tc-map.json")
        if os.path.isfile(mp):
            data, merr = _read_json(mp)
            if merr or not isinstance(data, dict):
                findings.append(_err("TR0", mp, "tc-map.json must be a JSON object of TC id -> value"
                                     + (": %s" % merr if merr else "")))
            else:
                mapped.update(k for k, v in data.items() if v)

    for c in cases:
        cid = c.get("id")
        if c.get("status") == "approved" and cid not in java and cid not in mapped:
            findings.append(_err("TR3", paths["test-cases.json"], "%s is approved but has no automated test" % cid))
        if c.get("status") != "approved":
            findings.append(Finding("TR6", "warn", paths["test-cases.json"],
                                    "%s is still draft - the owner has not approved it" % cid))

    for tid in sorted(java):
        if tid not in tc_ids:
            for p in java[tid]:
                findings.append(_err("TR4", p, "test method for %s, which is not in test-cases.json" % tid))

    if iters:
        n, d = iters[-1]
        rp = os.path.join(d, "results.json")
        if os.path.isfile(rp):
            data, err = _read_json(rp)
            if err:
                findings.append(_err("TR0", rp, "cannot read results.json: %s" % err))
            elif _invalid(rp, "results.json", validate_contract.validate_results, data):
                findings.append(_invalid(rp, "results.json", validate_contract.validate_results, data))
            else:
                for cid, st in sorted((data.get("cases") or {}).items()):
                    if st == "fail":
                        findings.append(_err("TR5", rp, "%s failed in iteration-%d" % (cid, n)))
    return findings


def main(argv):
    if len(argv) != 2:
        print("usage: trace_check.py <project_root>", file=sys.stderr)
        return 1
    return afcore.report(trace(argv[1]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
