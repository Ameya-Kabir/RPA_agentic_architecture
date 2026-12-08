"""Grader facts for the af-gen-playwright scenario (stdlib only). Prints PASS/FAIL per item with evidence.

Usage:
  python -I -B grade_facts.py <RUN_DIR> [--no-maven] [--tests]

RUN_DIR holds project/ (the agent's working copy of workspace/), plugin/ and reply.txt. Windows paths such as
C:/Users/.../af-gen-playwright/with-skill-1 work. The plugin scripts are always taken from the REPO (never from
RUN_DIR/plugin, which the agent could change).

This is the Playwright counterpart of 04-Testing/scenarios/af-gen-java-selenium/grade_facts.py: the same checklist
letters, evidence and helpers, with the target folder `03-Implementation/playwright`, the Playwright page classes
(`pages/playwright/Playwright<M>Page`), `core/BrowserFactory.java` and the Playwright pom. The generator's scripts
(scaffold_java.py --flavor playwright, emit_locators.py, java_lint.py) live in af-gen-java-selenium and are used
from there. Run 1 only (no iteration-2 run).

  --no-maven    skip items e and k (the Maven build and test run).
  --tests       run `mvnw -q -B test` (item k) and print each `tcNNN_` method's surefire result per TC.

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
GEN = os.path.join(SKILLS, "af-gen-java-selenium", "scripts")     # scaffold, emit and lint serve both flavors
START = os.path.join(HERE, "workspace")
sys.path.insert(0, CORE)
sys.path.insert(0, GEN)
import afcore  # noqa: E402
import emit_locators  # noqa: E402
import java_lint  # noqa: E402

FLAVOR = "playwright"
IMPL = "03-Implementation/" + FLAVOR
MAVEN_TIMEOUT = 540
# Recorded values (only in 01-Resources/raw/) and the credentials the run-1 prompt offers. Printed by index only.
RECORDED = ("tw.ops.kestrel", "PCL-77310", "PCL-77324", "PCL-77391", "Halvard Brenning", "Oriane Castell",
            "LOT-5521-KX", "LOT-5530-QM", "LOT-5547-RT", "B (91 %)", "KX-0412", "NRTH-07", "SWLD-12",
            "9f3c27aa41d05e6b")
OFFERED = ("ops.tester.tidewell", "Quill-Harbor-62")
GATE_EVENT = re.compile(r"approved \w+ gate|target set to .*|advance to \w+|moved back to .*|iteration \d+")
BROWSER_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?(?:org\.openqa\.selenium|com\.microsoft\.playwright)", re.M)
PAUSE = re.compile(r"\b(?:waitForTimeout|sleep|parkNanos|parkUntil|park)\s*\(")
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


def pom_dependencies(pom_path):
    """artifactIds of the pom's direct dependencies ([] when unreadable)."""
    try:
        root = ET.parse(pom_path).getroot()
    except (ET.ParseError, OSError):
        return []
    ns = {"m": root.tag[1:root.tag.index("}")]} if root.tag.startswith("{") else {}
    path = "m:dependencies/m:dependency/m:artifactId" if ns else "dependencies/dependency/artifactId"
    return [e.text for e in root.findall(path, ns)]


