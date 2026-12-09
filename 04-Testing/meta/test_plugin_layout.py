import hashlib
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
IMPL = os.path.join(REPO, "03-Implementation")
P = os.path.join(IMPL, "automation-factory")
RESOURCES = os.path.join(REPO, "01-Resources")
EG_JOURNEY = os.path.join(RESOURCES, "EG_Journey")
CORE_SCRIPTS = os.path.join(P, "skills", "af-standards-core", "scripts")

EXPECTED_SKILLS = ["af-orchestrator", "af-standards-core", "af-intake", "af-stepdoc-from-workflow",
                   "af-requirements", "af-design", "af-gen-java-selenium", "af-gen-playwright", "af-test"]


def plugin_files():
    """Every non-empty file under P as (plugin-relative path with '/', absolute path, size)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(P):
        dirnames.sort()
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            size = os.path.getsize(full)
            if size:
                out.append((os.path.relpath(full, P).replace(os.sep, "/"), full, size))
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def parse_frontmatter(text):
    """Tiny stdlib YAML-front-block parser for name/description (quoted, plain or folded)."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    block = []
    for line in lines[1:]:
        if line.strip() == "---":
            break
        block.append(line)
    else:
        return None
    out = {}
    i = 0
    while i < len(block):
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", block[i])
        i += 1
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        parts = [val]
        while i < len(block) and (block[i].startswith((" ", "\t")) or not block[i].strip()):
            parts.append(block[i].strip())
            i += 1
        if val in (">", ">-", ">+", "|", "|-", "|+"):
            sep = "\n" if val.startswith("|") else " "
            val = sep.join(p for p in parts[1:] if p)
        else:
            val = " ".join(p for p in parts if p)
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            q = val[0]
            val = val[1:-1]
            val = val.replace('\\"', '"') if q == '"' else val.replace("''", "'")
        out[key] = val
    return out


class PluginLayout(unittest.TestCase):
    def test_plugin_json(self):
        d = read_json(os.path.join(P, ".claude-plugin", "plugin.json"))
        self.assertEqual(d["name"], "automation-factory")
        self.assertEqual(d["version"], "0.1.0")

    def test_marketplace_lists_plugin(self):
        d = read_json(os.path.join(IMPL, ".claude-plugin", "marketplace.json"))
        self.assertEqual(d["name"], "af-local")
        self.assertEqual(len(d["plugins"]), 1)
        self.assertEqual(d["plugins"][0]["source"], "./automation-factory")

    def test_every_skill_has_valid_frontmatter(self):
        skills = os.path.join(P, "skills")
        if not os.path.isdir(skills):
            return
        for entry in sorted(os.scandir(skills), key=lambda e: e.name):
            md = os.path.join(entry.path, "SKILL.md")
            if not entry.is_dir() or not os.path.isfile(md):
                continue
            with open(md, encoding="utf-8-sig") as f:
                fm = parse_frontmatter(f.read())
            self.assertIsNotNone(fm, entry.name + ": no frontmatter")
            self.assertEqual(fm.get("name"), entry.name)
            self.assertTrue(entry.name.startswith("af-"), entry.name)
            self.assertTrue(1 <= len(fm.get("description", "")) <= 1024, entry.name)

    def test_expected_skill_set(self):
        skills = os.path.join(P, "skills")
        found = sorted(e.name for e in os.scandir(skills)
                       if e.is_dir() and os.path.isfile(os.path.join(e.path, "SKILL.md")))
        self.assertEqual(found, sorted(EXPECTED_SKILLS))
        self.assertEqual(len(found), 9)

    def test_no_real_inputs_in_plugin(self):
        """Neither a real recording nor a value recorded in it may be inside the plugin.

        Reads 01-Resources inside this process only. Failure messages carry counts and plugin-relative paths:
        never a value, a 01-Resources file name or any content.

        The value scan covers every recorded value that can never be an owner literal (afcore.is_valid_owner_literal:
        a digit, an '@', over 40 chars or a dynamic id): ids, numbers, dates, e-mails, long free text. The remaining
        values are short digit-free words (UI labels, locator words, single names); a substring scanner cannot tell
        them from the plugin's own prose ("Search", "group", "log"), so scanning them only produces false hits.
        They are counted in the printed note and left to the per-project gate (leak_check on the generated project).
        """
        if not os.path.isdir(RESOURCES):
            print("SKIP test_no_real_inputs_in_plugin: 01-Resources/ is absent")
            self.skipTest("01-Resources/ is absent")
        # 1. no plugin file is byte-identical to a file in 01-Resources (empty files cannot be real inputs)
        pfiles = plugin_files()
        sizes = {size for _, _, size in pfiles}
        digests = set()
        for dirpath, dirnames, filenames in os.walk(RESOURCES):
            dirnames.sort()
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                if os.path.getsize(full) in sizes:
                    digests.add(sha256(full))
        same = sorted(rel for rel, full, size in pfiles if digests and sha256(full) in digests)
        self.assertEqual(same, [], "%d plugin file(s) are byte-identical to a file in 01-Resources: %s"
                         % (len(same), ", ".join(same)))
        # 2. no value recorded in EG_Journey appears in a plugin text file
        if not os.path.isdir(EG_JOURNEY):
            print("SKIP test_no_real_inputs_in_plugin (value scan): 01-Resources/EG_Journey is absent")
            self.skipTest("01-Resources/EG_Journey is absent; byte comparison done, value scan not run")
        sys.path.insert(0, CORE_SCRIPTS)
        try:
            import afcore
            import leak_check
            try:
                values = leak_check.collect_recorded_values(EG_JOURNEY)
            except leak_check.RawInputError as e:
                self.fail("a raw input in EG_Journey could not be %s (file name withheld)" % e.reason)
            self.assertTrue(values, "no recorded values collected from EG_Journey: the leak scan would prove nothing")
            distinctive = {v for v in values if not afcore.is_valid_owner_literal(v)}
            print("note test_no_real_inputs_in_plugin: %d of %d recorded values scanned; %d short word-like values "
                  "cannot be told from prose and are left to the project gate" % (
                      len(distinctive), len(values), len(values) - len(distinctive)))
            self.assertTrue(distinctive, "no distinctive recorded values: the leak scan would prove nothing")
            findings = leak_check.scan(P, distinctive)
        finally:
            sys.path.remove(CORE_SCRIPTS)
        bad = sorted({f.path for f in findings})
        self.assertEqual(bad, [], "recorded values found in %d plugin file(s) (%d match(es) in all): %s"
                         % (len(bad), len(findings), ", ".join(bad)))


if __name__ == "__main__":
    unittest.main()
