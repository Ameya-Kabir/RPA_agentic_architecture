#!/usr/bin/env python
"""Golden end-to-end acceptance check of an automation-factory run (stdlib only).

Usage: python -I -B check_golden.py <run_dir> [--skip-live]

<run_dir> is the project folder of a finished golden run (04-Testing/golden/run-<yyyymmdd>). check(run_dir) returns
afcore findings, all errors, printed in the house format (exit 0 clean, 1 any finding):

  G1  02-Design/step-document.json missing or invalid (validate_contract)
  G2  trace_check reports anything (codes only)
  G3  leak_check reports anything, LK2 included (codes only; a golden run always has journeys in raw/)
  G4  the latest 04-Testing/iteration-N/results.json is missing, invalid or its verdict is not PASS
  G5  java_lint reports an error for the Java project of the run's target (af-state.json "target": java-selenium ->
      03-Implementation/java-selenium, playwright -> 03-Implementation/playwright); a missing or unreadable
      af-state.json, or a target without a Java project (ae, unknown), is a G5 finding naming the target
  G6  05-Final_Solution/final-report.md missing
  G7  live run failed: the packaged jar, run against sample-portal/ served by `python -m http.server` on a free
      port, with invented credentials and code in AF_* environment variables, must exit 0 and write the three
      invented patients. Skipped with --skip-live.

No recorded value is printed; the live check uses invented values of its own.
"""
import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SKILLS = os.path.join(REPO, "03-Implementation", "automation-factory", "skills")
for _d in (os.path.join(SKILLS, "af-standards-core", "scripts"),
           os.path.join(SKILLS, "af-gen-java-selenium", "scripts")):
    sys.path.insert(0, _d)
import afcore  # noqa: E402
import java_lint  # noqa: E402
import leak_check  # noqa: E402
import trace_check  # noqa: E402
import validate_contract  # noqa: E402
from afcore import Finding  # noqa: E402

PORTAL = os.path.join(HERE, "sample-portal")
STEPDOC = "02-Design/step-document.json"
STATE = "af-state.json"
JAVA_PROJECTS = {"java-selenium": "03-Implementation/java-selenium", "playwright": "03-Implementation/playwright"}
FINAL_DIR = "05-Final_Solution"
PATIENTS = ("Test Patient Alpha", "Test Patient Bravo", "Test Patient Charlie")
# Invented test values; the sample portal accepts any non-empty user, password and code.
LIVE_USER = "golden-run-user"
LIVE_PASSWORD = "Golden-Run-Pass-9"
LIVE_OTP = "482651"
RUN_TIMEOUT_S = 240


def _err(code, path, msg):
    return Finding(code, "error", path, msg)


def _codes_summary(findings):
    counts = {}
    for f in findings:
        counts[f.code] = counts.get(f.code, 0) + 1
    return ", ".join("%s x%d" % (c, n) for c, n in sorted(counts.items()))


def _p(root, rel):
    return os.path.join(root, *rel.split("/"))


# ------------------------------------------------------------------ G1-G6

def check_g1(root):
    path = _p(root, STEPDOC)
    if not os.path.isfile(path):
        return [_err("G1", STEPDOC, "step document missing")]
    try:
        doc = afcore.load_json(path)
    except (OSError, ValueError):
        return [_err("G1", STEPDOC, "step document cannot be parsed")]
    if not isinstance(doc, dict) or doc.get("schema") != "af-stepdoc/1":
        return [_err("G1", STEPDOC, "not an af-stepdoc/1 document")]
    found = validate_contract.validate_stepdoc(doc)
    bad = [f for f in found if f.severity == "error"]
    return [_err("G1", STEPDOC, "step document invalid: " + _codes_summary(bad))] if bad else []


def check_g2(root):
    found = trace_check.trace(root)
    return [_err("G2", "trace_check", "trace_check reported " + _codes_summary(found))] if found else []


def check_g3(root):
    found = leak_check.check(root)
    return [_err("G3", "leak_check", "leak_check reported " + _codes_summary(found))] if found else []


