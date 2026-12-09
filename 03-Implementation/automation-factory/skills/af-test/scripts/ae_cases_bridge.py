"""AE test bridge: test-cases.json -> simulate_flow cases, simulator report -> af-results/1 (stdlib only).

Usage:
  ae_cases_bridge.py to-cases --cases <test-cases.json> --step-map <af-step-map.json> --stepdoc <step-document.json>
                     --out <sim-cases.json> [--iteration-dir <04-Testing/iteration-N>]
  ae_cases_bridge.py results  --report <simulation_report.md> --cases <test-cases.json> --iteration N --out <results.json>
  ae_cases_bridge.py results  --not-run --cases <test-cases.json> --iteration N --out <results.json>

to-cases: one simulator case per test case (the list `simulate_flow.py --cases` replays; the case name is the TC id).
  `inputs` become `params` (strings; booleans "true"/"false"; a list, object or null input is AEB0). `expect` is the
  outcome the TC wants: "failure" when its `expected` text holds the word `Failure` (the result convention's word,
  capital F), else "success" (Complete and Diverted both end the workflow successfully).
  A page state acts on the AE steps the step map names for the step-document steps that use the locator:
    rows:<n>        stub: n invented rows ("SYNTHETIC-<i>"), on a data-reading step (get_value, extract_table, assert)
    absent          stub "rows": [] on a data-reading step; with none mapped, an error forced on the first mapped
                    interaction step that uses the locator (a click on a missing element fails)
    value:<x>       stub: one row holding the TC's value, on a data-reading step
    error:<type>    `forced: {"WF::Step": "error"}` on the first mapped step that uses the locator, of any action:
                    the simulator runs that step's error hop (or fails the workflow with R2 when it has none)
    present         nothing (a stub already succeeds)
  The simulator applies a stub only on a step it does not model itself (UI, database, REST, mail, file steps): a
  Filter Rows, Switch Case, loop, Detect Empty Stream or script step ignores it, so the map must name the step that
  fetches from the page.
  Findings (warn, exit 2; files are still written):
    AEB1  no mapped step can take the state (map incomplete); the TC is left out of the cases file, so it ends `skip`
    AEB5  the locator is mapped only to a loop/decision step, where a stub would be ignored; not applied
    AEB6  two locators of one TC stub the same AE step; the later overwrites the earlier
  Errors (exit 1, nothing written): AEB0 an input cannot be read or is invalid, AEB2 a step-map entry is malformed.
  With --iteration-dir it also writes tc-map.json there, listing the TCs that were bridged.
results: reads the simulator's simulation_report.md. A TC is `pass` when its case row's result equals the outcome it
  expects and it has no error (for an expected failure: no error beyond the R2 "step fails and has no error hop"
  rows of that report section, which are the failure itself); `fail` otherwise, and `fail` for every case of a
  section whose static checks found an error (shown as "static check" in the Findings table); a TC with no row is
  `skip`. Verdict: FAIL if any fail; INCOMPLETE when nothing ran (--not-run, or no TC pass/fail), a TC with
  priority other than P3 is `skip`, or the report says the scripts were NOT run (AEB7) while a P1/P2 TC exists
  (script results are placeholders: never PASS); else PASS. --not-run writes every TC `skip`: "ready for manual simulation".
  Findings: AEB7 warn (report says scripts were NOT run: script results are placeholders, verdict INCOMPLETE; exit 2),
  AEB9 warn (some files were not read by the simulator). AEB4 error: not a simulator report, or a case row that
  cannot be parsed (nothing written; the row's text is never echoed).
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

# Steps that only drive the UI: a stub on them is not how a missing element is modelled.
INTERACTION = frozenset(("navigate", "click", "set_value", "select_option", "keypress", "scroll", "wait",
                         "upload", "download"))
# Steps that read from the page: the AE step behind them is a stub step (UI/outside), which takes stub rows.
READ_ACTIONS = frozenset(("get_value", "extract_table", "assert"))
# Steps the simulator models itself (Filter Rows, Switch Case, loops): a stub on them is ignored.
CONTROL_ACTIONS = frozenset(("loop", "decision"))
ENV = {"maven": False, "browser": False}
REPORT_HEAD = "# Back-end simulation report"
_SECTION_RE = re.compile(r"^## ")
_CASE_START_RE = re.compile(r"^\|\s*\d+\s*\|\s*(TC-\d{3})\s*\|")
# The reason text can hold `|` (the simulator escapes only the case name): the last three columns are the numbers.
_CASE_ROW_RE = re.compile(r"^\|\s*\d+\s*\|\s*(TC-\d{3})\s*\|\s*(success|failure)\b.*\|\s*\d+\s*\|\s*(\d+)\s*\|"
                          r"\s*\d+\s*\|\s*$")
_STATIC_ERR_RE = re.compile(r"^\|\s*error\s*\|[^|]*\|[^|]*\|.*\|\s*static check\s*\|\s*$")
_R2_ERR_RE = re.compile(r"^\|\s*error\s*\|\s*R2\s*\|")
_RANK = {"fail": 2, "pass": 1, "skip": 0}


class BridgeError(Exception):
    def __init__(self, code, path, message):
        Exception.__init__(self, message)
        self.finding = Finding(code, "error", path, message)


def _f(code, sev, path, msg):
    return Finding(code, sev, path, msg)


def expected_outcome(tc):
    """"failure" when the TC's `expected` text holds the word Failure (result convention), else "success"."""
    return "failure" if re.search(r"\bFailure\b", (tc or {}).get("expected") or "") else "success"


