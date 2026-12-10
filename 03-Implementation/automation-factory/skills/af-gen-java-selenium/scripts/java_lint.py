#!/usr/bin/env python
"""Lint a generated Java/Selenium or Java/Playwright project against references/java-selenium-standards.md (stdlib only).

Usage: python -I -B java_lint.py <project_dir> [--stepdoc <step-document.json>]

<project_dir> is the Maven project (it holds src/main/java). Comments and the contents of string, text-block and
char literals are masked before code is matched, so a word in a comment or a message never counts as code.
A package folder named `flows` or `pages` (at any depth below src/{main,test}/java) marks flow or page code.

  J0 error  project or step document unreadable (nothing else is checked)
  J1 error  flow code (main or test flows/) uses the browser library: any org.openqa.selenium or
            com.microsoft.playwright reference, or the browser-bound classes WebDriver, WebElement, Locators,
            Waits, DriverFactory (Selenium) and Page, Locator, FrameLocator, BrowserContext, BrowserFactory
            (Playwright)
  J2 error  main flows/ or pages/ code holds a selector: a string literal with `//` (not `://`), `[@`, `css=`,
            `xpath=` or a CSS `#id`; or a By.id/name/xpath/cssSelector/className/linkText/partialLinkText call
            (By.tagName for the cells of a row found through Locators is allowed); or a Playwright
            .locator(...), .frameLocator(...) or .getByAltText/Label/Placeholder/Role/TestId/Text/Title(...) call
            (only row.locator("td"|"th"|"tr") is allowed, and not on a page or frame: an identifier named
            page/frame/p/context or declared Page/Frame/FrameLocator/BrowserContext, or a call named page()/frame())
  J3 error  a pause in main sources: Thread.sleep, TimeUnit.X.sleep, any sleep(...), LockSupport.park*,
            Object.wait(timeout), Playwright's waitForTimeout(...). Exactly <base>/core/Retry.java is exempt, <base> being the package folder
            that holds App.java (no App.java: nothing is exempt)
  J4 warn   main flows/ file over 300 lines or pages/ file over 400 lines; error over 1.5x (450 / 600)
  J5 error  a logging call (LOG/log/logger/... .trace|debug|info|warn|error|log, System.out/err.print*) whose
            arguments call secret(...) (always), or - with --stepdoc - name a secret process parameter or a
            get_value output: an identifier equal to a one-word name (status, not statusCode), an identifier
            whose words contain a multi-word name (portalCredentialsUsername), a method that is the accessor
            of a multi-word name (orderStatus(), getOrderStatus()), or the name as a string argument of a
            nested call such as get("api_token"). Other method names (r.status(), s.id()) and variables
            declared as Result never count
  J6 warn   a @Test/@ParameterizedTest/@RepeatedTest/@TestFactory/@TestTemplate method in src/test/java
            flows/ or pages/ whose name does not match tc<3 digits>_<name>

Findings print as `<CODE> <severity> <path>:<line>: <message>`, the path relative to <project_dir>. Messages name
rules, parameter names and method names only, never a literal's text. Exit 0 clean, 1 any error, 2 warnings only.
"""
import argparse
import bisect
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
from afcore import Finding  # noqa: E402

FLOW_LIMIT = 300
PAGE_LIMIT = 400
HARD_FACTOR = 1.5

SELENIUM_RE = re.compile(r"\borg\s*\.\s*openqa\s*\.\s*selenium\b")
PLAYWRIGHT_RE = re.compile(r"\bcom\s*\.\s*microsoft\s*\.\s*playwright\b")
DRIVER_CLASS_RE = re.compile(r"(?<![\w$.])(?:[\w$]+\s*\.\s*)*(WebDriver|WebElement|Locators|Waits|DriverFactory"
                             r"|Page|Locator|FrameLocator|BrowserContext|BrowserFactory)\b(?![\w$])")
