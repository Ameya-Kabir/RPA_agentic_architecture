#!/usr/bin/env python
"""Final package (phase 5): the artefact plus three reports in 05-Final_Solution/ (stdlib only).

Usage: package_final.py <project_root>

package(project_root) -> list[Finding]. It checks, in order, and returns every finding it finds (nothing is
written when there is one):
  PF1  the state is not `final` (or af-state.json cannot be read)
  PF2  the latest results (04-Testing/iteration-<highest N>/results.json) are missing or the verdict is not PASS
  PF3  trace_check reports anything (errors and TR6 drafts alike); only the codes are reported
  PF4  leak_check reports anything; only the codes are reported, never a path's content or a value.
       Exception: LK2 (nothing to check against) is accepted when state.input_modes is a subset of
       {brd, stepdoc}: those projects have no recording by construction; the report then says
       "leak check: nothing checked (no journey or page)". In any other mode LK2 blocks.
  PF5  no artefact: java-selenium / playwright need the shaded jar `target/<artifactId>-<version>.jar` (or
       `*-all.jar`; `original-*.jar` is never taken) in 03-Implementation/<target>/; ae needs the folder
       03-Implementation/ae/ (copied whole into 05-Final_Solution/ae/)
On success package() copies the artefact and writes final-report.md (assets/final-report-template.md),
traceability.md and kb-proposals.md, all inside 05-Final_Solution/. package() never touches the state.

CLI: prints the findings (afcore.report) and exits 1 on any; on success it moves the state with
af_state `advance done` (the only place the state moves) and exits 0.
"""
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SKILLS, "af-standards-core", "scripts"))
import af_state  # noqa: E402
import afcore  # noqa: E402
import leak_check  # noqa: E402
import trace_check  # noqa: E402
import validate_contract  # noqa: E402
from afcore import Finding  # noqa: E402

TEMPLATE = os.path.join(HERE, "..", "assets", "final-report-template.md")
LAYERS = os.path.join(SKILLS, "af-test", "references", "layers.md")
FINAL_DIR = "05-Final_Solution"
METHOD_RE = re.compile(r"void (tc(\d{3})_\w*)")
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
TC_STATUS = {"pass": "pass", "fail": "FAIL", "skip": "skip"}


def _err(code, path, msg):
    return Finding(code, "error", path, msg)


def _codes_summary(findings):
    counts = {}
    for f in findings:
        counts[f.code] = counts.get(f.code, 0) + 1
    return ", ".join("%s x%d" % (c, n) for c, n in sorted(counts.items()))


def _latest_results(root):
    """(n, path) of the highest 04-Testing/iteration-N that exists, or None."""
    best = None
    for n, d in trace_check._iterations(root):
        best = (n, d)
    return best


def _read_json(path):
    return afcore.load_json(path)


def _find_java_jar(java_dir):
    """The shaded jar in <java_dir>/target, or None. Never an original-*.jar."""
    tgt = os.path.join(java_dir, "target")
    if not os.path.isdir(tgt):
        return None
    jars = sorted(e.name for e in os.scandir(tgt) if e.is_file() and e.name.endswith(".jar")
                  and not e.name.startswith("original-") and not e.name.endswith(("-sources.jar", "-javadoc.jar", "-tests.jar")))
    if not jars:
        return None
    wanted = None
    pom = os.path.join(java_dir, "pom.xml")
    if os.path.isfile(pom):
        try:
            ns = "{http://maven.apache.org/POM/4.0.0}"
            top = ET.parse(pom).getroot()
            aid = top.findtext(ns + "artifactId") or top.findtext("artifactId")
            ver = top.findtext(ns + "version") or top.findtext("version")
            if aid and ver:
                wanted = "%s-%s.jar" % (aid.strip(), ver.strip())
        except ET.ParseError:
            wanted = None
    if wanted in jars:
        return wanted
    for j in jars:
        if j.endswith("-all.jar"):
            return j
    return jars[0] if len(jars) == 1 else None


def _artefact(root, target):
    """(kind, name) of the artefact to copy: ('jar', filename) or ('dir', 'ae'); None when there is none."""
    impl = os.path.join(root, "03-Implementation", target)
    if target == "ae":
        if os.path.isdir(impl) and any(True for _ in os.scandir(impl)):
            return "dir", "ae"
        return None
    jar = _find_java_jar(impl)
    return ("jar", jar) if jar else None


