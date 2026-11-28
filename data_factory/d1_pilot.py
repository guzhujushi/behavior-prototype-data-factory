"""Run D1 with a frozen seed catalog and an independent result oracle."""
import argparse
from hashlib import sha256
from pathlib import Path

from behavior_proto import primitive, providers
from behavior_proto.profile import environment

from .common.schema import ROOT, canonical, parse
from .common.storage import Store

INT = {"builtin": "int"}
CASES = ROOT / "d1-d2" / "d1_cases.json"
PATH = (
    ("sum", "sum", {"list": INT}, frozenset({"list.int_sum", "list.int_count", "int.increment"})),
    ("clamp", "clamp", INT, frozenset({"int.clamp_nonnegative"})),
)


def _hash_module(module):
    return sha256(Path(module.__file__).read_bytes()).hexdigest()


def freeze_snapshot(store):
    """Store the exact declarations that the current seed rules will link."""
    return store.artifact({
        "kind": "d1-seed-v1",
        "catalog": primitive.CATALOG,
        "providers": primitive.PROVIDERS,
        "linker_sha256": _hash_module(primitive),
        "provider_code_sha256": _hash_module(providers),
    })


def _bind(snapshot, env, step, override=None):
    name, query, arg_type, registered = step
    catalog = snapshot["catalog"]
    matches = sorted(row["id"] for row in primitive.get_summary(query, catalog=catalog))
    candidate = override
    if candidate is None and len(matches) == 1:
        candidate = matches[0]
    report = {"step": name, "query": query, "matches": matches, "candidate": candidate}
    if candidate is None:
        return dict(report, status="UNKNOWN", reason="no unique retrieval result")
    status, reason, provider = primitive.link_primitives(
        candidate, [arg_type], env, catalog=catalog, providers=snapshot["providers"])
    if status != "PASS":
        return dict(report, status=status, reason=reason)
    if (candidate not in registered or candidate not in providers.IMPLEMENTATIONS
            or provider["entry"] != f"behavior_proto.providers:IMPLEMENTATIONS[{candidate}]"):
        return dict(report, status="UNKNOWN", reason="implementation not registered for D1")
    if catalog[candidate]["output"] != INT:
        return dict(report, status="FAIL", reason="output contract differs")
    return dict(report, status="PASS", provider=provider["id"], revision=catalog[candidate]["revision"])


def run_d1(store, *, snapshot_ref=None, sum_primitive=None):
    current_ref = freeze_snapshot(store)
    snapshot_ref = current_ref if snapshot_ref is None else snapshot_ref
    snapshot = store.read(snapshot_ref)
    if snapshot_ref != current_ref:
        # The store may contain older declarations, but executable code comes from this checkout.
        return {"status": "STALE", "snapshot_ref": snapshot_ref, "current_ref": current_ref}

    env = environment()
    bindings = [_bind(snapshot, env, PATH[0], sum_primitive), _bind(snapshot, env, PATH[1])]
    raw = CASES.read_bytes()
    result = {"snapshot_ref": snapshot_ref, "environment": env, "bindings": bindings,
              "oracle_sha256": sha256(raw).hexdigest(), "cases": []}
    blocked = next((row for row in bindings if row["status"] != "PASS"), None)
    if blocked is not None:
        result.update(status=blocked["status"], phase="binding")
    else:
        sum_items, clamp = (providers.IMPLEMENTATIONS[row["candidate"]] for row in bindings)
        for case in parse(raw.decode("utf-8")):
            amounts, expected = case["amounts"], case["expected"]
            if type(amounts) is not list or any(type(x) is not int for x in amounts) or type(expected) is not int:
                raise ValueError("D1 oracle is outside the exact integer-list domain")
            observed = clamp(sum_items(amounts))
            result["cases"].append(dict(case, observed=observed,
                                        status="PASS" if type(observed) is int and observed == expected else "FAIL"))
        passed = bool(result["cases"]) and all(row["status"] == "PASS" for row in result["cases"])
        result.update(status="PASS" if passed else "FAIL", phase="independent_oracle")
    return dict(result, evidence_ref=store.artifact(result))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Execute the independently verified D1 order-total pilot")
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--snapshot")
    parser.add_argument("--sum-primitive")
    args = parser.parse_args(argv)
    run = run_d1(Store(args.root), snapshot_ref=args.snapshot, sum_primitive=args.sum_primitive)
    print(canonical(run))
    return 0 if run["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
