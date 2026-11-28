"""Small fully offline preparation demo. No teacher calls or public code execution."""
import argparse
import copy
import json
import statistics
import time
from pathlib import Path

from behavior_proto import translate_source
from behavior_proto.primitive import CATALOG

from .adapters.oracle import fixture_oracle
from .adapters.validator import ValidatorAdapter
from .adapters.workspace import visible_slice
from .common.records import make_record
from .common.schema import ROOT, canonical, digest
from .common.storage import Store
from .dataset_export import export
from .discover_projects import discover, query
from .primitive_ingest import ingest
from .reasoning_teacher import replay
from .reverse_translate import reverse
from .scorer import features


def run(directory, *, parquet=False):
    output = Path(directory)
    if output.exists():
        raise ValueError("use a fresh demo destination")
    store = Store(output)
    metadata = {"repo": {"url": "https://github.com/example/offline-fixture", "commit": "a" * 40,
                         "license": None, "stars": 100, "age": 5, "archived": False, "fork": None},
                "description": "offline project fixture", "purpose": "small integer utilities",
                "usage": "fixture only", "has_tests": True, "evidence": ["repository-owned-test-fixture"]}
    project = discover(metadata, "compute an integer total with unspecified inputs")
    saved = store.save_project_candidate({"record": project})
    source = (ROOT / "examples/roundtrip.py").read_text()
    reversed_result = reverse(source, store, trusted_fixture=True, context="slice")
    bundle = store.read(reversed_result["bundle_ref"])
    correct = fixture_oracle(bundle)
    wrong = copy.deepcopy(bundle)
    wrong["bir"]["fn:choose"][0]["then"][0]["value"]["args"][1] = {"const": -4}
    wrong_report = ValidatorAdapter(store, exact_fixture_domain=True).check(wrong)
    wrong_oracle = fixture_oracle(wrong)
    proposal = {"candidate_ref": "fixture:increment", "operation": "reuse", "target_ref": "int.increment",
                "semantic_record": CATALOG["int.increment"], "provider_proposal": None, "optional_body_ref": None,
                "source_refs": [], "assumptions": [], "obligations": [], "unknowns": [], "rationale": "same seed"}
    primitive = ingest(proposal, store)
    task = {"target": "task-fixture", "description": "cancel an order with missing state policy",
            "obligations": ["preserve-authority"], "unknowns": [], "permissions": [], "catalog": ["int.increment"]}
    visible = visible_slice(task)
    action = {"action": "REQUIRE", "target": task["target"], "base_revision": digest(visible),
              "params": {"query": "Which order states allow cancellation?"}, "dependencies": [],
              "obligations": task["obligations"], "rationale": "Cancellation policy is required"}
    close = dict(action, action="CLOSE", params={})
    trace = replay(task, [close, action, action], store, max_calls=3)
    row = make_record(store, identifier="debug:one", task_id=task["target"], visible=visible, output=action,
                      lineage=["offline-fixture"], structural="PASS")
    (output / "records.jsonl").write_text(canonical(row) + "\n")
    (output / "versions.json").write_text(canonical(row["versions"]) + "\n")
    manifest = export([row], output / "datasets-debug", debug=True, current_versions=row["versions"], parquet=parquet)
    blocked = export([row], output / "datasets-training-blocked", current_versions=row["versions"])
    timings = []
    for _ in range(5):
        started = time.perf_counter()
        ValidatorAdapter(store, exact_fixture_domain=True).check(bundle)
        timings.append(time.perf_counter() - started)
    report = store.read(reversed_result["validation"]["report_ref"])
    score = features(report["checks"], report["obligations"])
    measurement = {"mode": "real-validator/fixture-oracle/mock-policy", "network_calls": 0,
                   "query": query("integer utilities"), "discovery": saved, "reverse": reversed_result,
                   "fixture_oracle": correct, "wrong_fallback": {"local": wrong_report["gates"],
                                                              "oracle": wrong_oracle},
                   "primitive": primitive, "trajectory": trace, "features": score,
                   "dataset": manifest, "training_export": blocked,
                   "timings": {"validate_samples": timings, "p50": statistics.median(timings),
                               "p95_nearest_rank": max(timings), "count": 5},
                   "performance_unmeasured": ["peak RAM", "CPU utilization", "live API throughput", "cache hit rate"]}
    (output / "report.json").write_text(json.dumps(measurement, indent=2) + "\n")
    markdown = ["# Offline Data Factory demo", "",
                "Mode is real v0.2 validation, repository fixture oracle and Mock Policy.", "",
                f"- Network calls {measurement['network_calls']}",
                f"- Original fixture test {correct['result']}",
                f"- Changed fallback local gate {wrong_report['gates']['enter_behavior']}",
                f"- Changed fallback oracle {wrong_oracle['result']}",
                f"- Mock candidate selected {trace['selected']}, terminal {trace['terminal']}",
                f"- Debug rows {manifest['rows']}, training rows {blocked['rows']}", "",
                "| Candidate | Gate | Terminal |", "| --- | --- | --- |"]
    markdown += [f"| {c['id']} | {c['gate']} | {c['terminal']} |" for c in trace["candidates"]]
    (output / "REPORT.md").write_text("\n".join(markdown) + "\n")
    return measurement


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--parquet", action="store_true")
    args = parser.parse_args()
    report = run(args.destination, parquet=args.parquet)
    print(canonical({"mode": report["mode"], "network_calls": 0, "dataset": report["dataset"]}))