BY_CALL_RE = re.compile(r"\bBy\s*\.\s*(id|name|xpath|cssSelector|className|linkText|partialLinkText)\s*\(")
PW_SELECTOR_CALL_RE = re.compile(r"\.\s*(locator|frameLocator|getByAltText|getByLabel|getByPlaceholder|getByRole"
                                 r"|getByTestId|getByText|getByTitle)\s*\(")
PW_ROOT_NAMES = frozenset(("page", "frame", "mainframe", "contentframe", "p", "context"))  # a whole page, not a row
TAIL_IDENT_RE = re.compile(r"([A-Za-z_$][\w$]*)\s*$")
ROW_STRUCTURE = ("td", "th", "tr")  # row.locator("td"): structure of a row found through Locators, not a selector
SELECTOR_RES = (
    ("an XPath '//'", re.compile(r"(?<!:)//")),
    ("an XPath '[@'", re.compile(r"\[@")),
    ("a 'css=' prefix", re.compile(r"\bcss=", re.I)),
    ("an 'xpath=' prefix", re.compile(r"\bxpath=", re.I)),
    ("a CSS '#id'", re.compile(r"(?:^|[\s>+~,(])#[A-Za-z_][\w-]*|^\s*[a-z][a-z0-9]*#[A-Za-z_][\w-]*")),
)
PAUSE_RES = (
    ("Thread.sleep / sleep(...)", re.compile(r"\bsleep\s*\(")),
    ("Playwright waitForTimeout(...)", re.compile(r"\bwaitForTimeout\s*\(")),
    ("LockSupport.park*", re.compile(r"\bpark(?:Nanos|Until)?\s*\(")),
    ("Object.wait(timeout)", re.compile(r"\bwait\s*\(\s*[^)\s]")),
)
LOG_CALL_RE = re.compile(
    r"\b(?:[\w$]*(?:log|LOG|Log|logger|LOGGER|Logger)[\w$]*\s*\.\s*(?:trace|debug|info|warn|error|log)"
    r"|System\s*\.\s*(?:out|err)\s*\.\s*(?:print|println|printf|format))\s*\(")
SECRET_CALL_RE = re.compile(r"\.\s*secret\s*\(")
RESULT_VAR_RE = re.compile(r"\bResult\s+([A-Za-z_$][\w$]*)")  # core.Result variables: messages are value-free
IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")
TEST_ANN_RE = re.compile(r"@(?:org\s*\.\s*junit\s*\.\s*jupiter\s*\.\s*(?:api|params)\s*\.\s*)?"
                         r"(Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate)\b")
ANN_RE = re.compile(r"@[\w$.\s]+?(?=[\s(]|$)")
METHOD_NAME_RE = re.compile(r"[^;{}()@=]*?([A-Za-z_$][\w$]*)\s*\(")
TC_NAME_RE = re.compile(r"tc\d{3}_[A-Za-z0-9]\w*")


# ------------------------------------------------------------------ source masking

def mask(src):
    """(code, literals): `code` is `src` with comments and the contents of string/text-block/char literals
    replaced by spaces (newlines and length kept); `literals` lists (offset of the opening quote, raw content)
    for string literals and text blocks."""
    out = list(src)
    lits = []
    n = len(src)

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    i = 0
    while i < n:
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
        elif src.startswith('"""', i):
            k = i + 3
            while k < n and not src.startswith('"""', k):
                k += 2 if src[k] == "\\" else 1
            lits.append((i, src[i + 3:k]))
            blank(i + 3, k)
            i = min(k + 3, n)
        elif src[i] in "\"'":
            q = src[i]
            k = i + 1
            while k < n and src[k] != q and src[k] != "\n":
                k += 2 if src[k] == "\\" else 1
            if q == '"':
                lits.append((i, src[i + 1:k]))
            blank(i + 1, k)
            i = k + 1
        else:
            i += 1
    return "".join(out), lits


