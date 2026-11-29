"""Generic M3 Runner contract tests. Every teacher and adjudicator is local."""
import copy
import json
import unittest
from tempfile import TemporaryDirectory

from data_factory.common.schema import digest
from data_factory.common.storage import Store
from data_factory.reverse_translate import analyze_slices
from data_factory.retriever import retrieve
from data_factory.runner import (
    CallableBindingOracle,
    M3Runner,
    ScriptedTeacher,
    build_primitive_catalog,
    normalize_slice_context,
    render_markdown,
    verify_run,
)


SOURCE = '''"""Fixture module."""

import math

LIMIT = 3


def helper(value: int) -> int:
    return value + LIMIT


def main(value: int) -> int:
    return helper(value) + int(math.sqrt(value))
'''

QUERY = ("Compute an order total by summing exact integer amounts and clamp "
         "a negative total to zero.")
TOP_CANDIDATE = retrieve(QUERY, limit=1)[0]["id"]
SOURCE_REF = {"repo": "fixture/repo", "commit": "a" * 40, "path": "fixture.py",
              "sha256": "b" * 64, "line": 1, "end_line": 14}


def make_task(**changes):
    task = {
        "target": "main",
        "description": "Compute main by combining helper with an integer square root.",
        "obligations": ["preserve-input-contract"],
        "unknowns": [],
        "permissions": ["primitive.query"],
        "catalog": [],
        "primitive_query": QUERY,
        "repo": "fixture/repo",
        "commit": "a" * 40,
        "task_family": "m3-fixture",
        "source_refs": [copy.deepcopy(SOURCE_REF)],
    }
    task.update(changes)
    return task


def action(kind, *, query=None, children=None, rationale=None):
    params = {}
    if query is not None:
        params["query"] = query
    if children is not None:
        params["children"] = children
    return {"action": kind, "params": params, "dependencies": [],
            "rationale": rationale or f"Mock fixture action: {kind}"}


def passing_actions():
    return [action("REQUIRE", query=TOP_CANDIDATE), action("VERIFY"), action("CLOSE")]


class FixtureOracle:
    name = "fixture-oracle"

    def __init__(self, status="PASS", error=None):
        self.status = status
        self.error = error
        self.calls = []

    def check(self, candidate, *, query, task, context):
        identifier = candidate if isinstance(candidate, str) else candidate.get("id")
        self.calls.append({"candidate": identifier, "query": query})
        if self.error is not None:
            raise self.error
        return {"status": self.status, "reason": f"fixture oracle {self.status}",
                "evidence": {"candidate": identifier}}


