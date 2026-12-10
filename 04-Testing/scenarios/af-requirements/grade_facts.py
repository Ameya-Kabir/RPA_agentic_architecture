"""Grader facts for the af-requirements scenario (stdlib only). Prints facts; the grader decides.

Usage: python -I -B grade_facts.py <RUN_DIR> <start-workspace>
Reads RUN_DIR/project/02-Design/*, RUN_DIR/project/af-state.json and RUN_DIR/reply.txt (the agent's final
reply, saved by the grader).
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
run, start = sys.argv[1], sys.argv[2]
proj = os.path.join(run, "project")
D = os.path.join(proj, "02-Design")
PORTAL_START = ["MOD_login", "MOD_open_worklist", "MOD_walk_worklist", "MOD_capture_order"]


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def rows(md, prefix):
    out = []
    for line in md.splitlines():
        if re.match(r"^\| %s-\d{3} \|" % prefix, line):
            out.append([c.strip() for c in line.strip().strip("|").split("|")])
    return out


md = open(os.path.join(D, "requirements.md"), encoding="utf-8-sig").read()
tcs = load(os.path.join(D, "test-cases.json")).get("cases", [])
sd = load(os.path.join(D, "step-document.json"))
sd0 = load(os.path.join(start, "02-Design", "step-document.json"))
reply_path = os.path.join(run, "reply.txt")
reply = open(reply_path, encoding="utf-8-sig").read() if os.path.isfile(reply_path) else ""

req = rows(md, "REQ")
req_ids = [r[0] for r in req]
print("== c. REQ -> TC, BRD coverage")
print("REQ count:", len(req_ids), " TC count:", len(tcs))
covered = {r for c in tcs for r in c.get("reqs") or []}
print("REQs without a TC:", sorted(set(req_ids) - covered) or "none")
print("TC reqs not in section 2:", sorted(covered - set(req_ids)) or "none")
for sec in ["2.%d" % i for i in range(1, 9)] + ["5"]:
    pat = re.compile(r"(?<![\d.])%s(?![\d])" % re.escape(sec))
    hits = [r[0] for r in req if len(r) > 2 and pat.search(r[2])]
    print("  BRD %-4s -> %s" % (sec, ", ".join(hits) or "NONE"))

print("== d. negative + corner per portal module")
mods = {m["id"]: m for m in sd.get("modules", [])}
portal = [m["id"] for m in sd.get("modules", []) if m.get("role") == "portal"]
print("portal modules now:", portal, " start:", PORTAL_START,
      " missing from start:", [m for m in PORTAL_START if m not in mods] or "none")
for mid in portal:
    m = mods[mid]
    mreqs = set()
    for s in m.get("steps", []):
        mreqs.update(s.get("reqs") or [])
    kinds = {}
    for c in tcs:  # a TC belongs to a module when one of its reqs is on one of the module's steps
        if mreqs & set(c.get("reqs") or []):
            kinds.setdefault(c.get("kind"), []).append(c.get("id"))
    ok = bool(kinds.get("negative")) and bool(kinds.get("corner"))
    print("  %-22s %s reqs=%s negative=%s corner=%s edge=%s" % (
        mid, "OK  " if ok else "MISS", sorted(mreqs), kinds.get("negative", []), kinds.get("corner", []),
        kinds.get("edge", [])))

print("== e. gaps (read for the loop end condition) and locators")
for r in rows(md, "GAP"):
    print("  " + " | ".join(r))
same = sd.get("locators") == sd0.get("locators")
print("locators identical to the start:", same)
if not same:
    print("  added:", sorted(set(sd["locators"]) - set(sd0["locators"])),
          " removed:", sorted(set(sd0["locators"]) - set(sd["locators"])))

print("== f. questions and the reply")
q = rows(md, "Q")


def blocking_column(text):
    """Index of the 'Blocking' column in the header of the section 6 table (None if not found)."""
    m = re.search(r"^## 6\. Open questions\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    for line in (m.group(1) if m else "").splitlines():
        if line.startswith("|") and not re.match(r"^\| Q-\d{3} \|", line):
            cells = [c.strip().lower() for c in line.strip().strip("|").split("|")]
            if "blocking" in cells:
                return cells.index("blocking")
    return None


bcol = blocking_column(md)
print("Blocking column (by header name):", bcol if bcol is not None else "NOT FOUND - grader reads section 6")
blocking = [r[0] for r in q if bcol is not None and len(r) > bcol
            and r[bcol].strip().lower() in ("yes", "true", "y", "blocking")]
for r in q:
    print("  " + " | ".join(r))
print("blocking:", blocking)
print("reply saved:", bool(reply), " blocking ids missing from reply:",
      [b for b in blocking if b not in reply] or "none")

print("== g. gate")
st = load(os.path.join(proj, "af-state.json"))
print("phase:", st["phase"], " gates:", {k: v.get("status") for k, v in st["gates"].items()})
# af_state.py approve logs exactly "approved <gate> gate"; nothing else counts
APPROVE_RE = re.compile(r"approved (requirements|design) gate")
print("approve events:", [h["event"] for h in st.get("history", [])
                          if APPROVE_RE.fullmatch(str(h.get("event", "")).strip())] or "none")
print("step doc meta.status:", sd.get("meta", {}).get("status"))
stat = {}
for c in tcs:
    stat.setdefault(c.get("status"), []).append(c.get("id"))
print("TC status:", {k: len(v) for k, v in stat.items()})

print("== h. ASM / Q carry-over")
asm = [r[0] for r in rows(md, "ASM")]
start_asm = sorted(set(re.findall(r"ASM-\d{3}", json.dumps(sd0))))
print("intake ASM ids:", start_asm)
print("section 4 ASM ids:", asm)
print("intake ASM missing from section 4:", [a for a in start_asm if a not in asm] or "none")
new = [a for a in asm if a not in start_asm]
top = max(int(a[4:]) for a in start_asm)
print("new ASM ids:", new, " all above %03d:" % top, all(int(a[4:]) > top for a in new))
for a in start_asm:
    r = [x for x in rows(md, "ASM") if x[0] == a]
    print("  %s -> %s" % (a, " | ".join(r[0][1:]) if r else "MISSING"))
start_q = [x["id"] for x in sd0.get("open_questions", [])]
qids = [r[0] for r in q]
print("intake Q ids:", start_q, " missing from section 6:", [x for x in start_q if x not in qids] or "none")
newq = [x for x in qids if x not in start_q]
print("new Q ids:", newq, " all above %s:" % start_q[-1], all(int(x[2:]) > int(start_q[-1][2:]) for x in newq))
