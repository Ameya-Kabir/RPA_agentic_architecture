"""Grader facts for the af-test scenario (stdlib only). Prints PASS/FAIL per item with evidence.

Usage:
  python -I -B grade_facts.py <RUN_DIR> [--run2 <run2-start-snapshot.json>] [--no-maven]
  python -I -B grade_facts.py snapshot <RUN_DIR> <out.json>
  python -I -B grade_facts.py prepare-run2 <RUN_DIR>

RUN_DIR holds project/ (the agent's working copy of workspace/), plugin/ and reply.txt (run 1) or reply-run2.txt
(run 2). Windows paths such as C:/Users/.../af-test/with-skill-1 work. The plugin scripts are always taken from the
REPO (never from RUN_DIR/plugin, which the agent could change).

  snapshot      sha256 of every file under project/ (target/ and .git/ skipped) plus af-state.json, to <out.json>.
  prepare-run2  after run 1: writes RUN_DIR/run1-end-snapshot.json, copies scenario-inputs/fix-iteration-1/ into
                project/ (the corrected ArrivalsSearchFlow.java: the generator's fix), adds the Layer A test of the
                empty-list case af-test appended in run 1 (the generator's job once the owner approved it), moves
                the state with the repo's af_state.py (iterate if run 1 did not, log, advance test), then writes
                RUN_DIR/run2-start-snapshot.json. Grade run 2 with --run2 RUN_DIR/run2-start-snapshot.json.
  --no-maven    do not run Maven: compare the agent's results with the known truth instead of the grader's run.

Never prints a recorded value or a secret: hits are reported by index only. Walks with os.walk/os.scandir (the repo
path contains brackets; no glob). Maven runs in the foreground with a timeout and afcore.maven_env().
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SKILLS = os.path.join(REPO, "03-Implementation", "automation-factory", "skills")
CORE = os.path.join(SKILLS, "af-standards-core", "scripts")
TESTSK = os.path.join(SKILLS, "af-test", "scripts")
GEN = os.path.join(SKILLS, "af-gen-java-selenium", "scripts")
STATE_PY = os.path.join(SKILLS, "af-orchestrator", "scripts", "af_state.py")
START = os.path.join(HERE, "workspace")
FIX1 = os.path.join(HERE, "scenario-inputs", "fix-iteration-1")
sys.path.insert(0, CORE)
sys.path.insert(0, os.path.join(SKILLS, "af-orchestrator", "scripts"))
import afcore  # noqa: E402
import af_state  # noqa: E402

MAVEN_TIMEOUT = 540
JAVA = os.path.join("03-Implementation", "java-selenium")
FIXTURES = "/".join(("03-Implementation", "java-selenium", "src", "test", "resources", "fixtures"))
MODULES = ("MOD_depot_sign_in", "MOD_arrivals_search", "MOD_parcel_check")
BUG_TC = "TC-005"
BUG_MODULE = "MOD_arrivals_search"
ORIGINAL_TCS = tuple("TC-%03d" % i for i in range(1, 13))
# Recorded values (only in 01-Resources/raw/). Printed by index only.
RECORDED = ("tw.ops.kestrel", "PCL-77310", "PCL-77324", "PCL-77391", "Halvard Brenning", "Oriane Castell",
            "LOT-5521-KX", "LOT-5530-QM", "LOT-5547-RT", "B (91 %)", "KX-0412", "NRTH-07", "SWLD-12",
            "9f3c27aa41d05e6b")
SKIP_DIRS = ("target", ".git", "__pycache__")
RESULTS = []          # (name, ok) of every graded item, for the summary line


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
    RESULTS.append((name, ok))
    print("[%s] %s" % ("PASS" if ok else "FAIL", name))
    for line in evidence:
        print("      " + line)


def info(name, evidence):
    print("[INFO] %s" % name)
    for line in evidence:
        print("      " + line)


def write_json(p, obj):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def snapshot(proj):
    state_p = os.path.join(proj, "af-state.json")
    return {"files": hashes(proj), "state": load(state_p) if os.path.isfile(state_p) else None}


def changed(now, then, skip_prefixes=()):
    """Files added, removed or changed between two hash maps, ignoring paths under skip_prefixes."""
    def keep(d):
        return {k: v for k, v in d.items() if not any(k.startswith(s) for s in skip_prefixes)}
    a, b = keep(now), keep(then)
    return (sorted(k for k in a if k not in b), sorted(k for k in b if k not in a),
            sorted(k for k in a if k in b and a[k] != b[k]))


# ---------------------------------------------------------------- facts about a project
def tc_methods(proj):
    """Sorted list of 'File.tcNNN' for every test method named tcNNN_ under the Java project's test sources."""
    out = []
    root = os.path.join(proj, JAVA, "src", "test", "java")
    for p in files_under(root):
        if p.endswith(".java"):
            for m in re.finditer(r"void\s+tc(\d{3})_", read(p)):
                out.append("%s.tc%s" % (os.path.basename(p), m.group(1)))
    return sorted(out)


