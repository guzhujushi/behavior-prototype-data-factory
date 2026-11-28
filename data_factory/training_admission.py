"""Trusted operator admission for the D2 lane and the generic M3 export lane."""
from .common.schema import ROOT, digest, validate
from .common.storage import safe
from .contamination import ExclusionTable, structured_identities
from .d2_pilot import verify_staged_d2
from .runner import verify_run


def lineage_key(value):
    return value.strip().lower().rstrip("/").removesuffix(".git")


def identity_keys(lineages, clones, task_families):
    return ({("repo", lineage_key(lineage)) for lineage in lineages}
            | {("clone", clone) for clone in clones}
            | {("family", family) for family in task_families})


class D2Admission:
    """This policy and DB are operator-controlled, outside the teacher interface."""

    lineage_index_enabled = False

    def __init__(self, store, policy, *, source_root=ROOT):
        validate("d2_admission", safe(policy))
        self.store = store
        self.source_root = source_root
        self.reviews = {key: entry.copy() for key, entry in policy["reviews"].items()}
        table = policy["exclusions"]
        self.reviewed = identity_keys(**table["reviewed"])
        self.excluded = identity_keys(**table["excluded"])
        self.table_ref = digest(table)

    def scope(self, records, mapping):
        incomplete, blocked = set(), set()
        for row in records:
            group = mapping[row["record_id"]]
            keys = identity_keys(row["lineage"], row["clone_hashes"], [row["task_family"]])
            if keys & self.excluded:
                blocked.add(group)
            if not row["lineage"] or not row["clone_hashes"] or not keys <= self.reviewed:
                incomplete.add(group)
        return incomplete, blocked

    def quality(self, row):
        review = self.reviews.get(digest(row))
        if review is None:
            return None
        return dict(row["quality"], review=review["decision"], license=review["license"],
                    contamination="clean")

    def evidence(self, row):
        try:
            evidence = verify_staged_d2(self.store, row, source_root=self.source_root)
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if evidence is None:
            return None
        review = self.reviews[digest(row)]
        return dict(evidence, staged_row_sha256=digest(row), exclusion_table_sha256=self.table_ref,
                    review_sha256=digest(review), reviewer=review["reviewer"],
                    license_evidence=review["license_evidence"])


class M3Admission:
    """Operator review plus independent replay for generic Runner reasoning_action rows."""

    lineage_index_enabled = True

    def __init__(self, store, policy, *, exclusion_table=None):
        validate("m3_admission", safe(policy))
        self.store = store
        self.reviews = {key: entry.copy() for key, entry in policy["reviews"].items()}
        self.policy_ref = digest(policy)
        self.exclusion_table = exclusion_table or ExclusionTable.load()
        self.table_ref = self.exclusion_table.sha256

    @staticmethod
    def identities(row):
        return structured_identities(row.get("lineage", []), row.get("clone_hashes", []),
                                     [row.get("task_family")], row.get("source_refs", []))

    def excluded(self, row):
        return self.exclusion_table.matches(self.identities(row))

    def scope(self, records, mapping):
        incomplete, blocked = set(), set()
        for row in records:
            group = mapping[row["record_id"]]
            if self.excluded(row):
                blocked.add(group)
            if not row["lineage"] or not row["clone_hashes"] or not row["task_family"]:
                incomplete.add(group)
        return incomplete, blocked

    def quality(self, row):
        review = self.reviews.get(digest(row))
        if review is None:
            return None
        return dict(row["quality"], review=review["decision"], license=review["license"],
                    contamination=review["contamination"])

    def evidence(self, row):
        review = self.reviews.get(digest(row))
        if (review is None or review["decision"] != "approved"
                or review["license"] != "allowed" or review["contamination"] != "clean"):
            return None
        if self.excluded(row) or row["mode"] != "real" or row["terminal"] != "PASS":
            return None
        run = self.store.get("m3_runs", row["trajectory_id"])
        if run is None:
            return None
        if (run.get("trajectory_id") != row["trajectory_id"]
                or run.get("resume_signature") != row["trajectory_id"]
                or run.get("review_required") is not True):
            return None
        verified = verify_run(self.store, run)
        if (verified is None or verified["status"] != "PASS"
                or verified["terminal"] != "PASS" or run.get("mode") != "real"):
            return None
        matches = [record["reasoning_action"] for record in run.get("records", [])
                   if record.get("record_id") == row["record_id"]]
        if len(matches) != 1 or matches[0] != row:
            return None
        if any(record["reasoning_action"].get("mode") != "real"
               for record in run.get("records", [])):
            return None
        return dict(verified, record_sha256=digest(row), trajectory_sha256=digest(run),
                    review_sha256=digest(review), reviewer=review["reviewer"],
                    reviewed_at=review["reviewed_at"],
                    license_evidence=review["license_evidence"],
                    contamination_evidence=review["contamination_evidence"],
                    exclusion_table_sha256=self.table_ref,
                    admission_policy_sha256=self.policy_ref,
                    runner_training_eligible=run.get("training_eligible"),
                    runner_review_required=run.get("review_required"),
                    formal_admission="trusted-operator-review-and-replay")


def make_admission(store, policy, *, kind=None, source_root=ROOT):
    """Construct the explicit export lane while preserving the default D2 behavior."""
    if kind not in {None, "d2", "m3"}:
        raise ValueError("admission kind must be d2 or m3")
    selected = kind or ("m3" if policy.get("version") == "m3-admission-0.1" else "d2")
    if selected == "m3":
        return M3Admission(store, policy)
    return D2Admission(store, policy, source_root=source_root)
