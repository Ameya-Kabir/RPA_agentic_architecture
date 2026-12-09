#!/usr/bin/env python
"""Turn an existing AutomationEdge Process Studio workflow (.psw) or process (.psp) into a draft Step Document
(af-stepdoc/1), the reverse of the Step Document -> AE table in af-design/references/ae-mapping.md.

Usage: python -I -B psw_to_stepdoc.py <file|folder> --out <step-document.json> [--md <file>] [--project NAME]
           [--force]

Input must be PLAIN XML. A sealed file is refused (PW1): make a readable copy with
epic-referral-bots/scripts/unseal_copy.py and convert the copy; the original is never touched. The loader is
ps-workflow-standards (flowmodel, psxml), found in <AF_SKILLS_HOME or ~/.claude/skills>; it is only read.

What it writes: one module per .psw (a .psp gives the `flow` from its hops), steps in hop order from the start step,
FilterRows / ConditionsStep -> decision, WorkflowExecutor -> call, web-gui steps -> click / set_value / get_value /
select_option / wait / scroll with locators (frame switches become locator `frames`), unknown step types -> custom.
Nothing recorded is copied: typed texts, URLs, compared constants and parameter defaults are dropped (a typed text
or start URL becomes a ${parameter}); data literals inside XPaths follow the intake rule (parameterized or the
strategy is dropped). Parameters keep `secret`.

Findings (`<CODE> <severity> <path>: <message>`): PW0 error unreadable input / loader missing; PW1 error sealed;
PW2 info step type with no Step Document action (-> custom); PW3 warn unreachable step skipped; PW4 warn called
workflow not in the converted set (-> custom); PW5 info housekeeping step not represented. Exit 0 clean (only infos),
1 any error (nothing written), 2 warnings only (file written). Output is counts only, never content.
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "..", "..", "af-standards-core", "scripts")
INTAKE = os.path.join(HERE, "..", "..", "af-intake", "scripts")
sys.path.insert(0, CORE)
sys.path.insert(0, INTAKE)
import afcore  # noqa: E402
import leak_check  # noqa: E402
import locator_rules  # noqa: E402
import validate_contract  # noqa: E402

Finding = afcore.Finding
MAX_STEPS = 99                      # step ids are S010..S990
SKIP_DIRS = ("__pycache__", "_simulation", "logs", ".git")
VAR_RE = re.compile(r"\$\{([^}]+)\}|%%([^%]+)%%")
SECRET_RE = re.compile(r"password|pass|pwd|otp|code|secret|token")
PW_XPATH_RE = re.compile(r"(?i)@type\s*=\s*['\"]password['\"]")
SCOPE_RE = re.compile(r"^(?:Local|Global|Project)\.")
PREFIX_RE = re.compile(r"^(?:wc|wsv|wgv|wu|wsf|wea|wps|dds|wec|fr|we|sb|eb)_", re.I)
FN_RE = re.compile(r"[A-Za-z=<>! ]{1,14}")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z ]{0,40}")
STEM_RE = re.compile(r"[A-Za-z0-9_. -]{1,80}")

# AE step types with no Step Document action that is only housekeeping (PW5): the Step Document keeps no trace of them.
PLUMBING = frozenset((
    "Dummy StartWorkflow WriteToLog EndStep CloseWindowStep Delay SetDelay WebSetDelay SetRetryCount "
    "BlockUntilStepsFinish BlockingStep GetVariable SetVariable SetPSVariables").split())
# Mapped to one action with the AE type in the description (nothing else is read from the step).
SIMPLE = {
    "db_query": "DynamicSQLRow TableInput ExecSQL Update InsertUpdate TableOutput".split(),
    "api_call": ["AdvancedRestClient"],
    "mail_send": "Office365_SendEmail Mail".split(),
    "mail_read": ["Office365_EmailMessageInput"],
    "file_op": "DELETE_FILES_STEP GetFileNames ProcessFiles TextFileInput TextFileOutput "
               "PDFUtils_MergeMultiplePdfs".split(),
    "upload": "FileUploadStep AdvancedWebFileUpload".split(),
    "download": "DowmloadImage DownloadImage".split(),
    "keypress": ["SpecialKeyAction"],
    "extract_table": ["LoopTableStep"],
}
SIMPLE_OF = {t: a for a, ts in SIMPLE.items() for t in ts}
CUSTOM_BY_TABLE = frozenset(("ScriptValueMod", "UserDefinedJavaClass"))   # custom is their row in the table
WAIT_COND = {"elementpresent": "present", "elementvisible": "visible", "elementtobeclickable": "clickable",
             "elementnotpresent": "absent", "elementinvisible": "absent", "elementnotvisible": "absent",
             "elementdisappears": "absent"}


class PsMissing(Exception):
    pass


class Ref:
    """A branch target that is resolved to a step id once every step has one."""

    def __init__(self, node):
        self.node = node


def skills_home():
    return os.environ.get("AF_SKILLS_HOME") or os.path.join(os.path.expanduser("~"), ".claude", "skills")


def _ps():
    d = os.path.join(skills_home(), "ps-workflow-standards", "scripts")
    if not os.path.isfile(os.path.join(d, "flowmodel.py")) or not os.path.isfile(os.path.join(d, "psxml.py")):
        raise PsMissing("ps-workflow-standards not found at <skills home>/ps-workflow-standards/scripts; install the "
                        "skill or set AF_SKILLS_HOME")
    if d not in sys.path:
        sys.path.insert(0, d)
    import flowmodel
    import psxml
    return flowmodel, psxml


def snake(s):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s or "")
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]+", "_", s)).strip("_").lower()


def pname(s):
    n = snake(s)
    return n if n and n[0].isalpha() else "p_" + n if n else "value"


def unique(base, used):
    if base not in used:
        return base
    n = 2
    while "%s_%d" % (base, n) in used:
        n += 1
    return "%s_%d" % (base, n)


def one_line(s, limit=120):
    return " ".join((s or "").split())[:limit]


def stem_of(path):
    return os.path.splitext(os.path.basename(path))[0]


def module_id(stem):
    return "MOD_" + (snake(re.sub(r"^(?:WF|PR)_", "", stem, flags=re.I)) or "workflow")


def norm_type(t):
    return t[4:] if t.startswith("New_") else t


def flat(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


class Conv:
    """One conversion run: shared parameter, locator and name registries; per-module step building."""

    def __init__(self, project):
        self.project = project
        self.findings = []
        self.params = collections.OrderedDict()
        self.declared = set()               # step document parameters that the workflows declare
        self.ae_names = {}                  # AE variable / parameter name -> step document parameter name
        self.locators = collections.OrderedDict()
        self.loc_keys = {}
        self.loc_names = set()
        self.outputs = collections.OrderedDict()
        self.lit_names = {}                 # XPath data literal -> parameter name (memory only, never written)
        self.questions = []                 # (text, blocking)
        self.modules = []
        self.called = set()
        self.module_of = {}                 # stem.lower() -> module id
        self.sources = []

    # -------------------------------------------------------------- parameters
    def add_finding(self, code, sev, path, msg):
        self.findings.append(Finding(code, sev, path, msg))

    def register_param(self, name, secret=False, required=True, description=""):
        p = self.params.get(name)
        if p is None:
            self.params[name] = {"name": name, "type": "credential" if secret else "string", "required": required,
                                 "secret": bool(secret), "description": description}
        elif secret:
            p["secret"], p["type"] = True, "credential"
        return name

    def fresh_param(self, base, secret=False, description=""):
        name = unique(pname(base), set(self.params) | set(self.outputs))
        return self.register_param(name, secret, True, description)

    def declare(self, flow):
        for p in flow.params.values():
            self.declared.add(self.ae_param(p.name, secret=p.secret, required=not p.optional,
                                            description=one_line(p.desc)))

    def ae_param(self, ae_name, secret=False, required=True, description="workflow variable; source to confirm"):
        key = SCOPE_RE.sub("", ae_name.strip())
        if key in self.ae_names:
            return self.register_param(self.ae_names[key], secret, required, description)
        name = unique(pname(key), set(self.params) | set(self.outputs))
        self.ae_names[key] = name
        return self.register_param(name, secret, required, description)

    def ref_to_param(self, text, mod):
        """`${name}` / `%%name%%` references in `text` become ${parameter}; None when it names an Internal variable."""
        bad = []

        def sub(m):
            ref = (m.group(1) or m.group(2) or "").strip()
            if ref.startswith("Internal."):
                bad.append(ref)
                return ""
            sn = pname(SCOPE_RE.sub("", ref))
            if sn in mod["outputs_so_far"]:
                return "${%s}" % sn
            return "${%s}" % self.ae_param(ref)
        out = VAR_RE.sub(sub, text)
        return None if bad else out

    def text_param(self, text, label, mod, hint=""):
        """The ${parameter} that stands for a typed text. Recorded literals are never copied."""
        t = (text or "").strip()
        m = VAR_RE.fullmatch(t)
        if m and not (m.group(1) or m.group(2) or "").strip().startswith("Internal."):
            return self.ref_to_param(t, mod)
        secret = bool(SECRET_RE.search(snake(label))) or bool(PW_XPATH_RE.search(hint))
        return "${%s}" % self.fresh_param(snake(label) or "typed_value", secret, "typed input; recorded value removed")

    def portal_url(self, url, mod):
        t = (url or "").strip()
        m = VAR_RE.fullmatch(t)
        if m and not (m.group(1) or m.group(2) or "").strip().startswith("Internal."):
            return self.ref_to_param(t, mod)
        if "portal_url" not in self.params:
            self.register_param("portal_url", False, True, "portal start page (value removed, no default)")
        return "${portal_url}"

    # -------------------------------------------------------------- locators
    def _xpath(self, x):
        """The sanitized XPath strategy (data literals parameterized or the strategy dropped), or None."""
        lits = list(leak_check.xpath_attr_literals(x, "*"))
        if any("${" in lit for _, _, lit in lits):
            for attr, ptag, lit in lits:
                if "${" in lit:
                    continue
                data = (afcore.classify_text(ptag, lit) == "replace" if attr is None
                        else afcore.attr_literal_kind(attr, lit, ptag) == "data")
                if data:
                    return None
            return {"by": "xpath", "value": x}
        used = set(self.params) | set(self.outputs)
        s, new = locator_rules.parameterize_text({"by": "xpath", "value": x}, "*", used, self.lit_names, None)
        if s is not None and new:
            self.register_param(new, False, False, "row selector value")
        return s

    def strategy(self, kind, value, mod):
        """One strategy dict for an AE locator kind and value, or None (dropped by the rules)."""
        v = (value or "").strip()
        k = flat(kind)
        if not v or k not in ("xpath", "id", "name", "classname", "cssselector", "css", "linktext",
                              "partiallinktext", "tagname"):
            return None
        v = self.ref_to_param(v, mod)
        if not v:
            return None
        if k == "xpath":
            return self._xpath(v)
        if k in ("id", "name"):
            if afcore.is_dynamic_id(v) or re.search(r"[@\s]", v):
                return None
            return {"by": k, "value": v}
        if k == "classname":
            toks = v.split()
            if not toks or any(not re.fullmatch(r"[A-Za-z_-][\w-]*", t) or afcore.is_dynamic_id(t) for t in toks):
                return None
            return {"by": "css", "value": "." + ".".join(toks)}
        if k in ("cssselector", "css"):
            return {"by": "css", "value": v} if locator_rules.css_ok(v, "*") else None
        if k == "tagname":
            return {"by": "css", "value": v} if re.fullmatch(r"[a-z][a-z0-9-]*", v) else None
        if "${" in v:
            return {"by": "text", "value": v}
        name = self.lit_names.get(v) or self.fresh_param("link_text", False, "link text value")
        self.lit_names[v] = name
        self.register_param(name, False, False, "link text value")
        return {"by": "text", "value": "${%s}" % name}

    def locator(self, base, kind, value, frames, label, rel, mod):
        """(locator id, None) or (None, reason)."""
        if any(f is None for f in frames):
            return None, "frame could not be identified safely"
        s = self.strategy(kind, value, mod)
        if s is None:
            return None, "locator removed by the data rules or not mapped (%s)" % (
                kind if WORD_RE.fullmatch(kind or "") else "kind")
        key = json.dumps([list(frames), [s]], sort_keys=True)
        if key in self.loc_keys:
            return self.loc_keys[key], None
        n = unique(snake(PREFIX_RE.sub("", snake(base))) or "element", self.loc_names)
        self.loc_names.add(n)
        lid = "LOC_" + n
        self.loc_keys[key] = lid
        self.locators[lid] = {"description": one_line(label), "frames": list(frames), "strategies": [s],
                              "source": "workflow:%s#%s" % (rel, one_line(label, 60))}
        return lid, None

    # -------------------------------------------------------------- one module
    def build(self, flow, rel, mid, stem, psp_names=()):
        """Convert one .psw Flow into module dict(s)."""
        self.declare(flow)
        mod = {"outputs_so_far": set(), "rel": rel, "flow": flow, "mid": mid}
        nodes = flow.nodes
        rank = {"main": 0, "true": 0, "false": 1, "case": 0, "default": 1, "error": 2}

        def succ(n):
            hs = [h for h in flow.out(n) if h.dst in nodes and h.dst != n]
            return sorted(hs, key=lambda h: rank.get(h.kind, 0))

        starts = [n for n in flow.order if n and n in nodes and not [h for h in flow.inc(n) if h.src in nodes]
                  and (succ(n) or len(nodes) == 1)]
        self.consumed = set()
        seq, seen = [], set()
        stack = [(s, (), None) for s in reversed(starts)]
        while stack:
            n, frames, errsrc = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            steps, out_frames = self.handle(flow.nodes[n], frames, mod, flow, rel)
            seq.append((n, steps, errsrc))
            for h in reversed(succ(n)):
                stack.append((h.dst, out_frames, errsrc or (n if h.kind == "error" else None)))
        for n in flow.order:
            if n and n in nodes and n not in seen:
                self.add_finding("PW3", "warn", "%s#%s" % (rel, n), "unreachable step skipped (%s)" % nodes[n].type)
        # flatten, number, split long modules
        flat_steps = []
        for n, steps, errsrc in seq:
            for st in steps:
                if errsrc:
                    st["description"] = one_line("error path of %s: %s" % (errsrc, st.get("description", "")), 200)
                flat_steps.append((n, st))
        chunk = MAX_STEPS - 1
        parts = [flat_steps[i:i + chunk] for i in range(0, len(flat_steps), chunk)] or [[]]
        if len(flat_steps) <= MAX_STEPS:
            parts = [flat_steps]
        ids = [mid] + [unique("%s_part_%d" % (mid, k), set()) for k in range(2, len(parts) + 1)]
        first_id = {}
        for pi, part in enumerate(parts):
            for si, (n, st) in enumerate(part):
                st["id"] = "%s.S%03d" % (ids[pi], (si + 1) * 10)
                first_id.setdefault(n, st["id"])

        def resolve(node):
            guard = 0
            while node is not None and guard < 500:
                if node in first_id:
                    return first_id[node]
                nxt = [h for h in succ(node) if h.kind != "error"]
                node = nxt[0].dst if nxt else None
                guard += 1
            return "end"
        out = []
        for pi, part in enumerate(parts):
            steps = [st for _, st in part]
            for st in steps:
                for b in st.get("branches", []):
                    if isinstance(b["goto"], Ref):
                        b["goto"] = resolve(b["goto"].node)
            if pi + 1 < len(parts):
                steps.append({"id": "%s.S%03d" % (ids[pi], (len(steps) + 1) * 10), "action": "call",
                              "module": ids[pi + 1], "reqs": [], "description": "continues in the next part"})
            out.append((ids[pi], steps))
        modules = []
        for pi, (pid, steps) in enumerate(out):
            outs = [s["output"] for s in steps if s.get("output")]
            refs = []
            for s in steps:
                loc = self.locators.get(s.get("locator"), {})
                for t in [s.get("value")] + [x.get("value") for x in loc.get("strategies", []) + loc.get("frames", [])]:
                    if isinstance(t, str):
                        refs += [r for r in afcore.PARAM_RE.findall(t) if r not in refs and r not in outs]
            modules.append({"id": pid, "name": snake(re.sub(r"^(?:WF|PR)_", "", stem, flags=re.I)).replace("_", " ")
                            + ("" if pi == 0 else " part %d" % (pi + 1)),
                            "role": self.role(steps), "description": "converted from %s" % rel,
                            "inputs": refs, "outputs": outs, "on_error": "abort", "steps": steps})
        customs = [(s["id"], s.get("_why", "")) for _, steps in out for s in steps if s["action"] == "custom"]
        if customs:
            shown = ", ".join(c for c, _ in customs[:12]) + (" and %d more" % (len(customs) - 12)
                                                              if len(customs) > 12 else "")
            self.questions.append(("%s: %d custom step(s) (%s) have no Step Document action; what does each do and "
                                   "how should it be rebuilt?" % (mid, len(customs), shown), True))
        for m in modules:
            for s in m["steps"]:
                s.pop("_why", None)
        return modules

    @staticmethod
    def role(steps):
        acts = collections.Counter(s["action"] for s in steps)
        if any(s.get("locator") for s in steps):
            return "portal"
        for a, r in (("db_query", "db"), ("api_call", "api"), ("mail_send", "mail"), ("mail_read", "mail"),
                     ("file_op", "file")):
            if acts.get(a):
                return r
        return "orchestration"

    # -------------------------------------------------------------- step handlers
    def custom(self, node, rel, why, pw2=True):
        t = node.type
        if pw2:
            self.add_finding("PW2", "info", "%s#%s" % (rel, node.name),
                             "step type %s has no Step Document action; emitted as custom" % t)
        desc = "AE %s step %s: %s" % (t if WORD_RE.fullmatch(t.replace("_", " ")) else "(odd type)",
                                      one_line(node.name, 60), why)
        return {"id": "", "action": "custom", "description": desc, "reqs": [], "_why": why}

    def step(self, action, node, **kw):
        s = {"id": "", "action": action}
        s.update(kw)
        s.setdefault("description", one_line(node.name, 80))
        s["reqs"] = []
        return s

    def handle(self, node, frames, mod, flow, rel):
        """([step dicts], frames after the step)."""
        t = norm_type(node.type)
        if node.name in self.consumed:
            return [], frames
        h = getattr(self, "h_" + t, None)
        if h is not None:
            return h(node, frames, mod, flow, rel)
        if t in PLUMBING:
            self.add_finding("PW5", "info", "%s#%s" % (rel, node.name), "housekeeping step %s not represented" % t)
            return [], (() if t == "EndStep" else frames)
        if t in SIMPLE_OF:
            a = SIMPLE_OF[t]
            return [self.step(a, node, description=one_line("AE %s: %s (settings not copied)" % (t, node.name), 120))], frames
        if t in CUSTOM_BY_TABLE:
            return [self.custom(node, rel, "script or Java logic to review", pw2=False)], frames
        return [self.custom(node, rel, "no mapping for this type", pw2=True)], frames

    def _loc_or_custom(self, node, kind, value, frames, mod, rel, base=None, label=None):
        lid, why = self.locator(base or node.name, kind, value, frames, label or node.name, rel, mod)
        return lid, why

    def _fail(self, node, why, mod, rel, frames):
        st = self.custom(node, rel, why, pw2=False)
        if "frame" in why:
            self.questions.append(("%s: %s; which frame is it?" % (node.name, why), True))
        return [st], frames

    def h_SwitchFrameStep(self, node, frames, mod, flow, rel):
        how = flat(node.text("locateCriteria"))
        if how in ("default", "defaultcontent", ""):
            return [], ()
        if how == "parent":
            return [], tuple(frames[:-1])
        kind = {"id": "id", "name": "name"}.get(how) or node.text("criteria")
        s = self.strategy(kind, node.text("value"), mod)
        if s is not None and s["by"] == "xpath" and "${" in s["value"] and not re.search(r"\$\{[a-z]", s["value"]):
            s = None
        return [], tuple(frames) + (s,)

    def h_BeginStep(self, node, frames, mod, flow, rel):
        v = self.portal_url(node.text("url"), mod)
        return [self.step("navigate", node, value=v)], ()
    h_UrlNavigationStep = h_BeginStep

    def h_ClickStep(self, node, frames, mod, flow, rel):
        lid, why = self._loc_or_custom(node, node.text("criteria"), node.text("value"), frames, mod, rel)
        if lid is None:
            return self._fail(node, why, mod, rel, frames)
        return [self.step("click", node, locator=lid)], frames

    def h_PageScroll(self, node, frames, mod, flow, rel):
        lid, _ = self._loc_or_custom(node, node.text("criteria"), node.text("value"), frames, mod, rel)
        return [self.step("scroll", node, **({"locator": lid} if lid else {}))], frames

    def h_SetTextStep(self, node, frames, mod, flow, rel):
        out = []
        fields = node.el.findall("setTextFields/field") or [node.el]
        for i, f in enumerate(fields):
            crit, val = (f.findtext("criteria") or "").strip(), (f.findtext("value") or "").strip()
            label = node.name if len(fields) == 1 else "%s %d" % (node.name, i + 1)
            lid, why = self.locator(label, crit, val, frames, label, mod["rel"], mod)
            if lid is None:
                out.append(self.custom(node, mod["rel"], why, pw2=False))
                continue
            value = self.text_param(f.findtext("text") or "", PREFIX_RE.sub("", snake(label)), mod, val)
            out.append(self.step("set_value", node, locator=lid, value=value, description=one_line(label, 80)))
        return out, frames

    def h_GetTextStep(self, node, frames, mod, flow, rel):
        out = []
        fields = node.el.findall("getTextRow/field") or [node.el]
        for i, f in enumerate(fields):
            crit, val = (f.findtext("criteria") or "").strip(), (f.findtext("value") or "").strip()
            label = node.name if len(fields) == 1 else "%s %d" % (node.name, i + 1)
            lid, why = self.locator(label, crit, val, frames, label, rel, mod)
            if lid is None:
                out.append(self.custom(node, rel, why, pw2=False))
                continue
            out.append(self.step("get_value", node, locator=lid, output=self.output(
                f.findtext("outputField") or f.findtext("output") or label, mod), description=one_line(label, 80)))
        return out, frames

    def h_GetElementAttribute(self, node, frames, mod, flow, rel):
        out = []
        attrs = node.el.findall("attributes/attribute") or [None]
        for i, a in enumerate(attrs):
            label = node.name if len(attrs) == 1 else "%s %d" % (node.name, i + 1)
            lid, why = self.locator(label, node.text("criteria"), node.text("value"), frames, label, rel, mod)
            if lid is None:
                out.append(self.custom(node, rel, why, pw2=False))
                continue
            attr = (a.findtext("attrOrPropName") or "").strip() if a is not None else ""
            desc = "%s (attribute %s)" % (one_line(label, 60), attr if WORD_RE.fullmatch(attr.replace("-", " ")) else "?")
            fld = (a.findtext("fields") or "") if a is not None else ""
            out.append(self.step("get_value", node, locator=lid, output=self.output(fld or label, mod),
                                 description=desc))
        return out, frames

    def output(self, name, mod):
        n = pname(re.sub(r"^\$\{|\}$", "", (name or "").strip()))
        mod["outputs_so_far"].add(n)
        self.outputs.setdefault(n, {"name": n, "type": "string", "description": "read from the page"})
        return n

    def h_DropDownSelectionStep(self, node, frames, mod, flow, rel):
        lid, why = self._loc_or_custom(node, node.text("criteria"), node.text("value"), frames, mod, rel)
        if lid is None:
            return self._fail(node, why, mod, rel, frames)
        v = self.text_param(node.text("selectionValue"), snake(node.name) + "_choice", mod)
        return [self.step("select_option", node, locator=lid, value=v)], frames

    def h_WaitUntil(self, node, frames, mod, flow, rel):
        cond = WAIT_COND.get(flat(node.text("expectedCondition")))
        lid, why = self._loc_or_custom(node, node.text("criteria"), node.text("value"), frames, mod, rel)
        if lid is None or cond is None:
            return self._fail(node, why or "wait condition not mapped", mod, rel, frames)
        d = node.text("delay")
        secs = int(d) if re.fullmatch(r"\d{1,4}", d or "") and int(d) > 0 else 30
        note = "" if secs == int(d or 0) else " (timeout not read from the workflow: default 30 s, confirm)"
        return [self.step("wait", node, locator=lid, condition=cond, timeout_s=secs,
                          description=one_line(node.name, 80) + note)], frames

    def h_ConditionsStep(self, node, frames, mod, flow, rel):
        lid, why = self._loc_or_custom(node, node.text("criteria"), node.text("value"), frames, mod, rel)
        if lid is None:
            return self._fail(node, why, mod, rel, frames)
        word = flat(node.text("conditions"))
        word = {"isdisplayed": "visible", "isselected": "selected", "isenabled": "enabled",
                "ispresent": "present", "isclickable": "clickable"}.get(word, snake(node.text("conditions")) or "present")
        cond = "%s:%s" % (word, lid)
        outf = node.text("output")
        hs = [h for h in flow.out(node.name) if h.dst in flow.nodes and h.kind != "error"]
        fused = None
        if len(hs) == 1 and flow.nodes[hs[0].dst].type == "FilterRows" and outf \
                and len(flow.inc(hs[0].dst)) == 1:
            f = flow.nodes[hs[0].dst]
            if outf in [(e.text or "").strip() for e in f.el.iter("leftvalue")]:
                fused = f
        if fused is not None:
            self.consumed.add(fused.name)
            branches = self.fr_branches(fused, flow)
            desc = one_line(node.name, 60) + " (with the filter %s)" % one_line(fused.name, 40)
        else:
            nxt = Ref(hs[0].dst) if hs else "end"
            branches = [{"when": "true", "goto": nxt}, {"when": "false", "goto": nxt}]
            desc = one_line(node.name, 60) + " (result stored in a field; no following filter found)"
        return [self.step("decision", node, locator=lid, condition=cond, branches=branches, description=desc)], frames

    def fr_branches(self, n, flow):
        t, f = n.text("send_true_to"), n.text("send_false_to")
        hs = {h.kind: h.dst for h in flow.out(n.name) if h.kind in ("true", "false")}
        mains = [h.dst for h in flow.out(n.name) if h.kind == "main"]
        tt = t if t in flow.nodes else hs.get("true") or (mains[0] if mains and not t and not f else None)
        ff = f if f in flow.nodes else hs.get("false")
        return [{"when": "true", "goto": Ref(tt) if tt else "end"}, {"when": "false", "goto": Ref(ff) if ff else "end"}]

    def cond_text(self, c, mod):
        subs = c.findall("conditions/condition")
        if subs:
            parts = []
            for i, s in enumerate(subs):
                txt = self.cond_text(s, mod)
                op = (s.findtext("operator") or "").strip().upper()
                parts.append(txt if i == 0 else "%s %s" % ("or" if "OR" in op else "and", txt))
            text = "(%s)" % " ".join(parts)
        else:
            left = (c.findtext("leftvalue") or "").strip()
            fn = (c.findtext("function") or "").strip()
            fn = fn if FN_RE.fullmatch(fn) else "?"
            right = (c.findtext("rightvalue") or "").strip()
            const = (c.findtext("value/text") or "").strip()
            text = "%s %s" % (pname(left) if left else "?", fn)
            if "NULL" not in fn.upper():
                if right:
                    text += " " + pname(right)
                elif const:
                    ref = self.ref_to_param(const, mod) if VAR_RE.fullmatch(const) else None
                    text += " " + (ref or "<constant>")
        if (c.findtext("negated") or "").strip().upper() == "Y":
            text = "not (%s)" % text
        return text

    def h_FilterRows(self, node, frames, mod, flow, rel):
        comp = node.el.find("compare/condition")
        cond = one_line(self.cond_text(comp, mod), 300) if comp is not None else "?"
        d = one_line(node.name, 60) + " (constants in the condition were not copied)"
        return [self.step("decision", node, condition=cond, branches=self.fr_branches(node, flow),
                          description=d)], frames

    def h_SwitchCase(self, node, frames, mod, flow, rel):
        br = []
        for i, c in enumerate(node.el.findall("cases/case"), 1):
            tgt = (c.findtext("target_step") or "").strip()
            br.append({"when": "case_%d" % i, "goto": Ref(tgt) if tgt in flow.nodes else "end"})
        d = node.text("default_target_step")
        br.append({"when": "default", "goto": Ref(d) if d in flow.nodes else "end"})
        fld = node.text("fieldname")
        return [self.step("decision", node, condition="switch on %s" % (pname(fld) if fld else "?"), branches=br,
                          description=one_line(node.name, 60) + " (case values were not copied)")], frames

    def h_WorkflowExecutor(self, node, frames, mod, flow, rel):
        fn = node.text("filename") or node.text("trans_name") or node.text("transname")
        stem = os.path.splitext(re.split(r"[\\/]", fn)[-1])[0] if fn else ""
        mid = self.module_of.get(stem.lower())
        if mid:
            self.called.add(mid)
            return [self.step("call", node, module=mid)], frames
        shown = stem if STEM_RE.fullmatch(stem) else "(name not shown)"
        self.add_finding("PW4", "warn", "%s#%s" % (rel, node.name),
                         "called workflow %s is not in the converted set; emitted as custom" % shown)
        self.questions.append(("%s calls the workflow %s, which was not converted; provide it (plain copy) or say what "
                               "it does." % (mod["mid"], shown), True))
        return [self.custom(node, rel, "calls workflow %s (not converted)" % shown, pw2=False)], frames


# ------------------------------------------------------------------ loading

def _walk(folder):
    out = []
    for r, d, fs in os.walk(folder):
        d[:] = sorted(x for x in d if x not in SKIP_DIRS)
        out += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith((".psw", ".psp"))]
    return out


def _load(files, root, fm, px, conv):
    """{path: Flow} for the files; a sealed file is PW1, an unreadable one PW0 (no absolute path is printed)."""
    flows = collections.OrderedDict()
    for p in files:
        rel = os.path.relpath(p, root).replace(os.sep, "/") if os.path.isdir(root) else os.path.basename(p)
        try:
            flows[p] = fm.load(p)
        except px.SealedFileError:
            conv.add_finding("PW1", "error", rel,
                             "sealed file (not plain XML); the original is never converted or modified: make a "
                             "readable copy with epic-referral-bots/scripts/unseal_copy.py <bot_dir> <out_dir> and "
                             "convert the copy")
        except Exception as e:  # noqa: BLE001
            conv.add_finding("PW0", "error", rel, "not readable as a workflow or process (%s)" % type(e).__name__)
    return flows


def _calls(flow):
    out = []
    for n in flow.nodes.values():
        if norm_type(n.type) == "WorkflowExecutor" or n.type == "WORKFLOW":
            fn = n.text("filename") or n.text("trans_name") or n.text("transname")
            if fn:
                out.append(os.path.splitext(re.split(r"[\\/]", fn)[-1])[0])
    return out


def convert(path):
    """(step document dict, findings). A sealed or unreadable input gives ({}, findings with an error)."""
    try:
        fm, px = _ps()
    except PsMissing as e:
        return {}, [Finding("PW0", "error", os.path.basename(path) or "input", str(e))]
    path = os.path.abspath(path)
    project = os.path.basename(path) if os.path.isdir(path) else stem_of(path)
    conv = Conv(project)
    root = path if os.path.isdir(path) else os.path.dirname(path)
    if os.path.isdir(path):
        files = _walk(path)
    elif os.path.isfile(path) and path.lower().endswith((".psw", ".psp")):
        files = [path]
    else:
        return {}, [Finding("PW0", "error", os.path.basename(path), "input is not a .psw, .psp or a folder")]
    if not files:
        return {}, [Finding("PW0", "error", os.path.basename(path), "no .psw or .psp files found")]
    flows = _load(files, root, fm, px, conv)
    if path.lower().endswith(".psp") and os.path.isfile(path) and path in flows:
        # a single process: load the .psw files it calls (and those they call), found beside or below it
        index = {}
        for p in _walk(root):
            if p.lower().endswith(".psw"):
                index.setdefault(stem_of(p).lower(), p)
        todo = list(_calls(flows[path]))
        while todo:
            s = todo.pop(0).lower()
            p = index.get(s)
            if p is None or p in flows:
                continue
            flows.update(_load([p], root, fm, px, conv))
            if p in flows:
                todo += _calls(flows[p])
    if any(f.severity == "error" for f in conv.findings):
        return {}, conv.findings
    psws = [(p, f) for p, f in flows.items() if f.kind == "psw"]
    psps = [(p, f) for p, f in flows.items() if f.kind == "psp"]
    ids = set()
    mids = []
    for p, f in psws:
        mid = unique(module_id(stem_of(p)), ids)
        ids.add(mid)
        mids.append(mid)
        conv.module_of.setdefault(stem_of(p).lower(), mid)
    rels = {p: (os.path.relpath(p, root).replace(os.sep, "/")) for p in flows}
    for p, f in psps:
        conv.declare(f)
    for (p, f), mid in zip(psws, mids):
        conv.modules += conv.build(f, rels[p], mid, stem_of(p))
    conv.sources = [{"kind": "workflow", "file": rels[p]} for p in flows]
    # flow: the process hops when there is a process, else the modules nothing calls
    flow_ids = []
    for p, f in psps:
        flow_ids += _process_order(conv, f, rels[p])
    if not psps:
        flow_ids = [m for m in mids if m not in conv.called] or list(mids)
    flow_ids = list(collections.OrderedDict.fromkeys(flow_ids))
    live = {s["locator"] for m in conv.modules for s in m["steps"] if s.get("locator")}
    locators = collections.OrderedDict((k, v) for k, v in conv.locators.items() if k in live)
    referenced = {r for m in conv.modules for r in m["inputs"]}
    plist = [p for n, p in conv.params.items() if n in referenced or n in conv.declared]
    oq = [{"id": "Q-%03d" % (i + 1), "text": t, "blocking": b} for i, (t, b) in enumerate(conv.questions)]
    outs = [o for n, o in conv.outputs.items() if any(n in m["outputs"] for m in conv.modules)]
    doc = {"schema": "af-stepdoc/1",
           "meta": {"project": project, "status": "draft", "sources": conv.sources},
           "process": {"name": project, "purpose": "reconstructed from existing workflow files; confirm",
                       "trigger": "to confirm", "parameters": plist, "outputs": outs},
           "locators": locators, "modules": conv.modules, "flow": flow_ids, "open_questions": oq}
    return doc, conv.findings


def _process_order(conv, pf, rel):
    """Module ids of the WORKFLOW entries in hop order from the start entry of a process."""
    nodes = pf.nodes
    outs = {n: [h.dst for h in pf.out(n) if h.dst in nodes] for n in nodes}
    starts = [n for n in pf.order if n in nodes and not [h for h in pf.inc(n) if h.src in nodes]] or list(pf.order)[:1]
    seq, seen, stack = [], set(), list(reversed(starts))
    branching = False
    while stack:
        n = stack.pop()
        if n in seen or n not in nodes:
            continue
        seen.add(n)
        seq.append(n)
        branching = branching or len(outs[n]) > 1
        stack += list(reversed(outs[n]))
    ids = []
    for n in seq:
        node = nodes[n]
        if node.type != "WORKFLOW":
            continue
        fn = node.text("filename") or node.text("transname")
        stem = os.path.splitext(re.split(r"[\\/]", fn)[-1])[0] if fn else ""
        mid = conv.module_of.get(stem.lower())
        if mid:
            ids.append(mid)
        else:
            conv.add_finding("PW4", "warn", "%s#%s" % (rel, n), "called workflow %s is not in the converted set" % (
                stem if STEM_RE.fullmatch(stem) else "(name not shown)"))
            conv.questions.append(("%s: the process runs a workflow that was not converted (%s); provide a plain copy."
                                   % (rel, one_line(n, 60)), True))
    if branching:
        conv.questions.append(("%s: the process branches after some entries; `flow` lists the modules in hop order "
                               "(first branch first). Confirm the order and the conditions between modules." % rel,
                               False))
    return ids


# ------------------------------------------------------------------ CLI

def _summary(doc):
    steps = [s for m in doc["modules"] for s in m["steps"]]
    act = collections.Counter(s["action"] for s in steps)
    return ("modules=%d steps=%d locators=%d parameters=%d outputs=%d calls=%d decisions=%d custom=%d questions=%d"
            % (len(doc["modules"]), len(steps), len(doc["locators"]), len(doc["process"]["parameters"]),
               len(doc["process"]["outputs"]), act["call"], act["decision"], act["custom"], len(doc["open_questions"])))


def print_findings(findings):
    """Errors and warnings one per line; infos grouped by code (counts only). Returns the exit code."""
    infos = collections.Counter()
    for f in findings:
        if f.severity == "info":
            infos[f.code] += 1
        else:
            print("%s %s %s: %s" % f)
    for code in sorted(infos):
        print("%s info summary: %d step(s)" % (code, infos[code]))
    if any(f.severity == "error" for f in findings):
        return 1
    return 2 if any(f.severity == "warn" for f in findings) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="psw_to_stepdoc.py")
    ap.add_argument("path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--md")
    ap.add_argument("--project")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if os.path.exists(a.out) and not a.force:
        try:
            old = afcore.load_json(a.out)
        except (OSError, ValueError):
            old = None
        meta = old.get("meta") if isinstance(old, dict) else None
        if isinstance(meta, dict) and meta.get("status") == "reviewed":
            print("PW6 error %s: step document is reviewed; refusing to overwrite (use --force)"
                  % os.path.basename(a.out))
            return 1
    doc, findings = convert(a.path)
    if not doc:
        return print_findings(findings) or 1
    if a.project:
        doc["meta"]["project"] = doc["process"]["name"] = a.project
    bad = [f for f in validate_contract.validate_stepdoc(doc) if f.severity == "error"]
    if bad:
        print_findings(findings + bad)
        print("PW7 error %s: generated step document is invalid; nothing written" % os.path.basename(a.out))
        return 1
    warn = [f for f in validate_contract.validate_stepdoc(doc) if f.severity == "warn"]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    afcore.dump_json(a.out, doc)
    if a.md:
        import render_stepdoc
        os.makedirs(os.path.dirname(os.path.abspath(a.md)), exist_ok=True)
        with open(a.md, "w", encoding="utf-8", newline="\n") as f:
            f.write(render_stepdoc.render(doc))
    code = print_findings(findings + warn)
    print(_summary(doc) + " " + " ".join("%s=%d" % (c, sum(1 for f in findings if f.code == c))
                                         for c in ("PW2", "PW3", "PW4", "PW5")))
    return code


if __name__ == "__main__":
    sys.exit(main())
