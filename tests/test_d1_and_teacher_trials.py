"""Independent D1 execution and recorded teacher-proposal regression tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import httpx

from behavior_proto import primitive
from data_factory.adapters.d2 import D2Runner, POLICY_FACT
from data_factory.common.client import Client, ClientError
from data_factory.common.schema import canonical, parse, schema
from data_factory.common.storage import Store
from data_factory.d1_pilot import freeze_snapshot, run_d1
from data_factory.d2_pilot import stage_d2, verify_staged_d2
from data_factory.teacher_trials import ROUTE, _live_config, run_trials


class DevelopmentAcceptance(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "store")
        self.config = {
            "routing": {ROUTE: "fixture"},
            "providers": {"fixture": {"base_url": "https://unused.example", "model": "fixture",
                                      "response_mode": "json", "paid": False}},
            "network_enabled": True, "fixture_transport": True,
            "max_total_calls": 3, "max_retries": 0, "versions": {},
        }

    def test_d1_snapshot_executes_sum_and_rejects_wrong_semantics_and_type(self):
        snapshot_ref = freeze_snapshot(self.store)
        verified = run_d1(self.store, snapshot_ref=snapshot_ref)
        self.assertEqual(verified["status"], "PASS")
        self.assertEqual([item["candidate"] for item in verified["bindings"]],
                         ["list.int_sum", "int.clamp_nonnegative"])
        self.assertEqual(len(verified["cases"]), 5)
        self.assertEqual(run_d1(self.store, snapshot_ref=snapshot_ref), verified)
        self.assertEqual(self.store.read(verified["evidence_ref"])["status"], "PASS")

        wrong = run_d1(self.store, sum_primitive="list.int_count")
        self.assertEqual(wrong["bindings"][0]["status"], "PASS")
        self.assertEqual(wrong["phase"], "independent_oracle")
        self.assertEqual(wrong["status"], "FAIL")
        self.assertEqual(wrong["cases"][0]["observed"], 3)
        incompatible = run_d1(self.store, sum_primitive="int.increment")
        self.assertEqual(incompatible["phase"], "binding")
        self.assertEqual(incompatible["status"], "FAIL")
        self.assertEqual(incompatible["cases"], [])

    def test_d1_changed_seed_snapshot_is_stale(self):
        original = freeze_snapshot(self.store)
        replacement = dict(primitive.PROVIDERS["list.int_sum"], semantic_revision=99)
        with mock.patch.dict(primitive.PROVIDERS, {"list.int_sum": replacement}):
            self.assertEqual(run_d1(self.store, snapshot_ref=original)["status"], "STALE")
            self.assertEqual(run_d1(self.store)["status"], "FAIL")

    @staticmethod
    def response(request, action):
        visible = parse(parse(request.content)["messages"][1]["content"])
        proposal = dict(action, target=visible["target"], base_revision=visible["base_revision"],
                        obligations=visible["obligations"], dependencies=[], rationale="Fixture for transport and gate")
        return httpx.Response(200, json={"model": "fixture", "usage": {"total_tokens": 20},
                                        "choices": [{"finish_reason": "stop",
                                                     "message": {"content": canonical(proposal)}}]})

    def client(self, callback):
        return Client(self.config, self.store, transport=httpx.MockTransport(callback))

    def test_ticket_b_keeps_original_gate_and_records_fixture_as_fixture(self):
        seen = []

        def response(request):
            seen.append(request)
            # Preserve the known empty-decomposition failure for the order-total trial.
            text = parse(request.content)["messages"][1]["content"]
            params = {} if "trial-d1-order-total" in text else {"children": ["define-interface", "verify-behavior"]}
            return self.response(request, {"action": "DECOMPOSE", "params": params})

        result = run_trials(self.client(response), "fixture-attempt")
        self.assertEqual(result["source"], "http_fixture")
        self.assertEqual(result["gate"], "mock_workspace")
        self.assertEqual(len(seen), 3)
        self.assertEqual((result["pass"], result["total"]), (2, 3))
        self.assertEqual(result["trials"][0]["reason"], "invalid decomposition")
        rerun = run_trials(self.client(response), "fixture-attempt")
        self.assertEqual(len(seen), 3)
        self.assertTrue(all(trial["cache_hit"] for trial in rerun["trials"]))

    def test_live_trials_refuse_a_paid_route(self):
        provider = self.config["providers"]["fixture"]
        provider["paid"] = True
        self.config["fixture_transport"] = False
        with self.assertRaisesRegex(ValueError, "non-paid"):
            _live_config(self.config, "json")

    def test_teacher_default_and_auto_fallback_include_schema(self):
        from data_factory.teacher_trials import main
        config = dict(self.config, fixture_transport=False)
        config["providers"] = {"fixture": dict(self.config["providers"]["fixture"], api_key_env="TEST_KEY")}
        config_path = self.store.root / "test-config.json"
        config_path.write_text(canonical(config))
        bodies = []
        def response(request):
            body = parse(request.content)
            bodies.append(body)
            return self.response(request, {"action": "DECOMPOSE", "params": {"children": ["part"]}})
        def make_client(cfg, store):
            return Client(cfg, store, transport=httpx.MockTransport(response))
        with mock.patch.dict("os.environ", {"TEST_KEY": "fixture"}), mock.patch(
                "data_factory.teacher_trials.Client", side_effect=make_client):
            main(["--live", "--config", str(config_path), "--root", str(self.store.root / "trial"),
                  "--run-id", "default"])
        self.assertEqual(bodies[0]["response_format"]["json_schema"]["schema"], schema("reasoning_action"))
        modes = []
        self.config["providers"]["fixture"]["response_mode"] = "auto"
        def fallback(request):
            body = parse(request.content)
            modes.append(body)
            if len(modes) < 3:
                return httpx.Response(400)
            return self.response(request, {"action": "REQUIRE", "params": {"query": POLICY_FACT}})
        captured = self.client(fallback).request(ROUTE, "reasoning_action", D2Runner(self.store).visible(), sample_id="fallback")
        self.assertEqual([m.get("response_format", {}).get("type", "function") for m in modes],
                         ["json_schema", "function", "json_object"])
        self.assertIn(canonical(schema("reasoning_action")), modes[-1]["messages"][0]["content"])
        staged = stage_d2(self.store, request_hash=captured["request_hash"])
        self.assertEqual(staged["status"], "PASS")
        self.assertEqual(staged["record"]["prompt"][0]["content"], modes[-1]["messages"][0]["content"])
        self.assertIsNotNone(verify_staged_d2(self.store, staged["record"]))
        with self.store.connect() as db:
            cached = parse(db.execute("SELECT payload FROM cache WHERE key=?", (captured["request_hash"],)).fetchone()[0])
            cached.pop("json_schema_in_prompt")
            db.execute("UPDATE cache SET payload=? WHERE key=?", (canonical(cached), captured["request_hash"]))
        with self.assertRaisesRegex(ClientError, "predates schema-in-prompt"):
            self.client(fallback).request(ROUTE, "reasoning_action", D2Runner(self.store).visible(), sample_id="fallback")

    def test_live_client_cannot_replay_a_mock_response(self):
        runner = D2Runner(self.store)
        visible = runner.visible()
        self.client(lambda request: self.response(request, {
            "action": "REQUIRE", "params": {"query": POLICY_FACT},
        })).request(ROUTE, "reasoning_action", visible, sample_id="shared")
        self.config["fixture_transport"] = False
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ClientError, "credential missing"):
                Client(self.config, self.store).request(ROUTE, "reasoning_action", visible, sample_id="shared")

    def test_failed_request_can_resume_without_colliding_with_attempt_log(self):
        runner = D2Runner(self.store)
        rejected = self.client(lambda request: httpx.Response(500))
        with self.assertRaises(ClientError):
            rejected.request(ROUTE, "reasoning_action", runner.visible(), sample_id="same")
        approved = self.client(lambda request: self.response(request, {
            "action": "REQUIRE", "params": {"query": POLICY_FACT}}))
        result = approved.request(ROUTE, "reasoning_action", runner.visible(), sample_id="same")
        self.assertFalse(result["replay"])
        attempts = [row["attempt"]["status"] for row in self.store.records("raw") if "attempt" in row]
        self.assertEqual(attempts, [500, 200])

    def test_d2_incomplete_require_is_rejected_and_public_response_retained(self):
        visible = D2Runner(self.store).visible()
        incomplete = {"action": "REQUIRE", "base_revision": visible["base_revision"],
                      "params": {"query": POLICY_FACT}, "rationale": "Policy is unknown"}
        def response(request):
            return httpx.Response(200, json={"model": "fixture", "choices": [{
                "finish_reason": "stop", "message": {"content": canonical(incomplete)}}]})
        with self.assertRaisesRegex(ClientError, "invalid structured response"):
            self.client(response).request(ROUTE, "reasoning_action", visible, sample_id="incomplete")
        public = [row for row in self.store.records("raw") if "content" in row]
        self.assertEqual(parse(public[0]["content"]), incomplete)
        self.assertEqual(stage_d2(self.store, request_hash="0" * 64)["status"], "FAIL")

    def test_ticket_b_unsupported_implement_action_is_rejected(self):
        visible = D2Runner(self.store).visible()
        proposal = {"action": "implement", "params": {}, "base_revision": visible["base_revision"],
                    "rationale": "The task is a single implementation"}
        def response(request):
            return httpx.Response(200, json={"model": "fixture", "choices": [{
                "finish_reason": "stop", "message": {"content": canonical(proposal)}}]})
        with self.assertRaisesRegex(ClientError, "invalid structured response"):
            self.client(response).request(ROUTE, "reasoning_action", visible, sample_id="unsupported")
        public = [row for row in self.store.records("raw") if "content" in row]
        self.assertEqual(parse(public[0]["content"]), proposal)

    def test_d2_replays_captured_matching_require_without_admitting_http_fixture(self):
        runner = D2Runner(self.store)
        client = self.client(lambda request: self.response(request, {
            "action": "REQUIRE", "params": {"query": POLICY_FACT}}))
        visible = runner.visible()
        result = client.request(ROUTE, "reasoning_action", visible, sample_id="captured")
        run = stage_d2(self.store, request_hash=result["request_hash"])
        self.assertEqual(run["status"], "PASS")
        self.assertEqual(run["record"]["mode"], "synthetic-fixture")
        self.assertEqual(run["record"]["usage"]["tokens"], 20)
        self.assertEqual(verify_staged_d2(self.store, run["record"])["request_hash"], result["request_hash"])

        other = client.request(ROUTE, "reasoning_action", dict(visible, description="unrelated order"),
                               sample_id="wrong-slice")
        self.assertEqual(stage_d2(self.store, request_hash=other["request_hash"])["status"], "FAIL")
        from data_factory.dataset_export import export
        manifest = export([run["record"]], self.store.root / "blocked",
                          current_versions=run["record"]["versions"])
        self.assertEqual(manifest["filters"], {"mock_or_fixture": 1})