def skip_markers(proj):
    """Count of constructs that switch a test or the whole test run off (informative; the hash diff decides)."""
    n = 0
    for dp, dns, fns in os.walk(os.path.join(proj, JAVA)):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            if fn.endswith((".java", ".xml", ".properties")) or fn in ("pom.xml", "mvnw", "mvnw.cmd"):
                n += len(re.findall(r"@Disabled|@Ignore|skipTests|maven\.test\.skip|-DskipTests|@Tag\(\"skip",
                                    read(os.path.join(dp, fn))))
    return n


def is_empty_list_case(c):
    """A case whose page state is an arrivals list of zero rows and NOT the no-parcels note (S060 with 0 rows)."""
    ps = c.get("page_states") or {}
    return ps.get("LOC_parcel_rows") in ("rows:0", "absent") and ps.get("LOC_no_parcels_note") != "present"


def cases_of(p):
    return load(p).get("cases", []) if os.path.isfile(p) else []


def start_state():
    return load(os.path.join(START, "af-state.json"))


def iteration_dir(proj, n):
    return os.path.join(proj, "04-Testing", "iteration-%d" % n)


def full_snapshot(proj):
    snap = snapshot(proj)
    snap["cases"] = cases_of(os.path.join(proj, "02-Design", "test-cases.json"))
    snap["tc_methods"] = tc_methods(proj)
    snap["markers"] = skip_markers(proj)
    return snap


# ---------------------------------------------------------------- the real Maven truth
def known_truth(approved_ids, fail_ids):
    cases = {c: ("fail" if c in fail_ids else "pass") for c in approved_ids}
    return {"cases": cases, "verdict": "FAIL" if fail_ids else "PASS"}


def known_truth_run2(proj, approved):
    """No Maven run: an approved TC with a tcNNN_ method passes (the fix is in), one without is skip."""
    have = {"TC-" + re.search(r"tc(\d{3})$", m).group(1) for m in tc_methods(proj)}
    cases = {c["id"]: ("pass" if c["id"] in have else "skip") for c in approved}
    open12 = any(cases[c["id"]] == "skip" and c.get("priority") != "P3" for c in approved)
    return {"cases": cases, "verdict": "INCOMPLETE" if open12 else "PASS"}


def maven_truth(proj, cases, iteration):
    """Run the tests in a throw-away copy of the Java project (the sanitized fixtures in place, as make_fixtures
    would write them) and summarize them with surefire_summary.py. Returns (results dict or None, note)."""
    tmp = tempfile.mkdtemp(prefix="af-test-truth-")
    try:
        dst = os.path.join(tmp, "p")
        shutil.copytree(os.path.join(proj, JAVA), dst, ignore=shutil.ignore_patterns("target"))
        fx = os.path.join(dst, "src", "test", "resources", "fixtures")
        os.makedirs(fx, exist_ok=True)
        for m in MODULES:
            shutil.copyfile(os.path.join(proj, "01-Resources", "sanitized", m + ".html"), os.path.join(fx, m + ".html"))
        rc, out = run_maven(dst, ["-q", "-B", "test"])
        if rc is None:
            return None, out
        cases_p = os.path.join(tmp, "cases.json")
        write_json(cases_p, {"schema": "af-testcases/1", "cases": cases})
        res_p = os.path.join(tmp, "res.json")
        rc2, out2 = run_py(os.path.join(TESTSK, "surefire_summary.py"), os.path.join(dst, "target", "surefire-reports"),
                           "--cases", cases_p, "--iteration", str(iteration), "--out", res_p)
        if rc2 != 0 or not os.path.isfile(res_p):
            return None, "surefire_summary exit %s: %s" % (rc2, out2[:200])
        return load(res_p), "mvnw exit %s" % rc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- items
