"""Trusted construction of provenance envelopes; model responses remain proposals."""
import datetime
import json

from behavior_proto.profile import PROFILE
from behavior_proto.primitive import CATALOG, PROVIDERS
from behavior_proto.validator import VALIDATOR_REVISION

from .schema import digest, prompt, schema, validate
from ..scorer import VERSION


def versions(task):
    return {"profile": digest(PROFILE), "validator": VALIDATOR_REVISION, "catalog": digest(CATALOG),
            "provider": digest(PROVIDERS), "prompt": digest(prompt(task)), "schema": digest(schema(task)),
            "scorer": VERSION}


def make_record(store, *, identifier, task_id, visible, output, task_type="reasoning_action",
                mode="mock", source_refs=(), lineage=(), family="fixture", structural="UNKNOWN"):
    version = versions("reasoning_action")
    record = {"schema_version": "df-0.1", "record_id": identifier, "job_id": "demo-preparation",
              "task_id": task_id, "source_refs": list(source_refs), "lineage": list(lineage),
              "task_family": family, "clone_hashes": [], "mode": mode, "versions": version,
              "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "input_ref": store.artifact(visible), "output_ref": store.artifact(output),
              "quality": {"structural": structural, "semantic": "NOT_RUN", "review": "pending",
                          "license": "UNKNOWN", "contamination": "UNKNOWN", "sensitive": False},
              "usage": {"calls": 0, "tokens": None, "seconds": 0, "money": None},
              "task_type": task_type, "trajectory_id": task_id, "step": 0,
              "prompt": [{"role": "system", "content": prompt("reasoning_action")},
                         {"role": "user", "content": json.dumps(visible)}],
              "completion": [{"role": "assistant", "content": json.dumps(output)}],
              "terminal": "UNKNOWN", "label_scope": "mock_contract", "error_category": None}
    previous = store.get('tasks', identifier)
    if previous is not None:
        record['created_at'] = previous['created_at']
    validate("task_record", record)
    store.append("tasks", identifier, record)
    return record