class Source:
    def __init__(self, rel, text):
        self.rel = rel
        self.text = text
        self.code, self.literals = mask(text)
        self._nl = [m.start() for m in re.finditer("\n", text)]

    def line(self, offset):
        return bisect.bisect_left(self._nl, offset) + 1

    def where(self, offset):
        return "%s:%d" % (self.rel, self.line(offset))

    def line_count(self):
        return self.text.count("\n") + (1 if self.text and not self.text.endswith("\n") else 0)


def _close_paren(code, open_at):
    """Index just after the ')' matching code[open_at] == '(' (len(code) when unbalanced)."""
    depth = 0
    for k in range(open_at, len(code)):
        c = code[k]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return k + 1
    return len(code)


def words(name):
    """Lower-case words of an identifier or parameter name: portalCredentials / portal_credentials ->
    ['portal', 'credentials']."""
    out = []
    for part in re.split(r"[^A-Za-z0-9]+", name):
        out += [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+", part)]
    return out


def _contains(seq, sub):
    m = len(sub)
    return m > 0 and any(seq[k:k + m] == sub for k in range(len(seq) - m + 1))


# ------------------------------------------------------------------ rules

def check_j1(src):
    out = []
    for m in SELENIUM_RE.finditer(src.code):
        out.append(Finding("J1", "error", src.where(m.start()),
                           "flow code references org.openqa.selenium; Selenium belongs in pages/selenium"))
    for m in PLAYWRIGHT_RE.finditer(src.code):
        out.append(Finding("J1", "error", src.where(m.start()),
                           "flow code references com.microsoft.playwright; Playwright belongs in pages/playwright"))
    for m in DRIVER_CLASS_RE.finditer(src.code):
        span = src.code[m.start():m.end()]
        if SELENIUM_RE.search(span) or PLAYWRIGHT_RE.search(span):
            continue
        out.append(Finding("J1", "error", src.where(m.start(1)),
                           "flow code uses %s; flows call page interfaces only" % m.group(1)))
    return out


def _row_receiver(src, dot_at):
    """Can the receiver of the `.locator(` call at dot_at be a row (a Locator found through Locators)? Not when it
    is a page or frame: an identifier named page/frame/p/..., one declared as Page/Frame/FrameLocator/BrowserContext
    in this file, or a call named like one (session.page(), x.mainFrame()). A call such as rows.get(0) or
    locators.find(page, id) returns a Locator, so it can be a row."""
    before = src.code[:dot_at].rstrip()
    if before.endswith(")"):
        depth, k = 0, len(before) - 1
        while k >= 0:
            depth += before[k] == ")"
            depth -= before[k] == "("
            if depth == 0:
                break
            k -= 1
        call = TAIL_IDENT_RE.search(before[:k])
        return not (call and call.group(1).lower() in PW_ROOT_NAMES)
    ident = TAIL_IDENT_RE.search(before)
    if not ident:
        return False
    name = ident.group(1)
    if name.lower() in PW_ROOT_NAMES:
        return False
    return not re.search(r"\b(?:Page|Frame|FrameLocator|BrowserContext)\s+%s\b" % re.escape(name), src.code)


def check_j2(src):
    out = []
    for offset, content in src.literals:
        for label, rx in SELECTOR_RES:
            if rx.search(content):
                out.append(Finding("J2", "error", src.where(offset),
                                   "string literal looks like a selector (%s); selectors live only in "
                                   "locators.json" % label))
                break
    for m in BY_CALL_RE.finditer(src.code):
        out.append(Finding("J2", "error", src.where(m.start()),
                           "By.%s(...) builds a selector in code; add a locator to the step document and use "
                           "Locators/Waits" % m.group(1)))
    literal_at = dict(src.literals)
    for m in PW_SELECTOR_CALL_RE.finditer(src.code):
        pos = m.end()
        while pos < len(src.code) and src.code[pos].isspace():
            pos += 1
        content = literal_at.get(pos)
        if m.group(1) == "locator" and content is not None and content.strip() in ROW_STRUCTURE \
                and src.code[pos + len(content) + 2:].lstrip().startswith(")") and _row_receiver(src, m.start()):
            continue
        out.append(Finding("J2", "error", src.where(m.start()),
                           ".%s(...) builds a selector in code; add a locator to the step document and use "
                           "Locators/Waits (only row.locator(\"td\"|\"th\"|\"tr\") on a row, not a page or frame, "
                           "is allowed)" % m.group(1)))
    return out


def check_j3(src):
    out = []
    for label, rx in PAUSE_RES:
        for m in rx.finditer(src.code):
            out.append(Finding("J3", "error", src.where(m.start()),
                               "%s pauses the run; wait for a condition with Waits (core/Retry.java is the only "
                               "place allowed to pause)" % label))
    return out


def check_j4(src, limit, kind):
    lines = src.line_count()
    if lines > limit * HARD_FACTOR:
        return [Finding("J4", "error", src.rel, "%s class has %d lines, over 1.5x the limit of %d; split it"
                        % (kind, lines, limit))]
    if lines > limit:
        return [Finding("J4", "warn", src.rel, "%s class has %d lines, over the limit of %d" % (kind, lines, limit))]
    return []


def _names(ident_words, is_call, name_words):
    """Does an identifier in a logging call name the secret/output with these words?

    A method name (identifier followed by '(') counts only as the accessor of a multi-word name: orderStatus() or
    getOrderStatus() / readOrderStatus() for order_status; r.status(), s.id() and getSimpleName() never match. A
    one-word name must be the whole identifier (status, not statusCode); a multi-word name may sit inside a longer
    one (portalCredentialsUsername names portal_credentials)."""
    if is_call:
        if len(name_words) < 2:
            return False
        bare = ident_words[1:] if ident_words[:1] in (["get"], ["read"]) else ident_words
        return bare == name_words or ident_words == name_words
    if len(name_words) == 1:
        return ident_words == name_words
    return _contains(ident_words, name_words)


def check_j5(src, sensitive):
    """sensitive: [(name, words, what)] from the step document (may be empty)."""
    out = []
    result_vars = set(RESULT_VAR_RE.findall(src.code))
    for m in LOG_CALL_RE.finditer(src.code):
        open_at = m.end() - 1
        close = _close_paren(src.code, open_at)
        args = src.code[open_at + 1:close - 1]
        reason = None
        if SECRET_CALL_RE.search(args):
            reason = "passes AppConfig.secret(...)"
        if reason is None and sensitive:
            idents = [(words(t.group(0)), args[t.end():].lstrip().startswith("("))
                      for t in IDENT_RE.finditer(args) if t.group(0) not in result_vars]
            for name, ws, what in sensitive:
                if any(_names(iw, call, ws) for iw, call in idents):
                    reason = "names %s '%s'" % (what, name)
                    break
            if reason is None:
                for offset, content in src.literals:
                    if not open_at < offset < close:
                        continue
                    before = src.code[open_at + 1:offset].rstrip()
                    if not before.endswith("("):
                        continue  # only a string argument of a nested call, never the message itself
                    lw = words(content)
                    hit = next((n for n, ws, _ in sensitive if lw == ws), None)
                    if hit:
                        what = next(w for n, _, w in sensitive if n == hit)
                        reason = "looks up %s '%s'" % (what, hit)
                        break
        if reason:
            out.append(Finding("J5", "error", src.where(m.start()),
                               "logging call %s; never log secrets or get_value outputs" % reason))
    return out


def check_j6(src):
    out = []
    code = src.code
    for m in TEST_ANN_RE.finditer(code):
        pos = m.end()
        while True:
            while pos < len(code) and code[pos].isspace():
                pos += 1
            if pos < len(code) and code[pos] == "(":
                pos = _close_paren(code, pos)
                continue
            a = ANN_RE.match(code, pos) if pos < len(code) and code[pos] == "@" else None
            if a:
                pos = a.end()
                continue
            break
        nm = METHOD_NAME_RE.match(code, pos)
        if not nm:
            continue
        name = nm.group(1)
        if not TC_NAME_RE.fullmatch(name):
            out.append(Finding("J6", "warn", src.where(nm.start(1)),
                               "test method %s does not bind a test case; name it tcNNN_<camelCaseTitle>" % name))
    return out


# ------------------------------------------------------------------ driver

def _sensitive(doc):
    """[(name, words, what)] for secret process parameters and get_value outputs of an af-stepdoc/1."""
    if not isinstance(doc, dict):
        raise ValueError("step document is not a JSON object")
    out = []
    process = doc.get("process") if isinstance(doc.get("process"), dict) else {}
    for p in process.get("parameters") or []:
        if isinstance(p, dict) and p.get("secret") is True and isinstance(p.get("name"), str):
            out.append((p["name"], words(p["name"]), "secret parameter"))
    for m in doc.get("modules") or []:
        steps = m.get("steps") if isinstance(m, dict) else None
        for s in steps if isinstance(steps, list) else []:
            if isinstance(s, dict) and s.get("action") == "get_value" and isinstance(s.get("output"), str):
                out.append((s["output"], words(s["output"]), "get_value output"))
    return [t for t in out if t[1]]


def _sources(root, sub):
    base = os.path.join(root, "src", sub, "java")
    out = []
    if not os.path.isdir(base):
        return out
    for path in afcore.walk_files(base, (".java",)):
        rel_pkg = os.path.relpath(path, base).replace(os.sep, "/")
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            out.append((rel_pkg.split("/"), Source(rel, f.read())))
    return out


def lint(project_dir, stepdoc_path=None):
    """Findings for the project at project_dir (a Maven project root)."""
    shown = os.path.basename(os.path.normpath(project_dir)) or project_dir
    if not os.path.isdir(os.path.join(project_dir, "src", "main", "java")):
        return [Finding("J0", "error", shown, "no src/main/java folder; not a generated Java project")]
    sensitive = []
    if stepdoc_path is not None:
        try:
            sensitive = _sensitive(afcore.load_json(stepdoc_path))
        except (OSError, ValueError) as e:
            return [Finding("J0", "error", os.path.basename(stepdoc_path),
                            "step document unreadable (%s)" % type(e).__name__)]
    findings = []
    main = _sources(project_dir, "main")
    bases = {tuple(parts[:-1]) for parts, _ in main if parts[-1] == "App.java"}  # <base>: the folder of App.java
    for parts, src in main:
        dirs = parts[:-1]
        flows, pages = "flows" in dirs, "pages" in dirs
        if flows:
            findings += check_j1(src)
        if flows or pages:
            findings += check_j2(src)
        retry = parts[-2:] == ["core", "Retry.java"] and tuple(parts[:-2]) in bases
        if not retry:
            findings += check_j3(src)
        if flows:
            findings += check_j4(src, FLOW_LIMIT, "flow")
        elif pages:
            findings += check_j4(src, PAGE_LIMIT, "page")
        findings += check_j5(src, sensitive)
    for parts, src in _sources(project_dir, "test"):
        dirs = parts[:-1]
        if "flows" in dirs:
            findings += check_j1(src)
        if "flows" in dirs or "pages" in dirs:
            findings += check_j6(src)
    return findings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="java_lint.py", description="Lint a generated Java/Selenium project.")
    ap.add_argument("project_dir")
    ap.add_argument("--stepdoc", help="step-document.json; enables the secret/output name checks of J5")
    args = ap.parse_args(argv)
    return afcore.report(lint(args.project_dir, args.stepdoc))


if __name__ == "__main__":
    sys.exit(main())
