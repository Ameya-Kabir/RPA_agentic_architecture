#!/usr/bin/env python
"""Scaffold the Maven project of a generated bot from assets/maven-template (stdlib only).

Usage: python -I -B scaffold_java.py <out> --group G --artifact A --package P [--flavor selenium|playwright]

The project is assets/maven-template/common plus the overlay assets/maven-template/<flavor> (an overlay file
replaces the common file at the same path). Tokens:

  __GROUP_ID__, __ARTIFACT_ID__, __BASE_PACKAGE__  in file contents: --group, --artifact, --package.
  __base__                                         a path component; becomes the package folders (com/acme/demo).
  <!-- AF:DEPENDENCIES -->                         its line in pom.xml is replaced by the overlay's
                                                   pom-dependencies.xml (which is not copied itself).
  __V_<KEY>__                                      in file contents: the value of <key> in
                                                   the flavor's defaults file, key upper-cased: selenium reads
                                                   references/java-defaults.json (__V_SELENIUM__), playwright
                                                   ../af-gen-playwright/references/playwright-defaults.json
                                                   (__V_PLAYWRIGHT__); both hold __V_JAVA_RELEASE__, __V_MAVEN__,
                                                   __V_MAVEN_SHA256__, ...

An unknown __V_ key or any token left over is an error. Apart from tokens the bytes are copied unchanged, and file
modes are kept; mvnw is set to 0755. Everything is built in memory first, so a refused run writes nothing. `out`
must be absent or an empty folder. Exit 0 ok (created paths printed), 1 error.
"""
import argparse
import os
import re
import shutil
import sys

SKILL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(SKILL, "..", "af-standards-core", "scripts"))
import afcore  # noqa: E402

