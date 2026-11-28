"""D2 acceptance: actual source reads, execution, replay and formal export."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from data_factory.adapters.d2 import CASE_FAMILY, POLICY_FACT, POLICY_FILE, D2Runner
from data_factory.common.schema import ROOT, digest, parse
from data_factory.common.storage import Store
from data_factory.d2_pilot import stage_d2, verify_staged_d2
from data_factory.dataset_export import export
from data_factory.training_admission import D2Admission


class D2Tests(unittest.TestCase):
    def setUp(self):
        working = TemporaryDirectory()
        self.addCleanup(working.cleanup)
        self.root = Path(working.name)
        self.source_root = self.root / "checkout"
        self.path = self.source_root / POLICY_FILE
        self.path.parent.mkdir(parents=True)
        self.original = (ROOT / POLICY_FILE).read_bytes()
        self.path.write_bytes(self.original)
        self.store = Store(self.root / "store")

    def action(self, runner, kind, **overrides):
        visible = runner.visible()
        return dict({"action": kind, "target": visible["target"],
                     "base_revision": visible["base_revision"], "obligations": visible["obligations"],
                     "dependencies": [], "rationale": "Test the current task",
                     "params": {"query": POLICY_FACT} if kind == "REQUIRE" else {}}, **overrides)

    def rules(self, states):
        self.path.write_text(json.dumps({"version": "d2-policy-0.1", "cancellable_states": states}))

    def review_policy(self, record):
        return {
            "exclusions": {"version": "v0.1",
                           "reviewed": {"lineages": record["lineage"], "clones": record["clone_hashes"],
                                        "task_families": [record["task_family"]]},
                           "excluded": {"lineages": [], "clones": [], "task_families": []}},
            "reviews": {digest(record): {"reviewer": "test-reviewer", "decision": "approved",
                                         "license": "allowed", "license_evidence": "test-only authored sample"}},
        }

    def exported(self, records, name, policy=None):
        admission = D2Admission(self.store, policy, source_root=self.source_root) if policy else None
        return export(records, self.root / name, current_versions=records[0]["versions"], admission=admission)

    def test_d2_stage_replay_and_export_one_reviewed_record(self):
        run = stage_d2(self.store, source_root=self.source_root)
        self.assertEqual(run["status"], "PASS")
        self.assertEqual(stage_d2(self.store, source_root=self.source_root), run)
        record = run["record"]
        self.assertEqual(record["mode"], "real")
        self.assertEqual(record["quality"]["review"], "pending")
        evidence = verify_staged_d2(self.store, record, source_root=self.source_root)
        oracle = self.store.read(evidence["business_check"]["oracle_ref"])
        self.assertEqual(oracle["status"], "PASS")
        self.assertEqual(len(oracle["cases"]), 6)
        manifest = self.exported([record], "training", self.review_policy(record))
        self.assertEqual(manifest["rows"], 1)
        self.assertEqual(manifest["filters"], {})
        rows = [parse(line) for path in (self.root / "training").glob("*.jsonl")
                for line in path.read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(parse(row["completion"][0]["content"])["action"], "REQUIRE")
        self.assertNotIn("cancellable_states", row["prompt"][1]["content"])
        metadata = parse(row["metadata_json"])
        self.assertEqual(metadata["quality"]["review"], "approved")
        self.assertEqual(metadata["runtime_evidence"]["staged_row_sha256"], digest(record))
        self.assertEqual(metadata["runtime_evidence"]["event_ids"], evidence["event_ids"])

    def test_revalidation_invalidates_only_affected_check_and_uses_new_fact(self):
        runner = D2Runner(self.store, source_root=self.source_root)
        self.assertEqual(runner.apply(self.action(runner, "CLOSE"))["gate"], "UNKNOWN")
        self.assertEqual(runner.apply(self.action(runner, "REQUIRE"))["gate"], "PASS")
        first = runner.apply(self.action(runner, "VERIFY"))
        self.assertEqual(first["gate"], "PASS")
        self.rules(["pending", "shipped"])
        self.assertEqual(runner.apply(self.action(runner, "CLOSE"))["gate"], "UNKNOWN")
        self.assertEqual(runner.state["business_check"]["status"], "STALE")
        self.assertEqual(runner.state["binding_check"], "PASS")
        second = runner.apply(self.action(runner, "VERIFY"))
        self.assertEqual(second["invalidated"]["status"], "STALE")
        self.assertNotEqual(first["source_ref"], second["source_ref"])
        self.assertEqual(second["gate"], "FAIL")
        self.assertEqual(runner.apply(self.action(runner, "CLOSE"))["gate"], "FAIL")
        self.path.write_bytes(self.original)
        self.assertEqual(runner.apply(self.action(runner, "VERIFY"))["gate"], "PASS")
        self.assertEqual(runner.apply(self.action(runner, "CLOSE"))["terminal"], "PASS")

    def test_runner_rejects_unauthorized_query_stale_revision_and_missing_source(self):
        runner = D2Runner(self.store, source_root=self.source_root)
        start = runner.visible()
        self.assertEqual(runner.apply(self.action(runner, "REQUIRE", params={"query": "/outside/path"}))["gate"], "FAIL")
        self.assertEqual(runner.apply(self.action(runner, "REQUIRE", obligations=[]))["gate"], "FAIL")
        self.assertEqual(runner.apply(self.action(runner, "REQUIRE", base_revision="old"))["gate"], "FAIL")
        self.assertEqual(runner.visible(), start)
        self.path.unlink()
        self.assertEqual(runner.apply(self.action(runner, "REQUIRE"))["gate"], "UNKNOWN")
        self.assertEqual(runner.state["unknowns"], [POLICY_FACT])

    def test_export_requires_exact_staging_receipt_current_source_and_review(self):
        record = stage_d2(self.store, source_root=self.source_root)["record"]
        self.assertEqual(self.exported([record], "no-policy")["filters"], {"exclusions_unverified": 1})
        policy = self.review_policy(record)
        policy["reviews"].clear()
        self.assertEqual(self.exported([record], "no-review", policy)["filters"], {"quality_quarantine": 1})
        policy = self.review_policy(record)
        policy["reviews"][digest(record)]["decision"] = "rejected"
        self.assertEqual(self.exported([record], "rejected-review", policy)["filters"],
                         {"quality_quarantine": 1})
        policy = self.review_policy(record)
        policy["reviews"][digest(record)]["license"] = "denied"
        self.assertEqual(self.exported([record], "denied-license", policy)["filters"],
                         {"quality_quarantine": 1})
        modified = dict(record, output_ref="forged-output")
        self.assertEqual(self.exported([modified], "forged", self.review_policy(modified))["filters"],
                         {"M3_evidence_import_unavailable": 1})
        self.rules(["pending"])
        self.assertEqual(self.exported([record], "stale-source", self.review_policy(record))["filters"],
                         {"M3_evidence_import_unavailable": 1})

    def test_excluded_clone_and_unreviewed_lineage_block_entire_group(self):
        record = stage_d2(self.store, source_root=self.source_root)["record"]
        policy = self.review_policy(record)
        related = dict(record, record_id="related", lineage=["fork.example/demo.git"], task_family="related",
                       clone_hashes=["related-clone"], task_id="other", trajectory_id="other")
        manifest = self.exported([record, dict(related, task_family=CASE_FAMILY)], "unreviewed", policy)
        self.assertEqual(manifest["filters"], {"exclusions_unverified": 2})
        policy["exclusions"]["excluded"]["clones"] = ["related-clone"]
        manifest = self.exported([record, dict(related, task_family=CASE_FAMILY)], "excluded", policy)
        self.assertEqual(manifest["filters"], {"evaluation_lineage": 2})

    def test_other_training_types_and_raw_quality_keep_existing_gates(self):
        record = stage_d2(self.store, source_root=self.source_root)["record"]
        approved = dict(record["quality"], review="approved", license="allowed", contamination="clean")
        variants = [
            dict(record, record_id="mock", mode="mock"),
            dict(record, record_id="recover", task_type="recovery", quality=approved),
            dict(record, record_id="semantic", task_type="semantic", quality=approved),
            dict(record, record_id="structural", task_type="structural", quality=approved),
            dict(record, record_id="stale", versions=dict(record["versions"], validator="old")),
            dict(record, record_id="sensitive", quality=dict(approved, sensitive=True)),
        ]
        manifest = self.exported([record, *variants], "mixed", self.review_policy(record))
        self.assertEqual(manifest["rows"], 1)
        self.assertEqual(manifest["filters"], {
            "mock_or_fixture": 1, "M3_evidence_import_unavailable": 1,
            "independent_evidence_import_unavailable": 1, "trusted_training_admission_not_connected": 1,
            "STALE": 1, "quality_quarantine": 1,
        })
