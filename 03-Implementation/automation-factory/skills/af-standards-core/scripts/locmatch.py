"""Parse simple locator strategies so generators and checks can match them to HTML elements."""
import re

_NAME = r"[A-Za-z*][\w-]*"
_PRED = r"@[\w-]+=(?:'[^']*'|\"[^\"]*\")"
_PREDS = r"%s(?:\s+and\s+%s)*" % (_PRED, _PRED)
_XPATH_RE = re.compile(
    r"^//(?P<t1>%s)(?:\[(?P<p1>%s)\])?(?://(?P<t2>%s)(?:\[(?P<p2>%s)\])?)?$"
    % (_NAME, _PREDS, _NAME, _PREDS))
_CSS_RE = re.compile(
    r"^(?P<tag>[A-Za-z][\w-]*)?(?:#(?P<id>[\w-]+)|\.(?P<cls>[\w-]+)|"
    r"\[(?P<attr>[\w-]+)=(?:'(?P<v1>[^']*)'|\"(?P<v2>[^\"]*)\")\])$")
_PAIR_RE = re.compile(r"@([\w-]+)=(?:'([^']*)'|\"([^\"]*)\")")


def _attrs(preds):
    out = {}
    for m in _PAIR_RE.finditer(preds or ""):
        out[m.group(1)] = m.group(2) if m.group(2) is not None else m.group(3)
    return out


def parse_simple(strategy):
    by, val = strategy.get("by"), strategy.get("value")
    if not isinstance(val, str) or not val:
        return None
    if by in ("id", "name"):
        return {"scope": None, "tag": "*", "attrs": {by: val}}
    if by == "css":
        m = _CSS_RE.match(val.strip())
        if not m:
            return None
        attrs = {}
        if m.group("id"):
            attrs["id"] = m.group("id")
        elif m.group("cls"):
            attrs["class"] = m.group("cls")
        else:
            attrs[m.group("attr")] = m.group("v1") if m.group("v1") is not None else m.group("v2")
        return {"scope": None, "tag": m.group("tag") or "*", "attrs": attrs}
    if by == "xpath":
        m = _XPATH_RE.match(val.strip())
        if not m:
            return None
        if m.group("t2"):
            return {"scope": {"tag": m.group("t1"), "attrs": _attrs(m.group("p1"))},
                    "tag": m.group("t2"), "attrs": _attrs(m.group("p2"))}
        return {"scope": None, "tag": m.group("t1"), "attrs": _attrs(m.group("p1"))}
    return None


def matches(element_tag, element_attrs, parsed):
    """Tag and every attribute of `parsed` must match (scope is not checked here)."""
    if parsed["tag"] != "*" and parsed["tag"].lower() != (element_tag or "").lower():
        return False
    for k, v in parsed["attrs"].items():
        have = (element_attrs or {}).get(k)
        if have is None:
            return False
        if k == "class":
            if v not in str(have).split():
                return False
        elif have != v:
            return False
    return True
