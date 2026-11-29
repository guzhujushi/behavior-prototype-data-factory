"""Generic M3 reasoning-action Runner with replayable evidence records.

The Runner is transport-agnostic: tests and local fixtures can supply a
scripted teacher, while a future live run can supply ``Policy`` or an object
with the same ``propose`` method. It never selects a teacher endpoint itself.
BM25 only proposes Primitive candidates. A separate oracle decides bindings.
"""
import copy
import datetime
import re
from collections.abc import Mapping
from typing import Protocol

from .adapters.workspace import M3Workspace, visible_slice
from .common.records import versions
from .common.schema import canonical, digest, prompt, schema, validate
from .common.storage import Store
from .retriever import make_retriever

RUNNER_VERSION = "m3-runner-0.1"
SLICE_FIELDS = ("target", "description", "obligations", "unknowns", "permissions", "catalog")
META_FIELDS = ("source_refs", "repo", "commit", "task_family", "primitive_query")
EVALUATOR_FIELDS = {"reference", "hidden_tests"}


class BindingOracle(Protocol):
    """Independent contract for adjudicating one selected Primitive candidate."""

    name: str

    def check(self, candidate, *, query, task, context):
        """Return ``{"status": "PASS"|"FAIL"|"UNKNOWN", "reason": str, ...}``."""


class UnavailableBindingOracle:
    """Fail closed until the caller wires an actual independent oracle."""

    name = "unavailable-independent-oracle"

    def check(self, candidate, *, query, task, context):
        return {"status": "UNKNOWN",
                "reason": "no independent binding oracle is configured"}


class CallableBindingOracle:
    """Adapt a pure ``check(candidate, *, query, task, context)`` callable."""

    def __init__(self, check, *, name=None):
        if not callable(check):
            raise TypeError("binding oracle must be callable")
        self.check = check
        self.name = name or getattr(check, "__name__", type(check).__name__)


class ScriptedTeacher:
    """Deterministic local teacher for tests and explicit Mock demonstrations."""

    name = "mock-scripted"
    mode = "mock"

    def __init__(self, actions):
        self.actions = list(actions)
        self.calls = 0

    def propose(self, task, *, base_revision, sample_id):
        if self.calls >= len(self.actions):
            raise ValueError("scripted teacher has no remaining action")
        item = self.actions[self.calls]
        self.calls += 1
        if callable(item):
            action = item(task, base_revision=base_revision, sample_id=sample_id)
        else:
            action = copy.deepcopy(item)
            action["base_revision"] = base_revision
        if not isinstance(action, Mapping):
            raise ValueError("scripted teacher must return a mapping action")
        action = dict(action)
        action.setdefault("target", task["target"])
        action.setdefault("base_revision", base_revision)
        action.setdefault("obligations", task["obligations"])
        action.setdefault("dependencies", [])
        action.setdefault("params", {})
        action.setdefault("rationale", "Deterministic Mock fixture action")
        return {"data": validate("reasoning_action", action), "transport": "mock",
                "usage": {"total_tokens": 0},
                "attempts": [{"mode": "mock", "status": 200, "seconds": 0}],
                "sample_id": sample_id, "replay": False}


