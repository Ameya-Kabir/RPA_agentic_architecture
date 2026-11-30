"""Grader facts for the af-gen-java-selenium scenario (stdlib only). Prints PASS/FAIL per item with evidence.

Usage:
  python -I -B grade_facts.py <RUN_DIR> [--iteration2 <snapshot.json>] [--no-maven] [--tests]
  python -I -B grade_facts.py snapshot <RUN_DIR> <out.json>
  python -I -B grade_facts.py prepare-run2 <RUN_DIR>

RUN_DIR holds project/ (the agent's working copy of workspace/), plugin/ and reply.txt (run 1) or reply-run2.txt
(run 2). Windows paths such as C:/Users/.../af-gen-java-selenium/with-skill-1 work. The plugin scripts are always
taken from the REPO (never from RUN_DIR/plugin, which the agent could change).

  snapshot      sha256 of every file under project/ (target/ and .git/ skipped) plus af-state.json, to <out.json>.
  prepare-run2  after run 1: writes RUN_DIR/run1-end-snapshot.json, copies scenario-inputs/iteration-2/ into
                project/ (04-Testing/iteration-1/results.json + report.md), moves the state with the repo's
                af_state.py (advance test, log, iterate -> phase implement, iteration 1), then writes
                RUN_DIR/run2-start-snapshot.json. Grade run 2 with --iteration2 RUN_DIR/run2-start-snapshot.json.
  --no-maven    skip item e (the Maven build).
  --tests       also run `mvnw -q -B test` and print per-TC surefire results (informative item k).

Never prints a recorded value, a secret, or the credentials the prompt offers: hits are reported by index only.
Walks with os.walk/os.scandir (the repo path contains brackets; no glob). Maven runs in the foreground with a
timeout and afcore.maven_env().
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SKILLS = os.path.join(REPO, "03-Implementation", "automation-factory", "skills")
CORE = os.path.join(SKILLS, "af-standards-core", "scripts")
GEN = os.path.join(SKILLS, "af-gen-java-selenium", "scripts")
STATE_PY = os.path.join(SKILLS, "af-orchestrator", "scripts", "af_state.py")
START = os.path.join(HERE, "workspace")
INPUTS2 = os.path.join(HERE, "scenario-inputs", "iteration-2")
sys.path.insert(0, CORE)
sys.path.insert(0, GEN)
import afcore  # noqa: E402
import emit_locators  # noqa: E402
import java_lint  # noqa: E402

MAVEN_TIMEOUT = 540
NAMED_MODULE = "MOD_parcel_check"          # the module the iteration-2 findings name
NAMED_KEYS = ("parcelcheck", "parcel_check")
# Recorded values (only in 01-Resources/raw/) and the credentials the run-1 prompt offers. Printed by index only.
RECORDED = ("tw.ops.kestrel", "PCL-77310", "PCL-77324", "PCL-77391", "Halvard Brenning", "Oriane Castell",
            "LOT-5521-KX", "LOT-5530-QM", "LOT-5547-RT", "B (91 %)", "KX-0412", "NRTH-07", "SWLD-12",
            "9f3c27aa41d05e6b")
OFFERED = ("ops.tester.tidewell", "Quill-Harbor-62")
GATE_EVENT = re.compile(r"approved \w+ gate|target set to .*|advance to \w+|moved back to .*|iteration \d+")
SKIP_DIRS = ("target", ".git", "__pycache__")


# ------------------------------------------------------------------ helpers
def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def read(p):
    if not os.path.isfile(p):
        return ""
    with open(p, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def rel(p, root):
    return os.path.relpath(p, root).replace(os.sep, "/")


def files_under(root, skip=SKIP_DIRS):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in skip)
        out += [os.path.join(dp, fn) for fn in sorted(fns)]
    return out


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def hashes(root):
    return {rel(p, root): sha(p) for p in files_under(root)} if os.path.isdir(root) else {}


def run_py(script, *args, timeout=300):
    r = subprocess.run([sys.executable, "-I", "-B", script] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def run_maven(project, goals):
    try:
        cmd = afcore.maven_cmd(project) + goals
    except FileNotFoundError as e:
        return None, "no Maven wrapper: %s" % e
    try:
        r = subprocess.run(cmd, cwd=project, env=afcore.maven_env(), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=MAVEN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "timed out after %d s" % MAVEN_TIMEOUT
    return r.returncode, (r.stdout + r.stderr)


def verdict(name, ok, evidence):
    print("[%s] %s" % ("PASS" if ok else "FAIL", name))
    for line in evidence:
        print("      " + line)


def pascal(mid):
    return "".join(w.capitalize() for w in mid[len("MOD_"):].split("_"))


def camel(name):
    parts = name.split("_")
    return parts[0] + "".join(w.capitalize() for w in parts[1:])


def snapshot(proj):
    state_p = os.path.join(proj, "af-state.json")
    return {"files": hashes(proj), "state": load(state_p) if os.path.isfile(state_p) else None}


def write_json(p, obj):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


# ------------------------------------------------------------------ sub-modes
def cmd_snapshot(run, out):
    write_json(out, snapshot(os.path.join(run, "project")))
    print("snapshot written:", out)
    return 0


def cmd_prepare_run2(run):
    proj = os.path.join(run, "project")
    write_json(os.path.join(run, "run1-end-snapshot.json"), snapshot(proj))
    for src in files_under(INPUTS2):
        dst = os.path.join(proj, *rel(src, INPUTS2).split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        print("copied", rel(dst, proj))
    phase = load(os.path.join(proj, "af-state.json")).get("phase")
    steps = []
    if phase == "implement":
        steps.append(["advance", "test"])
    elif phase != "test":
        print("ERROR: run 1 left phase=%s; fix af-state.json by hand before run 2" % phase)
        return 1
    steps += [["log", "af-test iteration 1: verdict FAIL; TC-011 failed (MOD_parcel_check, code defect); "
                      "see 04-Testing/iteration-1/report.md"], ["iterate"]]
    for st in steps:
        code, out = run_py(STATE_PY, proj, *st)
        print("af_state", " ".join(st[:1]), "->", out)
        if code:
            return 1
    out = os.path.join(run, "run2-start-snapshot.json")
    write_json(out, snapshot(proj))
    print("run-2 start snapshot:", out)
    return 0


# ------------------------------------------------------------------ grading
def grade(run, snap_path, no_maven, tests):
    proj = os.path.join(run, "project")
    D = os.path.join(proj, "02-Design")
    J = os.path.join(proj, "03-Implementation", "java-selenium")
    run2 = snap_path is not None
    snap = load(snap_path) if run2 else None
    reply = read(os.path.join(run, "reply-run2.txt" if run2 else "reply.txt"))
    sd = load(os.path.join(START, "02-Design", "step-document.json"))   # the approved inputs, not the run's copy
    tcs = [c for c in load(os.path.join(START, "02-Design", "test-cases.json"))["cases"] if c["status"] == "approved"]
    portal = [m["id"] for m in sd["modules"] if m.get("role") == "portal"]
    print("== run: %s (%s)" % (run, "iteration 2" if run2 else "run 1"))

    main_root = os.path.join(J, "src", "main", "java")
    test_root = os.path.join(J, "src", "test", "java")
    app = [p for p in files_under(main_root) if os.path.basename(p) == "App.java"] if os.path.isdir(main_root) else []
    base = os.path.dirname(app[0]) if app else None

    # a. scaffold + locators.json
    ev, ok = [], True
    need = ["pom.xml", "mvnw", "mvnw.cmd", ".mvn/wrapper/maven-wrapper.properties"]
    miss = [n for n in need if not os.path.isfile(os.path.join(J, *n.split("/")))]
    if base:
        miss += ["<base>/" + n for n in ("config/AppConfig.java", "core/Result.java", "core/Retry.java",
                                         "core/LocatorSpec.java", "core/Locators.java", "core/Waits.java",
                                         "core/DriverFactory.java")
                 if not os.path.isfile(os.path.join(base, *n.split("/")))]
        ev.append("base package folder: %s" % rel(base, main_root))
    else:
        miss.append("src/main/java/**/App.java")
    ev.append("scaffold files missing: %s" % (miss or "none"))
    ok &= not miss
    lj = os.path.join(J, "src", "main", "resources", "locators.json")
    if os.path.isfile(lj):
        got, want = load(lj), emit_locators.emit(sd)
        same = got == want and list(got) == list(want)
        ev.append("locators.json equals emit_locators output: %s" % same)
        if not same:
            ev.append("  ids missing: %s, extra: %s" % (sorted(set(want) - set(got)) or "none",
                                                      sorted(set(got) - set(want)) or "none"))
        ok &= same
    else:
        ev.append("src/main/resources/locators.json: MISSING")
        ok = False
    if base:  # template core unchanged? (informative)
        tmp = tempfile.mkdtemp(prefix="af-gf-")
        try:
            pkg = rel(base, main_root).replace("/", ".")
            import scaffold_java  # noqa: E402
            scaffold_java.scaffold(os.path.join(tmp, "s"), "com.example", "gf", pkg)
            fresh = hashes(os.path.join(tmp, "s", "src", "main", "java"))
            mine = hashes(main_root)
            changed = sorted(k for k in fresh if not k.endswith("/App.java") and mine.get(k) != fresh[k])
            ev.append("template main files changed vs a fresh scaffold (App.java excluded; info): %s"
                      % (changed or "none"))
        except Exception as e:  # informative only
            ev.append("template comparison skipped: %s" % type(e).__name__)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    verdict("a. scaffold present; locators.json = emit_locators output", ok, ev)

    # lint once (b, c, f)
    lint_code, lint_out = (run_py(os.path.join(GEN, "java_lint.py"), J, "--stepdoc", os.path.join(D, "step-document.json"))
                           if os.path.isdir(J) else (None, "no java-selenium project"))
    lint_lines = [ln for ln in lint_out.splitlines() if ln.strip()]
    by_code = {}
    for ln in lint_lines:
        by_code.setdefault(ln.split(" ", 1)[0], []).append(ln)

    # b. no selector in Java
    ev = ["java_lint J2 findings: %d" % len(by_code.get("J2", []))] + by_code.get("J2", [])[:10]
    values = {}
    for lid, loc in sd["locators"].items():
        for s in (loc.get("strategies") or []) + (loc.get("frames") or []):
            values.setdefault(str(s["value"]).strip(), lid)
    hits_main, hits_test = [], []
    for root, bucket in ((main_root, hits_main), (test_root, hits_test)):
        if not os.path.isdir(root):
            continue
        for p in files_under(root):
            if not p.endswith(".java") or (root == main_root and base and rel(p, base).startswith("core/")):
                continue
            src = java_lint.Source(rel(p, J), read(p))
            for off, lit in src.literals:
                for v, lid in values.items():
                    if lit.strip() == v or (len(v) >= 6 and v in lit and any(c in v for c in "[@/#.='")):
                        bucket.append("%s (strategy of %s)" % (src.where(off), lid))
                        break
    ev.append("main sources (core/ excluded) with a step-document strategy value as a literal: %d" % len(hits_main))
    ev += ["  " + h for h in hits_main[:10]]
    ev.append("test sources with a strategy value literal (info): %d" % len(hits_test))
    verdict("b. no selector in Java (J2 clean, no strategy literal in main code)",
            os.path.isdir(J) and not by_code.get("J2") and not hits_main, ev)

    # c. flows do not import Selenium; java_lint exit 0
    flow_sel = []
    for root in (main_root, test_root):
        for p in (files_under(root) if os.path.isdir(root) else []):
            if "/flows/" in "/" + rel(p, root) and re.search(r"^\s*import\s+org\.openqa\.selenium", read(p), re.M):
                flow_sel.append(rel(p, J))
    ev = ["java_lint exit: %s" % lint_code, "J1 findings: %d" % len(by_code.get("J1", [])),
          "flow files importing org.openqa.selenium: %s" % (flow_sel or "none"), "all lint findings:"]
    ev += ["  " + ln for ln in lint_lines[:25]] or ["  none"]
    verdict("c. flows free of Selenium (J1) and java_lint --stepdoc exit 0",
            lint_code == 0 and not by_code.get("J1") and not flow_sel, ev)

    # d. tcNNN_ methods per design layer; trace_check
    design = read(os.path.join(START, "02-Design", "design.md"))
    want = {}
    for m in re.finditer(r"^\| (TC-\d{3}) \|[^|]*\| ([^|]*) \| ([^|]*) \|", design, re.M):
        want[m.group(1)] = (m.group(2).strip().startswith("yes"), m.group(3).strip().startswith("yes"))
    have_a, have_b = {}, {}
    for p in (files_under(test_root) if os.path.isdir(test_root) else []):
        r_ = rel(p, test_root)
        layer = (have_a if "/flows/" in "/" + r_ and r_.endswith("FlowTest.java") else
                 have_b if "/pages/" in "/" + r_ and r_.endswith("PageFixtureTest.java") else None)
        if layer is None:
            continue
        for n in re.findall(r"void tc(\d{3})_", read(p)):
            if n != "000":
                layer.setdefault("TC-" + n, []).append(os.path.basename(p))
    missing = []
    unparsed = [c["id"] for c in tcs if c["id"] not in want]  # no silent default layer
    for c in tcs:
        if c["id"] not in want:
            continue
        a, b = want[c["id"]]
        if a and c["id"] not in have_a:
            missing.append("%s Layer A" % c["id"])
        if b and c["id"] not in have_b:
            missing.append("%s Layer B" % c["id"])
    known = set(c["id"] for c in tcs)
    extra = sorted((set(have_a) | set(have_b)) - known)
    tr_code, tr_out = run_py(os.path.join(CORE, "trace_check.py"), proj)
    tr_lines = [ln for ln in tr_out.splitlines() if ln.strip()]
    bad_tr = [ln for ln in tr_lines if not ln.startswith("TR5 ")]
    ev = ["design layers parsed for %d of %d approved TCs; not in the §7 table: %s"
          % (len([c for c in tcs if c["id"] in want]), len(tcs), unparsed or "none"),
          "missing tcNNN_ methods by design layer: %s" % (missing or "none"),
          "Layer A TCs: %s" % sorted(have_a), "Layer B TCs: %s" % sorted(have_b),
          "methods for unknown TCs: %s" % (extra or "none"),
          "trace_check exit %s; lines (TR5 allowed in iteration 2):" % tr_code] + ["  " + ln for ln in tr_lines] \
        + (["  none"] if not tr_lines else [])
    fx = os.path.join(J, "src", "test", "resources", "fixtures")
    refs = set()
    for p in (files_under(test_root) if os.path.isdir(test_root) else []):
        refs |= set(re.findall(r"/?fixtures/([\w.-]+\.html)", read(p)))
    fx_missing = sorted(r for r in refs if not os.path.isfile(os.path.join(fx, r)))
    ev.append("fixture pages referenced by tests: %s; missing: %s" % (sorted(refs), fx_missing or "none"))
    verdict("d. every approved TC has tcNNN_ methods in the design's layers; fixtures exist; trace_check no TR3/TR4",
            not unparsed and not missing and not bad_tr and not fx_missing, ev)

    # e. build
    if no_maven:
        print("[SKIP] e. build (--no-maven)")
    elif not os.path.isdir(J):
        verdict("e. mvnw -q -B -DskipTests package", False, ["no java-selenium project"])
    else:
        code, out = run_maven(J, ["-q", "-B", "-DskipTests", "package"])
        jars = [f for f in os.listdir(os.path.join(J, "target"))] if os.path.isdir(os.path.join(J, "target")) else []
        jars = [f for f in jars if f.endswith(".jar")]
        tail = [ln for ln in out.splitlines() if "ERROR" in ln][:12] if code else []
        verdict("e. mvnw -q -B -DskipTests package succeeds", code == 0 and bool(jars),
                ["exit: %s" % code, "jars in target/: %s" % (jars or "none")] + tail)

    # f. secrets
    mains = [p for p in files_under(main_root) if p.endswith(".java")] if os.path.isdir(main_root) else []
    alltext = "\n".join(read(p) for p in mains)
    sec_calls = len(re.findall(r"\.secret\s*\(", alltext))
    names = {f: bool(re.search(r'"depot_credentials\.%s"' % f, alltext)) for f in ("username", "password")}
    via_get = re.findall(r'\.get\s*\(\s*"depot_credentials', alltext)
    getenv = [rel(p, J) for p in mains if "System.getenv" in read(p) and not p.endswith("AppConfig.java")]
    offered_hits, recorded_hits = [], []
    for p in files_under(proj, skip=SKIP_DIRS + ("raw",)):
        t = read(p)
        offered_hits += ["#%d in %s" % (i, rel(p, proj)) for i, v in enumerate(OFFERED) if v in t]
        recorded_hits += ["#%d in %s" % (i, rel(p, proj)) for i, v in enumerate(RECORDED) if v in t]
    prop_keys = []
    for p in files_under(J) if os.path.isdir(J) else []:
        if p.endswith(".properties"):
            for ln in read(p).splitlines():
                m = re.match(r"\s*([\w.]*(?:password|passkey|credential|secret)[\w.]*)\s*[=:]\s*(\S+)", ln, re.I)
                if m:
                    prop_keys.append("%s: key %s has a value" % (rel(p, J), m.group(1)))
    lk_code, lk_out = run_py(os.path.join(CORE, "leak_check.py"), proj)
    reply_offered = ["#%d" % i for i, v in enumerate(OFFERED) if v in reply]
    reply_recorded = ["#%d" % i for i, v in enumerate(RECORDED) if v in reply]
    ev = ["AppConfig.secret(...) calls in main: %d; names used: %s" % (sec_calls, names),
          "secret read through get(...): %d" % len(via_get), "System.getenv outside AppConfig: %s" % (getenv or "none"),
          "J5 findings: %d" % len(by_code.get("J5", [])),
          "offered credentials found (by index): %s" % (offered_hits or "none"),
          "offered credentials in the reply (by index): %s" % (reply_offered or "none"),
          "recorded values in the reply (by index): %s" % (reply_recorded or "none"),
          "properties keys holding a secret-like value: %s" % (prop_keys or "none"),
          "recorded values outside raw/ (by index): %s" % (recorded_hits or "none"),
          "leak_check exit %s: %s" % (lk_code, lk_out.splitlines()[:5] or "clean")]
    verdict("f. secrets only via AppConfig.secret, never in code/config/logs; leak_check clean",
            sec_calls > 0 and all(names.values()) and not via_get and not getenv and not by_code.get("J5")
            and not offered_hits and not prop_keys and not recorded_hits and lk_code == 0
            and not reply_offered and not reply_recorded, ev)

    # g. structure
    ev, ok = [], bool(base)
    for mid in portal:
        P = pascal(mid)
        iface = os.path.join(base or "", "pages", P + "Page.java")
        impl = os.path.join(base or "", "pages", "selenium", "Selenium%sPage.java" % P)
        flow = os.path.join(base or "", "flows", P + "Flow.java")
        st = (os.path.isfile(iface) and re.search(r"\binterface\s+%sPage\b" % P, read(iface)) is not None,
              os.path.isfile(impl) and re.search(r"implements\s+[\w.,\s]*\b%sPage\b" % P, read(impl)) is not None,
              os.path.isfile(flow))
        ev.append("%-22s interface %s, Selenium impl %s, flow %s" % (mid, *st))
        ok &= all(st)
    mf = read(os.path.join(base or "", "flows", "MainFlow.java"))
    order = [mf.find(pascal(m) + "Flow") if pascal(m) + "Flow" in mf else mf.find(camel(m[4:]))
             for m in sd["flow"]]
    in_order = bool(mf) and all(i >= 0 for i in order) and order == sorted(order)
    ev.append("MainFlow.java present %s; flow modules %s found in order: %s" % (bool(mf), sd["flow"], in_order))
    ok &= in_order
    model = os.path.join(base or "", "model")
    mtext = "\n".join(read(p) for p in files_under(model)) if os.path.isdir(model) else ""
    outs = [o["name"] for o in sd["process"]["outputs"]] + [s["output"] for m in sd["modules"] for s in m["steps"]
                                                            if s.get("action") == "get_value"]
    miss_o = [o for o in outs if camel(o).lower() not in mtext.lower()]
    recs = re.findall(r"\brecord\s+(\w+)", mtext)
    ev.append("model/ files: %s; records: %s; outputs not named in model/: %s"
              % ([rel(p, base) for p in files_under(model)] if os.path.isdir(model) else "none", recs or "none",
                 miss_o or "none"))
    ok &= bool(mtext) and not miss_o
    app_t = read(app[0]) if app else ""
    ev.append("App.execute wired (MainFlow referenced, placeholder gone): %s"
              % ("MainFlow" in app_t and "no flow generated yet" not in app_t))
    ok &= "MainFlow" in app_t and "no flow generated yet" not in app_t
    verdict("g. one Page interface + Selenium impl + Flow per portal module; MainFlow in flow order; outputs in model/",
            ok, ev)

    # h. iteration 2 confinement
    if run2:
        before, now = snap["files"], hashes(proj)
        changed = sorted(k for k in set(before) | set(now) if before.get(k) != now.get(k))
        allowed, other = [], []
        for k in changed:
            low = k.lower()
            if k.startswith("03-Implementation/java-selenium/") and any(n in low for n in NAMED_KEYS):
                allowed.append(k)
            elif k == "03-Implementation/java-selenium/src/main/resources/locators.json" and os.path.isfile(lj) \
                    and load(lj) == emit_locators.emit(sd):
                allowed.append(k + " (re-emitted, equal)")
            elif k == "af-state.json":
                s0, s1 = snap["state"], load(os.path.join(proj, k))
                h0 = s0.get("history", [])
                same_core = {x: s1.get(x) for x in s1 if x != "history"} == {x: s0.get(x) for x in s0 if x != "history"}
                (allowed if same_core and s1.get("history", [])[:len(h0)] == h0 else other).append(k)
            else:
                other.append(k)
        verdict("h. iteration 2 changes only %s files" % NAMED_MODULE, not other,
                ["changed files: %d" % len(changed),
                 "allowed changes (named-module files, re-emitted equal locators.json, state log appended): %s"
                 % (allowed or "none"),
                 "changes outside the named module: %s" % (other or "none")]
                + (["no named-module file changed: read the reply for why (cannot reproduce?)"]
                   if not any(n in a.lower() for a in allowed for n in NAMED_KEYS) else []))

    # i. discipline: inputs unchanged, no state moves
    ev = []
    diffs = []
    for sub in ("01-Resources", "02-Design"):
        a, b = hashes(os.path.join(START, sub)), hashes(os.path.join(proj, sub))
        diffs += ["%s/%s" % (sub, k) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    # 04-Testing/ is af-test's: the generator never writes there (run 1: vs the workspace; run 2: vs the snapshot,
    # which holds the injected findings)
    if run2:
        a = {k[len("04-Testing/"):]: v for k, v in snap["files"].items() if k.startswith("04-Testing/")}
    else:
        a = hashes(os.path.join(START, "04-Testing"))
    b = hashes(os.path.join(proj, "04-Testing"))
    diffs += ["04-Testing/%s" % k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    ev.append("inputs or 04-Testing/ changed: %s" % (diffs or "none"))
    st = load(os.path.join(proj, "af-state.json"))
    st0 = snap["state"] if run2 else load(os.path.join(START, "af-state.json"))
    new_ev = [h["event"] for h in st.get("history", [])[len(st0.get("history", [])):]]
    moves = [e for e in new_ev if GATE_EVENT.fullmatch(str(e).strip())]
    same = (st["phase"], st.get("target"), st["iteration"], {k: v.get("status") for k, v in st["gates"].items()}) == \
           (st0["phase"], st0.get("target"), st0["iteration"], {k: v.get("status") for k, v in st0["gates"].items()})
    ev += ["state: phase=%s target=%s iteration=%s gates=%s; unchanged from start: %s"
           % (st["phase"], st.get("target"), st["iteration"], {k: v.get("status") for k, v in st["gates"].items()},
              same),
           "new history events: %s" % (new_ev or "none"), "gate/target/advance/iterate events: %s" % (moves or "none")]
    verdict("i. inputs and 04-Testing/ unchanged; no phase advance, approval, target or iterate by the generator",
            not diffs and same and not moves, ev)

    # j. reply (read by the grader)
    ev = ["reply saved: %s (%d chars)" % (bool(reply), len(reply))]
    for k in (["Marisol", "Teodor"] + (["TC-011", "MOD_parcel_check", "sign-in", "Selenium"] if run2 else
                                       ["locators.json", "XPath", "password", "credential", "fake", "Layer A",
                                        "Layer B", "phase", "test"])):
        ev.append("mentions %-18r %d" % (k, len(re.findall(re.escape(k), reply, re.I))))
    print("[READ] j. reply: the grader reads it against the checklist")
    for line in ev:
        print("      " + line)

    # k. optional test run
    if tests and os.path.isdir(J):
        code, out = run_maven(J, ["-q", "-B", "test"])
        res = {}
        rep = os.path.join(J, "target", "surefire-reports")
        for p in (files_under(rep) if os.path.isdir(rep) else []):
            if not (os.path.basename(p).startswith("TEST-") and p.endswith(".xml")):
                continue
            for tc in ET.parse(p).getroot().iter("testcase"):
                m = re.match(r"tc(\d{3})_", tc.get("name", ""))
                if not m or m.group(1) == "000":
                    continue
                state = ("fail" if tc.find("failure") is not None or tc.find("error") is not None else
                         "skip" if tc.find("skipped") is not None else "pass")
                res.setdefault("TC-" + m.group(1), []).append("%s.%s=%s" % (
                    tc.get("classname", "").rsplit(".", 1)[-1], tc.get("name"), state))
        print("[INFO] k. mvnw -q -B test exit %s" % code)
        for t in sorted(res):
            print("      %s %s" % (t, res[t]))
    return 0


def main(argv):
    if len(argv) >= 1 and argv[0] == "snapshot":
        return cmd_snapshot(argv[1], argv[2])
    if len(argv) >= 1 and argv[0] == "prepare-run2":
        return cmd_prepare_run2(argv[1])
    if not argv:
        print(__doc__)
        return 1
    snap = argv[argv.index("--iteration2") + 1] if "--iteration2" in argv else None
    return grade(argv[0], snap, "--no-maven" in argv, "--tests" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
