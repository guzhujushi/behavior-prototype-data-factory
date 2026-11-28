"""Trusted operator inputs for the narrowly scoped D2 export lane."""
from .common.schema import ROOT, digest, validate
from .common.storage import safe
from .d2_pilot import verify_staged_d2


def lineage_key(value):
    return value.strip().lower().rstrip("/").removesuffix(".git")


def identity_keys(lineages, clones, task_families):
    return ({("repo", lineage_key(lineage)) for lineage in lineages}
            | {("clone", clone) for clone in clones}
            | {("family", family) for family in task_families})


class D2Admission:
    """This policy and DB are operator-controlled, outside the teacher interface."""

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