def _test_methods(root, target=None):
    """{'TC-005': ['ArrivalsSearchFlowTest.tc005_name', ...]} from 03-Implementation/<target>/src/test/java (tc000
    skipped); only the target's project, so a stale project of another target is not traced."""
    out = {}
    for proj in trace_check.test_projects(root, target):
        tdir = os.path.join(proj, "src", "test", "java")
        if not os.path.isdir(tdir):
            continue
        for path in afcore.walk_files(tdir, (".java",), skip_dirs=()):  # a Java package may be called target or raw
            cls = os.path.splitext(os.path.basename(path))[0]
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
            for m in METHOD_RE.finditer(text):
                if m.group(2) != "000":
                    out.setdefault("TC-" + m.group(2), []).append("%s.%s" % (cls, m.group(1)))
    return out


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ").strip()


def _table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def _ran(environment, key):
    """True unless the results say `key` did not run (an absent key or environment is not a claim either way)."""
    return not isinstance(environment, dict) or environment.get(key) is not False


def _environment_text(environment):
    """The results' environment as a bullet list (keys sorted, values as written); a note when it is absent."""
    if not isinstance(environment, dict) or not environment:
        return "Not recorded in results.json."
    return "\n".join("- %s: %s" % (k, json.dumps(v) if isinstance(v, (bool, type(None))) else v)
                     for k, v in sorted(environment.items()))


def _layer_rows(target, environment=None):
    """The layers.md table rows of the layers that ran for `target`, verbatim (header and separator included).

    A layer shows only when the results do not say it did not run: Layer A needs `environment.maven`, Layer B also
    `environment.browser`, the AE row `environment.ae_simulation`. Without any row a one-line note replaces the table.
    """
    try:
        with open(LAYERS, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError:
        return "See `af-test/references/layers.md` for what each layer proves and does not prove."
    table = [ln for ln in lines if ln.startswith("|")]
    head = table[:2]
    if target == "ae":
        wanted = [("| AE |", _ran(environment, "ae_simulation"), "the back-end simulation")]
    else:
        maven = _ran(environment, "maven")
        wanted = [("| Java / Playwright | Layer A", maven, "Layer A"),
                  ("| Java / Playwright | Layer B", maven and _ran(environment, "browser"), "Layer B")]
    rows, missing = [], []
    for prefix, ran, label in wanted:
        found = [ln for ln in table[2:] if ln.startswith(prefix)]
        if ran:
            rows += found
        else:
            missing.append(label)
    out = "\n".join(head + rows) if rows else "No test layer ran."
    if missing:
        out += "\n\n%s did not run (see Environment)." % ", ".join(missing)
    return out


def _run_sections(target, jar, props):
    if target == "ae":
        standalone = ("Not applicable: an AE automation runs on AutomationEdge. Before that, the back-end simulation "
                      "of every case ran with `ps-workflow-standards/scripts/simulate_flow.py`.")
        from_ae = ("1. Import the folder `ae/` of this package into Process Studio (a project of `PR_*.psp` and "
                   "`WF_*.psw` files).\n2. Publish it to the AE server and start the main process `PR_*.psp` with the "
                   "parameters listed in `02-Design/design.md`.\n3. Step 2 is a placeholder: the owner or the AE "
                   "developer runs it, UAT first. This package does not publish anything.")
        return standalone, from_ae
    cmd = "java -jar %s --config <%s>" % (jar, props)
    standalone = ("```\n%s\n```\n\n`<%s>` is the properties file the owner prepares for the target environment "
                  "(parameters in `02-Design/design.md`). Secrets are not in that file: they come from the `AF_*` "
                  "environment variables named there. Exit codes: 0 Complete, 2 Diverted, 1 Failure.\n\n"
                  "Rebuild from source: `mvnw -q -B -DskipTests package` in `03-Implementation/%s/`."
                  % (cmd, props, target))
    from_ae = ("Placeholder, not generated and not tested here: add a Shell/Process step to an AE workflow that runs "
               "the same command `%s` on the runner machine, and map its exit code (0 Complete, 2 Diverted, "
               "1 Failure) to the workflow result. The owner or the AE developer builds and tests this step, UAT first."
               % cmd)
    return standalone, from_ae


def _open_items(root, sdoc):
    items = []
    try:
        with open(os.path.join(root, "02-Design", "requirements.md"), "r", encoding="utf-8-sig") as f:
            for r in afcore.parse_id_table(f.read(), "Q"):
                items.append("- %s: %s" % (r["id"], _cell(r["cells"][1] if len(r["cells"]) > 1 else "")))
    except OSError:
        pass
    for q in sdoc.get("open_questions") or []:
        if isinstance(q, dict):
            items.append("- %s: %s" % (q.get("id", "Q-?"), _cell(q.get("text") or q.get("question") or "")))
    return "\n".join(items) if items else "None recorded."


def _render(template, values):
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text if text.endswith("\n") else text + "\n")