def _contains_evaluator_fields(value):
    if isinstance(value, Mapping):
        return bool(EVALUATOR_FIELDS.intersection(value)) or any(
            _contains_evaluator_fields(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_evaluator_fields(item) for item in value)
    return False


def _string_list(value):
    return isinstance(value, (list, tuple)) and all(
        isinstance(item, str) and item for item in value)


def _slice_problem(record):
    targets = record.get("targets")
    if not _string_list(targets) or not targets:
        return "slice record has no usable targets"
    ranges = record.get("ranges")
    if not isinstance(ranges, list) or not ranges:
        return "slice record has no source ranges"
    for span in ranges:
        if (not isinstance(span, Mapping) or not isinstance(span.get("file"), str)
                or not span.get("file") or not isinstance(span.get("line"), int)
                or isinstance(span.get("line"), bool) or not isinstance(span.get("end_line"), int)
                or isinstance(span.get("end_line"), bool)):
            return "slice record contains an invalid source range"
    sha256 = record.get("source_sha256")
    if not isinstance(sha256, str) or re.fullmatch(r"[0-9a-f]{64}", sha256) is None:
        return "slice record has no valid source_sha256"
    if "dependency_symbols" in record and not _string_list(record["dependency_symbols"]):
        return "slice record has invalid dependency symbols"
    return None


def _slice_records(slicing):
    if isinstance(slicing, (list, tuple)):
        records = [copy.deepcopy(dict(item)) for item in slicing
                   if isinstance(item, Mapping) and item.get("targets")]
        if not records:
            return [], "slice list contains no usable target record"
        for record in records:
            problem = _slice_problem(record)
            if problem:
                return [], problem
        return records, None
    if not isinstance(slicing, Mapping):
        return [], "no dependency-safe slice record supplied"
    if "targets" in slicing and "ranges" in slicing:
        record = copy.deepcopy(dict(slicing))
        problem = _slice_problem(record)
        if problem:
            return [], problem
        return [record], None
    records = [copy.deepcopy(dict(item)) for item in slicing.get("slices", [])
               if isinstance(item, Mapping) and item.get("targets")]
    if records and slicing.get("status", "sliced") != "fallback-full":
        for record in records:
            problem = _slice_problem(record)
            if problem:
                return [], problem
        return records, None
    fallback = slicing.get("fallback")
    reason = fallback.get("reason") if isinstance(fallback, Mapping) else None
    return [], reason or "dependency-safe slice plan contains no usable slice"


def _selected_slicing(slicing, records):
    if isinstance(slicing, Mapping) and "targets" in slicing and "ranges" in slicing:
        return {"status": "sliced", "slices": copy.deepcopy(records),
                "fallback": {"used": False, "reason": None}}
    if isinstance(slicing, Mapping):
        view = copy.deepcopy(dict(slicing))
        view["status"] = "sliced"
        view["slices"] = copy.deepcopy(records)
        view.setdefault("fallback", {"used": False, "reason": None})
        return view
    return {"status": "sliced", "slices": copy.deepcopy(records),
            "fallback": {"used": False, "reason": None}}


def _fallback_slicing(slicing, reason):
    view = copy.deepcopy(dict(slicing)) if isinstance(slicing, Mapping) else {}
    view.setdefault("slices", [])
    view["status"] = "fallback-full"
    view["fallback"] = {"used": True, "reason": reason}
    return view


def normalize_slice_context(task, slicing=None, *, requested="slice"):
    """Normalize one slice record or a slicing plan into explicit context metadata."""
    if not isinstance(task, Mapping) or "target" not in task:
        raise TypeError("task must be a mapping with a target")
    if requested not in {"slice", "full"}:
        raise ValueError("requested context must be slice or full")
    if requested == "full":
        records, fallback_reason = [], "full context requested"
    else:
        records, fallback_reason = _slice_records(slicing)
    aliases = {str(task["target"]), "fn:" + str(task["target"])}
    matching = [item for item in records if aliases.intersection(item.get("targets", []))]
    if matching:
        records = matching
    elif records:
        records = []
        fallback_reason = (f"slice plan does not contain task target {task['target']!r}")
    targets = sorted({target for item in records for target in item.get("targets", [])})
    dependencies = sorted({name for item in records for name in item.get("dependency_symbols", [])})
    ranges = []
    seen_ranges = set()
    for item in records:
        for span in item.get("ranges", []):
            key = canonical(span)
            if key not in seen_ranges:
                seen_ranges.add(key)
                ranges.append(copy.deepcopy(span))
    hashes = [item.get("source_sha256") for item in records if item.get("source_sha256")]
    if records:
        note = (f"dependency-safe slices selected: {len(records)} component(s), "
                f"{len(targets)} target(s)")
        used = "slice"
        slicing_view = _selected_slicing(slicing, records)
    else:
        reason = fallback_reason or "no supported dependency-safe slice is available"
        note = f"dependency-safe slice unavailable: {reason}; full task bundle used"
        used = "full"
        slicing_view = _fallback_slicing(slicing, reason)
    return {
        "requested": requested,
        "used": used,
        "note": note,
        "context_note": note,
        "slicing": slicing_view,
        "slice_records": records,
        "slice_ids": [item.get("slice_id") for item in records if item.get("slice_id")],
        "targets": targets,
        "dependency_symbols": dependencies,
        "ranges": ranges,
        "source_sha256": hashes[0] if len(hashes) == 1 else hashes,
        "unsupported": copy.deepcopy(slicing.get("unsupported", []))
        if isinstance(slicing, Mapping) else [],
    }


def _catalog_key(item):
    if isinstance(item, str):
        return item
    if isinstance(item, Mapping):
        return item.get("id")
    return None


def build_primitive_catalog(task, context, *, retriever=None, limit=5):
    """Use BM25 to propose candidates; never assign binding status here."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    retriever = retriever or make_retriever("bm25")
    query = task.get("primitive_query")
    if not isinstance(query, str) or not query:
        parts = [str(task.get("description", "")), str(task.get("target", "")),
                 " ".join(context.get("dependency_symbols", [])),
                 " ".join(context.get("targets", []))]
        query = " ".join(part for part in parts if part)
    ranked = list(retriever.retrieve(query, limit=limit)) if query else []
    merged = []
    seen = set()
    for item in [*ranked, *task.get("catalog", [])]:
        key = _catalog_key(item)
        if key is not None and key in seen:
            continue
        if key is not None:
            seen.add(key)
        merged.append(copy.deepcopy(item))
    evidence = {
        "query": query,
        "retriever": getattr(retriever, "name", type(retriever).__name__),
        "limit": limit,
        "candidate_ids": [key for key in (_catalog_key(item) for item in ranked)
                          if key is not None],
        "scores": {item["id"]: item.get("score") for item in ranked
                   if isinstance(item, Mapping) and "id" in item},
        "matched_terms": {item["id"]: item.get("matched_terms") for item in ranked
                          if isinstance(item, Mapping) and "id" in item},
    }
    return merged, evidence


def _source_refs(task, context):
    if context["used"] != "slice":
        return copy.deepcopy(list(task.get("source_refs", [])))
    repo = task.get("repo", "local")
    refs = []
    for item in context["slice_records"]:
        spans = item.get("ranges", [])
        files = sorted({span.get("file") for span in spans if span.get("file")})
        sha256 = item.get("source_sha256")
        if not sha256:
            continue
        refs.append({
            "repo": repo,
            "commit": task.get("commit") or "sha256:" + sha256,
            "path": files[0] if len(files) == 1 else item.get("slice_id", "slice"),
            "sha256": sha256,
            "line": min((span.get("line", 0) for span in spans), default=0),
            "end_line": max((span.get("end_line", 0) for span in spans), default=0),
        })
    return refs


def _teacher_name(teacher, override=None):
    if override:
        return override
    return getattr(teacher, "name", getattr(teacher, "__name__", type(teacher).__name__))


def _component_name(value):
    if value is None:
        return None
    name = getattr(value, "name", None) or getattr(value, "__name__", None)
    return name or type(value).__name__


def _call_teacher(teacher, visible, *, step, sample_id):
    if hasattr(teacher, "propose"):
        response = teacher.propose(visible, base_revision=visible["base_revision"],
                                   sample_id=sample_id)
    elif callable(teacher):
        response = teacher(visible, step=step, sample_id=sample_id)
    else:
        raise TypeError("teacher must expose propose() or be callable")
    if isinstance(response, Mapping) and isinstance(response.get("data"), Mapping):
        action = copy.deepcopy(dict(response["data"]))
        metadata = dict(response)
    elif isinstance(response, Mapping) and "action" in response:
        action = copy.deepcopy(dict(response))
        metadata = {}
    else:
        raise ValueError("teacher returned no structured reasoning_action")
    return validate("reasoning_action", action), metadata


def _response_mode(metadata, teacher):
    transport = metadata.get("transport")
    if transport == "http":
        return "real"
    if transport == "http_fixture":
        return "synthetic-fixture"
    mode = getattr(teacher, "mode", "mock")
    return mode if mode in {"real", "mock", "synthetic-fixture"} else "mock"


def _event_mode(mode):
    return "real" if mode in {"real", "synthetic-fixture"} else "mock"


def _usage(metadata):
    usage = metadata.get("usage")
    tokens = usage.get("total_tokens") if isinstance(usage, Mapping) else None
    if type(tokens) is not int or tokens < 0:
        tokens = None
    seconds = 0.0
    attempts = metadata.get("attempts") if isinstance(metadata.get("attempts"), list) else []
    for item in attempts:
        value = item.get("seconds", 0) if isinstance(item, Mapping) else 0
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            seconds += value
    return tokens, seconds


def _terminal_for(feedback):
    return feedback.get("terminal") or (
        "FAIL" if feedback.get("gate") == "FAIL" else "UNKNOWN")


def _transition(store, workspace, action, index, max_steps, *, event_mode, tokens):
    before = store.artifact(workspace.state)
    visible = workspace.visible()
    visible_ref = store.artifact(visible)
    catalog_ref = store.artifact(workspace.state["catalog"])
    action_ref = store.artifact(action)
    feedback = workspace.apply(action)
    feedback_ref = store.artifact(feedback)
    after = store.artifact(workspace.state)
    event = {
        "schema_version": "df-0.1", "task_id": action["target"], "kind": "m3-transition",
        "mode": event_mode, "before_ref": before, "slice_ref": visible_ref,
        "candidates_ref": catalog_ref, "action_ref": action_ref,
        "feedback_ref": feedback_ref, "after_ref": after,
        "cost": {"calls": 1, "tokens": tokens}, "remaining_calls": max_steps - index - 1,
        "terminal": _terminal_for(feedback),
    }
    event["event_id"] = digest([index, event])
    return validate("event_record", event), feedback, visible_ref, action_ref


def _task_record(store, *, run_signature, resume, index, visible, action, feedback,
                 visible_ref, action_ref, source_refs, task_family, mode, tokens, seconds):
    repos = sorted({item["repo"] for item in source_refs})
    hashes = [item["sha256"] for item in source_refs]
    terminal = _terminal_for(feedback)
    mode = mode if mode in {"real", "mock", "synthetic-fixture"} else "mock"
    label = {"real": "m3_real_runtime_contract",
             "mock": "m3_mock_runtime_contract",
             "synthetic-fixture": "m3_synthetic_fixture_runtime_contract"}[mode]
    record = {
        "schema_version": "df-0.1",
        "record_id": "m3-v2:" + digest([run_signature, index, action]),
        "job_id": resume,
        "task_id": action["target"],
        "source_refs": copy.deepcopy(source_refs),
        "lineage": repos,
        "task_family": task_family,
        "clone_hashes": hashes,
        "mode": mode,
        "versions": versions("reasoning_action"),
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "input_ref": visible_ref,
        "output_ref": action_ref,
        "quality": {"structural": "PASS", "semantic": "NOT_RUN", "review": "pending",
                    "license": "UNKNOWN", "contamination": "UNKNOWN", "sensitive": False},
        "usage": {"calls": 1, "tokens": tokens, "seconds": seconds, "money": None},
        "task_type": "reasoning_action",
        "trajectory_id": run_signature,
        "step": index,
        "prompt": [{"role": "system", "content": prompt("reasoning_action")},
                   {"role": "user", "content": canonical(visible)}],
        "completion": [{"role": "assistant", "content": canonical(action)}],
        "terminal": terminal,
        "label_scope": label,
        "error_category": "workspace_gate_fail" if feedback.get("gate") == "FAIL" else None,
    }
    existing = store.get('tasks', record['record_id'])
    if existing is not None:
        # A crash may leave a step record before its run envelope. Creation time
        # and measured latency belong to the first durable observation.
        record['created_at'] = existing['created_at']
        record['usage']['seconds'] = existing['usage']['seconds']
        if record != existing:
            raise ValueError('resume step differs from immutable task evidence')
        return existing
    return validate("task_record", record)


def _record_evidence(store, *, run_signature, sample_id, index, context, event, feedback,
                     reasoning_record, teacher_metadata):
    binding = feedback.get("binding")
    verification = feedback.get("verification")
    binding_status = binding["oracle"]["status"] if binding else "NO_BINDING"
    verifier_status = (verification.get("status", "UNKNOWN")
                       if isinstance(verification, Mapping) else "NOT_RUN")
    return {
        "schema_version": "df-0.1",
        "record_id": reasoning_record["record_id"],
        "kind": "reasoning_action",
        "task_id": reasoning_record["task_id"],
        "trajectory_id": run_signature,
        "step": index,
        "reasoning_action": reasoning_record,
        "evidence": {
            "sources": {
                "context": copy.deepcopy(context),
                "source_refs": copy.deepcopy(reasoning_record["source_refs"]),
                "before_ref": event["before_ref"],
                "slice_ref": event["slice_ref"],
                "catalog_ref": event["candidates_ref"],
                "action_ref": event["action_ref"],
                "feedback_ref": event["feedback_ref"],
                "after_ref": event["after_ref"],
                "input_revision": store.read(event["slice_ref"])["base_revision"],
                "result_revision": store.read(event["after_ref"])["revision"],
                "versions": copy.deepcopy(reasoning_record["versions"]),
            },
            "review": {
                "structural": "PASS",
                "semantic": "UNKNOWN",
                "binding_oracle": binding_status,
                "verifier": verifier_status,
                "oracle": binding_status,
                "human": "pending",
                "note": "Independent oracle adjudicates binding only; task semantics remain unverified.",
            },
            "replay": {
                "resume_signature": run_signature,
                "sample_id": sample_id,
                "action_sha256": digest(reasoning_record["completion"][0]["content"]),
                "event_sha256": digest(event),
                "feedback_sha256": event["feedback_ref"],
                "teacher_request_hash": teacher_metadata.get("request_hash"),
                "response_replay": bool(teacher_metadata.get("replay", False)),
                "response_sample_id": teacher_metadata.get("sample_id"),
            },
        },
    }


class M3Runner:
    """Bounded, resumable loop over one teacher action per Workspace state."""

    def __init__(self, store, task, base_revision, teacher, *, slicing=None,
                 retriever=None, oracle=None, verifier=None, resume="m3-local",
                 max_steps=8, catalog_limit=5, teacher_id=None):
        if not isinstance(store, Store):
            raise TypeError("store must be a Store")
        if not isinstance(task, Mapping):
            raise TypeError("task must be a mapping")
        if _contains_evaluator_fields(task):
            raise ValueError("evaluator fields are not accepted by the M3 Runner")
        if _contains_evaluator_fields(slicing):
            raise ValueError("evaluator fields are not accepted in slicing evidence")
        if not isinstance(base_revision, str) or not base_revision.strip():
            raise ValueError("base_revision must be a nonempty string")
        if not isinstance(max_steps, int) or isinstance(max_steps, bool) or not 1 <= max_steps <= 20:
            raise ValueError("max_steps must be 1..20")
        if not isinstance(catalog_limit, int) or isinstance(catalog_limit, bool) or catalog_limit <= 0:
            raise ValueError("catalog_limit must be a positive integer")
        if not isinstance(resume, str) or not resume:
            raise ValueError("resume must be a nonempty string")
        for field in ("target", "description"):
            if not isinstance(task.get(field), str) or not task[field]:
                raise ValueError(f"task.{field} must be a nonempty string")
        for field in ("obligations", "unknowns", "permissions"):
            if field in task and not _string_list(task[field]):
                raise ValueError(f"task.{field} must be a list of nonempty strings")
        if "catalog" in task and not isinstance(task["catalog"], list):
            raise ValueError("task.catalog must be a list")
        if "source_refs" in task and not isinstance(task["source_refs"], list):
            raise ValueError("task.source_refs must be a list")
        self.store = store
        self.task = {
            "target": copy.deepcopy(task["target"]),
            "description": copy.deepcopy(task["description"]),
            "obligations": copy.deepcopy(list(task.get("obligations", []))),
            "unknowns": copy.deepcopy(list(task.get("unknowns", []))),
            "permissions": copy.deepcopy(list(task.get("permissions", []))),
            "catalog": copy.deepcopy(list(task.get("catalog", []))),
        }
        self.task_meta = {}
        for key in META_FIELDS:
            if key in task:
                value = copy.deepcopy(task[key])
                self.task_meta[key] = list(value) if key == "source_refs" else value
        self.base_revision = base_revision
        self.teacher = teacher
        self.retriever = retriever or make_retriever("bm25")
        self.oracle = oracle if oracle is not None else UnavailableBindingOracle()
        self.verifier = verifier
        self.resume = resume
        self.max_steps = max_steps
        self.catalog_limit = catalog_limit
        self.teacher_id = _teacher_name(teacher, teacher_id)
        self.context = normalize_slice_context(task, slicing)
        catalog_task = dict(self.task_meta, target=self.task["target"],
                            description=self.task["description"],
                            catalog=copy.deepcopy(self.task["catalog"]))
        self.catalog, self.retrieval = build_primitive_catalog(
            catalog_task, self.context, retriever=self.retriever, limit=catalog_limit)
        self.task["catalog"] = copy.deepcopy(self.catalog)
        validate("reasoning_slice", dict(copy.deepcopy(self.task), base_revision=base_revision))
        self.workspace = M3Workspace(
            self.task, base_revision=base_revision, context=self.context,
            catalog=self.catalog, oracle=self.oracle, verifier=self.verifier)
        self.signature = digest({
            "runner": RUNNER_VERSION, "identity_version": 2, "task": self.task, "task_meta": self.task_meta,
            "base_revision": base_revision, "context": self.context,
            "slicing_sha256": digest(self.context["slicing"]),
            "catalog": self.catalog, "retrieval": self.retrieval,
            "prompt_sha256": digest(prompt("reasoning_action")),
            "schema_sha256": digest(schema("reasoning_action")),
            "versions": versions("reasoning_action"), "teacher": self.teacher_id,
            "teacher_fingerprint": getattr(teacher, "fingerprint", None),
            "oracle": _component_name(self.oracle),
            "verifier": _component_name(self.verifier),
            "resume": resume, "max_steps": max_steps, "catalog_limit": catalog_limit,
        })
        self.records = []
        self.events = []
        self.modes = []

    def _run_step(self, index):
        visible = self.workspace.visible()
        sample_id = "m3-sample-v2:" + digest([self.resume, self.signature, index])
        action, metadata = _call_teacher(self.teacher, visible, step=index, sample_id=sample_id)
        mode = _response_mode(metadata, self.teacher)
        tokens, seconds = _usage(metadata)
        event, feedback, visible_ref, action_ref = _transition(
            self.store, self.workspace, action, index, self.max_steps,
            event_mode=_event_mode(mode), tokens=tokens)
        source_refs = _source_refs(self.task_meta, self.context)
        reasoning_record = _task_record(
            self.store, run_signature=self.signature, resume=self.resume, index=index,
            visible=visible, action=action, feedback=feedback, visible_ref=visible_ref,
            action_ref=action_ref, source_refs=source_refs,
            task_family=self.task_meta.get("task_family", self.task["target"]),
            mode=mode, tokens=tokens, seconds=seconds)
        evidence = _record_evidence(
            self.store, run_signature=self.signature, sample_id=sample_id, index=index,
            context=self.context, event=event, feedback=feedback,
            reasoning_record=reasoning_record, teacher_metadata=metadata)
        self.store.append("events", event["event_id"], event)
        self.store.append("tasks", reasoning_record["record_id"], reasoning_record)
        self.events.append(event)
        self.records.append(evidence)
        self.modes.append(mode)
        return feedback

    def _status(self, terminal, gate, exhausted):
        if terminal == "PASS":
            return "PASS"
        if terminal == "FAIL" or gate == "FAIL":
            return "FAIL"
        if exhausted:
            return "BUDGET"
        return "UNKNOWN"

    def run(self):
        existing = self.store.get("m3_runs", self.signature)
        if existing is not None:
            if verify_run(self.store, existing) is None:
                raise ValueError("stored M3 run failed replay verification")
            return dict(existing, replay=True)
        terminal = "UNKNOWN"
        gate = "UNKNOWN"
        exhausted = True
        for index in range(self.max_steps):
            feedback = self._run_step(index)
            gate = feedback["gate"]
            terminal = _terminal_for(feedback)
            if terminal != "UNKNOWN" or gate != "PASS":
                exhausted = False
                break
        mode = "real" if "real" in self.modes else (
            "synthetic-fixture" if "synthetic-fixture" in self.modes else "mock")
        source_refs = _source_refs(self.task_meta, self.context)
        input_bundle = {
            "task": copy.deepcopy(self.task), "task_meta": copy.deepcopy(self.task_meta),
            "base_revision": self.base_revision, "context": copy.deepcopy(self.context),
            "catalog": copy.deepcopy(self.catalog)}
        run = {
            "schema_version": "df-0.1", "runner_version": RUNNER_VERSION, "identity_version": 2,
            "status": self._status(terminal, gate, exhausted),
            "terminal": terminal, "mode": mode, "task_id": self.task["target"],
            "task_family": self.task_meta.get("task_family", self.task["target"]),
            "trajectory_id": self.signature, "resume_signature": self.signature,
            "resume": self.resume, "base_revision": self.base_revision,
            "context": copy.deepcopy(self.context),
            "catalog": {"evidence": copy.deepcopy(self.retrieval),
                        "items": copy.deepcopy(self.catalog)},
            "input": copy.deepcopy(input_bundle),
            "input_ref": self.store.artifact(input_bundle),
            "source_refs": source_refs,
            "records": self.records, "events": self.events,
            "final_state_ref": self.store.artifact(self.workspace.state),
            "steps": len(self.records), "max_steps": self.max_steps,
            "catalog_limit": self.catalog_limit,
            "oracle": _component_name(self.oracle),
            "verifier": _component_name(self.verifier),
            "training_eligible": False,
            "review_required": True,
            "label_scope": "m3_runner_contract_evidence_only",
            "replay": False,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        try:
            self.store.append("m3_runs", self.signature, run)
        except ValueError:
            existing = self.store.get("m3_runs", self.signature)
            if (existing is None or existing.get("events") != self.events
                    or existing.get("final_state_ref") != run["final_state_ref"]):
                raise
            return existing
        return run


def run_task(store, task, base_revision, teacher, **kwargs):
    """Convenience wrapper around :class:`M3Runner`."""
    return M3Runner(store, task, base_revision, teacher, **kwargs).run()


class _RecordedBindingOracle:
    name = "recorded-binding-observation"

    def __init__(self):
        self.result = None

    def check(self, candidate, *, query, task, context):
        if self.result is None:
            return {"status": "UNKNOWN", "reason": "no recorded binding observation"}
        return copy.deepcopy(self.result)


class _RecordedVerifier:
    name = "recorded-verification-observation"

    def __init__(self):
        self.result = None

    def __call__(self, visible, *, bindings):
        if self.result is None:
            return {"status": "UNKNOWN", "reason": "no recorded verification observation"}
        return copy.deepcopy(self.result)


def verify_run(store, run, *, oracle=None, verifier=None):
    """Replay recorded actions and observations, then compare every event and state."""
    if isinstance(run, str):
        run = store.get("m3_runs", run)
    if not isinstance(run, Mapping):
        return None
    try:
        inputs = run["input"]
        events = run["events"]
        records = run["records"]
        max_steps = run.get("max_steps", len(events))
        if not isinstance(inputs, Mapping) or not isinstance(events, list) or not isinstance(records, list):
            return None
        if len(events) != len(records) or not events:
            return None
        input_task = inputs["task"]
        input_meta = inputs.get("task_meta", {})
        input_context = inputs["context"]
        input_catalog = inputs["catalog"]
        base_revision = inputs["base_revision"]
        if run.get("context") != input_context:
            return None
        if run.get("catalog", {}).get("items") != input_catalog:
            return None
        if run.get("source_refs") != _source_refs(input_meta, input_context):
            return None
        recorded_oracle = _RecordedBindingOracle()
        recorded_verifier = _RecordedVerifier()
        workspace = M3Workspace(
            input_task, base_revision=base_revision, context=input_context,
            catalog=input_catalog,
            oracle=oracle if oracle is not None else recorded_oracle,
            verifier=verifier if verifier is not None else recorded_verifier)
        replayed = []
        for index, (event, record) in enumerate(zip(events, records)):
            if not isinstance(event, Mapping) or not isinstance(record, Mapping):
                return None
            training = record.get("reasoning_action")
            evidence = record.get("evidence")
            if not isinstance(training, Mapping) or not isinstance(evidence, Mapping):
                return None
            validate("task_record", training)
            validate("event_record", event)
            sources = evidence.get("sources")
            review = evidence.get("review")
            replay = evidence.get("replay")
            if not all(isinstance(item, Mapping) for item in (sources, review, replay)):
                return None
            if record.get("record_id") != training.get("record_id"):
                return None
            if record.get("task_id") != training.get("task_id"):
                return None
            if record.get("trajectory_id") != run.get("resume_signature"):
                return None
            if record.get("step") != index or training.get("step") != index:
                return None
            if store.get("tasks", training["record_id"]) != training:
                return None
            if store.get("events", event["event_id"]) != event:
                return None
            if (sources.get("before_ref") != event.get("before_ref")
                    or sources.get("slice_ref") != event.get("slice_ref")
                    or sources.get("catalog_ref") != event.get("candidates_ref")
                    or sources.get("action_ref") != event.get("action_ref")
                    or sources.get("feedback_ref") != event.get("feedback_ref")
                    or sources.get("after_ref") != event.get("after_ref")):
                return None
            if sources.get("source_refs") != training.get("source_refs"):
                return None
            if sources.get("context") != input_context:
                return None
            if sources.get("versions") != training.get("versions"):
                return None
            sample_id = ("m3-sample-v2:" + digest([run.get('resume'), run.get('resume_signature'), index])
                         if run.get('identity_version') == 2 else
                         f"{run.get('resume')}:{str(run.get('resume_signature'))[:12]}:{index}")
            if (replay.get("resume_signature") != run.get("resume_signature")
                    or replay.get("sample_id") != sample_id
                    or replay.get("action_sha256") != digest(training["completion"][0]["content"])
                    or replay.get("event_sha256") != digest(event)
                    or replay.get("feedback_sha256") != event.get("feedback_ref")):
                return None
            if store.artifact(workspace.state) != event["before_ref"]:
                return None
            if store.artifact(workspace.visible()) != event["slice_ref"]:
                return None
            if store.artifact(workspace.state["catalog"]) != event["candidates_ref"]:
                return None
            action = store.read(event["action_ref"])
            if store.artifact(action) != event["action_ref"]:
                return None
            recorded_feedback = store.read(event["feedback_ref"])
            if store.artifact(recorded_feedback) != event["feedback_ref"]:
                return None
            visible = store.read(event["slice_ref"])
            if sources.get("input_revision") != visible["base_revision"]:
                return None
            if sources.get("result_revision") != store.read(event["after_ref"])["revision"]:
                return None
            if training.get("terminal") != _terminal_for(recorded_feedback):
                return None
            expected_error = ("workspace_gate_fail"
                              if recorded_feedback.get("gate") == "FAIL" else None)
            if training.get("error_category") != expected_error:
                return None
            if (training.get("input_ref") != event.get("slice_ref")
                    or training.get("output_ref") != event.get("action_ref")):
                return None
            if training.get("prompt") != [
                    {"role": "system", "content": prompt("reasoning_action")},
                    {"role": "user", "content": canonical(visible)}]:
                return None
            if training.get("completion") != [{"role": "assistant", "content": canonical(action)}]:
                return None
            binding = recorded_feedback.get("binding")
            binding_status = (binding["oracle"]["status"]
                              if isinstance(binding, Mapping) else "NO_BINDING")
            verification = recorded_feedback.get("verification")
            verifier_status = (verification.get("status", "UNKNOWN")
                               if isinstance(verification, Mapping) else "NOT_RUN")
            if (review.get("structural") != "PASS" or review.get("semantic") != "UNKNOWN"
                    or review.get("human") != "pending"
                    or review.get("binding_oracle") != binding_status
                    or review.get("oracle") != binding_status
                    or review.get("verifier") != verifier_status):
                return None
            if oracle is None and isinstance(recorded_feedback.get("binding"), Mapping):
                recorded_oracle.result = recorded_feedback["binding"].get("oracle")
            if verifier is None and isinstance(recorded_feedback.get("verification"), Mapping):
                recorded_verifier.result = recorded_feedback["verification"]
            replayed_event, feedback, _, _ = _transition(
                store, workspace, action, index, max_steps,
                event_mode=event_mode_for(record), tokens=training["usage"]["tokens"])
            if replayed_event != event or feedback != recorded_feedback:
                return None
            if store.artifact(workspace.state) != event["after_ref"]:
                return None
            replayed.append(replayed_event)
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        return None
    final_ref = store.artifact(workspace.state)
    if final_ref != run.get("final_state_ref"):
        return None
    if run.get("terminal") != replayed[-1].get("terminal"):
        return None
    terminal = replayed[-1].get("terminal")
    expected_status = ("PASS" if terminal == "PASS" else "FAIL" if terminal == "FAIL"
                       else "BUDGET" if len(replayed) == max_steps
                       and recorded_feedback.get("gate") == "PASS" else "UNKNOWN")
    if run.get("status") != expected_status:
        return None
    if run.get("steps") != len(replayed):
        return None
    if run.get("training_eligible") is not False or run.get("review_required") is not True:
        return None
    modes = {record["reasoning_action"].get("mode") for record in records}
    expected_mode = ("real" if "real" in modes else "synthetic-fixture"
                     if "synthetic-fixture" in modes else "mock")
    if run.get("mode") != expected_mode:
        return None
    if terminal == "PASS" and workspace.state.get("phase") != "closed":
        return None
    return {
        "resume_signature": run.get("resume_signature"),
        "status": run.get("status"),
        "terminal": run.get("terminal"),
        "steps": len(replayed),
        "event_ids": [item["event_id"] for item in replayed],
        "final_state_ref": final_ref,
        "phase": workspace.state.get("phase"),
        "bindings": [item.get("binding_id") for item in workspace.state.get("bindings", [])],
        "replay_mode": ("recorded-observations" if oracle is None and verifier is None
                        else "caller-supplied-adjudicators"),
    }


def event_mode_for(record):
    mode = record.get("reasoning_action", {}).get("mode")
    return "real" if mode in {"real", "synthetic-fixture"} else "mock"


def render_markdown(run):
    """Render an audit view from stored evidence; never invent process text."""
    context = run.get("context", {})
    lines = [f"# M3 trajectory {run.get('trajectory_id')}", "",
             f"- Status: {run.get('status')}",
             f"- Mode: {run.get('mode')}",
             f"- Context: {context.get('used')} ({context.get('context_note')})",
             f"- Steps: {run.get('steps')}",
             f"- Training eligible: {str(run.get('training_eligible')).lower()}", ""]
    for record in run.get("records", []):
        action = record.get("reasoning_action", {})
        evidence = record.get("evidence", {})
        sources = evidence.get("sources", {})
        review = evidence.get("review", {})
        replay = evidence.get("replay", {})
        lines.extend([
            f"## Step {record.get('step')}: {record.get('task_id')}", "",
            f"- Action: {canonical(action.get('completion'))}",
            f"- Source: {sources.get('slice_ref')}",
            f"- Review: binding {review.get('binding_oracle')} / verifier {review.get('verifier')}"
            f" / human {review.get('human')}",
            f"- Replay: {replay.get('event_sha256')}",
            f"- Record: {action.get('record_id')}", "",
        ])
    return "\n".join(lines).rstrip() + "\n"
