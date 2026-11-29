"""Prepared-only checks for the v0.1.2 BIR replay experiment.

This module reads local fixtures only. It does not call a teacher API, use the
network, execute teacher output, or export data. The BIR prepare check is an
operator-fixture gate check, not teacher evidence. The file is written in this
round but is not executed here.
"""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from data_factory.common.schema import digest, validate
from data_factory.common.storage import Store
from data_factory.adapters.execution_v012 import PureExecution

ROOT = Path(__file__).resolve().parents[1]
BUNDLE_PATH = ROOT / "examples/workspace-v012/bir/is_even.bundle.json"
MANIFEST_PATH = ROOT / "examples/workspace-v012/bir-replay.json"
CONFIG_PATH = ROOT / "configs/workspace_bir_replay_v012.json"
HOLDOUT_PATH = ROOT / "reports/data_factory/holdout-20/inputs.json"
DEV_PATH = ROOT / "reports/data_factory/trial-20-units/inputs.json"

FORBIDDEN_HOLDOUT_KEYS = {
    "allowed_primitives", "binding_contracts", "satisfied_requires",
    "oracle_cases", "cases", "expected", "expected_outputs", "gold", "gold_output",
    "oracle", "answer",
    "bir_bcs_sha256", "bir_function_sha256", "bir_context",
    "bundle", "bundle_ref", "contract",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_keys(child)


class BirReplayFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load(BUNDLE_PATH)
        cls.manifest = load(MANIFEST_PATH)
        cls.config = load(CONFIG_PATH)

    def action(self, plan):
        return {
            "version": "workspace-0.1.2",
            "action": "IMPLEMENT",
            "target": "is_even",
            "base_revision": self.manifest["base_revision"],
            "obligations": ["root"],
            "params": {"plan": plan},
            "rationale": "operator-authored BIR replay fixture for prepared experiment",
        }

    def test_bundle_and_manifest_hashes_agree(self):
        function = self.manifest["replay_plan"]["function"]
        specs = [spec for spec in self.bundle["bcs"]["functions"].values()
                 if spec["name"] == function]
        self.assertEqual(len(specs), 1)
        self.assertEqual(len(self.bundle["bcs"]["functions"]), 1)
        self.assertEqual(self.manifest["bundle_sha256"], digest(self.bundle))
        self.assertEqual(self.manifest["replay_plan"]["bundle_ref"], digest(self.bundle))
        self.assertEqual(self.manifest["bir_bcs_sha256"], digest(self.bundle["bcs"]))
        self.assertEqual(self.manifest["bir_function_sha256"], digest(specs[0]))

    def test_contract_carries_matching_operator_owned_bir_context(self):
        contract = self.manifest["contract"]["is_even"]
        self.assertEqual(contract["allowed_primitives"], [])
        self.assertEqual(contract["bir_bcs_sha256"], self.manifest["bir_bcs_sha256"])
        self.assertEqual(contract["bir_function_sha256"], self.manifest["bir_function_sha256"])
        self.assertEqual(contract["bir_context"], self.bundle["bcs"])

    def test_schema_accepts_bir_with_bundle_ref(self):
        validate("workspace_action_v012", self.action(self.manifest["replay_plan"]))

    def test_schema_accepts_inline_bundle(self):
        plan = {"kind": "bir", "function": "is_even", "bundle": self.bundle}
        validate("workspace_action_v012", self.action(plan))

    def test_schema_rejects_bare_bir_identity(self):
        with self.assertRaises(ValueError):
            validate("workspace_action_v012", self.action({"kind": "bir", "function": "is_even"}))

    def test_config_is_prepared_not_run_and_offline(self):
        replay = self.config["bir_replay"]
        self.assertEqual(replay["status"], "prepared-not-run")
        self.assertEqual(replay["harness"], "tests/test_bir_replay_v012.py")
        self.assertFalse(self.config["network_enabled"])
        self.assertFalse(self.config["execution_enabled"])
        self.assertFalse(self.config["formal_export_enabled"])
        self.assertTrue(replay["future_run_requirements"]["exact_fixture_domain"])
        self.assertIn("exact_fixture_domain", replay["known_setup_gap"])

    def test_prepared_bir_passes_exact_domain_prepare_gate(self):
        # build_runner does not expose exact_fixture_domain. This prepared check
        # constructs PureExecution directly; it does not execute code or modify
        # Runtime/Validator/Scorer.
        with TemporaryDirectory() as root:
            store = Store(root)
            self.assertEqual(store.artifact(self.bundle), self.manifest["bundle_sha256"])
            executor = PureExecution(store, self.manifest["contract"],
                self.manifest["oracle_cases"], allow_execution=False,
                exact_fixture_domain=True)
            result = executor.prepare("is_even", self.manifest["replay_plan"],
                                      {"is_even": {"bindings": {}}})
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["payload"]["kind"], "bir")
        self.assertEqual(result["payload"]["function"], "is_even")
        self.assertEqual(result["bundle_ref"], self.manifest["bundle_sha256"])


class HoldoutBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load(HOLDOUT_PATH)

    def test_holdout_has_twenty_unique_unseen_definitions(self):
        self.assertEqual(len(self.entries), 20)
        self.assertEqual({entry["unit"] for entry in self.entries},
                         {f"H{index}" for index in range(1, 21)})
        self.assertEqual(len({entry["task"]["target"] for entry in self.entries}), 20)
        self.assertEqual(len({entry["base_revision"] for entry in self.entries}), 20)
        for entry in self.entries:
            self.assertTrue(entry["task"]["target"].startswith("holdout-"))
            self.assertEqual(entry["slicing"]["status"], "fallback-full")

    def test_holdout_contains_no_oracle_or_implementation_configuration(self):
        for entry in self.entries:
            self.assertEqual(set(entry), {"unit", "task", "base_revision", "slicing", "source_note"})
            self.assertEqual(set(entry["task"]), {"target", "description", "obligations",
                                                  "unknowns", "permissions", "catalog"})
            self.assertEqual(entry["task"]["catalog"], [])
            leaked = set(walk_keys(entry)) & FORBIDDEN_HOLDOUT_KEYS
            self.assertEqual(leaked, set(), entry["unit"])

    def test_holdout_does_not_reuse_dev_targets_or_descriptions(self):
        dev = load(DEV_PATH)
        dev_targets = {entry["task"]["target"] for entry in dev}
        dev_descriptions = {entry["task"]["description"] for entry in dev}
        for entry in self.entries:
            self.assertNotIn(entry["task"]["target"], dev_targets)
            self.assertNotIn(entry["task"]["description"], dev_descriptions)


if __name__ == "__main__":
    unittest.main()
