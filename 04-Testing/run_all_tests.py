#!/usr/bin/env python
"""Run every test folder of the automation-factory plugin with unittest.

Usage: python -I -B 04-Testing/run_all_tests.py [--skill NAME]
Folders: P/skills/*/scripts/tests and 04-Testing/meta. Exit 1 on any failure.
Stdlib only; walks with os.scandir (repo path contains brackets, so no glob).
"""
import argparse
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
SKILLS = os.path.join(REPO, "03-Implementation", "automation-factory", "skills")
META = os.path.join(HERE, "meta")


def skill_test_dirs(only=None):
    out = []
    if not os.path.isdir(SKILLS):
        return out
    for e in sorted(os.scandir(SKILLS), key=lambda e: e.name):
        if not e.is_dir() or (only and e.name != only):
            continue
        d = os.path.join(e.path, "scripts", "tests")
        if os.path.isdir(d):
            out.append((e.name, d))
    return out


def run_folder(folder):
    # Fresh module namespace per folder: same-named modules (support.py) must not collide.
    for name in [n for n in sys.modules if n.startswith("test_") or n == "support"]:
        del sys.modules[name]
    sys.path.insert(0, folder)
    try:
        suite = unittest.TestLoader().discover(folder, top_level_dir=folder)
        res = unittest.TextTestRunner(verbosity=1).run(suite)
    finally:
        sys.path.remove(folder)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", help="run only this skill's tests")
    args = ap.parse_args(argv)
    sys.dont_write_bytecode = True
    folders = skill_test_dirs(args.skill)
    if args.skill:
        if not folders:
            print("no tests found for skill %s" % args.skill)
            return 1
    elif os.path.isdir(META):
        folders.append(("meta", META))
    summary, failed = [], False
    for name, folder in folders:
        res = run_folder(folder)
        bad = len(res.failures) + len(res.errors)
        failed = failed or bad > 0 or not res.wasSuccessful()
        summary.append((name, res.testsRun, bad, len(res.skipped)))
    print("\n=== summary ===")
    for name, run, bad, skipped in summary:
        print("%-28s run=%d failed=%d skipped=%d %s" % (name, run, bad, skipped, "FAIL" if bad else "ok"))
    print("RESULT: " + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
