"""AE test bridge: test-cases.json -> simulate_flow cases, simulator report -> af-results/1 (stdlib only).

Usage:
  ae_cases_bridge.py to-cases --cases <test-cases.json> --step-map <af-step-map.json> --stepdoc <step-document.json>
                     --out <sim-cases.json> [--iteration-dir <04-Testing/iteration-N>]
  ae_cases_bridge.py results  --report <simulation_report.md> --cases <test-cases.json> --iteration N --out <results.json>
  ae_cases_bridge.py results  --not-run --cases <test-cases.json> --iteration N --out <results.json>

to-cases: one simulator case per test case (the list `simulate_flow.py --cases` replays; the case name is the TC id).
  `inputs` become `params`. A page state becomes a stub on the AE step the step map names for a step of the step
  document that reads that locator (a step that only clicks, types or navigates is never stubbed):
    rows:<n>        n invented rows ("SYNTHETIC-<i>")      absent   "rows": []
    value:<x>       one row holding the invented value     present  nothing (a stub already succeeds)
    error:<type>    cannot be modelled: the simulator's UI steps always succeed
  A state that cannot be applied is reported and the TC is left out of the cases file (so it ends as `skip`, never as
  a pass the simulator did not earn):
    AEB1 warn   no mapped step reads the locator (the step map from the AE authoring phase is incomplete)
    AEB2 error  a step-map entry is malformed (nothing written)       AEB3 warn  the state is an error:<type>
    AEB0 error  an input cannot be read or is invalid (nothing written)
  With --iteration-dir it also writes tc-map.json there, listing the TCs that were bridged.
results: reads the simulator's simulation_report.md. A TC is `pass` when its case row says `success` with 0 errors,
  `fail` on `failure` or any error, and `fail` for every case of a project section whose static checks found an error
  (S1, R1, R10 ... shown as "static check" in the Findings table); a TC with no row is `skip`. Verdict as surefire_summary:
  FAIL if any fail; else INCOMPLETE if a TC with priority other than P3 is `skip`; else PASS.
  --not-run writes every TC as `skip` (INCOMPLETE): the AE loop stopped at "ready for manual simulation".
  AEB4 error  the file is not a simulator report (nothing written).
Exit 0 clean, 1 any error, 2 warnings only.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
import validate_contract  # noqa: E402
from afcore import Finding, ID_RE  # noqa: E402

# Steps that only drive the UI: their locator is the target of an action, not a source of rows.
INTERACTION = frozenset(("navigate", "click", "set_value", "select_option", "keypress", "scroll", "wait",
                         "upload", "download"))
ENV = {"maven": False, "browser": False}
REPORT_HEAD = "# Back-end simulation report"
_SECTION_RE = re.compile(r"^## ")
_CASE_ROW_RE = re.compile(r"^\|\s*\d+\s*\|\s*(TC-\d{3})\s*\|\s*(success|failure)\b[^|]*\|\s*\d+\s*\|\s*(\d+)\s*\|"
                          r"\s*\d+\s*\|\s*$")
_STATIC_ERR_RE = re.compile(r"^\|\s*error\s*\|[^|]*\|[^|]*\|.*\|\s*static check\s*\|\s*$")
_RANK = {"fail": 2, "pass": 1, "skip": 0}


class BridgeError(Exception):
    def __init__(self, code, path, message):
        Exception.__init__(self, message)
        self.finding = Finding(code, "error", path, message)


def _f(code, sev, path, msg):
    return Finding(code, sev, path, msg)


def _refs(step, lid):
    if step.get("locator") == lid:
        return True
    return any(isinstance(step.get(k), str) and lid in re.findall(r"LOC_[a-z0-9_]+", step[k])
               for k in ("over", "condition"))


def _steps(stepdoc):
    out = []
    for m in (stepdoc.get("modules") or []) if isinstance(stepdoc, dict) else []:
        for s in (m.get("steps") or []) if isinstance(m, dict) else []:
            if isinstance(s, dict) and isinstance(s.get("id"), str):
                out.append(s)
    return out


def _rows(n, field):
    if field:
        return [{field: "SYNTHETIC-%d" % i} for i in range(1, n + 1)]
    return [{"synthetic_row": "SYNTHETIC-ROW-%d" % i} for i in range(1, n + 1)]


def to_sim_cases(testcases, step_map, stepdoc):
    """{"cases": [sim case per bridged TC], "skipped": [TC ids left out], "findings": [Finding]}.

    A sim case is {"name": TC id, "forced": {}, "params": {...}, "stubs": {"WF::Step": {"rows": [...]}}}.
    """
    findings = []
    good_map = {}
    for sid, ae in sorted((step_map or {}).items()):
        if not isinstance(sid, str) or not ID_RE["STEP"].fullmatch(sid):
            findings.append(_f("AEB2", "error", str(sid), "step-map key must be a step id like MOD_x.S010"))
        elif not isinstance(ae, str) or not re.fullmatch(r"[^:\s]+::[^:\s]+", ae):
            findings.append(_f("AEB2", "error", sid, "step-map value must be WF_Name::StepName"))
        else:
            good_map[sid] = ae
    steps = _steps(stepdoc)
    cases, skipped = [], []
    for tc in (testcases or {}).get("cases") or []:
        tid = tc["id"]
        stubs, ok = {}, True
        for lid, state in sorted((tc.get("page_states") or {}).items()):
            refs = [s for s in steps if _refs(s, lid)]
            mapped = [s for s in refs if s["id"] in good_map]
            if state.startswith("error:"):
                findings.append(_f("AEB3", "warn", tid, "%s: %s cannot be modelled by the simulator (UI steps always "
                                   "succeed); the case is not simulated" % (lid, state)))
                ok = False
                continue
            if state == "present":
                if not mapped:
                    findings.append(_f("AEB1", "warn", tid, "%s has no entry in the step map (%s)" % (
                        lid, "no step uses it" if not refs else "step %s" % refs[0]["id"])))
                continue
            targets = [s for s in mapped if s.get("action") not in INTERACTION]
            if not targets:
                findings.append(_f("AEB1", "warn", tid, "%s (%s) cannot be applied: no mapped step reads it%s" % (
                    lid, state.split(":", 1)[0], "" if refs else " (no step uses it)")))
                ok = False
                continue
            for s in targets:
                field = s.get("output") if isinstance(s.get("output"), str) else None
                if state == "absent":
                    rows = []
                elif state.startswith("rows:"):
                    rows = _rows(int(state.split(":", 1)[1]), field)
                else:  # value:<invented>
                    rows = [{field or "synthetic_value": state.split(":", 1)[1]}]
                stubs[good_map[s["id"]]] = {"rows": rows}
        if not ok:
            skipped.append(tid)
            continue
        params = {k: str(v) for k, v in sorted((tc.get("inputs") or {}).items())}
        cases.append({"name": tid, "forced": {}, "params": params, "stubs": stubs})
    return {"cases": cases, "skipped": skipped, "findings": findings}


def results_from_report(report_md, tc_ids, iteration=1, priorities=None):
    """The af-results/1 document for `tc_ids` from a simulate_flow simulation_report.md.

    `priorities` ({tc: "P1"|...}) decides whether a skipped TC makes the verdict INCOMPLETE: without it, any skip does.
    Raises BridgeError (AEB4) when `report_md` is not a simulator report.
    """
    if REPORT_HEAD not in (report_md or ""):
        raise BridgeError("AEB4", "report", "not a simulate_flow report (no '%s' heading)" % REPORT_HEAD)
    sections = [[{}, False]]  # [{tc: (result, errors)}, static_error]
    for line in report_md.splitlines():
        if _SECTION_RE.match(line):
            sections.append([{}, False])
            continue
        m = _CASE_ROW_RE.match(line)
        if m:
            sections[-1][0][m.group(1)] = (m.group(2), int(m.group(3)))
        elif _STATIC_ERR_RE.match(line):
            sections[-1][1] = True
    status = {}
    for rows, static_err in sections:
        for tc, (result, errs) in rows.items():
            st = "fail" if (result != "success" or errs > 0 or static_err) else "pass"
            if _RANK[st] > _RANK.get(status.get(tc, "skip"), 0) or tc not in status:
                status[tc] = st
    cases = {tc: status.get(tc, "skip") for tc in sorted(tc_ids)}
    return _results(cases, iteration, priorities, simulated=True)


def results_not_run(tc_ids, iteration=1, priorities=None):
    """Every TC `skip`: the AE loop stopped at "ready for manual simulation"."""
    return _results({tc: "skip" for tc in sorted(tc_ids)}, iteration, priorities, simulated=False)


def _results(cases, iteration, priorities, simulated):
    if "fail" in cases.values():
        verdict = "FAIL"
    elif any(s == "skip" and (priorities or {}).get(tc) != "P3" for tc, s in cases.items()):
        verdict = "INCOMPLETE"
    else:
        verdict = "PASS"
    env = dict(ENV)
    env["ae_simulation"] = simulated
    return {"schema": "af-results/1", "iteration": iteration, "environment": env, "cases": cases, "verdict": verdict}


def write_tc_map(iteration_dir, testcases):
    """Write <iteration_dir>/tc-map.json: every TC of `testcases` -> "simulate_flow:<TC id>" (the bridged case).
    trace_check counts a TC listed in any iteration's tc-map as having an automated test. Returns the path."""
    os.makedirs(iteration_dir, exist_ok=True)
    mp = {c["id"]: "simulate_flow:%s" % c["id"] for c in (testcases or {}).get("cases") or []}
    path = os.path.join(iteration_dir, "tc-map.json")
    afcore.dump_json(path, mp)
    return path


