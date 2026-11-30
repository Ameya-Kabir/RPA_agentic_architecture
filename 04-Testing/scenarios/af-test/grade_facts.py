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


# ---------------------------------------------------------------- CLI (items follow below)
def main(argv):
    raise SystemExit("grader items are added in the next commit")


if __name__ == "__main__":
    main(sys.argv[1:])