def _refs(step, lid):
    if step.get("locator") == lid:
        return True
    return any(isinstance(step.get(k), str) and lid in re.findall(r"LOC_[a-z0-9_]+", step[k])
               for k in ("over", "condition"))


def _steps(stepdoc):
    """Steps of the step document in flow order (modules named by `flow` first, then the rest)."""
    if not isinstance(stepdoc, dict):
        return []
    mods = [m for m in (stepdoc.get("modules") or []) if isinstance(m, dict)]
    flow = [x for x in (stepdoc.get("flow") or []) if isinstance(x, str)]
    rank = {mid: i for i, mid in enumerate(flow)}
    mods.sort(key=lambda m: rank.get(m.get("id"), len(flow)))
    return [s for m in mods for s in (m.get("steps") or []) if isinstance(s, dict) and isinstance(s.get("id"), str)]


def _rows(n, field):
    if field:
        return [{field: "SYNTHETIC-%d" % i} for i in range(1, n + 1)]
    return [{"synthetic_row": "SYNTHETIC-ROW-%d" % i} for i in range(1, n + 1)]


def _param(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (str, int, float)):
        return str(v)
    raise TypeError(type(v).__name__)


def to_sim_cases(testcases, step_map, stepdoc):
    """{"cases": [sim case per bridged TC], "skipped": [TC ids left out], "findings": [Finding]}.

    A sim case is {"name": TC id, "forced": {"WF::Step": "error"}, "params": {...}, "expect": "success"|"failure",
    "stubs": {"WF::Step": {"rows": [...]}}}.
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
        stubs, forced, owner, ok = {}, {}, {}, True
        params = {}
        for k, v in sorted((tc.get("inputs") or {}).items()):
            try:
                params[k] = _param(v)
            except TypeError:
                findings.append(_f("AEB0", "error", tid, "input %s must be a string, number or boolean" % k))
        for lid, state in sorted((tc.get("page_states") or {}).items()):
            refs = [s for s in steps if _refs(s, lid)]
            mapped = [s for s in refs if s["id"] in good_map]
            if state == "present":
                if not mapped:
                    findings.append(_f("AEB1", "warn", tid, "%s has no entry in the step map (%s)" % (
                        lid, "no step uses it" if not refs else "step %s" % refs[0]["id"])))
                continue
            if state.startswith("error:"):
                if not mapped:
                    findings.append(_f("AEB1", "warn", tid, "%s (error) cannot be applied: no step that uses it is "
                                       "in the step map%s" % (lid, "" if refs else " (no step uses it)")))
                    ok = False
                else:
                    forced[good_map[mapped[0]["id"]]] = "error"
                continue
            targets = [s for s in mapped if s.get("action") in READ_ACTIONS]
            for s in mapped:
                if s.get("action") in CONTROL_ACTIONS:
                    findings.append(_f("AEB5", "warn", tid, "%s: step %s is a %s step; the simulator ignores a stub "
                                       "there, map the step that reads from the page" % (lid, s["id"], s["action"])))
            if not targets and state == "absent":
                clicks = [s for s in mapped if s.get("action") in INTERACTION]
                if clicks:
                    forced[good_map[clicks[0]["id"]]] = "error"
                    continue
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
                else:  # value:<x>, the TC's own (approved, invented) value
                    rows = [{field or "synthetic_value": state.split(":", 1)[1]}]
                key = good_map[s["id"]]
                if key in owner and owner[key] != lid:
                    findings.append(_f("AEB6", "warn", tid, "%s and %s stub the same AE step %s; the later wins" % (
                        owner[key], lid, key)))
                owner[key] = lid
                stubs[key] = {"rows": rows}
        if not ok:
            skipped.append(tid)
            continue
        cases.append({"name": tid, "forced": forced, "params": params, "stubs": stubs, "expect": expected_outcome(tc)})
    return {"cases": cases, "skipped": skipped, "findings": findings}


def report_flags(report_md):
    """Warnings from the simulator report's header: AEB7 scripts not run, AEB9 files not read. No file names echoed."""
    out = []
    text = report_md or ""
    if re.search(r"^Model of Process Studio.*Scripts: NOT run", text, re.M):
        out.append(_f("AEB7", "warn", "report", "the simulator did not run scripts (no Rhino jar / --no-js): script "
                      "results are placeholders; pass PS_HOME"))
    if re.search(r"^Not read \(sealed or invalid\):", text, re.M):
        out.append(_f("AEB9", "warn", "report", "the simulator could not read some files (sealed or invalid): their "
                      "cases have no row and are `skip`"))
    return out