class FixtureVerifier:
    name = "fixture-verifier"

    def __init__(self, status="PASS", error=None):
        self.status = status
        self.error = error
        self.calls = []

    def __call__(self, visible, *, bindings):
        self.calls.append({"target": visible.get("target"),
                           "bindings": [item["candidate"]["id"] for item in bindings]})
        if self.error is not None:
            raise self.error
        return {"status": self.status, "reason": f"fixture verifier {self.status}",
                "bindings": [item["candidate"]["id"] for item in bindings]}


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.store = Store(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def feedback(self, run, index=0):
        sources = run["records"][index]["evidence"]["sources"]
        return self.store.read(sources["feedback_ref"])

    def mock_runner(self, *, resume="mock-e2e", teacher=None, oracle=None, verifier=None):
        return M3Runner(
            self.store, make_task(), "rev-1",
            teacher or ScriptedTeacher(passing_actions()),
            slicing=analyze_slices(SOURCE, "fixture.py"),
            oracle=oracle if oracle is not None else FixtureOracle(),
            verifier=verifier if verifier is not None else FixtureVerifier(),
            resume=resume,
        )


class SliceContextTests(unittest.TestCase):
    def test_slice_plan_preserves_targets_symbols_ranges_and_hash(self):
        plan = analyze_slices(SOURCE, "fixture.py")

        context = normalize_slice_context(make_task(), plan)

        self.assertEqual(context["requested"], "slice")
        self.assertEqual(context["used"], "slice")
        self.assertIn("dependency-safe slices selected", context["context_note"])
        self.assertEqual(context["targets"], ["fn:helper", "fn:main"])
        self.assertEqual(context["dependency_symbols"], ["LIMIT", "helper", "int", "math"])
        self.assertEqual([item["line"] for item in context["ranges"]], [3, 5, 8, 12])
        self.assertTrue(all(item["file"] == "fixture.py" for item in context["ranges"]))
        self.assertRegex(context["source_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(context["slicing"]["status"], "sliced")
        self.assertFalse(context["slicing"]["fallback"]["used"])
        self.assertEqual(len(context["slice_ids"]), 1)
        self.assertEqual(context["unsupported"], [])

    def test_single_slice_record_and_explicit_full_context(self):
        plan = analyze_slices(SOURCE, "fixture.py")

        sliced = normalize_slice_context(make_task(), plan["slices"][0])
        full = normalize_slice_context(make_task(), plan["slices"][0], requested="full")

        self.assertEqual(sliced["used"], "slice")
        self.assertEqual(sliced["targets"], ["fn:helper", "fn:main"])
        self.assertEqual(full["used"], "full")
        self.assertIn("full context requested", full["context_note"])
        self.assertEqual(full["slicing"]["status"], "fallback-full")
        self.assertTrue(full["slicing"]["fallback"]["used"])

    def test_missing_or_unsafe_slice_uses_explicit_full_fallback(self):
        missing = normalize_slice_context(make_task(), None)
        self.assertEqual(missing["used"], "full")
        self.assertIn("no dependency-safe slice record supplied", missing["context_note"])
        self.assertEqual(missing["slicing"]["status"], "fallback-full")
        self.assertTrue(missing["slicing"]["fallback"]["used"])

        side_effect = ("CONFIG = load_config()\n\n"
                       "def identity(value: int) -> int:\n    return value\n")
        plan = analyze_slices(side_effect, "side-effect.py")
        context = normalize_slice_context(make_task(target="identity"), plan)
        self.assertEqual(context["used"], "full")
        self.assertIn("executes code at module scope", context["context_note"])
        self.assertTrue(context["slicing"]["fallback"]["used"])

        class_only = analyze_slices("class Box:\n    def size(self):\n        return 1\n",
                                    "class-only.py")
        context = normalize_slice_context(make_task(target="Box"), class_only)
        self.assertEqual(context["used"], "full")
        self.assertTrue(context["unsupported"])
        self.assertIn("Box", {item["name"] for item in context["unsupported"]})

    def test_mismatched_or_incomplete_slice_record_uses_full_fallback(self):
        plan = analyze_slices(SOURCE, "fixture.py")

        mismatch = normalize_slice_context(make_task(target="missing"), plan)
        self.assertEqual(mismatch["used"], "full")
        self.assertIn("does not contain task target", mismatch["context_note"])
        self.assertTrue(mismatch["slicing"]["fallback"]["used"])

        incomplete = copy.deepcopy(plan["slices"][0])
        incomplete.pop("source_sha256")
        missing_hash = normalize_slice_context(make_task(), incomplete)
        self.assertEqual(missing_hash["used"], "full")
        self.assertIn("source_sha256", missing_hash["context_note"])

        with self.assertRaises(ValueError):
            normalize_slice_context(make_task(), plan, requested="other")


class PrimitiveRetrievalTests(unittest.TestCase):
    def test_bm25_candidates_carry_score_terms_and_retriever_evidence(self):
        task = make_task(catalog=["local.seed"])
        context = normalize_slice_context(task, analyze_slices(SOURCE, "fixture.py"))

        catalog, evidence = build_primitive_catalog(task, context, limit=5)

        ids = [item if isinstance(item, str) else item["id"] for item in catalog]
        self.assertEqual(evidence["query"], QUERY)
        self.assertEqual(evidence["retriever"], "bm25")
        self.assertEqual(evidence["limit"], 5)
        self.assertEqual(evidence["candidate_ids"][0], TOP_CANDIDATE)
        self.assertIsInstance(evidence["scores"][TOP_CANDIDATE], float)
        self.assertTrue(evidence["matched_terms"][TOP_CANDIDATE])
        self.assertIn(TOP_CANDIDATE, ids)
        self.assertIn("local.seed", ids)
        selected = next(item for item in catalog if item["id"] == TOP_CANDIDATE)
        self.assertEqual(selected["retriever"], "bm25")
        self.assertNotIn("binding", selected)


class BindingOracleTests(StoreCase):
    def run_require(self, status, *, resume):
        oracle = FixtureOracle(status)
        runner = M3Runner(
            self.store, make_task(), "rev-1",
            ScriptedTeacher([action("REQUIRE", query=TOP_CANDIDATE)]),
            slicing=analyze_slices(SOURCE, "fixture.py"), oracle=oracle,
            resume=resume, max_steps=1,
        )
        return runner.run(), oracle

    def test_oracle_pass_binds_the_bm25_candidate(self):
        run, oracle = self.run_require("PASS", resume="oracle-pass")
        feedback = self.feedback(run)
        state = self.store.read(run["final_state_ref"])

        self.assertEqual(run["catalog"]["evidence"]["candidate_ids"][0], TOP_CANDIDATE)
        self.assertEqual(oracle.calls, [{"candidate": TOP_CANDIDATE, "query": TOP_CANDIDATE}])
        self.assertEqual(feedback["gate"], "PASS")
        self.assertEqual(feedback["binding"]["oracle"]["status"], "PASS")
        self.assertEqual(state["bindings"][0]["candidate"]["id"], TOP_CANDIDATE)
        self.assertEqual(run["records"][0]["evidence"]["review"]["binding_oracle"], "PASS")

    def test_oracle_fail_or_unknown_never_binds_a_retrieved_candidate(self):
        for status, terminal in (("FAIL", "FAIL"), ("UNKNOWN", "UNKNOWN")):
            with self.subTest(status=status):
                run, oracle = self.run_require(status, resume=f"oracle-{status.lower()}")
                feedback = self.feedback(run)
                state = self.store.read(run["final_state_ref"])

                self.assertEqual(run["catalog"]["evidence"]["candidate_ids"][0], TOP_CANDIDATE)
                self.assertEqual(oracle.calls[0]["candidate"], TOP_CANDIDATE)
                self.assertEqual(feedback["gate"], status)
                self.assertEqual(feedback["binding"]["oracle"]["status"], status)
                self.assertEqual(run["terminal"], terminal)
                self.assertEqual(state["bindings"], [])
                self.assertEqual(run["records"][0]["evidence"]["review"]["binding_oracle"], status)

    def test_unconfigured_or_raising_oracle_fails_closed(self):
        runner = M3Runner(
            self.store, make_task(), "rev-1",
            ScriptedTeacher([action("REQUIRE", query=TOP_CANDIDATE)]),
            slicing=analyze_slices(SOURCE, "fixture.py"), resume="oracle-missing",
            max_steps=1,
        )
        run = runner.run()
        feedback = self.feedback(run)
        self.assertEqual(feedback["gate"], "UNKNOWN")
        self.assertEqual(feedback["binding"]["oracle"]["status"], "UNKNOWN")
        self.assertIn("no independent binding oracle", feedback["reason"])
        self.assertEqual(run["oracle"], "unavailable-independent-oracle")

        def broken(candidate, *, query, task, context):
            raise RuntimeError("oracle unavailable")

        runner = M3Runner(
            self.store, make_task(), "rev-1",
            ScriptedTeacher([action("REQUIRE", query=TOP_CANDIDATE)]),
            slicing=analyze_slices(SOURCE, "fixture.py"),
            oracle=CallableBindingOracle(broken, name="broken-oracle"),
            resume="oracle-raises", max_steps=1,
        )
        run = runner.run()
        feedback = self.feedback(run)
        self.assertEqual(feedback["gate"], "UNKNOWN")
        self.assertEqual(feedback["binding"]["oracle"]["status"], "UNKNOWN")
        self.assertIn("RuntimeError", feedback["reason"])

    def test_clarify_records_a_decision_without_establishing_a_binding(self):
        oracle = FixtureOracle("PASS")
        runner = M3Runner(
            self.store, make_task(), "rev-1",
            ScriptedTeacher([action("CLARIFY", query="which policy applies?")]),
            slicing=analyze_slices(SOURCE, "fixture.py"), oracle=oracle,
            resume="clarify-only", max_steps=1,
        )
        run = runner.run()
        feedback = self.feedback(run)
        state = self.store.read(run["final_state_ref"])

        self.assertEqual(feedback["gate"], "PASS")
        self.assertIsNone(feedback["binding"])
        self.assertEqual(oracle.calls, [])
        self.assertEqual(state["bindings"], [])
        self.assertIn("which policy applies?", state["unknowns"])


class VerificationGateTests(StoreCase):
    def test_verify_fails_closed_without_an_independent_verifier(self):
        runner = M3Runner(
            self.store, make_task(), "rev-1",
            ScriptedTeacher([action("REQUIRE", query=TOP_CANDIDATE), action("VERIFY")]),
            slicing=analyze_slices(SOURCE, "fixture.py"), oracle=FixtureOracle(),
            resume="no-verifier",
        )
        run = runner.run()
        feedback = self.feedback(run, 1)
        state = self.store.read(run["final_state_ref"])

        self.assertEqual(feedback["gate"], "UNKNOWN")
        self.assertIn("independent verifier unavailable", feedback["reason"])
        self.assertIsNone(state["verification"])
        self.assertEqual(run["records"][1]["evidence"]["review"]["verifier"], "UNKNOWN")

    def test_verifier_exception_and_failure_stop_the_run(self):
        for label, verifier, gate in (
                ("raises", FixtureVerifier(error=RuntimeError("verifier unavailable")), "UNKNOWN"),
                ("fails", FixtureVerifier("FAIL"), "FAIL")):
            with self.subTest(label=label):
                runner = M3Runner(
                    self.store, make_task(), "rev-1",
                    ScriptedTeacher([action("REQUIRE", query=TOP_CANDIDATE), action("VERIFY")]),
                    slicing=analyze_slices(SOURCE, "fixture.py"), oracle=FixtureOracle(),
                    verifier=verifier, resume=f"verifier-{label}",
                )
                run = runner.run()
                feedback = self.feedback(run, 1)
                self.assertEqual(feedback["gate"], gate)
                self.assertEqual(run["terminal"], gate)
                if label == "raises":
                    self.assertIn("RuntimeError", feedback["reason"])

    def test_close_requires_fresh_verification_and_no_unresolved_unknowns(self):
        runner = M3Runner(
            self.store, make_task(), "rev-1", ScriptedTeacher([action("CLOSE")]),
            slicing=analyze_slices(SOURCE, "fixture.py"), resume="close-too-early",
            max_steps=1,
        )
        run = runner.run()
        self.assertEqual(self.feedback(run)["gate"], "UNKNOWN")
        self.assertIn("fresh passing independent verification", self.feedback(run)["reason"])

        runner = M3Runner(
            self.store, make_task(unknowns=["unresolved-decision"]), "rev-1",
            ScriptedTeacher([action("VERIFY"), action("CLOSE")]),
            slicing=analyze_slices(SOURCE, "fixture.py"), oracle=FixtureOracle(),
            verifier=FixtureVerifier(), resume="close-with-unknown",
        )
        run = runner.run()
        feedback = self.feedback(run, 1)
        state = self.store.read(run["final_state_ref"])
        self.assertEqual(feedback["gate"], "UNKNOWN")
        self.assertIn("unresolved unknowns block closure", feedback["reason"])
        self.assertEqual(state["phase"], "open")
        self.assertEqual(state["verification"]["status"], "PASS")

    def test_verification_is_stale_after_a_later_state_change(self):
        runner = M3Runner(
            self.store, make_task(), "rev-1",
            ScriptedTeacher([action("VERIFY"), action("REQUIRE", query=TOP_CANDIDATE),
                             action("CLOSE")]),
            slicing=analyze_slices(SOURCE, "fixture.py"), oracle=FixtureOracle(),
            verifier=FixtureVerifier(), resume="stale-verification",
        )
        run = runner.run()
        state = self.store.read(run["final_state_ref"])

        self.assertEqual(run["steps"], 3)
        self.assertEqual(self.feedback(run, 1)["gate"], "PASS")
        self.assertIsNone(state["verification"])
        self.assertEqual(self.feedback(run, 2)["gate"], "UNKNOWN")
        self.assertIn("fresh passing independent verification", self.feedback(run, 2)["reason"])


class RunnerEndToEndTests(StoreCase):
    def test_mock_slice_to_trajectory_and_reasoning_action_records(self):
        runner = self.mock_runner()
        run = runner.run()
        plan = analyze_slices(SOURCE, "fixture.py")

        self.assertEqual(run["status"], "PASS")
        self.assertEqual(run["terminal"], "PASS")
        self.assertEqual(run["steps"], 3)
        self.assertEqual(run["mode"], "mock")
        self.assertFalse(run["training_eligible"])
        self.assertTrue(run["review_required"])
        self.assertEqual(run["context"]["used"], "slice")
        self.assertEqual(run["context"]["targets"], ["fn:helper", "fn:main"])
        self.assertEqual(run["source_refs"][0]["sha256"], plan["slices"][0]["source_sha256"])
        self.assertEqual(run["source_refs"][0]["path"], "fixture.py")
        self.assertEqual(run["catalog"]["evidence"]["retriever"], "bm25")
        self.assertEqual(run["catalog"]["evidence"]["candidate_ids"][0], TOP_CANDIDATE)

        kinds = [json.loads(record["reasoning_action"]["completion"][0]["content"])["action"]
                 for record in run["records"]]
        self.assertEqual(kinds, ["REQUIRE", "VERIFY", "CLOSE"])
        self.assertEqual(len(self.store.records("tasks")), 3)
        self.assertEqual(len(self.store.records("events")), 3)
        self.assertEqual(len(self.store.records("m3_runs")), 1)

        for index, record in enumerate(run["records"]):
            self.assertEqual(record["kind"], "reasoning_action")
            self.assertEqual(record["step"], index)
            evidence = record["evidence"]
            self.assertEqual(evidence["sources"]["context"]["used"], "slice")
            self.assertEqual(evidence["sources"]["input_revision"],
                             "rev-1" if index == 0 else evidence["sources"]["input_revision"])
            self.assertEqual(evidence["replay"]["resume_signature"], run["resume_signature"])
            self.assertRegex(evidence["replay"]["sample_id"], r"^m3-sample-v2:[0-9a-f]{64}$")
            self.assertRegex(evidence["replay"]["action_sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(evidence["replay"]["event_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(record["reasoning_action"]["source_refs"], run["source_refs"])
        self.assertEqual(run["records"][0]["evidence"]["review"]["binding_oracle"], "PASS")
        self.assertEqual(run["records"][1]["evidence"]["review"]["verifier"], "PASS")

        state = self.store.read(run["final_state_ref"])
        self.assertEqual(state["phase"], "closed")
        self.assertEqual(state["verification"]["status"], "PASS")
        self.assertEqual(state["bindings"][0]["candidate"]["id"], TOP_CANDIDATE)
        self.assertEqual(len({event["event_id"] for event in run["events"]}), 3)
        self.assertEqual([event["remaining_calls"] for event in run["events"]], [7, 6, 5])

        verified = verify_run(self.store, run)
        self.assertIsNotNone(verified)
        self.assertEqual(verified["steps"], 3)
        self.assertEqual(verified["phase"], "closed")
        self.assertEqual(verified["event_ids"], [event["event_id"] for event in run["events"]])
        self.assertEqual(verified["replay_mode"], "recorded-observations")
        independently_verified = verify_run(
            self.store, run, oracle=FixtureOracle(), verifier=FixtureVerifier())
        self.assertEqual(independently_verified["replay_mode"], "caller-supplied-adjudicators")

        markdown = render_markdown(run)
        self.assertIn("Status: PASS", markdown)
        self.assertIn("Context: slice", markdown)
        self.assertIn("Training eligible: false", markdown)
        self.assertIn("## Step 0: main", markdown)

    def test_same_resume_signature_replays_without_resampling(self):
        first = self.mock_runner().run()
        teacher = ScriptedTeacher(passing_actions())
        replay = self.mock_runner(teacher=teacher).run()

        self.assertTrue(replay["replay"])
        self.assertEqual(teacher.calls, 0)
        self.assertEqual(replay["resume_signature"], first["resume_signature"])
        self.assertEqual(replay["events"], first["events"])
        self.assertEqual(len(self.store.records("tasks")), 3)
        self.assertEqual(len(self.store.records("events")), 3)

    def test_verify_run_detects_tampered_records_and_observations(self):
        run = self.mock_runner().run()
        self.assertIsNotNone(verify_run(self.store, run))

        altered_terminal = copy.deepcopy(run)
        altered_terminal["terminal"] = "FAIL"
        self.assertIsNone(verify_run(self.store, altered_terminal))

        altered_status = copy.deepcopy(run)
        altered_status["status"] = "FAIL"
        self.assertIsNone(verify_run(self.store, altered_status))

        altered_mode = copy.deepcopy(run)
        altered_mode["mode"] = "real"
        self.assertIsNone(verify_run(self.store, altered_mode))

        altered_event = copy.deepcopy(run)
        altered_event["events"][0]["terminal"] = "FAIL"
        self.assertIsNone(verify_run(self.store, altered_event))

        altered_record = copy.deepcopy(run)
        altered_record["records"][0]["reasoning_action"]["completion"][0]["content"] = "{}"
        self.assertIsNone(verify_run(self.store, altered_record))

        altered_review = copy.deepcopy(run)
        altered_review["records"][1]["evidence"]["review"]["verifier"] = "FAIL"
        self.assertIsNone(verify_run(self.store, altered_review))

        self.assertIsNone(verify_run(self.store, run, oracle=FixtureOracle("FAIL"),
                                     verifier=FixtureVerifier()))


class RunnerFallbackAndValidationTests(StoreCase):
    def test_runner_without_slice_uses_full_and_keeps_source_refs(self):
        runner = M3Runner(
            self.store, make_task(), "rev-1", ScriptedTeacher([action("DEFER")]),
            slicing=None, resume="full-fallback", max_steps=1,
        )
        run = runner.run()

        self.assertEqual(run["context"]["used"], "full")
        self.assertIn("no dependency-safe slice record supplied", run["context"]["context_note"])
        self.assertEqual(run["context"]["slicing"]["status"], "fallback-full")
        self.assertTrue(run["context"]["slicing"]["fallback"]["used"])
        self.assertEqual(run["source_refs"], make_task()["source_refs"])
        self.assertEqual(run["terminal"], "UNKNOWN")
        self.assertEqual(run["records"][0]["evidence"]["review"]["binding_oracle"], "NO_BINDING")

    def test_evaluator_fields_are_rejected(self):
        for task in (make_task(reference="SECRET"),
                     make_task(hidden_tests=["SECRET"]),
                     make_task(catalog=[{"id": "unsafe", "reference": "SECRET"}])):
            with self.subTest(task=task):
                with self.assertRaises(ValueError):
                    M3Runner(self.store, task, "rev-1", ScriptedTeacher([]), slicing=None)

        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(), "rev-1", ScriptedTeacher([]),
                     slicing={"targets": ["fn:main"], "ranges": [], "reference": "SECRET"})

    def test_input_validation_and_stale_action_gate(self):
        teacher = ScriptedTeacher([])
        slices = analyze_slices(SOURCE, "fixture.py")
        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(), "", teacher, slicing=slices)
        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(), "rev-1", teacher, slicing=slices, max_steps=0)
        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(), "rev-1", teacher, slicing=slices, catalog_limit=0)
        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(target=""), "rev-1", teacher, slicing=slices)
        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(obligations="not-a-list"), "rev-1", teacher,
                     slicing=slices)
        with self.assertRaises(ValueError):
            M3Runner(self.store, make_task(catalog={"unsafe": "mapping"}), "rev-1", teacher,
                     slicing=slices)

        def stale(visible, *, base_revision, sample_id):
            return {"action": "DECOMPOSE", "target": visible["target"],
                    "base_revision": "stale-revision", "params": {"children": ["child"]},
                    "dependencies": [], "obligations": visible["obligations"],
                    "rationale": "Deliberately stale Mock action"}

        runner = M3Runner(
            self.store, make_task(), "rev-1", ScriptedTeacher([stale]),
            slicing=slices, resume="stale-action", max_steps=1,
        )
        run = runner.run()
        state = self.store.read(run["final_state_ref"])
        self.assertEqual(run["status"], "FAIL")
        self.assertEqual(run["terminal"], "FAIL")
        self.assertEqual(self.feedback(run)["gate"], "FAIL")
        self.assertEqual(run["records"][0]["reasoning_action"]["error_category"],
                         "workspace_gate_fail")
        self.assertEqual(state["revision"], "rev-1")


if __name__ == "__main__":
    unittest.main()
