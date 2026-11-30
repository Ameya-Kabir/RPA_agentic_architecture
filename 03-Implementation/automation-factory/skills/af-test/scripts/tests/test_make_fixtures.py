import html.parser
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, ".."))
SKILL = os.path.abspath(os.path.join(SCRIPTS, ".."))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(SKILL, "..", "af-standards-core", "scripts"))
import afcore  # noqa: E402
import locmatch  # noqa: E402
import make_fixtures  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "make_fixtures.py")
REPO = os.path.abspath(os.path.join(SKILL, "..", "..", "..", ".."))
SAMPLE = os.path.join(REPO, "04-Testing", "scenarios", "af-gen-java-selenium", "workspace",
                      "02-Design", "step-document.json")
VOID = {"input", "br", "img", "meta", "hr", "link"}


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.kids = tag, attrs, parent, []


class Dom(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = Node("#root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_endtag(self, tag):
        c = self.cur
        while c is not self.root and c.tag != tag:
            c = c.parent
        if c is not self.root:
            self.cur = c.parent


def parse(doc):
    d = Dom()
    d.feed(doc)
    return d.root


def walk(n):
    for k in n.kids:
        yield k
        yield from walk(k)


def frame_doc(root, frame):
    """Descend into the iframe a frame strategy designates (srcdoc is not part of the tree)."""
    if frame["by"] == "index":
        frames = [n for n in walk(root) if n.tag == "iframe"]
        return parse(frames[int(frame["value"])].attrs["srcdoc"])
    p = locmatch.parse_simple(frame)
    for n in walk(root):
        if n.tag == "iframe" and locmatch.matches(n.tag, n.attrs, p):
            return parse(n.attrs["srcdoc"])
    return None


def finds(root, parsed):
    for n in walk(root):
        if locmatch.matches(n.tag, n.attrs, parsed):
            sc = parsed["scope"]
            if sc is None:
                return True
            a = n.parent
            while a is not None:
                if locmatch.matches(a.tag, a.attrs, sc):
                    return True
                a = a.parent
    return False


def count(root, parsed):
    return sum(1 for n in walk(root) if locmatch.matches(n.tag, n.attrs, parsed))


def locate(page, loc):
    """(document, parsed first parseable strategy) after descending the frames, or None."""
    root = parse(page)
    for fr in loc["frames"]:
        root = frame_doc(root, fr)
        if root is None:
            return None
    for s in loc["strategies"]:
        s = dict(s, value=afcore.PARAM_RE.sub(lambda m: "sample_" + m.group(1), s["value"]))
        p = locmatch.parse_simple(s)
        if p:
            return root, p
    return None


def loc_(strategies, frames=None):
    return {"description": "d", "frames": frames or [], "strategies": strategies}


def doc(locators, steps):
    mods = [{"id": "MOD_one", "name": "One", "role": "portal", "description": "d", "inputs": [],
             "outputs": [], "on_error": "abort", "steps": steps}]
    return {"schema": "af-stepdoc/1", "locators": locators, "modules": mods, "flow": ["MOD_one"]}


def step(n, action, **kw):
    s = {"id": "MOD_one.S%03d" % n, "action": action, "reqs": ["REQ-001"]}
    s.update(kw)
    return s


class MakeFixturesTest(unittest.TestCase):
    def test_each_locator_matchable(self):
        locs = {
            "LOC_a": loc_([{"by": "id", "value": "tw-user"}]),
            "LOC_b": loc_([{"by": "css", "value": "div.signin-error"}, {"by": "id", "value": "x"}]),
            "LOC_c": loc_([{"by": "xpath", "value": "//form[@name='f']//input[@name='op']"}]),
            "LOC_d": loc_([{"by": "text", "value": "Go"}, {"by": "name", "value": "go"}]),
            "LOC_e": loc_([{"by": "xpath", "value": "//a[@data-parcel='${parcel_ref}']"}]),
            "LOC_f": loc_([{"by": "css", "value": "[data-k='v']"}]),
        }
        steps = [step(i + 1, "click", locator=k) for i, k in enumerate(locs)]
        out, findings = make_fixtures.synthesize(doc(locs, steps))
        self.assertEqual(findings, [])
        for lid, loc in locs.items():
            r = locate(out["MOD_one"], loc)
            self.assertIsNotNone(r, lid)
            self.assertTrue(finds(*r), lid)
        self.assertIn("sample_parcel_ref", out["MOD_one"])
        self.assertNotIn("${", out["MOD_one"])

    def test_nested_frames(self):
        fr = [{"by": "name", "value": "outer"}, {"by": "id", "value": "inner"}]
        locs = {
            "LOC_deep": loc_([{"by": "id", "value": "deep"}], fr),
            "LOC_mid": loc_([{"by": "id", "value": "mid"}], fr[:1]),
            "LOC_top": loc_([{"by": "id", "value": "top"}]),
            "LOC_idx": loc_([{"by": "id", "value": "byidx"}], [{"by": "index", "value": 1}]),
        }
        steps = [step(i + 1, "click", locator=k) for i, k in enumerate(locs)]
        out, findings = make_fixtures.synthesize(doc(locs, steps))
        self.assertEqual(findings, [])
        for lid, loc in locs.items():
            r = locate(out["MOD_one"], loc)
            self.assertIsNotNone(r, lid)
            self.assertTrue(finds(*r), lid)
        top = parse(out["MOD_one"])
        self.assertFalse(finds(top, locmatch.parse_simple({"by": "id", "value": "deep"})))

    def test_rows_for_loops(self):
        locs = {
            "LOC_rows": loc_([{"by": "xpath", "value": "//table[@id='g']//tr[@class='row']"}]),
            "LOC_tbl": loc_([{"by": "css", "value": "td.cell"}]),
            "LOC_one": loc_([{"by": "id", "value": "single"}]),
        }
        steps = [step(1, "loop", over="rows:LOC_rows", body="MOD_two"),
                 step(2, "extract_table", locator="LOC_tbl", output="t"),
                 step(3, "click", locator="LOC_one")]
        out, findings = make_fixtures.synthesize(doc(locs, steps))
        self.assertEqual(findings, [])
        for lid, n in (("LOC_rows", 3), ("LOC_tbl", 3), ("LOC_one", 1)):
            root, p = locate(out["MOD_one"], locs[lid])
            self.assertEqual(count(root, p), n, lid)

    def test_unsynth_reported(self):
        locs = {
            "LOC_ok": loc_([{"by": "id", "value": "ok"}]),
            "LOC_bad": loc_([{"by": "text", "value": "Go"},
                             {"by": "xpath", "value": "/html/body/div[2]/a"}]),
        }
        steps = [step(1, "click", locator="LOC_ok"), step(2, "click", locator="LOC_bad")]
        out, findings = make_fixtures.synthesize(doc(locs, steps))
        self.assertEqual(len(findings), 1)
        f = findings[0]
        self.assertEqual((f.code, f.severity), ("UNSYNTH", "warn"))
        self.assertIn("LOC_bad", f.path + f.message)
        self.assertNotIn("Go", out["MOD_one"])

    def test_no_foreign_values(self):
        locs = {"LOC_a": loc_([{"by": "id", "value": "aid"}])}
        d = doc(locs, [step(1, "set_value", locator="LOC_a", value="SECRET-VALUE-9",
                            description="Patient Zed Quux")])
        d["locators"]["LOC_a"]["description"] = "Quux Field"
        out, _ = make_fixtures.synthesize(d)
        for bad in ("SECRET", "Quux", "Zed"):
            self.assertNotIn(bad, out["MOD_one"])

    def test_non_portal_skipped(self):
        d = doc({}, [])
        d["modules"].append({"id": "MOD_api", "name": "A", "role": "api", "description": "d",
                             "inputs": [], "outputs": [], "on_error": "abort", "steps": []})
        out, _ = make_fixtures.synthesize(d)
        self.assertEqual(list(out), ["MOD_one"])

    def test_captured_html_preferred(self):
        with tempfile.TemporaryDirectory() as t:
            proj, san = os.path.join(t, "proj"), os.path.join(t, "san")
            os.makedirs(san)
            captured = b"<html><body>\xc3\xa9 CAPTURED\r\n</body></html>"
            with open(os.path.join(san, "MOD_one.html"), "wb") as f:
                f.write(captured)
            fx = {"MOD_one": "<html>synth</html>", "MOD_two": "<html>synth2</html>"}
            written = make_fixtures.write_fixtures(proj, fx, sanitized_dir=san)
            d = os.path.join(proj, "src", "test", "resources", "fixtures")
            self.assertEqual(sorted(written), sorted(os.path.join(d, n) for n in
                                                     ("MOD_one.html", "MOD_two.html")))
            with open(os.path.join(d, "MOD_one.html"), "rb") as f:
                self.assertEqual(f.read(), captured)
            with open(os.path.join(d, "MOD_two.html"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "<html>synth2</html>")

    def test_write_rejects_bad_module_id(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                make_fixtures.write_fixtures(t, {"../evil": "x"})

    def test_sample_stepdoc_matchable(self):
        d = afcore.load_json(SAMPLE)
        out, findings = make_fixtures.synthesize(d)
        self.assertEqual(sorted(out), ["MOD_arrivals_search", "MOD_depot_sign_in", "MOD_parcel_check"])
        unsynth = {f.path.split(":")[-1] for f in findings}
        self.assertEqual(unsynth, {"LOC_parcel_rows"})
        for m in d["modules"]:
            for lid in {s.get("locator") for s in m["steps"] if s.get("locator")}:
                if lid in unsynth:
                    continue
                r = locate(out[m["id"]], d["locators"][lid])
                self.assertIsNotNone(r, lid)
                self.assertTrue(finds(*r), (m["id"], lid))

    def _run(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", SCRIPT, *args], capture_output=True,
                              text=True, timeout=60)

    def test_cli_default_sanitized_dir_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "02-Design"))
            os.makedirs(os.path.join(t, "01-Resources", "sanitized"))
            with open(os.path.join(t, "01-Resources", "sanitized", "MOD_one.html"), "w") as f:
                f.write("<html>CAP</html>")
            sd = os.path.join(t, "02-Design", "step-document.json")
            locs = {"LOC_a": loc_([{"by": "id", "value": "a"}]),
                    "LOC_bad": loc_([{"by": "text", "value": "Go"}])}
            d = doc(locs, [step(1, "click", locator="LOC_a"), step(2, "click", locator="LOC_bad")])
            d["modules"].append(dict(d["modules"][0], id="MOD_two", steps=[
                dict(step(1, "click", locator="LOC_a"), id="MOD_two.S001")]))
            d["flow"] = ["MOD_one", "MOD_two"]
            afcore.dump_json(sd, d)
            proj = os.path.join(t, "proj")
            r = self._run(sd, proj)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("UNSYNTH warn", r.stdout)
            fx = os.path.join(proj, "src", "test", "resources", "fixtures")
            with open(os.path.join(fx, "MOD_one.html")) as f:
                self.assertEqual(f.read(), "<html>CAP</html>")
            self.assertTrue(os.path.isfile(os.path.join(fx, "MOD_two.html")))
            empty = os.path.join(t, "empty")
            os.makedirs(empty)
            r = self._run(sd, proj, "--sanitized-dir", empty)
            self.assertEqual(r.returncode, 2)
            with open(os.path.join(fx, "MOD_one.html")) as f:
                self.assertIn('id="a"', f.read())

    def test_cli_invalid_stepdoc_writes_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            sd = os.path.join(t, "step-document.json")
            afcore.dump_json(sd, {"schema": "af-stepdoc/1", "locators": {},
                                  "modules": [{"id": "bad"}], "flow": []})
            proj = os.path.join(t, "proj")
            r = self._run(sd, proj)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertFalse(os.path.exists(proj))

    def test_cli_clean_exit_zero(self):
        with tempfile.TemporaryDirectory() as t:
            sd = os.path.join(t, "step-document.json")
            afcore.dump_json(sd, doc({"LOC_a": loc_([{"by": "id", "value": "a"}])},
                                     [step(1, "click", locator="LOC_a")]))
            r = self._run(sd, os.path.join(t, "p"))
            self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