def results_from_report(report_md, tc_ids, iteration=1, priorities=None, expects=None):
    """The af-results/1 document for `tc_ids` from a simulate_flow simulation_report.md.

    `expects` ({tc: "success"|"failure"}, default success) is the outcome each TC wants; `priorities` ({tc: "P1"...})
    decides whether a skipped TC makes the verdict INCOMPLETE (without it any skip does).
    Raises BridgeError (AEB4) when `report_md` is not a simulator report or a case row cannot be parsed.
    """
    if REPORT_HEAD not in (report_md or ""):
        raise BridgeError("AEB4", "report", "not a simulate_flow report (no '%s' heading)" % REPORT_HEAD)
    expects = expects or {}
    sections = [[{}, False, 0]]  # [{tc: (result, errors)}, static_error, R2 error rows]
    for line in report_md.splitlines():
        if _SECTION_RE.match(line):
            sections.append([{}, False, 0])
            continue
        m = _CASE_ROW_RE.match(line)
        if m:
            sections[-1][0][m.group(1)] = (m.group(2), int(m.group(3)))
            continue
        start = _CASE_START_RE.match(line)
        if start:
            raise BridgeError("AEB4", "report", "the case row of %s cannot be parsed (not the simulator's format)"
                              % start.group(1))
        if _STATIC_ERR_RE.match(line):
            sections[-1][1] = True
        elif _R2_ERR_RE.match(line):
            sections[-1][2] += 1
    status = {}
    for rows, static_err, r2 in sections:
        for tc, (result, errs) in rows.items():
            want = expects.get(tc, "success")
            if static_err or result != want:
                st = "fail"
            elif want == "success":
                st = "pass" if errs == 0 else "fail"
            else:
                st = "pass" if errs <= r2 else "fail"
            if tc not in status or _RANK[st] > _RANK[status[tc]]:
                status[tc] = st
    cases = {tc: status.get(tc, "skip") for tc in sorted(tc_ids)}
    env_scripts = not any(f.code == "AEB7" for f in report_flags(report_md))
    return _results(cases, iteration, priorities, simulated=True, scripts_run=env_scripts)


def results_not_run(tc_ids, iteration=1, priorities=None):
    """Every TC `skip`: the AE loop stopped at "ready for manual simulation"."""
    return _results({tc: "skip" for tc in sorted(tc_ids)}, iteration, priorities, simulated=False, scripts_run=False)


def _results(cases, iteration, priorities, simulated, scripts_run):
    ran = any(s in ("pass", "fail") for s in cases.values())
    required = any((priorities or {}).get(tc) != "P3" for tc in cases)  # a P1/P2 case (or priority unknown)
    if "fail" in cases.values():
        verdict = "FAIL"
    elif not simulated or not ran or any(s == "skip" and (priorities or {}).get(tc) != "P3"
                                         for tc, s in cases.items()):
        verdict = "INCOMPLETE"  # a run where nothing executed is never PASS
    elif required and not scripts_run:
        verdict = "INCOMPLETE"  # the scripts did not run: their results are placeholders, never a pass
    else:
        verdict = "PASS"
    env = dict(ENV)
    env["ae_simulation"] = simulated
    env["scripts_run"] = scripts_run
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
    if not isinstance(doc.get("cases"), list) or not doc["cases"]:
        raise BridgeError("AEB0", os.path.basename(path), "test cases file has no non-empty 'cases' list")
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
    expects = {c["id"]: expected_outcome(c) for c in tcs.get("cases") or []}
    flags = []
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
        doc = results_from_report(text, ids, a.iteration, prio, expects)
        flags = report_flags(text)
    if validate_contract.validate_results(doc):
        raise BridgeError("AEB0", "results", "results document failed af-results/1 validation")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    afcore.dump_json(a.out, doc)
    return afcore.report(flags)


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
