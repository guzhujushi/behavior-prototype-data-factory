"""首批能力集合三门 scoped 验收自检（路线 B，工单 08 前置）。

只校验 FIRST_BATCH_CAPABILITY_SET_20261213.json 的结构与事实一致性，
防止把模拟晋升/本地资格写成正式准入、安装或训练资格。
"""

import importlib
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SET_PATH = REPO_ROOT / "reports" / "data_factory" / "FIRST_BATCH_CAPABILITY_SET_20261213.json"
SEED_PATH = REPO_ROOT / "reports" / "data_factory" / "CORE_SEED_EXECUTION_20261213.json"


def load_capability_set():
    with SET_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def flattened_seed_operations():
    with SEED_PATH.open(encoding="utf-8") as handle:
        seed_doc = json.load(handle)
    operations = set()
    for result in seed_doc["results"]:
        operations.update(result["operations"])
    return operations


class FirstBatchCapabilitySetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load_capability_set()

    def test_version_and_baseline(self):
        self.assertEqual(self.doc["version"], "first-batch-capability-set-v1")
        self.assertIsInstance(self.doc["baseline"], str)
        self.assertGreater(len(self.doc["baseline"]), 0)

    def test_seeds_equal_flattened_core_seed_operations(self):
        expected = flattened_seed_operations()
        seeds = self.doc["seeds"]
        self.assertEqual(len(seeds), 10)
        self.assertEqual(len(set(seeds)), 10)
        self.assertEqual(set(seeds), expected)

    def test_capability_ids_and_evidence_paths_exist(self):
        expected_ids = {"core-seeds", "w5-oracle-receipt", "c2a-offline-batch"}
        capabilities = self.doc["capabilities"]
        self.assertEqual({capability["id"] for capability in capabilities}, expected_ids)
        for capability in capabilities:
            evidence = capability["evidence"]
            self.assertIsInstance(evidence, list)
            self.assertGreater(len(evidence), 0)
            for path in evidence:
                resolved = REPO_ROOT / path
                self.assertTrue(resolved.exists(), f"evidence path missing: {path}")
            self.assertIsInstance(capability["status"], str)
            self.assertGreater(len(capability["status"]), 0)
            self.assertIsInstance(capability["limits"], str)
            self.assertGreater(len(capability["limits"]), 0)

    def test_consumer_entries_importable(self):
        teacher_batch = importlib.import_module("data_factory.teacher_batch")
        self.assertTrue(callable(getattr(teacher_batch, "run_batch")))
        oracle_receipt = importlib.import_module("behavior_proto.oracle_receipt")
        self.assertTrue(callable(getattr(oracle_receipt, "assess")))

    def test_gates_structure_and_verdicts(self):
        gates = self.doc["gates"]
        expected_keys = {
            "gate1_candidate_promotion",
            "gate2_seed_qualification_or_admission",
            "gate3_installation_consumers",
        }
        self.assertEqual(set(gates.keys()), expected_keys)
        for name, gate in gates.items():
            for field in ("needs", "evidence", "gap", "verdict"):
                self.assertIn(field, gate, f"{name} missing field {field}")
            self.assertIsInstance(gate["evidence"], list)
            self.assertGreater(len(gate["evidence"]), 0)
            for path in gate["evidence"]:
                self.assertTrue((REPO_ROOT / path).exists(), f"{name} evidence path missing: {path}")
            self.assertIn(gate["verdict"], {"PASS", "BLOCKED", "PENDING_USER"})
        self.assertEqual(gates["gate1_candidate_promotion"]["verdict"], "PENDING_USER")
        self.assertEqual(gates["gate2_seed_qualification_or_admission"]["verdict"], "PASS")
        self.assertEqual(gates["gate3_installation_consumers"]["verdict"], "PENDING_USER")

    def test_excluded_dependencies(self):
        excluded = self.doc["excluded_dependencies"]
        self.assertEqual({entry["id"] for entry in excluded}, {"chain", "m7", "flatten"})
        for entry in excluded:
            self.assertFalse(entry["required_for_first_batch"])
            self.assertIsInstance(entry["rationale"], str)
            self.assertGreater(len(entry["rationale"].strip()), 0)

    def test_no_formal_status_escalation(self):
        self.assertEqual(self.doc["real_promotion_events"], 0)
        self.assertFalse(self.doc["formal_admission"])
        self.assertFalse(self.doc["formal_installation"])
        self.assertFalse(self.doc["training_eligible"])


if __name__ == "__main__":
    unittest.main()