def latest_results(root):
    best = None
    for n, d in trace_check._iterations(root):
        best = (n, d)
    return best


def check_g4(root):
    best = latest_results(root)
    if best is None:
        return [_err("G4", "04-Testing", "no iteration folder with results")]
    n, d = best
    rel = "04-Testing/iteration-%d/results.json" % n
    path = os.path.join(d, "results.json")
    try:
        doc = afcore.load_json(path)
    except (OSError, ValueError):
        return [_err("G4", rel, "results.json missing or unreadable")]
    verdict = doc.get("verdict") if isinstance(doc, dict) else None
    if verdict != "PASS":
        return [_err("G4", rel, "verdict is %s, not PASS" % (verdict if isinstance(verdict, str) else "missing"))]
    return []


def java_project(root):
    """(relative project folder, None) for the run's target, or (None, finding) when the state names no Java target."""
    try:
        state = afcore.load_json(_p(root, STATE))
    except (OSError, ValueError):
        return None, _err("G5", STATE, "af-state.json is missing or unreadable; the run's target is unknown")
    target = state.get("target") if isinstance(state, dict) else None
    if not isinstance(target, str) or target not in JAVA_PROJECTS:
        shown = target if isinstance(target, str) else "missing"
        return None, _err("G5", STATE, "target %s has no Java project to lint (expected one of: %s)"
                          % (shown, ", ".join(sorted(JAVA_PROJECTS))))
    return JAVA_PROJECTS[target], None


def check_g5(root):
    folder, problem = java_project(root)
    if problem:
        return [problem]
    proj = _p(root, folder)
    if not os.path.isdir(_p(proj, "src/main/java")):
        return [_err("G5", folder, "no Java project (src/main/java)")]
    try:
        found = java_lint.lint(os.path.abspath(proj), os.path.abspath(_p(root, STEPDOC)))
    except OSError:
        return [_err("G5", folder, "java_lint could not read the project")]
    bad = [f for f in found if f.severity == "error"]
    return [_err("G5", folder, "java_lint reported " + _codes_summary(bad))] if bad else []


def check_g6(root):
    if not os.path.isfile(_p(root, FINAL_DIR + "/final-report.md")):
        return [_err("G6", FINAL_DIR, "final-report.md missing")]
    return []


# ------------------------------------------------------------------ G7

def env_name(name):
    """Mirror of AppConfig.envName: portal_credentials.password -> AF_PORTAL_CREDENTIALS_PASSWORD."""
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    snake = re.sub(r"[^A-Za-z0-9]+", "_", snake).strip("_").upper()
    return "AF_" + snake


def find_jar(root):
    d = _p(root, FINAL_DIR)
    if not os.path.isdir(d):
        return None
    jars = sorted(e.path for e in os.scandir(d)
                  if e.is_file() and e.name.endswith(".jar") and not e.name.startswith("original-"))
    return jars[0] if jars else None


