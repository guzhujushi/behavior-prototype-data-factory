"""Yield scan (Part A of the reverse-translator fix): measure how many
top-level functions in boltons + more-itertools the CURRENT AST translator
can fully lower. Script-run, no Codex, no model calls (AST only).

Method (per function, in-process):
  1. ast-extract the single top-level def from its library file, INCLUDING
     decorators (ast.get_source_segment strips them, so slice lines manually
     from the first decorator line to end_lineno).
  2. Call data_factory.reverse_translate.reverse(source, store,
     context="slice").
  3. Fully lowerable iff BOTH hold:
     (a) slicing status is "sliced" (output["context"] == "slice");
     (b) the BIR (bundle read back from the Store) contains zero
         "unsupported" statements (op == "unsupported", or any nested
         {"unsupported": ...} value).
  Anything else is a rejection, classified into defaults / decorators /
  nested function / unmodelable call / other (most specific applicable one).

Outputs (all under reports/data_factory/reverse-pilot/, uncommitted):
  yield_results.json  - per-function records + summary counts
  yield-store/        - dedicated Store for this scan (separate from the
                        pilot store and from the repo's real data/)
The human report is written separately as REVERSE_YIELD_20261130.md.
"""

import ast
import json
import sys
import time
from pathlib import Path

REPO = Path('/tmp/vscode-agent-codex-sandbox-lEsZRk/p3-baseline-69be281')
sys.path.insert(0, str(REPO))

from data_factory.common.storage import Store  # noqa: E402
from data_factory.reverse_translate import reverse  # noqa: E402

PILOT_DIR = REPO / "reports" / "data_factory" / "reverse-pilot"
YIELD_STORE_DIR = Path('/home/guzhujushi/SSLM/behavior-prototype-data-factory-v0.1.1/behavior-prototype/reports/data_factory/p3-identity-membership/yield-store-baseline-69be281')
RESULTS_PATH = Path('/home/guzhujushi/SSLM/behavior-prototype-data-factory-v0.1.1/behavior-prototype/reports/data_factory/p3-identity-membership/yield_results_baseline_69be281.json')

LIBS = [
    ("more-itertools", Path("/tmp/mi-pilot/more_itertools")),
    ("boltons", Path("/tmp/boltons-pilot/boltons")),
]

CATEGORIES = ["defaults", "decorators", "nested function", "unmodelable call", "other"]


def enumerate_functions(lib_name, root):
    """All top-level FunctionDef/AsyncFunctionDef in non-test .py files."""
    found = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if "test" in str(rel).lower():
            continue
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
        lines = text.splitlines(keepends=True)
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            # get_source_segment drops decorators; slice lines manually.
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            segment = "".join(lines[start - 1:node.end_lineno])
            found.append({
                "library": lib_name,
                "file": str(rel),
                "name": node.name,
                "line": node.lineno,
                "is_async": isinstance(node, ast.AsyncFunctionDef),
                "source": segment,
                "features": ast_features(node),
            })
    return found


