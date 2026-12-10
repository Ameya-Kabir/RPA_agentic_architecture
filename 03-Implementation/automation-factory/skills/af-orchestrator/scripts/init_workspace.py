#!/usr/bin/env python
"""Create an automation-factory project workspace (spec 7.1).

Usage: init_workspace.py <root> --name N --modes journey,html
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_state  # noqa: E402

DIRS = ("01-Resources/raw", "01-Resources/sanitized", "02-Design/kb", "03-Implementation",
        "04-Testing", "05-Final_Solution")
# ae-scratch/ is the unsealed copy of the AE project (it holds bot credentials); .env holds secrets.
GITIGNORE = ("01-Resources/raw/", "**/target/", "**/*.log", "**/screenshots/", "**/ae-scratch/", ".env")


def init_workspace(root, name, input_modes):
    if os.path.exists(os.path.join(root, af_state.STATE_FILE)):
        raise af_state.StateError("%s already exists; refusing to initialise" % af_state.STATE_FILE)
    state = af_state.new_state(name, input_modes)  # validates modes before any change
    created = []
    for d in DIRS:
        p = os.path.join(root, *d.split("/"))
        os.makedirs(p, exist_ok=True)
        created.append(p)
    gi = os.path.join(root, ".gitignore")
    existing = ""
    if os.path.exists(gi):
        with open(gi, "r", encoding="utf-8-sig") as f:
            existing = f.read()
    have = set(line.strip() for line in existing.splitlines())
    missing = [line for line in GITIGNORE if line not in have]
    if missing or not existing:
        prefix = existing + ("\n" if existing and not existing.endswith("\n") else "")
        with open(gi, "w", encoding="utf-8", newline="\n") as f:
            f.write(prefix + "".join(line + "\n" for line in missing))
    created.append(gi)
    af_state.save(root, state)
    created.append(os.path.join(root, af_state.STATE_FILE))
    return created


def main(argv=None):
    ap = argparse.ArgumentParser(prog="init_workspace.py")
    ap.add_argument("root")
    ap.add_argument("--name", required=True)
    ap.add_argument("--modes", required=True)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    try:
        init_workspace(args.root, args.name, modes)
    except (af_state.StateError, OSError) as e:
        print("ST-CLI error %s: %s" % (os.path.join(args.root, af_state.STATE_FILE), e))
        return 1
    print("phase=intake workspace created at %s" % args.root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