KB_PROPOSALS = """# Knowledge-base proposals: {project}

Written at the end of the project. The owner decides what moves into a domain skill (shape: `SKILL.md`,
`references/overview.md`, `ui-reference.md`, `playbook.md`, `module_catalog.md`); the factory never edits one.

## New locators

## Quirks

## Reusable modules

## Corner cases
"""


def package(project_root):
    root = os.path.abspath(project_root)
    try:
        state = af_state.load(root)
    except af_state.StateError as e:
        return [_err("PF1", "af-state.json", str(e))]
    if state["phase"] != "final":
        return [_err("PF1", "af-state.json", "phase is '%s', not 'final'" % state["phase"])]

    findings = []
    latest = _latest_results(root)
    results = None
    if latest is None or not os.path.isfile(os.path.join(latest[1], "results.json")):
        findings.append(_err("PF2", "04-Testing", "no results.json in the latest test iteration"))
    else:
        rp = os.path.join(latest[1], "results.json")
        rel = "04-Testing/iteration-%d/results.json" % latest[0]
        try:
            results = _read_json(rp)
        except (OSError, ValueError):
            findings.append(_err("PF2", rel, "results.json cannot be read"))
        else:
            if not isinstance(results, dict) or results.get("verdict") != "PASS":
                v = results.get("verdict") if isinstance(results, dict) else None
                findings.append(_err("PF2", rel, "verdict is %s, not PASS" % (v if isinstance(v, str) else "missing")))
                results = None
            elif any(f.severity == "error" for f in
                     validate_contract.validate_results(results)):
                findings.append(_err("PF2", rel, "results.json is not a valid af-results/1 document"))
                results = None

    tr = trace_check.trace(root)
    if tr:
        findings.append(_err("PF3", "02-Design", "trace_check reports %s" % _codes_summary(tr)))
    lk = leak_check.check(root)
    no_recordings = set(state["input_modes"]) <= {"brd", "stepdoc"}
    if no_recordings and lk and all(f.code == "LK2" for f in lk):
        lk = []
    else:
        no_recordings = False
    if lk:
        findings.append(_err("PF4", "01-Resources", "leak_check reports %s" % _codes_summary(lk)))

    art = _artefact(root, state["target"])
    if art is None:
        findings.append(_err("PF5", "03-Implementation/%s" % state["target"],
                             "no artefact: %s" % ("project folder missing or empty" if state["target"] == "ae"
                                                  else "no shaded jar in target/ (run mvnw package)")))
    if findings:
        return findings

    final = os.path.join(root, FINAL_DIR)
    os.makedirs(final, exist_ok=True)
    target = state["target"]
    kind, name = art
    src = os.path.join(root, "03-Implementation", target)
    for e in list(os.scandir(final)):   # artefacts of an earlier run: another jar name, an ae/ folder
        if (e.is_file() and e.name.endswith(".jar") and not (kind == "jar" and e.name == name)) \
                or (e.is_dir() and e.name == "ae" and kind != "dir"):
            if e.is_dir():
                shutil.rmtree(e.path)
            else:
                os.remove(e.path)
    if kind == "jar":
        shutil.copy2(os.path.join(src, "target", name), os.path.join(final, name))
        package_files = ["`%s` (the shaded jar)" % name]
    else:
        dst = os.path.join(final, "ae")
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        package_files = ["`ae/` (the AE project folder)"]
    package_files += ["`final-report.md`", "`traceability.md`", "`kb-proposals.md`"]

    design = os.path.join(root, "02-Design")
    cases = [c for c in (_read_json(os.path.join(design, "test-cases.json")).get("cases") or [])
             if isinstance(c, dict)]
    sdoc = _read_json(os.path.join(design, "step-document.json"))
    with open(os.path.join(design, "requirements.md"), "r", encoding="utf-8-sig") as f:
        req_rows = afcore.parse_id_table(f.read(), "REQ")
    res = results.get("cases") or {}
    methods = _test_methods(root, target)
    project = state["project"]
    counts = {}
    for c in cases:
        st = TC_STATUS.get(res.get(c["id"]), "not run")
        counts[st] = counts.get(st, 0) + 1
    summary = "%d requirements, %d test cases (%s)." % (
        len(req_rows), len(cases), ", ".join("%d %s" % (n, s) for s, n in sorted(counts.items())))

    modules = [m for m in (sdoc.get("modules") or []) if isinstance(m, dict)]
    modules_table = _table(["Module", "Name", "Role", "Steps"],
                           [(m.get("id", ""), m.get("name", ""), m.get("role", ""), len(m.get("steps") or []))
                            for m in modules])
    tc_table = _table(["TC", "Title", "Priority", "Result"],
                      [(c["id"], c.get("title", ""), c.get("priority", ""), TC_STATUS.get(res.get(c["id"]), "not run"))
                       for c in cases])
    tech = ("Target **%s**, set at the design gate. The scored comparison and the facts it rests on are in "
            "`02-Design/design.md` (section 2) and `02-Design/tech-facts.json`." % target)
    props = "properties file"
    standalone, from_ae = _run_sections(target, name if kind == "jar" else "", props)
    values = {
        "project": project, "target": target, "iteration": str(latest[0]), "verdict": results["verdict"],
        "summary": summary, "technology_decision": tech, "modules_table": modules_table, "tc_table": tc_table,
        "environment": _environment_text(results.get("environment")),
        "does_not_prove": _layer_rows(target, results.get("environment")) + (
            chr(10) * 2 + "Leak check: nothing checked (no journey or page)." if no_recordings else ""),
        "run_standalone": standalone, "run_from_ae": from_ae,
        "open_items": _open_items(root, sdoc), "package_files": "\n".join("- " + p for p in package_files),
    }
    with open(TEMPLATE, "r", encoding="utf-8-sig") as f:
        _write(os.path.join(final, "final-report.md"), _render(f.read(), values))

    steps_by_req = {}
    for m in modules:
        for st in m.get("steps") or []:
            for r in st.get("reqs") or []:
                steps_by_req.setdefault(r, []).append(st.get("id", ""))
    rows = []
    for r in req_rows:
        rid = r["id"]
        covering = [c for c in cases if rid in (c.get("reqs") or [])]
        steps = ", ".join(steps_by_req.get(rid, [])) or "-"
        if not covering:
            rows.append((rid, "-", steps, "-", "-"))
        for c in covering:
            rows.append((rid, c["id"], steps, ", ".join(methods.get(c["id"], [])) or "-",
                         TC_STATUS.get(res.get(c["id"]), "not run")))
    tr_text = ("# Traceability: %s\n\nRequirement to test case to step to test method to result "
               "(iteration %d, verdict %s).\n\n%s\n"
               % (project, latest[0], results["verdict"],
                  _table(["REQ", "TC", "Step", "Test method", "Result"], rows)))
    _write(os.path.join(final, "traceability.md"), tr_text)
    _write(os.path.join(final, "kb-proposals.md"), KB_PROPOSALS.format(project=project))
    return []


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 1:
        print("usage: package_final.py <project_root>", file=sys.stderr)
        return 1
    root = argv[0]
    findings = package(root)
    if findings:
        afcore.report(findings)
        return 1
    try:
        state = af_state.load(root)
        af_state.advance(state, "done")
        af_state.save(root, state)
    except (af_state.StateError, OSError) as e:
        print("PF1 error af-state.json: %s" % e)
        return 1
    print("packaged: %s" % af_state.summary(state))
    return 0


if __name__ == "__main__":
    sys.exit(main())