def ast_features(node):
    args = node.args
    has_defaults = bool(args.defaults) or any(d is not None for d in args.kw_defaults)
    has_param_modes = bool(args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg)
    nested_defs = [n for n in ast.walk(node)
                   if n is not node and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    nested_classes = [n for n in ast.walk(node)
                      if n is not node and isinstance(n, ast.ClassDef)]
    return {
        "has_defaults": has_defaults,
        "has_param_modes": has_param_modes,
        "has_type_params": bool(getattr(node, "type_params", [])),
        "has_decorators": bool(node.decorator_list),
        "decorator_count": len(node.decorator_list),
        "has_nested_def": bool(nested_defs),
        "nested_def_names": [n.name for n in nested_defs],
        "has_nested_class": bool(nested_classes),
    }


def find_unsupported_bir(obj, path="bir"):
    """Recursively find unsupported markers in a BIR structure."""
    hits = []
    if isinstance(obj, dict):
        if obj.get("op") == "unsupported":
            hits.append({"path": path, "kind": "unsupported-op",
                         "reason": obj.get("reason")})
        if "unsupported" in obj:
            hits.append({"path": path, "kind": "unsupported-value",
                         "reason": str(obj.get("unsupported"))})
        for key, value in obj.items():
            hits.extend(find_unsupported_bir(value, f"{path}.{key}"))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            hits.extend(find_unsupported_bir(value, f"{path}[{i}]"))
    return hits


def own_unit(plan, name):
    """The top-level-function unit for this function, if present."""
    for unit in plan.get("units", []):
        if unit.get("name") == name and unit.get("boundary") == "top-level-function":
            return unit
    return None


def classify(fn, sliced, hits, plan):
    """Primary rejection category + human-readable detail.

    Returns (category, detail). Category is one of CATEGORIES, or None when
    the function is fully lowerable.
    """
    features = fn["features"]
    hit_reasons = sorted({(h.get("reason") or "") for h in hits})
    plan_reasons = sorted({(u.get("reason") or "")
                           for u in plan.get("unsupported", [])})
    fallback_reason = (plan.get("fallback") or {}).get("reason") or ""

    if sliced:
        if not hits:
            return None, None
        if any("callable" in r for r in hit_reasons):
            return "unmodelable call", "; ".join(hit_reasons)
        if any("signature" in r for r in hit_reasons):
            if features["has_defaults"] or features["has_param_modes"] \
                    or features["has_type_params"]:
                return "defaults", "; ".join(hit_reasons)
            if features["has_decorators"]:
                return "decorators", "; ".join(hit_reasons)
            return "other", "; ".join(hit_reasons)
        return "other", "; ".join(hit_reasons)

    # Not sliced: the slicing gate rejected it (or its component).
    unit = own_unit(plan, fn["name"])
    if unit is not None:
        tr = unit.get("translation", {})
        if tr.get("status") != "supported":
            reason = tr.get("reason") or ""
            if "parameter modes/defaults" in reason:
                if features["has_defaults"] or features["has_param_modes"] \
                        or features["has_type_params"]:
                    return "defaults", reason
                if features["has_decorators"]:
                    return "decorators", reason
                return "other", reason
            return "other", reason
    # Own unit supported but no slice: blocked by its component / module.
    if features["has_nested_def"]:
        for u in plan.get("unsupported", []):
            if u.get("kind") == "dependency-component" and (
                    u.get("name") == fn["name"]
                    or any(n in (u.get("name") or "") for n in features["nested_def_names"])):
                return "nested function", u.get("reason") or fallback_reason
    return "other", fallback_reason or "; ".join(plan_reasons)


def main():
    YIELD_STORE_DIR.mkdir(parents=True, exist_ok=True)
    store = Store(YIELD_STORE_DIR)
    all_fns = []
    for lib_name, root in LIBS:
        all_fns.extend(enumerate_functions(lib_name, root))
    print(f"[scan] {len(all_fns)} top-level functions enumerated "
          f"({sum(1 for f in all_fns if f['library'] == 'more-itertools')} more-itertools, "
          f"{sum(1 for f in all_fns if f['library'] == 'boltons')} boltons)")

    records = []
    started = time.perf_counter()
    for i, fn in enumerate(all_fns, 1):
        rec = {"library": fn["library"], "file": fn["file"], "name": fn["name"],
               "line": fn["line"], "is_async": fn["is_async"],
               "features": fn["features"]}
        t0 = time.perf_counter()
        try:
            output = reverse(fn["source"], store, context="slice")
            sliced = output.get("context") == "slice" and \
                output.get("slicing", {}).get("status") == "sliced"
            bundle = store.read(output["bundle_ref"])
            hits = find_unsupported_bir(bundle.get("bir", {}))
            rec["sliced"] = sliced
            rec["bir_unsupported_hits"] = hits
            rec["bir_unsupported_count"] = len(hits)
            rec["coverage"] = output.get("coverage")
            rec["plan_fallback_reason"] = (output.get("slicing", {}).get("fallback") or {}).get("reason")
            rec["plan_unsupported_reasons"] = sorted(
                {(u.get("reason") or "") for u in output.get("slicing", {}).get("unsupported", [])})
            if sliced and not hits:
                rec["verdict"] = "fully_lowerable"
                rec["category"] = None
                rec["detail"] = None
            else:
                category, detail = classify(fn, sliced, hits, output.get("slicing", {}))
                rec["verdict"] = "rejected"
                rec["category"] = category
                rec["detail"] = detail
            # Secondary metric: sliced, and the ONLY unsupported BIR
            # statements are docstring Expr markers (code body lowered).
            rec["docstring_only_failure"] = bool(
                sliced and hits and all(h.get("reason") == "Expr" for h in hits))
        except Exception as exc:  # noqa: BLE001 - record, don't crash the scan
            rec["verdict"] = "error"
            rec["category"] = "error"
            rec["detail"] = f"{type(exc).__name__}: {exc}"
            rec["sliced"] = False
            rec["bir_unsupported_count"] = None
        rec["seconds"] = round(time.perf_counter() - t0, 3)
        records.append(rec)
        if i % 50 == 0 or i == len(all_fns):
            done = [r for r in records if r["verdict"] == "fully_lowerable"]
            print(f"[scan] {i}/{len(all_fns)} done, fully lowerable so far: {len(done)}, "
                  f"elapsed {round(time.perf_counter() - started, 1)}s")

    summary = build_summary(records)
    summary["elapsed_seconds"] = round(time.perf_counter() - started, 1)
    RESULTS_PATH.write_text(json.dumps(
        {"summary": summary, "records": records},
        ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"[done] results -> {RESULTS_PATH}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def build_summary(records):
    def count(lib, verdict=None, category=None):
        return sum(1 for r in records
                   if (lib is None or r["library"] == lib)
                   and (verdict is None or r["verdict"] == verdict)
                   and (category is None or r["category"] == category))

    summary = {"total": len(records), "by_library": {}}
    for lib in ("more-itertools", "boltons"):
        total = count(lib)
        full = count(lib, verdict="fully_lowerable")
        summary["by_library"][lib] = {
            "total": total,
            "fully_lowerable": full,
            "fully_lowerable_pct": round(100.0 * full / total, 1) if total else 0.0,
            "sliced": sum(1 for r in records if r["library"] == lib and r.get("sliced")),
            "rejected": count(lib, verdict="rejected"),
            "error": count(lib, verdict="error"),
        }
    total = len(records)
    full = count(None, verdict="fully_lowerable")
    summary["combined"] = {
        "total": total,
        "fully_lowerable": full,
        "fully_lowerable_pct": round(100.0 * full / total, 1) if total else 0.0,
        "sliced": sum(1 for r in records if r.get("sliced")),
        "rejected": count(None, verdict="rejected"),
        "error": count(None, verdict="error"),
    }
    summary["rejection_categories"] = {
        c: count(None, verdict="rejected", category=c) for c in CATEGORIES}
    summary["rejection_categories_by_library"] = {
        lib: {c: count(lib, verdict="rejected", category=c) for c in CATEGORIES}
        for lib in ("more-itertools", "boltons")}
    summary["docstring_only_failures"] = sum(
        1 for r in records if r.get("docstring_only_failure"))
    summary["pilot_functions"] = {
        r["name"]: {"verdict": r["verdict"], "category": r["category"],
                    "sliced": r.get("sliced"),
                    "bir_unsupported_count": r.get("bir_unsupported_count")}
        for r in records if r["name"] in ("flatten", "chunked", "first")}
    return summary


if __name__ == "__main__":
    raise SystemExit(main())
