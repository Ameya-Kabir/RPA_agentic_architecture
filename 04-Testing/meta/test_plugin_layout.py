import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
IMPL = os.path.join(REPO, "03-Implementation")
P = os.path.join(IMPL, "automation-factory")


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


if __name__ == "__main__":
    unittest.main()