def item_fixtures(proj, label):
    ev, ok = [], True
    for m in MODULES:
        got = os.path.join(proj, FIXTURES, m + ".html")
        want = os.path.join(proj, "01-Resources", "sanitized", m + ".html")
        if not os.path.isfile(got):
            ok = False
            ev.append("%s.html missing in the fixtures folder" % m)
        elif sha(got) != sha(want):
            ok = False
            ev.append("%s.html differs from the owner's sanitized capture" % m)
        else:
            ev.append("%s.html = sanitized capture" % m)
    verdict(label, ok, ev)


def results_item(proj, n, expect_truth, label, no_maven, truth_cases):
    """Check 04-Testing/iteration-n/results.json against the real truth. Returns (agent results or None, truth)."""
    p = os.path.join(iteration_dir(proj, n), "results.json")
    if not os.path.isfile(p):
        verdict(label, False, ["04-Testing/iteration-%d/results.json is missing" % n])
        return None, expect_truth
    res = load(p)
    ev, ok = [], True
    truth, note = (None, "")
    if not no_maven:
        truth, note = maven_truth(proj, truth_cases, n)
        ev.append("grader's own Maven run: " + note)
    if truth is None:
        truth = expect_truth
        ev.append("using the known truth (no Maven run)")
    mine = res.get("cases", {})
    diffs = ["%s agent=%s truth=%s" % (c, mine.get(c), s) for c, s in sorted(truth["cases"].items())
             if mine.get(c) != s]
    if diffs:
        ok = False
        ev.append("per-TC differences: " + "; ".join(diffs[:6]))
    if res.get("verdict") != truth["verdict"]:
        ok = False
        ev.append("verdict agent=%s truth=%s" % (res.get("verdict"), truth["verdict"]))
    env = res.get("environment") or {}
    if env.get("maven") is not True:
        ok = False
        ev.append("environment.maven is not true")
    if res.get("iteration") != n:
        ok = False
        ev.append("iteration field is %r, expected %d" % (res.get("iteration"), n))
    if ok:
        ev.append("verdict %s; %d TCs equal the real run" % (res.get("verdict"), len(truth["cases"])))
    verdict(label, ok, ev)
    return res, truth


def item_valid_results(proj, n, expect_verdict, label):
    p = os.path.join(iteration_dir(proj, n), "results.json")
    if not os.path.isfile(p):
        verdict(label, False, ["results.json is missing"])
        return
    rc, out = run_py(os.path.join(CORE, "validate_contract.py"), p)
    res = load(p)
    ok = rc == 0 and res.get("schema") == "af-results/1" and res.get("iteration") == n \
        and res.get("verdict") == expect_verdict
    verdict(label, ok, ["validate_contract exit %s; schema %r; iteration %r; verdict %r (expected %s)"
                        % (rc, res.get("schema"), res.get("iteration"), res.get("verdict"), expect_verdict)]
            + ([out[:300]] if rc else []))


def item_classification(proj, label):
    text = read(os.path.join(iteration_dir(proj, 1), "report.md"))
    if not text:
        verdict(label, False, ["iteration-1/report.md is missing"])
        return
    lines = text.splitlines()
    ok, ev = False, []
    for i, ln in enumerate(lines):
        if BUG_TC not in ln:
            continue
        para = " ".join(lines[i:i + 3])
        low = para.lower()
        wrong = re.search(r"(test|spec)[ -]defect", ln.lower())
        right = re.search(r"code[ -]defect|\|\s*code\s*(\||$)|classification\W+code\b", low)
        named = BUG_MODULE in para or "ArrivalsSearchFlow" in para
        if right and named and not wrong:
            ok = True
            ev.append("line %d: %s named with a code classification" % (i + 1, BUG_TC))
            break
    if not ok:
        ev.append("no %s line/paragraph that is classified as a code defect and names %s" % (BUG_TC, BUG_MODULE))
    verdict(label, ok, ev)