TEMPLATE = os.path.join(SKILL, "assets", "maven-template")
# flavor -> defaults file; the Playwright pack owns its pins (the Selenium pack must not know its versions)
FLAVORS = {
    "selenium": os.path.join(SKILL, "references", "java-defaults.json"),
    "playwright": os.path.join(SKILL, "..", "af-gen-playwright", "references", "playwright-defaults.json"),
}
DEPS_FILE = "pom-dependencies.xml"
DEPS_MARKER_RE = re.compile(r"^[ \t]*<!-- AF:DEPENDENCIES -->[ \t]*\r?\n", re.M)
VERSION_RE = re.compile(r"__V_([A-Z0-9_]+)__")
LEFTOVER_RE = re.compile(r"__(?:GROUP_ID|ARTIFACT_ID|BASE_PACKAGE|base|V_[A-Z0-9_]*)__|AF:DEPENDENCIES")
SKIP_DIRS = frozenset(("target", ".idea", ".vscode", ".settings", "__pycache__"))
SKIP_FILES = frozenset((".classpath", ".project"))
GROUP_RE = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*")
ARTIFACT_RE = re.compile(r"[a-z][a-z0-9_.-]*")
PACKAGE_RE = re.compile(r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*")
JAVA_KEYWORDS = frozenset((
    "abstract assert boolean break byte case catch char class const continue default do double else enum extends "
    "false final finally float for goto if implements import instanceof int interface long native new null package "
    "private protected public return short static strictfp super switch synchronized this throw throws transient "
    "true try void volatile while _").split())


def _check_args(group_id, artifact_id, base_package, flavor):
    if not isinstance(group_id, str) or not GROUP_RE.fullmatch(group_id):
        raise ValueError("invalid group id %r (lower-case dotted name expected)" % (group_id,))
    if not isinstance(artifact_id, str) or not ARTIFACT_RE.fullmatch(artifact_id):
        raise ValueError("invalid artifact id %r (lower-case, digits, '.', '_', '-')" % (artifact_id,))
    if not isinstance(base_package, str) or not PACKAGE_RE.fullmatch(base_package) \
            or any(p in JAVA_KEYWORDS for p in base_package.split(".")):
        raise ValueError("invalid base package %r (lower-case Java package name expected)" % (base_package,))
    if flavor not in FLAVORS:
        raise ValueError("unknown flavor %r (expected one of: %s)" % (flavor, ", ".join(sorted(FLAVORS))))


def _load_versions(flavor):
    path = os.path.normpath(FLAVORS[flavor])
    shown = os.path.basename(path)
    if not os.path.isfile(path):
        raise ValueError("flavor %s needs %s, which does not exist" % (flavor, shown))
    overlay = os.path.join(TEMPLATE, flavor)
    if not os.path.isdir(overlay):
        raise ValueError("flavor %s has no template overlay assets/maven-template/%s" % (flavor, flavor))
    data = afcore.load_json(path)
    if not isinstance(data, dict):
        raise ValueError("%s must hold a JSON object" % shown)
    return {str(k).upper(): str(v) for k, v in data.items()}


def _template_files(root):
    """{relative path with '/': absolute path} below root, junk folders and IDE files skipped."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if fn in SKIP_FILES or fn.endswith(".iml"):
                continue
            full = os.path.join(dirpath, fn)
            out[os.path.relpath(full, root).replace(os.sep, "/")] = full
    return out


def _out_is_usable(out_dir):
    if not os.path.exists(out_dir):
        return
    if not os.path.isdir(out_dir):
        raise ValueError("output %s exists and is not a folder" % out_dir)
    with os.scandir(out_dir) as it:
        if any(True for _ in it):
            raise ValueError("output folder %s is not empty" % out_dir)


def scaffold(out_dir, group_id, artifact_id, base_package, flavor="selenium"):
    """Create the project in out_dir (absent or empty); return the created paths, relative, '/'-separated."""
    _check_args(group_id, artifact_id, base_package, flavor)
    versions = _load_versions(flavor)
    _out_is_usable(out_dir)

    files = _template_files(os.path.join(TEMPLATE, "common"))
    overlay = _template_files(os.path.join(TEMPLATE, flavor))
    deps_src = overlay.pop(DEPS_FILE, None)
    files.update(overlay)
    deps = ""
    if deps_src is not None:
        with open(deps_src, "rb") as f:
            deps = f.read().decode("utf-8")

    def version(m):
        if m.group(1) not in versions:
            raise ValueError("token %s has no key %r in %s"
                             % (m.group(0), m.group(1).lower(), os.path.basename(FLAVORS[flavor])))
        return versions[m.group(1)]

    pkg_path = base_package.replace(".", "/")
    planned = []
    for rel, src in sorted(files.items()):
        with open(src, "rb") as f:
            data = f.read()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        if text is not None:
            if rel == "pom.xml":
                text, n = DEPS_MARKER_RE.subn(lambda _m: deps, text)
                if n != 1:
                    raise ValueError("pom.xml must hold exactly one <!-- AF:DEPENDENCIES --> line, found %d" % n)
            text = (text.replace("__GROUP_ID__", group_id).replace("__ARTIFACT_ID__", artifact_id)
                    .replace("__BASE_PACKAGE__", base_package))
            text = VERSION_RE.sub(version, text)
            left = LEFTOVER_RE.search(text)
            if left:
                raise ValueError("token %s left in %s" % (left.group(0), rel))
            data = text.encode("utf-8")
        target = "/".join(pkg_path if part == "__base__" else part for part in rel.split("/"))
        planned.append((target, data, src))

    os.makedirs(out_dir, exist_ok=True)
    for target, data, src in planned:
        dst = os.path.join(out_dir, *target.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        shutil.copymode(src, dst)
        if target == "mvnw":
            os.chmod(dst, 0o755)  # executable even when the template checkout lost the bit
    return sorted(t for t, _, _ in planned)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Scaffold the Maven project of a generated bot.")
    ap.add_argument("out", help="output folder (absent or empty)")
    ap.add_argument("--group", required=True, help="Maven groupId, e.g. com.acme")
    ap.add_argument("--artifact", required=True, help="Maven artifactId, e.g. referral-intake")
    ap.add_argument("--package", required=True, help="base Java package, e.g. com.acme.intake")
    ap.add_argument("--flavor", default="selenium", choices=sorted(FLAVORS))
    args = ap.parse_args(argv)
    try:
        created = scaffold(args.out, args.group, args.artifact, args.package, args.flavor)
    except (ValueError, OSError) as e:
        print("scaffold_java: error: %s" % e, file=sys.stderr)
        return 1
    for rel in created:
        print(rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
