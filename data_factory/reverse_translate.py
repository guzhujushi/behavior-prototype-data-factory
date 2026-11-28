"""Deterministic extraction first, optional proposals through a guarded adapter."""
from behavior_proto import translate_source
from behavior_proto.inventory import coverage

from .adapters.validator import ValidatorAdapter, inventory
from .common.schema import digest


def reverse(source, store, *, context="full", trusted_fixture=False):
    bundle, units = translate_source(source, "selected-source.py")
    adapter = ValidatorAdapter(store, exact_fixture_domain=trusted_fixture)
    result = adapter.check(bundle)
    frozen = inventory(source)
    for unit in frozen["units"]:
        unit["selected"] = unit["boundary"] == "top-level-function"
    report = store.read(result["report_ref"])
    return {"mode": "synthetic-fixture" if trusted_fixture else "static",
            "bundle_ref": store.artifact(bundle), "validation": result, "inventory": frozen,
            "coverage": coverage(units, report),
            "context": "full", "requested_context": context,
            "context_note": "dependency-safe slice unavailable; full task bundle used" if context == "slice" else None,
            "semantic": "NOT_RUN", "revision": digest(bundle)}


def main():
    from .cli import run
    run("reverse")


if __name__ == "__main__":
    main()
