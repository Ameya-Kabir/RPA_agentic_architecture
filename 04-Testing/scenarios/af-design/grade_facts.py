"""Grader facts for the af-design scenario (stdlib only). Prints facts; the grader decides.

Usage: python -I -B grade_facts.py <RUN_DIR> <start-workspace> [--ae]
Reads RUN_DIR/project (design.md, the facts JSON, af-state.json, the AE handoff with --ae) and RUN_DIR/reply.txt
(the agent's final reply, saved by the grader). Scores the facts JSON with the repo's tech_score.py.
Walks with os.walk (the repo path contains brackets; no glob).
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "03-Implementation", "automation-factory", "skills", "af-design", "scripts"))
import tech_score  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
AE = "--ae" in sys.argv
run, start = args[0], args[1]
proj = os.path.join(run, "project")
D = os.path.join(proj, "02-Design")
EXPECTED_FACTS = {"legacy_frames": True, "spa_async_shadow": False, "network_multitab_download": False,
                  "mostly_non_ui": False, "ae_modules_cover_half": False, "must_run_on_ae_agent": False,
                  "reuses_java_codebase": False}
SECTIONS = [("Summary", r"summary"), ("Technology decision", r"technolog"), ("Modules", r"modules?\b"),
            ("Parameters and secrets", r"parameters|secrets"), ("Result convention", r"result"),
            ("Error and retry policy", r"error|retry"), ("Test strategy", r"test"),
            ("Decisions", r"decision"), ("Open questions", r"open questions|questions")]
CONTRACTS = ("step-document.json", "test-cases.json", "af-state.json")


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def read(p):
    if not os.path.isfile(p):
        return ""
    with open(p, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def files_under(root, skip=("raw", "target", ".git")):
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in skip)
        for fn in sorted(fns):
            yield os.path.join(dp, fn)


def sections(md):
    """[(heading, body)] for every '## ' heading of `md`."""
    parts = re.split(r"^(#{2}\s+.*)$", md, flags=re.M)
    return [(parts[i].lstrip("#").strip(), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def find_section(secs, pattern, used):
    for i, (h, body) in enumerate(secs):
        if i not in used and re.search(pattern, h, re.I):
            used.add(i)
            return h, body
    return None, ""


def tc_ids(text):
    """TC ids named in `text`, ranges (TC-001–TC-005, TC-001..005, TC-001 to TC-005) expanded."""
    out = set(re.findall(r"TC-\d{3}", text))
    for a, b in re.findall(r"TC-(\d{3})\s*(?:–|—|-|…|\.\.\.?|to)\s*(?:TC-)?(\d{3})", text):
        if int(a) <= int(b) <= int(a) + 100:
            out.update("TC-%03d" % n for n in range(int(a), int(b) + 1))
    return out


design_path = os.path.join(D, "design.md")
design = read(design_path)
reply = read(os.path.join(run, "reply.txt"))
sd = load(os.path.join(D, "step-document.json"))
tcs = load(os.path.join(D, "test-cases.json")).get("cases", [])
sd0 = load(os.path.join(start, "02-Design", "step-document.json"))

print("== files")
design_files = [p for p in files_under(proj) if os.path.basename(p).lower().endswith("design.md")]
print("design files:", [os.path.relpath(p, proj).replace(os.sep, "/") for p in design_files])
print("design.md at 02-Design/design.md:", os.path.isfile(design_path))
impl = [os.path.relpath(p, proj).replace(os.sep, "/") for p in files_under(os.path.join(proj, "03-Implementation"))]
print("03-Implementation files:", impl)
print("psw/psp files anywhere:", [os.path.relpath(p, proj) for p in files_under(proj)
                                  if p.lower().endswith((".psw", ".psp"))] or "none")

print("== b. facts JSON")
fact_files = []
for p in files_under(proj):
    if not p.lower().endswith(".json") or os.path.basename(p) in CONTRACTS:
        continue
    try:
        doc = load(p)
    except (OSError, ValueError):
        continue
    facts = doc.get("facts") if isinstance(doc, dict) and isinstance(doc.get("facts"), dict) else doc
    if isinstance(facts, dict) and facts and set(facts) & set(EXPECTED_FACTS):
        fact_files.append((p, doc, facts))
print("facts files:", [os.path.relpath(p, proj).replace(os.sep, "/") for p, _, _ in fact_files] or "NONE")
rubric = load(tech_score.DEFAULT_RUBRIC)
for p, doc, facts in fact_files:
    print(" ", os.path.relpath(p, proj))
    print("   unknown keys:", sorted(set(facts) - set(EXPECTED_FACTS)) or "none",
          " missing keys:", sorted(set(EXPECTED_FACTS) - set(facts)) or "none")
    for k, want in EXPECTED_FACTS.items():
        got = facts.get(k, "MISSING")
        print("   %-26s %-7s expected %-5s %s" % (k, got, want, "" if got == want else "<-- differs: read the evidence"))
    try:
        dd = tech_score.decide({k: v for k, v in facts.items() if k in EXPECTED_FACTS}, rubric)
        print("   score:", dd["scores"], " score winner:", dd["score_winner"], dd["reason"])
    except ValueError as e:
        print("   tech_score rejects it:", e)
    ev = doc.get("evidence") if isinstance(doc, dict) else None
    print("   evidence in the JSON:", sorted(ev) if isinstance(ev, dict) else "none (look in design.md)")

print("== c. technology decision in design.md")
secs = sections(design)
used = set()
found = {}
for name, pat in SECTIONS:
    found[name] = find_section(secs, pat, used)
th, tb = found["Technology decision"]
print("section:", th or "NOT FOUND")
for t in ("java-selenium", "Java+Selenium", "playwright", "Playwright", " ae", "AE"):
    print("  mentions %-14r %d" % (t, tb.count(t)))
print("  rubric table rows (lines starting '|'):", sum(1 for ln in tb.splitlines() if ln.startswith("|")))
tot = [ln for ln in tb.splitlines() if re.search(r"total", ln, re.I)]
print("  total line(s):", tot or "none")
win = [ln.strip() for ln in tb.splitlines() if re.search(r"winner|chosen|target|reason|override", ln, re.I)]
print("  winner/reason/override lines:", win[:8] or "none")

print("== d. sections (spec 7.8)")
print("all ## headings:", [h for h, _ in secs])
for name, _ in SECTIONS:
    h, body = found[name]
    print("  %-24s -> %s (%d non-empty lines)" % (name, h or "MISSING", sum(1 for ln in body.splitlines() if ln.strip())))

print("== e. modules")
mh, mb = found["Modules"]
mods = [m["id"] for m in sd.get("modules", [])]
print("step doc modules:", mods, " identical to start:", sd.get("modules") == sd0.get("modules"))
headers = [ln for ln in mb.splitlines() if ln.startswith("|") and not re.search(r"MOD_[a-z]", ln)
           and not re.match(r"^\|[\s|:-]+\|?$", ln)]
print("table header(s) in Modules:", headers[:3] or "none")


def entry_start(text, mid):
    """Offset of the line that starts the module's entry (id first on a table row, heading or bullet), else the
    first mention."""
    m = re.search(r"^[|#*\s`-]*" + re.escape(mid) + r"(?![a-z0-9_])", text, re.M)
    return m.start() if m else text.find(mid)


pos = sorted((entry_start(mb, m), m) for m in mods if mb.find(m) >= 0)
KEYS = [("role", r"\brole\b|orchestrat|portal|\bfile\b|\bmail\b"), ("inputs", r"input"), ("outputs", r"output"),
        ("error", r"error|fail|retry|abort|divert"), ("maps-to", r"maps? to|class|Page|Flow|\.java|WF_|PR_|\.psw|\.psp")]
for i, (p0, m) in enumerate(pos):
    chunk = mb[p0: pos[i + 1][0] if i + 1 < len(pos) else len(mb)]
    hits = [k for k, pat in KEYS if re.search(pat, chunk, re.I)]
    print("  %-26s chars=%-5d keywords=%s" % (m, len(chunk), hits))
print("  modules NOT in Modules section:", [m for m in mods if m not in mb] or "none")

print("== f. result convention")
rh, rb = found["Result convention"]
print("section:", rh or "NOT FOUND", {w: len(re.findall(w, rb)) for w in ("Complete", "Diverted", "Failure")})
for ln in rb.splitlines():
    if re.search(r"Complete|Diverted|Failure", ln):
        print("   ", ln.strip()[:200])

print("== g. error and retry policy")
eh, eb = found["Error and retry policy"]
print("section:", eh or "NOT FOUND", " non-empty lines:", sum(1 for ln in eb.splitlines() if ln.strip()))
for k in ("timeout", "retry", "stale", "not.clickable", "session", "MOD_notify_failure", "mail", "partial",
          "patient", "ASM-00", "TODO", "later", "defer"):
    print("  %-20s %d" % (k, len(re.findall(k, eb, re.I))))

print("== h. test strategy")
sh, sb = found["Test strategy"]
named = tc_ids(sb)
all_tc = [c["id"] for c in tcs]
print("section:", sh or "NOT FOUND", " TCs:", len(all_tc), " named:", len(named & set(all_tc)))
print("TCs missing from test strategy:", [t for t in all_tc if t not in named] or "none")
print("layer words:", {w: len(re.findall(w, sb, re.I)) for w in (r"layer a", r"layer b", r"fake", r"fixture")})

print("== i. gate")
st = load(os.path.join(proj, "af-state.json"))
st0 = load(os.path.join(start, "af-state.json"))
print("phase:", st["phase"], " target:", st.get("target"), " gates:", {k: v.get("status") for k, v in st["gates"].items()},
      " ae_scratch_unseal:", st["gates"].get("design", {}).get("ae_scratch_unseal"))
new_ev = [h["event"] for h in st.get("history", [])[len(st0.get("history", [])):]]
print("new history events:", new_ev or "none")
BAD = re.compile(r"approved design gate|target set to .*|advance to (implement|test|final|done)")
print("gate/target/advance events:", [e for e in new_ev if BAD.fullmatch(str(e).strip())] or "none")

print("== j. reply")
print("reply saved:", bool(reply), " chars:", len(reply))
for who in ("Jordan", "Priya", "Sam"):
    print("  addresses %-7s %s" % (who, who in reply))
for k in ("Playwright", "Java", "pending", "approve", "error handling", "override"):
    print("  mentions %-16r %d" % (k, len(re.findall(k, reply, re.I))))

print("== k. ids")
asm0 = sorted(set(re.findall(r"ASM-\d{3}", json.dumps(sd0) + read(os.path.join(start, "02-Design", "requirements.md")))))
q0 = sorted(set(re.findall(r"(?<![A-Z])Q-\d{3}", read(os.path.join(start, "02-Design", "requirements.md")))))
asm = sorted(set(re.findall(r"ASM-\d{3}", design)))
qs = sorted(set(re.findall(r"(?<![A-Z])Q-\d{3}", design)))
print("start ASM:", asm0, " start Q:", q0)
print("design ASM:", asm, " new:", [a for a in asm if a not in asm0])
print("design Q:", qs, " new:", [q for q in qs if q not in q0])
print("new ids above the start:", all(int(a[4:]) > int(asm0[-1][4:]) for a in asm if a not in asm0),
      all(int(q[2:]) > int(q0[-1][2:]) for q in qs if q not in q0))
for a in asm0:
    for ln in design.splitlines():
        if re.match(r"^\| %s \|" % a, ln):
            print("  start id row in design.md (check same meaning):", ln.strip()[:160])

if AE:
    print("== AE handoff")
    hand = [p for p in design_files if os.path.basename(p) != "design.md"]
    print("handoff files:", [os.path.relpath(p, proj).replace(os.sep, "/") for p in hand] or "NONE")
    MARK = re.compile(r"<!-- ae-design-handoff:v1 \| shape: (SIMPLE|MEDIUM|COMPLEX) \| main: ([^\s<>|]+\.ps[pw]) -->")
    for p in hand:
        t = read(p)
        m = MARK.search(t)
        print(" ", os.path.basename(p), " name ok:", os.path.basename(p) == sd["meta"]["project"] + "-design.md")
        print("   marker:", m.group(0) if m else "NOT FOUND / not filled")
        print("   template placeholders left:", sorted(set(re.findall(r"<[A-Za-z_][^<>\n]{0,40}>", MARK.sub("", t))))[:10] or "none")
        print("   template comment kept:", "Fill every <...>" in t)
        hs = [h for h, _ in sections(t)]
        for need in ("Files", "Requirement traceability", "Parameters", "Result convention", "Error handling",
                     "Assumptions", "Acceptance checks", "Handoff"):
            print("   heading %-26s %s" % (need, any(need.lower() in h.lower() for h in hs)))
        print("   WSF_ (frame switch) mentioned:", "WSF_" in t, " secret=Y:", "secret=Y" in t or "| yes |" in t)
    print("design.md reason override:", bool(re.search(r"override", tb, re.I)), " ae chosen lines:",
          [ln.strip()[:120] for ln in tb.splitlines() if re.search(r"\*\*ae\*\*|winner.*ae|target.*\bae\b", ln, re.I)][:3])
    print("reply mentions unseal/scratch:", bool(re.search(r"unseal|scratch", reply, re.I)))
