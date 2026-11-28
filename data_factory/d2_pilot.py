"""Record and replay one authored D2 trajectory in the existing staging store."""
import argparse
import datetime

from .adapters.d2 import CASE_FAMILY, ORDER_FLOW, POLICY_FACT, D2Runner
from .common.records import versions
from .common.schema import ROOT, canonical, digest, prompt, validate
from .common.storage import Store

PLAN = (
    ("REQUIRE", {"query": POLICY_FACT}, "The rule governing cancellation is missing."),
    ("VERIFY", {}, "Check the retrieved rule against independent cases."),
    ("CLOSE", {}, "Close after the business check passes."),
)


def _step(runner, action, index):
    store = runner.store
    before = store.artifact(runner.state)
    visible = store.artifact(runner.visible())
    action_ref = store.artifact(action)
    feedback = runner.apply(action)
    event = {
        "schema_version": "df-0.1", "task_id": ORDER_FLOW, "kind": "d2-transition", "mode": "real",
        "before_ref": before, "slice_ref": visible, "action_ref": action_ref,
        "candidates_ref": store.artifact([action]), "feedback_ref": store.artifact(feedback),
        "after_ref": store.artifact(runner.state), "cost": {"calls": 0, "tokens": None},
        "remaining_calls": 0, "terminal": feedback.get("terminal", "UNKNOWN"),
    }
    event["event_id"] = digest([index, event])
    return validate("event_record", event), feedback


def stage_d2(store, *, source_root=ROOT):
    runner = D2Runner(store, source_root=source_root)
    events = []
    for index, (kind, params, rationale) in enumerate(PLAN):
        visible = runner.visible()
        action = {
            "action": kind, "target": ORDER_FLOW, "base_revision": visible["base_revision"],
            "params": params, "dependencies": [] if kind == "REQUIRE" else [POLICY_FACT],
            "obligations": visible["obligations"], "rationale": rationale,
        }
        event, feedback = _step(runner, action, index)
        store.append("events", event["event_id"], event)
        events.append(event)
        if feedback["gate"] != "PASS":
            return {"status": feedback["gate"], "events": events}

    key = "d2:" + digest(events)
    existing = store.get("d2_runs", key)
    if existing is not None:
        return existing
    first = events[0]
    source = store.read(runner.state["policy_ref"])
    source_ref = {name: source[name] for name in ("repo", "path", "sha256", "line", "end_line")}
    source_ref["commit"] = "sha256:" + source["sha256"]  # Local content snapshot, not a Git commit.
    record = {
        "schema_version": "df-0.1", "record_id": key, "job_id": "d2-local-pilot", "task_id": ORDER_FLOW,
        "source_refs": [source_ref], "lineage": [source["repo"]], "task_family": CASE_FAMILY,
        "clone_hashes": [source["sha256"]], "mode": "real", "versions": versions("reasoning_action"),
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "input_ref": first["slice_ref"], "output_ref": first["action_ref"],
        "quality": {"structural": "PASS", "semantic": "PASS", "review": "pending",
                    "license": "UNKNOWN", "contamination": "UNKNOWN", "sensitive": False},
        "usage": {"calls": 0, "tokens": None, "seconds": 0, "money": None},
        "task_type": "reasoning_action", "trajectory_id": key, "step": 0,
        "prompt": [{"role": "system", "content": prompt("reasoning_action")},
                   {"role": "user", "content": canonical(store.read(first["slice_ref"]))}],
        "completion": [{"role": "assistant", "content": canonical(store.read(first["action_ref"]))}],
        "terminal": "PASS", "label_scope": "d2_scripted_require_with_independent_oracle", "error_category": None,
    }
    validate("task_record", record)
    run = {"status": "PASS", "events": events, "record": record}
    try:
        store.append("d2_runs", key, run)
    except ValueError:
        # A concurrent staging run may already have recorded the identical trace.
        existing = store.get("d2_runs", key)
        if existing is None or existing["events"] != events:
            raise
        return existing
    return run


def verify_staged_d2(store, record, *, source_root=ROOT):
    """Re-execute the local trace and require the exact originally staged row."""
    run = store.get("d2_runs", record["record_id"])
    if run is None or run["status"] != "PASS" or run["record"] != record:
        return None
    runner = D2Runner(store, source_root=source_root)
    if len(run["events"]) != len(PLAN):
        return None
    for index, event in enumerate(run["events"]):
        action = store.read(event["action_ref"])
        if action["action"] != PLAN[index][0]:
            return None
        replayed, feedback = _step(runner, action, index)
        if event != replayed or feedback["gate"] != "PASS":
            return None
    if runner.state["phase"] != "closed":
        return None
    return {"event_ids": [event["event_id"] for event in run["events"]],
            "business_check": runner.state["business_check"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Stage or verify a local D2 run")
    parser.add_argument("--root", required=True)
    parser.add_argument("--verify", metavar="RECORD_ID")
    args = parser.parse_args(argv)
    store = Store(args.root)
    if args.verify:
        run = store.get("d2_runs", args.verify)
        evidence = verify_staged_d2(store, run["record"]) if run is not None else None
        print(canonical({"evidence": evidence, "status": "PASS" if evidence else "UNKNOWN"}))
        return 0 if evidence else 1
    run = stage_d2(store)
    print(canonical(run["record"] if run["status"] == "PASS" else run))
    return 0 if run["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
