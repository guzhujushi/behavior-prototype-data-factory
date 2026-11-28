"""Fixed, reviewed mutants and legal candidates. Run with python -m tests.measure_validator."""
import copy
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from behavior_proto import lower, translate_source, validate

ROOT = Path(__file__).resolve().parents[1]
EXACT = {"assume_annotations": True}


def candidates(base):
    good = [
        ("valid-base", lambda b, f, rows: None),
        ("valid-explicit-default", lambda b, f, rows: f.update(properties={"evaluation": "ordered"})),
        ("valid-type-alias", lambda b, f, rows: (
            b["bcs"].update(types={"ExactInt": {"builtin": "int"}}),
            f.update(returns={"type_ref": "ExactInt"}))),
        ("valid-module-default", lambda b, f, rows: (
            b["bcs"].update(modules={"m": {"defaults": {"evaluation": "ordered"}}}), f.update(module="m"))),
    ]
    wrong = [
        ("invalid-condition", "SCHEMA", lambda b, f, rows: rows[0].update(cond="n > 0")),
        ("duplicate-op-id", "REF.IDENTITY", lambda b, f, rows: rows.append(copy.deepcopy(rows[0]))),
        ("dangling-local", "REF.SCOPE", lambda b, f, rows: rows[0].update(cond={"ref": "missing"})),
        ("unknown-op", "EXPR.OP", lambda b, f, rows: rows[0].update(cond={"expr": "invented", "args": []})),
        ("bad-return-type", "TYPE.RETURN", lambda b, f, rows: rows[-1].update(value={"const": "string"})),
        ("bad-invariant", "CONTRACT.INVARIANT", lambda b, f, rows: f.update(contracts=[
            {"id": "hard", "phase": "invariant", "predicate": {"const": False}}])),
        ("forbidden-resource", "EFFECT.POLICY", lambda b, f, rows: (
            b["bcs"].update(resources={"secret": {"kind": "file"}}), f.update(writes=["secret"]))),
        ("intrinsic-conflict", "DEFAULT.INTRINSIC", lambda b, f, rows: f.update(
            properties={"scope_model": "block-local"})),
        ("missing-primitive", "REF.PRIMITIVE", lambda b, f, rows: rows[-1].update(
            value={"expr": "call", "primitive": "missing", "args": []})),
    ]
    for kind, definitions in (("valid", [(name, None, mutation) for name, mutation in good]), ("known_error", wrong)):
        for name, rule, mutate in definitions:
            value = copy.deepcopy(base)
            mutate(value, value["bcs"]["functions"]["fn:choose"], value["bir"]["fn:choose"])
            yield name, kind, rule, value
    value = copy.deepcopy(base)
    target = value["bir"]["fn:choose"][0]["then"][0]["value"]["args"]
    target[1] = {"const": -4}
    yield "wrong-fallback", "business_drift", None, value
    value = copy.deepcopy(base)
    value["bir"]["fn:choose"][-1]["value"] = {"unsupported": "external callable"}
    yield "opaque-effect", "unknown", None, value
    value, _ = translate_source("def f(xs: list[int]) -> int:\n xs.append(1)\n return 0")
    yield "undeclared-parameter-write", "known_error", "EFFECT.UNDECLARED", value


def independent_test(original, generated):
    with tempfile.TemporaryDirectory() as temp:
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-I", "-S", str(ROOT / "tests/differential_worker.py")],
                input=json.dumps({"original": original, "generated": generated}),
                cwd=temp, env={"PATH": os.defpath}, text=True, capture_output=True, timeout=5,
                check=False)
        except subprocess.TimeoutExpired:
            return "TIMEOUT", "differential worker timed out"
    if result.returncode == 0:
        return "PASS", result.stdout.strip()
    stderr = result.stderr.strip().splitlines()
    detail = stderr[-1] if stderr else f"worker exit {result.returncode}"
    if "AssertionError: (" in detail:
        return "FAIL", detail
    return "ERROR", detail


def measure():
    source = (ROOT / "examples/roundtrip.py").read_text(encoding="utf-8")
    base, _ = translate_source(source, "examples/roundtrip.py")
    rows = []
    for name, kind, rule, candidate in candidates(base):
        validation = validate(candidate, **EXACT)
        failed = sorted({c["rule_id"] for c in validation["checks"] if c["status"] == "FAIL"})
        blocked = {c["rule_id"] for c in validation["checks"] if c["status"] == "UNKNOWN"}
        gate = validation["gates"]["enter_behavior"]
        test, observation = "NOT_RUN", None
        if gate == "PASS":
            test, observation = independent_test(source, lower(candidate, **EXACT))
        rows.append({"id": name, "category": kind, "gate": gate, "expected_rule": rule,
                     "detected": rule in failed if rule else None, "fail_rules": failed,
                     "unknown_rules": sorted(blocked), "independent_test": test, "observation": observation})
    counts = Counter(row["gate"] for row in rows)
    known = [row for row in rows if row["category"] == "known_error"]
    valid = [row for row in rows if row["category"] == "valid"]
    tested = [row for row in rows if row["independent_test"] in ("PASS", "FAIL")]
    return {"total": len(rows), "gate_counts": counts,
            "metrics": {
                "detection": [sum(row["detected"] for row in known), len(known)],
                "false_rejection": [sum(row["gate"] != "PASS" for row in valid), len(valid)],
                "escape": [sum(row["independent_test"] == "FAIL" for row in tested), len(tested)],
                "explicit_rejection": [counts["FAIL"], len(rows)],
                "unknown": [counts["UNKNOWN"], len(rows)],
                "independent_not_run": sum(row["independent_test"] == "NOT_RUN" for row in rows),
                "independent_timeout_or_error": sum(row["independent_test"] in ("TIMEOUT", "ERROR") for row in rows),
            }, "rows": rows}


if __name__ == "__main__":
    result = measure()
    print(json.dumps(result, indent=2))
    metrics = result["metrics"]
    if (metrics["detection"][0] != metrics["detection"][1]
            or metrics["false_rejection"][0] or metrics["escape"] != [1, 5]
            or metrics["independent_timeout_or_error"]
            or any(row["independent_test"] != "PASS" for row in result["rows"] if row["category"] == "valid")
            or any(row["gate"] != "UNKNOWN" for row in result["rows"] if row["category"] == "unknown")):
        sys.exit(1)