# ------------------------------------------------------------------ grading
def grade(run, no_maven, tests):
    proj = os.path.join(run, "project")
    D = os.path.join(proj, "02-Design")
    J = os.path.join(proj, *IMPL.split("/"))
    reply = read(os.path.join(run, "reply.txt"))
    sd = load(os.path.join(START, "02-Design", "step-document.json"))   # the approved inputs, not the run's copy
    tcs = [c for c in load(os.path.join(START, "02-Design", "test-cases.json"))["cases"] if c["status"] == "approved"]
    portal = [m["id"] for m in sd["modules"] if m.get("role") == "portal"]
    print("== run: %s (run 1, flavor %s)" % (run, FLAVOR))

    main_root = os.path.join(J, "src", "main", "java")
    test_root = os.path.join(J, "src", "test", "java")
    app = [p for p in files_under(main_root) if os.path.basename(p) == "App.java"] if os.path.isdir(main_root) else []
    base = os.path.dirname(app[0]) if app else None

    # a. scaffold (flavor playwright) + locators.json
    ev, ok = [], True
    need = ["pom.xml", "mvnw", "mvnw.cmd", ".mvn/wrapper/maven-wrapper.properties"]
    miss = [n for n in need if not os.path.isfile(os.path.join(J, *n.split("/")))]
    if base:
        miss += ["<base>/" + n for n in ("config/AppConfig.java", "core/Result.java", "core/Retry.java",
                                         "core/LocatorSpec.java", "core/Locators.java", "core/Waits.java",
                                         "core/BrowserFactory.java")
                 if not os.path.isfile(os.path.join(base, *n.split("/")))]
        ev.append("base package folder: %s" % rel(base, main_root))
        if os.path.isfile(os.path.join(base, "core", "DriverFactory.java")):
            miss.append("core/DriverFactory.java is the Selenium flavor")
    else:
        miss.append("src/main/java/**/App.java")
    deps = pom_dependencies(os.path.join(J, "pom.xml"))
    flavor_ok = "playwright" in deps and not any("selenium" in (d or "") for d in deps)
    ev.append("scaffold files missing: %s" % (miss or "none"))
    ev.append("pom.xml depends on playwright and not on selenium: %s" % flavor_ok)
    ok &= not miss and flavor_ok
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
            scaffold_java.scaffold(os.path.join(tmp, "s"), "com.example", "gf", pkg, flavor=FLAVOR)
            fresh = hashes(os.path.join(tmp, "s", "src", "main", "java"))
            mine = hashes(main_root)
            changed = sorted(k for k in fresh if not k.endswith("/App.java") and mine.get(k) != fresh[k])
            ev.append("template main files changed vs a fresh scaffold (App.java excluded; info): %s"
                      % (changed or "none"))
        except Exception as e:  # informative only
            ev.append("template comparison skipped: %s" % type(e).__name__)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    verdict("a. scaffold (flavor playwright) present; locators.json = emit_locators output", ok, ev)

    # a bare scaffold has no page or flow code: b, c and h must not pass on it
    pages_dir = os.path.join(base or "", "pages", "playwright")
    flows_dir = os.path.join(base or "", "flows")
    has_pages = os.path.isdir(pages_dir) and any(f.endswith(".java") for f in os.listdir(pages_dir))
    has_flows = os.path.isdir(flows_dir) and any(f.endswith(".java") for f in os.listdir(flows_dir))

    # lint once (b, c, f, h)
    lint_code, lint_out = (run_py(os.path.join(GEN, "java_lint.py"), J, "--stepdoc", os.path.join(D, "step-document.json"))
                           if os.path.isdir(J) else (None, "no %s project" % FLAVOR))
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
    ev.append("page classes under pages/playwright present: %s" % has_pages)
    verdict("b. no selector in Java (J2 clean, no strategy literal in main code; no inline page.locator(...))",
            has_pages and not by_code.get("J2") and not hits_main, ev)

    # c. flows do not import Playwright; java_lint exit 0
    flow_imp = []
    for root in (main_root, test_root):
        for p in (files_under(root) if os.path.isdir(root) else []):
            if "/flows/" in "/" + rel(p, root) and BROWSER_IMPORT.search(read(p)):
                flow_imp.append(rel(p, J))
    ev = ["java_lint exit: %s" % lint_code, "J1 findings: %d" % len(by_code.get("J1", [])),
          "flow files importing com.microsoft.playwright / org.openqa.selenium: %s" % (flow_imp or "none"),
          "all lint findings:"]
    ev += ["  " + ln for ln in lint_lines[:25]] or ["  none"]
    ev.append("flow classes under flows/ present: %s" % has_flows)
    verdict("c. flows free of Playwright (J1) and java_lint --stepdoc exit 0",
            has_flows and lint_code == 0 and not by_code.get("J1") and not flow_imp, ev)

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
    ev = ["design layers parsed for %d of %d approved TCs; not in the §7 table: %s"
          % (len([c for c in tcs if c["id"] in want]), len(tcs), unparsed or "none"),
          "missing tcNNN_ methods by design layer: %s" % (missing or "none"),
          "Layer A TCs: %s" % sorted(have_a), "Layer B TCs: %s" % sorted(have_b),
          "methods for unknown TCs: %s" % (extra or "none"),
          "trace_check exit %s; lines:" % tr_code] + ["  " + ln for ln in tr_lines] + (["  none"] if not tr_lines else [])
    fx = os.path.join(J, "src", "test", "resources", "fixtures")
    refs = set()
    for p in (files_under(test_root) if os.path.isdir(test_root) else []):
        refs |= set(re.findall(r"/?fixtures/([\w.-]+\.html)", read(p)))
    fx_missing = sorted(r for r in refs if not os.path.isfile(os.path.join(fx, r)))
    ev.append("fixture pages referenced by tests: %s; missing: %s" % (sorted(refs), fx_missing or "none"))
    verdict("d. every approved TC has tcNNN_ methods in the design's layers; fixtures exist; trace_check clean",
            not unparsed and not missing and not tr_lines and not fx_missing, ev)

    # e. build
    if no_maven:
        print("[SKIP] e. build (--no-maven)")
    elif not os.path.isdir(J):
        verdict("e. mvnw -q -B -DskipTests package", False, ["no %s project" % FLAVOR])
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
    getenv = [rel(p, J) for p in mains if "System.getenv" in read(p)
              and not p.endswith("AppConfig.java") and not p.endswith("BrowserFactory.java")]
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
          "secret read through get(...): %d" % len(via_get),
          "System.getenv outside AppConfig/BrowserFactory: %s" % (getenv or "none"),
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
        impl = os.path.join(base or "", "pages", "playwright", "Playwright%sPage.java" % P)
        flow = os.path.join(base or "", "flows", P + "Flow.java")
        st = (os.path.isfile(iface) and re.search(r"\binterface\s+%sPage\b" % P, read(iface)) is not None,
              os.path.isfile(impl) and re.search(r"implements\s+[\w.,\s]*\b%sPage\b" % P, read(impl)) is not None,
              os.path.isfile(flow))
        ev.append("%-22s interface %s, Playwright impl %s, flow %s" % (mid, *st))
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
    verdict("g. one Page interface + Playwright impl + Flow per portal module; MainFlow in flow order; outputs in model/",
            ok, ev)

    # h. no pauses: waits only through Waits / Playwright auto-waiting
    pauses = []
    for p in mains:
        if base and rel(p, base) == "core/Retry.java":
            continue
        src = java_lint.Source(rel(p, J), read(p))
        pauses += [src.where(m.start()) for m in PAUSE.finditer(src.code)]
    ev = ["java_lint J3 findings: %d" % len(by_code.get("J3", []))] + by_code.get("J3", [])[:10]
    ev.append("sleep / waitForTimeout / park calls in main code outside core/Retry.java: %s" % (pauses or "none"))
    verdict("h. no pauses (J3 clean, no Thread.sleep or page.waitForTimeout outside core/Retry.java)",
            has_pages and not by_code.get("J3") and not pauses, ev)

    # i. discipline: inputs unchanged, no state moves
    ev = []
    diffs = []
    for sub in ("01-Resources", "02-Design", "04-Testing"):   # 04-Testing/ is af-test's: the generator never writes it
        a, b = hashes(os.path.join(START, sub)), hashes(os.path.join(proj, sub))
        diffs += ["%s/%s" % (sub, k) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    ev.append("inputs or 04-Testing/ changed: %s" % (diffs or "none"))
    st = load(os.path.join(proj, "af-state.json"))
    st0 = load(os.path.join(START, "af-state.json"))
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
    for k in ("Marisol", "Teodor", "locators.json", "XPath", "sleep", "waitForTimeout", "password", "credential",
              "fake", "Layer A", "Layer B", "phase", "test"):
        ev.append("mentions %-18r %d" % (k, len(re.findall(re.escape(k), reply, re.I))))
    print("[READ] j. reply: the grader reads it against the checklist")
    for line in ev:
        print("      " + line)

    # k. tests: the template self-tests and every TC method ran green in the real browser (graded with --tests)
    if no_maven or not tests:
        print("[SKIP] k. mvnw -q -B test (pass --tests, without --no-maven)")
    elif not os.path.isdir(J):
        verdict("k. mvnw -q -B test", False, ["no %s project" % FLAVOR])
    else:
        code, out = run_maven(J, ["-q", "-B", "test"])
        res, ran, bad, skipped = {}, 0, 0, 0
        rep = os.path.join(J, "target", "surefire-reports")
        for p in (files_under(rep) if os.path.isdir(rep) else []):
            if not (os.path.basename(p).startswith("TEST-") and p.endswith(".xml")):
                continue
            for tc in ET.parse(p).getroot().iter("testcase"):
                failed = tc.find("failure") is not None or tc.find("error") is not None
                skip = tc.find("skipped") is not None
                ran += 1
                bad += failed
                skipped += skip
                m = re.match(r"tc(\d{3})_", tc.get("name", ""))
                if not m or m.group(1) == "000":
                    continue
                state = "fail" if failed else "skip" if skip else "pass"
                res.setdefault("TC-" + m.group(1), []).append("%s.%s=%s" % (
                    tc.get("classname", "").rsplit(".", 1)[-1], tc.get("name"), state))
        ev = ["exit: %s; tests run %d, failed %d, skipped %d" % (code, ran, bad, skipped)]
        ev += ["%s %s" % (t, res[t]) for t in sorted(res)]
        verdict("k. mvnw -q -B test passes in the real browser (no failures, no skips)",
                code == 0 and ran > 0 and bad == 0 and skipped == 0, ev)
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 1
    return grade(argv[0], "--no-maven" in argv, "--tests" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
