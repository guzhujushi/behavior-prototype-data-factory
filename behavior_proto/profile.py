"""Rules for the prototype's Python 3.12 semantic profile."""
import ast
import json
import keyword
import platform
import sys
from pathlib import Path

DATA = Path(__file__).with_name("data")
PROFILE = json.loads((DATA / "python-3.12.json").read_text())
OPS = {
    "add": (ast.Add, 2), "sub": (ast.Sub, 2), "mul": (ast.Mult, 2),
    "floor_div": (ast.FloorDiv, 2), "mod": (ast.Mod, 2),
    "lt": (ast.Lt, 2), "le": (ast.LtE, 2), "eq": (ast.Eq, 2),
    "gt": (ast.Gt, 2), "ge": (ast.GtE, 2), "ne": (ast.NotEq, 2),
    "and": (ast.And, 2), "or": (ast.Or, 2), "neg": (ast.USub, 1),
    "not": (ast.Not, 1),
}
BUILTINS = {"int", "bool", "str", "none"}
UNKNOWN = {"unknown": True}


def environment():
    return {"implementation": platform.python_implementation(),
            "python": platform.python_version(), "optimize": sys.flags.optimize}


def identifier(name):
    return (isinstance(name, str) and name.isascii() and name.isidentifier()
            and not keyword.iskeyword(name) and name != "__debug__")


def valid_type(value, *, references=False):
    if not isinstance(value, dict) or len(value) != 1:
        return False
    key, arg = next(iter(value.items()))
    if key == "builtin":
        return isinstance(arg, str) and arg in BUILTINS
    if key == "unknown":
        return arg is True
    if key == "type_ref":
        return references and isinstance(arg, str) and bool(arg)
    if key in {"list", "optional"}:
        return valid_type(arg, references=references)
    if key == "named":
        return (isinstance(arg, dict) and arg.keys() == {"id", "base"}
                and isinstance(arg["id"], str) and bool(arg["id"])
                and valid_type(arg["base"], references=references))
    return False


def compatible(actual, expected):
    if "unknown" in actual or "unknown" in expected:
        return "UNKNOWN"
    if "named" in actual and "named" in expected:
        a, b = actual["named"], expected["named"]
        return compatible(a["base"], b["base"]) if a["id"] == b["id"] else "FAIL"
    if "optional" in expected:
        if actual == {"builtin": "none"}:
            return "PASS"
        return compatible(actual.get("optional", actual), expected["optional"])
    if "optional" in actual:
        cases = {compatible(actual["optional"], expected), compatible({"builtin": "none"}, expected)}
        return cases.pop() if len(cases) == 1 else "UNKNOWN"
    if "list" in actual and "list" in expected:
        return compatible(actual["list"], expected["list"])
    return "PASS" if actual == expected else "FAIL"


def load_bundle(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject(value):
        raise ValueError(f"non-JSON constant: {value}")

    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=pairs, parse_constant=reject)
