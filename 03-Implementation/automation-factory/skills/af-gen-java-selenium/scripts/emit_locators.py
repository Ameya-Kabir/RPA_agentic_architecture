"""Emit locators.json for the Java/Selenium template from a validated af-stepdoc/1.

Usage: emit_locators.py <step-document.json> <project>/src/main/resources/locators.json
Exit codes: 0 written, 1 step document invalid (nothing written), 2 written with warnings.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "af-standards-core", "scripts"))
import afcore  # noqa: E402
import validate_contract  # noqa: E402


def _entries(items):
    return [{"by": e["by"], "value": e["value"]} for e in (items or [])]


def emit(stepdoc):
    """{"LOC_x": {"frames": [...], "strategies": [...]}} in step-document order.

    Only by/value are kept (all Locators.load reads); description and source are dropped.
    """
    out = {}
    for lid, loc in (stepdoc.get("locators") or {}).items():
        out[lid] = {"frames": _entries(loc.get("frames")),
                    "strategies": _entries(loc.get("strategies"))}
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: emit_locators.py <step-document.json> <locators.json>", file=sys.stderr)
        return 1
    src, dst = argv
    name = os.path.basename(src)
    try:
        doc = afcore.load_json(src)
    except (OSError, ValueError) as e:
        return afcore.report([validate_contract._f("SCH2", name, "cannot parse %s (%s)" % (name, type(e).__name__))])
    if not isinstance(doc, dict) or doc.get("schema") != "af-stepdoc/1":
        return afcore.report([validate_contract._f("SCH1", name, "not an af-stepdoc/1 document")])
    findings = [validate_contract.Finding(f.code, f.severity, "%s:%s" % (name, f.path), f.message)
                for f in validate_contract.validate_stepdoc(doc)]
    code = afcore.report(findings)
    if code == 1:
        return 1
    parent = os.path.dirname(os.path.abspath(dst))
    os.makedirs(parent, exist_ok=True)
    afcore.dump_json(dst, emit(doc))
    return code


if __name__ == "__main__":
    sys.exit(main())