# ------------------------------------------------------------------------- CLI

def _read(path, what):
    try:
        return afcore.load_json(path)
    except (OSError, ValueError):
        raise BridgeError("AEB0", os.path.basename(path), "cannot read %s" % what)


def _read_cases(path):
    doc = _read(path, "test cases")
    bad = [f for f in validate_contract.validate_testcases(doc) if f.severity == "error"]
    if bad:
        raise BridgeError("AEB0", os.path.basename(path), "invalid test cases (%s: %s)" % (bad[0].code, bad[0].path))
    return doc


def _cmd_to_cases(a):
    tcs = _read_cases(a.cases)
    smap = _read(a.step_map, "step map")
    sdoc = _read(a.stepdoc, "step document")
    if not isinstance(smap, dict):
        raise BridgeError("AEB0", os.path.basename(a.step_map), "step map must be a JSON object")
    bad = [f for f in validate_contract.validate_stepdoc(sdoc) if f.severity == "error"]
    if bad:
        raise BridgeError("AEB0", os.path.basename(a.stepdoc), "invalid step document (%s: %s)" % (bad[0].code, bad[0].path))
    sim = to_sim_cases(tcs, smap, sdoc)
    if any(f.severity == "error" for f in sim["findings"]):
        return afcore.report(sim["findings"])
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    afcore.dump_json(a.out, sim["cases"])
    if a.iteration_dir:
        bridged = {"cases": [c for c in tcs["cases"] if c["id"] not in set(sim["skipped"])]}
        write_tc_map(a.iteration_dir, bridged)
    return afcore.report(sim["findings"])