def _parameters(root):
    try:
        doc = afcore.load_json(_p(root, STEPDOC))
        plist = doc["process"]["parameters"]
        return [p for p in plist if isinstance(p, dict) and isinstance(p.get("name"), str)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def live_settings(params, base_url, out_dir):
    """(properties, secrets) for the live run. Names come from the run's step document; values are invented.

    properties: non-secret parameter -> value. secrets: environment variable -> value."""
    props = {"headless": "true", "download_dir": out_dir.replace("\\", "/")}
    secrets = {}
    for p in params:
        name, ptype = p["name"], str(p.get("type") or "")
        low = name.lower()
        if p.get("secret") is True:
            if ptype == "credential" or low.endswith("credentials"):
                secrets[env_name(name + ".username")] = LIVE_USER
                secrets[env_name(name + ".password")] = LIVE_PASSWORD
            elif re.search(r"otp|code|passcode|totp", low):
                secrets[env_name(name)] = LIVE_OTP
            else:
                secrets[env_name(name)] = LIVE_PASSWORD
            continue
        if "url" in low:
            props[name] = base_url + "/login.html"
        elif "filter" in low:
            props[name] = "Everything"
        elif "sort" in low:
            props[name] = "Date received"
        elif re.search(r"dir|folder", low):
            props[name] = out_dir.replace("\\", "/")
        elif ptype == "file" or re.search(r"output|file|path", low):
            props[name] = out_dir.replace("\\", "/") + "/patients.csv"
        elif ptype == "integer" or re.search(r"max|limit", low):
            props[name] = "50"
        elif ptype == "boolean":
            props[name] = "true"
        elif p.get("default") not in (None, ""):
            props[name] = str(p["default"])
    props.setdefault("portal_url", base_url + "/login.html")
    return props, secrets


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(url, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def _redact(text, values):
    for v in values:
        text = text.replace(v, "[secret]")
    return text


def _output_text(out_dir):
    chunks = []
    for dp, _, fns in os.walk(out_dir):
        for fn in fns:
            try:
                with open(os.path.join(dp, fn), "r", encoding="utf-8-sig", errors="replace") as f:
                    chunks.append(f.read())
            except OSError:
                pass
    return "\n".join(chunks)


def check_g7(root):
    jar = find_jar(root)
    if jar is None:
        return [_err("G7", FINAL_DIR, "no runnable jar in 05-Final_Solution")]
    java = shutil.which("java")
    if java is None:
        return [_err("G7", "java", "java is not on PATH")]
    tmp = tempfile.mkdtemp(prefix="af-golden-live-")
    server = None
    try:
        out_dir = os.path.join(tmp, "out")
        cfg_dir = os.path.join(tmp, "cfg")
        os.makedirs(out_dir)
        os.makedirs(cfg_dir)
        port = free_port()
        base = "http://127.0.0.1:%d" % port
        server = subprocess.Popen(
            [sys.executable, "-I", "-B", "-m", "http.server", str(port), "--bind", "127.0.0.1",
             "--directory", PORTAL],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not wait_for(base + "/login.html"):
            return [_err("G7", "sample-portal", "the sample portal did not start")]
        props, secrets = live_settings(_parameters(root), base, out_dir)
        cfg = os.path.join(cfg_dir, "golden.properties")
        with open(cfg, "w", encoding="utf-8", newline="\n") as f:
            for k in sorted(props):
                f.write("%s=%s\n" % (k, props[k]))
        env = dict(os.environ)
        env.update(secrets)
        try:
            proc = subprocess.run([java, "-jar", jar, "--config", cfg], env=env, cwd=tmp,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=RUN_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return [_err("G7", os.path.basename(jar), "the live run did not finish in %d s" % RUN_TIMEOUT_S)]
        findings = []
        spoken = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            tail = _redact(" | ".join(spoken.strip().splitlines()[-3:]), secrets.values())[:300]
            findings.append(_err("G7", os.path.basename(jar), "live run exited %d: %s" % (proc.returncode, tail)))
        if any(v in spoken or v in _output_text(out_dir) for v in secrets.values()):
            findings.append(_err("G7", os.path.basename(jar), "a secret value appears in the run's output or file"))
        text = _output_text(out_dir)
        missing = [n for n in PATIENTS if n not in text]
        if missing:
            findings.append(_err("G7", "output file", "missing invented patients: " + ", ".join(missing)))
        return findings
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ entry points

def check(run_dir, live=True):
    root = os.path.abspath(run_dir)
    findings = []
    for fn in (check_g1, check_g2, check_g3, check_g4, check_g5, check_g6):
        findings += fn(root)
    if live:
        findings += check_g7(root)
    return findings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check_golden.py")
    ap.add_argument("run_dir")
    ap.add_argument("--skip-live", action="store_true", help="skip G7, the live run of the packaged jar")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.run_dir):
        return afcore.report([_err("G1", os.path.basename(args.run_dir), "run folder not found")])
    return afcore.report(check(args.run_dir, live=not args.skip_live))


if __name__ == "__main__":
    sys.exit(main())
