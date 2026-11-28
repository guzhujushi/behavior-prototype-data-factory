"""Quality filtering and lineage grouping for stable JSONL and optional Parquet."""
import argparse
import collections
import json
from pathlib import Path

from .common.schema import canonical, digest, validate
from .common.storage import safe

FEATURES = ("sample_id", "task_type", "trajectory_id", "step", "prompt", "completion", "metadata_json")
VERSION_KEYS = ("profile", "validator", "catalog", "provider", "prompt", "schema", "scorer")


def groups(records):
    parent = list(range(len(records)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, record in enumerate(records):
        keys = ([("repo", key.rstrip("/").lower()) for key in record["lineage"]]
                + [("clone", key) for key in record["clone_hashes"]]
                + [("family", record["task_family"]), ("task", record["task_id"]),
                   ("trajectory", record["trajectory_id"])])
        for key in keys:
            if key in seen:
                parent[root(i)] = root(seen[key])
            seen[key] = i
    members = collections.defaultdict(list)
    for i, record in enumerate(records):
        members[root(i)].append(record["record_id"])
    identity = {index: digest(sorted(ids)) for index, ids in members.items()}
    return {record["record_id"]: identity[root(i)] for i, record in enumerate(records)}


def export(records, destination, *, debug=False, current_versions, exclusions_verified=False,
           excluded_lineages=(), parquet=False):
    for record in records:
        validate("task_record", record)
    mapping = groups(records)  # Build before filtering so alternate views remain in the same split.
    blocked_groups = {mapping[row["record_id"]] for row in records
                      if set(row["lineage"]) & set(excluded_lineages)}
    unique, rejected = {}, collections.Counter()
    for row in sorted(records, key=lambda r: r["record_id"]):
        reason = None
        q = row["quality"]
        try:
            safe(row)
        except ValueError:
            reason = "sensitive"
        if reason is None and mapping[row["record_id"]] in blocked_groups:
            reason = "evaluation_lineage"
        if reason is None and row["versions"] != current_versions:
            reason = "STALE"
        if not debug and reason is None:
            if row["mode"] != "real":
                reason = "mock_or_fixture"
            elif not exclusions_verified:
                reason = "exclusions_unverified"
            elif q["sensitive"] or q["license"] != "allowed" or q["contamination"] != "clean" or q["review"] != "approved":
                reason = "quality_quarantine"
            elif q["structural"] != "PASS" or row["terminal"] == "FAIL":
                reason = "failed_candidate"
            elif row["task_type"] in ("reasoning_action", "recovery", "preference", "scorer"):
                reason = "M3_evidence_import_unavailable"
            elif row["task_type"] == "semantic":
                # No trusted independent evidence importer exists in v0.2.
                reason = "independent_evidence_import_unavailable"
            else:
                reason = "trusted_training_admission_not_connected"
        if reason:
            rejected[reason] += 1
            continue
        fingerprint = digest([row["task_type"], row["prompt"], row["completion"], mapping[row["record_id"]]])
        if fingerprint in unique:
            rejected["duplicate"] += 1
        else:
            unique[fingerprint] = row
    directory = Path(destination)
    directory.mkdir(parents=True, exist_ok=False)  # Immutable export version.
    splits = {"train": [], "validation": [], "test": []}
    group_splits = {}
    for row in unique.values():
        group = mapping[row["record_id"]]
        selector = int(group[:8], 16) % 10
        split = "test" if selector == 0 else "validation" if selector == 1 else "train"
        group_splits[group] = split
        metadata = {"group": group, "mode": row["mode"], "quality": row["quality"], "versions": row["versions"],
                    "terminal": row["terminal"], "label_scope": row["label_scope"],
                    "source_refs": row["source_refs"], "loss_mask": "completion_only_at_tokenization",
                    "student_logprob": None}
        splits[split].append({"sample_id": row["record_id"], "task_type": row["task_type"],
                              "trajectory_id": row["trajectory_id"], "step": row["step"],
                              "prompt": row["prompt"], "completion": row["completion"],
                              "metadata_json": canonical(metadata)})
    files = {}
    for split, rows in splits.items():
        path = directory / (split + ".jsonl")
        path.write_text("".join(canonical(row) + "\n" for row in rows), encoding="utf-8")
        import hashlib
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        if parquet:
            import pyarrow as pa
            import pyarrow.parquet as pq
            message = pa.struct([("role", pa.string()), ("content", pa.string())])
            arrow_schema = pa.schema([("sample_id", pa.string()), ("task_type", pa.string()),
                                      ("trajectory_id", pa.string()), ("step", pa.int64()),
                                      ("prompt", pa.list_(message)), ("completion", pa.list_(message)),
                                      ("metadata_json", pa.string())])
            target = directory / (split + ".parquet")
            pq.write_table(pa.Table.from_pylist(rows, schema=arrow_schema), target)
            files[target.name] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest = {"schema_version": "df-0.1", "mode": "debug" if debug else "training",
                "rows": len(unique), "projects": len({p for row in unique.values() for p in row["lineage"]}),
                "trajectories": len({row["trajectory_id"] for row in unique.values()}),
                "group_mapping": group_splits, "filters": dict(rejected), "files": files,
                "versions": [digest(current_versions)], "token_count": None,
                "token_method": "NOT_RUN: training tokenizer not selected"}
    validate("dataset_manifest", manifest)
    (directory / "manifest.json").write_text(canonical(manifest) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("records", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--parquet", action="store_true")
    parser.add_argument("--versions", type=Path, required=True)
    args = parser.parse_args()
    from .common.schema import parse
    rows = [parse(line) for line in args.records.read_text().splitlines()]
    print(canonical(export(rows, args.destination, debug=args.debug, parquet=args.parquet,
                           current_versions=parse(args.versions.read_text()))))


if __name__ == "__main__":
    main()