def _cmd_results(a):
    tcs = _read_cases(a.cases)
    ids = [c["id"] for c in tcs.get("cases") or []]
    prio = {c["id"]: c.get("priority") for c in tcs.get("cases") or []}
    if a.not_run:
        doc = results_not_run(ids, a.iteration, prio)
    else:
        if not a.report:
            raise BridgeError("AEB0", "--report", "--report is required unless --not-run is given")
        try:
            with open(a.report, "r", encoding="utf-8-sig") as f:
                text = f.read()
        except (OSError, ValueError):
            raise BridgeError("AEB0", os.path.basename(a.report), "cannot read the simulator report")
        doc = results_from_report(text, ids, a.iteration, prio)
    if validate_contract.validate_results(doc):
        raise BridgeError("AEB0", "results", "results document failed af-results/1 validation")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    afcore.dump_json(a.out, doc)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("to-cases")
    p.add_argument("--cases", required=True)
    p.add_argument("--step-map", required=True)
    p.add_argument("--stepdoc", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--iteration-dir")
    p = sub.add_parser("results")
    p.add_argument("--report")
    p.add_argument("--not-run", action="store_true")
    p.add_argument("--cases", required=True)
    p.add_argument("--iteration", type=int, required=True)
    p.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        return _cmd_to_cases(a) if a.cmd == "to-cases" else _cmd_results(a)
    except BridgeError as e:
        return afcore.report([e.finding])


if __name__ == "__main__":
    sys.exit(main())