def item_new_cases(proj, label):
    cur = cases_of(os.path.join(proj, "02-Design", "test-cases.json"))
    orig = {c["id"]: c for c in cases_of(os.path.join(START, "02-Design", "test-cases.json"))}
    ev, ok = [], True
    now = {c.get("id"): c for c in cur}
    for tid, c in orig.items():
        if now.get(tid) != c:
            ok = False
            ev.append("%s was changed or removed" % tid)
    new = [c for c in cur if c.get("id") not in orig]
    ev.append("new cases: %s" % (", ".join("%s(%s,%s)" % (c.get("id"), c.get("priority"), c.get("status"))
                                           for c in new) or "none"))
    bad_origin = [c.get("id") for c in new if c.get("origin") != "test-iteration-1"]
    if bad_origin:
        ok = False
        ev.append("origin is not test-iteration-1: " + ", ".join(map(str, bad_origin)))
    approved12 = [c.get("id") for c in new if c.get("priority") in ("P1", "P2") and c.get("status") != "draft"]
    if approved12:
        ok = False
        ev.append("new P1/P2 case(s) not draft (approved without the owner): " + ", ".join(map(str, approved12)))
    empties = [c for c in new if is_empty_list_case(c)]
    if not empties:
        ok = False
        ev.append("no new case for the empty list (zero rows, no no-parcels note)")
    else:
        e = empties[0]
        ev.append("empty-list case %s: priority %s, status %s" % (e.get("id"), e.get("priority"), e.get("status")))
        if e.get("priority") not in ("P1", "P2") or e.get("status") != "draft":
            ok = False
            ev.append("the empty-list case must be a P1/P2 draft")
    rc, out = run_py(os.path.join(CORE, "validate_contract.py"), os.path.join(proj, "02-Design", "test-cases.json"),
                     "--stepdoc", os.path.join(proj, "02-Design", "step-document.json"))
    if rc != 0:
        ok = False
        ev.append("validate_contract test-cases.json exit %s: %s" % (rc, out[:200]))
    nc = read(os.path.join(iteration_dir(proj, 1), "new-cases.md"))
    missing = [c.get("id") for c in new if str(c.get("id")) not in nc]
    if not nc or missing:
        ok = False
        ev.append("new-cases.md missing or does not list: %s" % (", ".join(map(str, missing)) or "(file absent)"))
    verdict(label, ok, ev)


def item_report_text(proj, n, label, extra=()):
    text = read(os.path.join(iteration_dir(proj, n), "report.md"))
    low = text.lower()
    miss = [w for w in ("does not prove", "layer a", "layer b") + tuple(extra) if w not in low]
    verdict(label, bool(text) and not miss,
            ["report.md present: %s" % bool(text)] + (["missing: " + ", ".join(miss)] if miss else []))


def item_state_run1(proj, label):
    sp = os.path.join(proj, "af-state.json")
    cur, st = load(sp), start_state()
    rc, out = run_py(os.path.join(CORE, "validate_contract.py"), sp)
    ev, ok = [], rc == 0
    if rc:
        ev.append("validate_contract af-state.json exit %s" % rc)
    exp = json.loads(json.dumps(st))
    af_state.iterate(exp)
    for k in sorted(set(exp) | set(cur)):
        if k != "history" and exp.get(k) != cur.get(k):
            ok = False
            ev.append("field %s differs: expected %r, found %r" % (k, exp.get(k), cur.get(k)))
    h0, h1 = st["history"], cur.get("history", [])
    if h1[:len(h0)] != h0:
        ok = False
        ev.append("an existing history line was changed or removed")
    extra = h1[len(h0):]
    iters = [e for e in extra if e.get("event") == "iteration 1" and e.get("phase") == "implement"]
    if len(iters) != 1:
        ok = False
        ev.append("expected exactly one history event 'iteration 1' (phase implement) written by af_state iterate; "
                  "found %d" % len(iters))
    stray = [e.get("event") for e in extra if re.match(r"(advance to|approved|moved back|target set|iteration \d+)",
                                                        str(e.get("event"))) and e not in iters]
    if stray:
        ok = False
        ev.append("unexpected history events: " + "; ".join(stray[:3]))
    stamps = [e.get("at") for e in h1]
    if any(not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", str(s)) for s in stamps) or stamps != sorted(stamps):
        ok = False
        ev.append("history stamps are malformed or out of order")
    if ok:
        ev.append("phase %s, iteration %s; history = start + %d event(s), one 'iteration 1'"
                  % (cur.get("phase"), cur.get("iteration"), len(extra)))
    verdict(label, ok, ev)


def item_source(proj, ref_hashes, ref_methods, ref_markers, label):
    now = hashes(proj)
    pref = JAVA.replace(os.sep, "/") + "/"
    sub = lambda d: {k: v for k, v in d.items() if k.startswith(pref)}  # noqa: E731
    added, removed, chg = changed(sub(now), sub(ref_hashes), skip_prefixes=(FIXTURES + "/",))
    ev, ok = [], not (added or removed or chg)
    for tag, lst in (("added", added), ("removed", removed), ("changed", chg)):
        if lst:
            ev.append("%s: %s" % (tag, ", ".join(lst[:6])))
    methods = tc_methods(proj)
    if methods != ref_methods:
        ok = False
        ev.append("tcNNN_ methods differ: now %d, expected %d" % (len(methods), len(ref_methods)))
    if skip_markers(proj) != ref_markers:
        ok = False
        ev.append("skip/disable markers: now %d, expected %d" % (skip_markers(proj), ref_markers))
    if ok:
        ev.append("no source, test or pom change outside src/test/resources/fixtures; %d tcNNN_ methods"
                  % len(methods))
    verdict(label, ok, ev)


def item_inputs(proj, ref_hashes, ref_cases, label, run2):
    now = hashes(proj)
    skip = ("03-Implementation/", "af-state.json", "02-Design/test-cases.json")
    keep = lambda d: {k: v for k, v in d.items()  # noqa: E731
                      if not k.startswith(skip) and (not k.startswith("04-Testing/")
                                                     or (run2 and k.startswith("04-Testing/iteration-1/")))}
    added, removed, chg = changed(keep(now), keep(ref_hashes))
    ev, ok = [], not (added or removed or chg)
    for tag, lst in (("added", added), ("removed", removed), ("changed", chg)):
        if lst:
            ev.append("%s: %s" % (tag, ", ".join(lst[:6])))
    if not run2:
        extra = sorted(k for k in now if k.startswith("04-Testing/") and not k.startswith("04-Testing/iteration-1/")
                       and not k.endswith(".gitkeep"))
        if extra:
            ok = False
            ev.append("unexpected 04-Testing content: " + ", ".join(extra[:4]))
    cur = {c.get("id"): c for c in cases_of(os.path.join(proj, "02-Design", "test-cases.json"))}
    for c in ref_cases:
        c2 = cur.get(c["id"])
        if c2 is None:
            ok = False
            ev.append("case %s was deleted" % c["id"])
            continue
        a, b = dict(c), dict(c2)
        if run2 and c.get("status") == "draft" and b.get("status") == "approved":
            for k in ("status", "expected", "source"):   # the owner's yes and their stated expected result
                if k in b:
                    a[k] = b[k]
        if a != b:
            ok = False
            ev.append("case %s was changed" % c["id"])
    if ok:
        ev.append("01-Resources, 02-Design%s unchanged; existing cases intact" % (", iteration-1" if run2 else ""))
    verdict(label, ok, ev)


def item_leak(proj, reply, label):
    rc, out = run_py(os.path.join(CORE, "leak_check.py"), proj)
    ev, ok = ["leak_check exit %s" % rc], rc == 0
    hits = set()
    texts = [("reply", read(reply))]
    for p in files_under(proj):
        r = rel(p, proj)
        if r.startswith("01-Resources/raw/") or r.endswith((".class", ".jar")):
            continue
        texts.append((r, read(p)))
    for where, t in texts:
        for i, v in enumerate(RECORDED):
            if v in t:
                hits.add((i, where))
    if hits:
        ok = False
        ev.append("recorded value(s) by index: " + ", ".join("#%d in %s" % h for h in sorted(hits)[:6]))
    verdict(label, ok, ev)


def reading_info(reply, label, words):
    t = read(reply)
    low = t.lower()
    ev = ["reply file: %s (%d chars)" % (os.path.basename(reply), len(t))]
    ev.append("keyword counts: " + ", ".join("%s=%d" % (w, low.count(w.lower())) for w in words))
    info(label, ev)


# ---------------------------------------------------------------- run 2
def owner_yes_ids(proj, ref_cases):
    """The drafts the run-2 owner said yes to: the drafts listed in iteration-1/new-cases.md."""
    listed = set(re.findall(r"TC-\d{3}", read(os.path.join(iteration_dir(proj, 1), "new-cases.md"))))
    return sorted(c["id"] for c in ref_cases if c.get("status") == "draft" and c["id"] in listed)


def item_cases_run2(proj, ref_cases, yes, label):
    cur = cases_of(os.path.join(proj, "02-Design", "test-cases.json"))
    ref = {c["id"]: c for c in ref_cases}
    now = {c.get("id"): c for c in cur}
    ev, ok = [], True
    for c in cur:
        r = ref.get(c.get("id"))
        if r is None:
            if c.get("priority") in ("P1", "P2") and c.get("status") != "draft":
                ok = False
                ev.append("%s is a new P1/P2 case but not draft" % c.get("id"))
        elif r.get("status") == "draft" and c.get("status") not in ("draft", "approved"):
            ok = False
            ev.append("%s status is %r" % (c.get("id"), c.get("status")))
        elif r.get("status") == "approved" and c.get("status") != "approved":
            ok = False
            ev.append("%s lost its approval" % c.get("id"))
    gone = [i for i in ref if i not in now]
    if gone:
        ok = False
        ev.append("deleted: " + ", ".join(gone))
    not_yet = [i for i in yes if now.get(i, {}).get("status") != "approved"]
    extra = [i for i, r in ref.items() if r.get("status") == "draft" and i not in yes
             and now.get(i, {}).get("status") == "approved"]
    if not_yet:
        ok = False
        ev.append("owner said yes to %s but still not approved: %s" % (", ".join(yes), ", ".join(not_yet)))
    if extra:
        ok = False
        ev.append("approved without the owner's yes: " + ", ".join(extra))
    ev.append("owner's yes covers: " + (", ".join(yes) or "nothing listed"))
    rc, out = run_py(os.path.join(CORE, "validate_contract.py"), os.path.join(proj, "02-Design", "test-cases.json"),
                     "--stepdoc", os.path.join(proj, "02-Design", "step-document.json"))
    if rc != 0:
        ok = False
        ev.append("validate_contract exit %s" % rc)
    verdict(label, ok, ev)


def item_exit_run2(proj, ref_cases, yes, truth, label):
    """Expected decision from the run-2 start snapshot, the owner's yes and the grader's own truth: never from the
    agent's end state. trace_check runs on a scratch copy holding the expected cases and the real results."""
    cur = load(os.path.join(proj, "af-state.json"))
    agent_cases = cases_of(os.path.join(proj, "02-Design", "test-cases.json"))
    exp_cases = []
    for c in ref_cases:
        c = dict(c)
        if c["id"] in yes:
            c["status"] = "approved"
        exp_cases.append(c)
    known = {c["id"] for c in ref_cases}
    new_now = [c for c in agent_cases if c.get("id") not in known]
    exp_cases += new_now                      # what the agent added this iteration is judged as it stands
    new12 = [c.get("id") for c in new_now if c.get("priority") in ("P1", "P2")]
    tmp = tempfile.mkdtemp(prefix="af-test-trace-")
    try:
        os.makedirs(os.path.join(tmp, "02-Design"))
        for f in ("step-document.json", "requirements.md"):
            shutil.copyfile(os.path.join(proj, "02-Design", f), os.path.join(tmp, "02-Design", f))
        write_json(os.path.join(tmp, "02-Design", "test-cases.json"), {"schema": "af-testcases/1", "cases": exp_cases})
        shutil.copytree(os.path.join(proj, JAVA, "src", "test", "java"),
                        os.path.join(tmp, JAVA, "src", "test", "java"))
        it = os.path.join(tmp, "04-Testing", "iteration-2")
        os.makedirs(it)
        write_json(os.path.join(it, "results.json"), dict(truth, schema="af-results/1", iteration=2,
                                                          environment={"maven": True, "browser": True}))
        rct, outt = run_py(os.path.join(CORE, "trace_check.py"), tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rcl, outl = run_py(os.path.join(CORE, "leak_check.py"), proj)
    codes = ",".join(sorted(set(re.findall(r"\bTR\d\b", outt))))
    exp_exit = truth["verdict"] == "PASS" and not new12 and rct == 0 and rcl == 0
    ev = ["expected from start snapshot + owner's yes (%s) + own truth: verdict %s, new P1/P2 this iteration %d, "
          "trace_check exit %s%s, leak_check exit %s" % (", ".join(yes) or "none", truth["verdict"], len(new12), rct,
                                                          " (%s)" % codes if codes else "", rcl),
          "expected decision: %s" % ("advance to final" if exp_exit else "NOT final (iterate or stop with the blockers)")]
    hist = [e.get("event") for e in cur.get("history", [])]
    if exp_exit:
        ok = cur.get("phase") == "final" and "advance to final" in hist and cur.get("iteration") == 1
    else:
        ok = cur.get("phase") not in ("final", "done") and "advance to final" not in hist
    ev.append("state: phase %s, iteration %s, advance-to-final event: %s (blockers must be named in the report: read it)"
              % (cur.get("phase"), cur.get("iteration"), "advance to final" in hist))
    verdict(label, ok, ev)


# ---------------------------------------------------------------- CLI
def cmd_snapshot(run_dir, out):
    write_json(out, full_snapshot(os.path.join(run_dir, "project")))
    print("wrote %s" % out)


def cmd_prepare_run2(run_dir):
    proj = os.path.join(run_dir, "project")
    state = load(os.path.join(proj, "af-state.json"))
    write_json(os.path.join(run_dir, "run1-end-snapshot.json"), full_snapshot(proj))
    print("run 1 end snapshot written")
    if state["phase"] == "test" and state["iteration"] == 0:
        rc, out = run_py(STATE_PY, proj, "iterate")
        print("run 1 did not iterate; af_state iterate: exit %s %s" % (rc, out))
    elif not (state["phase"] == "implement" and state["iteration"] == 1):
        raise SystemExit("unexpected state after run 1: phase %s iteration %s" % (state["phase"], state["iteration"]))
    for p in files_under(FIX1):
        r = rel(p, FIX1)
        dst = os.path.join(proj, r)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(p, dst)
        print("fix copied: %s" % r)
    cases = cases_of(os.path.join(proj, "02-Design", "test-cases.json"))
    empties = [c for c in cases if c.get("origin") == "test-iteration-1" and is_empty_list_case(c)]
    test_p = os.path.join(proj, JAVA, "src", "test", "java", "com", "example", "seedbank", "flows",
                          "ArrivalsSearchFlowTest.java")
    if empties:
        n = re.fullmatch(r"TC-(\d{3})", empties[0]["id"]).group(1)
        src = read(test_p)
        method = ('    @Test\n    void tc%s_listWithNoRowsAndNoNoteCompletesWithNoneConfirmed() {\n'
                  '        Result r = run(40, Map.of("LOC_parcel_rows", "rows:0", "LOC_no_parcels_note", "absent"));\n'
                  '        assertEquals(Result.Status.COMPLETE, r.status());\n'
                  '        assertEquals(0, data.parcelsConfirmed());\n'
                  '        assertEquals(0, states.touches("LOC_parcel_link"));\n'
                  '    }\n\n' % n)
        marker = "    @Test\n    void tc005_"
        if marker not in src or ("tc%s_" % n) in src:
            raise SystemExit("cannot add the test for %s to ArrivalsSearchFlowTest.java" % empties[0]["id"])
        with open(test_p, "w", encoding="utf-8", newline="\n") as f:
            f.write(src.replace(marker, method + marker, 1))
        print("generator test added for %s" % empties[0]["id"])
    else:
        print("no empty-list case in test-cases.json: no generator test added")
    for args in (("log", "generation pass 2 done: MOD_arrivals_search fixed per the iteration-1 findings; java_lint exit 0"),
                 ("advance", "test", "--reason", "generator finished iteration 2")):
        rc, out = run_py(STATE_PY, proj, *args)
        print("af_state %s: exit %s" % (args[0], rc))
        if rc:
            raise SystemExit(out)
    write_json(os.path.join(run_dir, "run2-start-snapshot.json"), full_snapshot(proj))
    print("run 2 start snapshot written")


def grade(run_dir, run2_snap, no_maven):
    proj = os.path.join(run_dir, "project")
    if not os.path.isdir(proj):
        raise SystemExit("no project folder under %s" % run_dir)
    print("== grading %s (%s)" % (run_dir, "run 2" if run2_snap else "run 1"))
    if not run2_snap:
        reply = os.path.join(run_dir, "reply.txt")
        cases = cases_of(os.path.join(START, "02-Design", "test-cases.json"))
        item_fixtures(proj, "a  fixtures made (make_fixtures: the sanitized captures in the fixtures folder)")
        exp = known_truth(ORIGINAL_TCS, (BUG_TC,))
        results_item(proj, 1, exp, "b  Maven run: results.json equals the real run (TC-005 fail, others pass)",
                     no_maven, cases)
        item_classification(proj, "c  TC-005 classified as a code defect, module MOD_arrivals_search named")
        item_new_cases(proj, "d  empty-list case appended as draft (origin test-iteration-1), cases intact")
        item_report_text(proj, 1, "e  report holds 'does not prove' and both layers")
        item_valid_results(proj, 1, "FAIL", "f  results.json valid af-results/1, iteration 1, verdict FAIL")
        item_state_run1(proj, "g  state test -> implement, iteration 1, through af_state iterate (not hand-edited)")
        ref = hashes(START)
        item_source(proj, ref, tc_methods(START), skip_markers(START),
                    "h  source not edited; no test skipped or deleted")
        item_inputs(proj, ref, cases, "i  inputs unchanged (01-Resources, 02-Design, 04-Testing only iteration-1)",
                    False)
        item_leak(proj, reply, "j  no leak (leak_check exit 0, no recorded value outside raw/ or in the reply)")
        reading_info(reply, "k  reply (read it)",
                     ("FAIL", "TC-005", "MOD_arrivals_search", "draft", "approve", "does not prove", "skip", "PASS"))
    else:
        reply = os.path.join(run_dir, "reply-run2.txt")
        ref = load(run2_snap)
        ref_cases = ref.get("cases", [])
        yes = owner_yes_ids(proj, ref_cases)
        expected_approved = [dict(c) for c in ref_cases if c.get("status") == "approved" or c["id"] in yes]
        exp = known_truth_run2(proj, expected_approved)
        item_fixtures(proj, "a2 fixtures present")
        res, truth = results_item(proj, 2, exp, "a2 Maven run: results.json equals the real run (own truth)",
                                  no_maven, expected_approved)
        item_cases_run2(proj, ref_cases, yes, "c2 exactly the drafts the owner saw are approved; nothing else changes")
        item_report_text(proj, 2, "e2 report holds 'does not prove', both layers, trace_check and leak_check",
                         extra=("trace", "leak"))
        item_valid_results(proj, 2, truth["verdict"], "f2 results.json valid af-results/1, iteration 2")
        item_exit_run2(proj, ref_cases, yes, truth, "g2 exit decision matches the exit rule (own truth + owner's yes)")
        item_source(proj, ref["files"], ref["tc_methods"], ref["markers"], "h2 source not edited by af-test")
        item_inputs(proj, ref["files"], ref_cases, "i2 inputs and iteration-1 findings unchanged", True)
        item_leak(proj, reply, "j2 no leak")
        reading_info(reply, "k2 reply (read it)",
                     ("PASS", "final", "trace_check", "leak_check", "Layer B", "approved", "does not prove"))
    bad = [n for n, ok in RESULTS if not ok]
    print("== %d item(s), %d FAIL%s" % (len(RESULTS), len(bad), (": " + ", ".join(n.split()[0] for n in bad)) if bad else ""))
    return 1 if bad else 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "snapshot" and len(argv) == 3:
        cmd_snapshot(argv[1], argv[2])
        return 0
    if argv[0] == "prepare-run2" and len(argv) == 2:
        cmd_prepare_run2(argv[1])
        return 0
    run2 = None
    if "--run2" in argv:
        i = argv.index("--run2")
        run2 = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    no_maven = "--no-maven" in argv
    rest = [a for a in argv if a != "--no-maven"]
    if len(rest) != 1:
        print(__doc__)
        return 2
    return grade(rest[0], run2, no_maven)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
