import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from behavior_proto import expand_body, get_summary, link_primitives, load_bundle, lower, translate_source, validate
from behavior_proto.inventory import coverage
from behavior_proto.primitive import CATALOG, PROVIDERS
from behavior_proto.profile import compatible, environment
from behavior_proto.providers import IMPLEMENTATIONS
from behavior_proto.validator import gates, refresh_evidence

ROOT = Path(__file__).resolve().parents[1]
INT = {"builtin": "int"}
EXACT = {"assume_annotations": True}


def inspect(source):
    bundle, _ = translate_source(source)
    return validate(bundle, **EXACT)


def statuses(result, rule):
    return [item["status"] for item in result["checks"] if item["rule_id"] == rule]


def example():
    return translate_source("def f(x: int) -> int:\n    return x\n")[0]


class PrototypeTests(unittest.TestCase):
    def test_T01_same_names_do_not_share_identity(self):
        bundle, _ = translate_source("def f(x: int) -> int: return x\ndef g(x: int) -> int: return x")
        f, g = bundle["bcs"]["functions"].values()
        self.assertNotEqual(f["params"], g["params"])
        self.assertEqual(validate(bundle, **EXACT)["gates"]["enter_behavior"], "PASS")
        bundle["bir"]["fn:g"][0]["value"] = {"ref": f["params"][0]}
        self.assertEqual(statuses(validate(bundle, **EXACT), "REF.SCOPE"), ["FAIL"])

    def test_T02_function_scope_and_uninitialized_paths(self):
        result = inspect("def f(x: int) -> int:\n if x: y = 2\n else: y = 1\n return y")
        self.assertEqual(result["gates"]["enter_behavior"], "PASS")
        for source in [
            "def f(x: int) -> int:\n if x: y = 2\n return y",
            "def f(xs: list[int]) -> int:\n for x in xs: y = x\n return y",
            "def f(x: int) -> int:\n return x + y\n y = 2",
        ]:
            with self.subTest(source=source):
                self.assertIn("UNKNOWN", statuses(inspect(source), "PY.BIND"))
        self.assertEqual(inspect("def f(x: int) -> int: return y")["gates"]["enter_behavior"], "UNKNOWN")

    def test_T03_closure_and_global_are_explicitly_unsupported(self):
        source = """value = 1
def f(x: int) -> int:
    global value
    def inner():
        nonlocal x
        x = 3
    return value
"""
        result = inspect(source)
        messages = [c["message"] for c in result["diagnostics"]]
        self.assertTrue(any("global/builtin reference value" in m for m in messages))
        self.assertTrue(any("FunctionDef" in m for m in messages))
        self.assertTrue(any("Global" in m for m in messages))
        self.assertEqual(result["gates"]["enter_behavior"], "UNKNOWN")

    def test_T04_defaults_precedence_and_intrinsic_conflict(self):
        bundle = example()
        bcs = bundle["bcs"]
        bcs["defaults"] = {"description": "task"}
        bcs["classes"] = {"first": {"description": "first"}, "second": {"description": "second"}}
        f = bcs["functions"]["fn:f"]
        f["classes"] = ["first"]
        f["properties"] = {"description": "local"}
        before = copy.deepcopy(bundle)
        result = validate(bundle, **EXACT)
        self.assertEqual(bundle, before)
        self.assertEqual(result, validate(bundle, **EXACT))
        self.assertEqual(result["effective_view"]["fn:f"]["properties"]["description"]["source"], "local")
        f["classes"].append("second")
        f["properties"]["short_circuit"] = "boolean"
        result = validate(bundle, **EXACT)
        self.assertEqual(statuses(result, "DEFAULT.CONFLICT"), ["FAIL"])
        self.assertEqual(statuses(result, "DEFAULT.INTRINSIC"), ["FAIL"])

    def test_T05_properties_need_evidence(self):
        props = validate(example(), **EXACT)["effective_view"]["fn:f"]["properties"]
        self.assertEqual(props["pure"]["value"], "UNKNOWN")
        self.assertEqual(props["thread_safe"]["value"], "UNKNOWN")

    def test_T06_alias_mutation_and_rebinding(self):
        bundle, _ = translate_source((ROOT / "examples/alias.py").read_text())
        result = validate(bundle, **EXACT)
        view = result["effective_view"]["fn:mutate"]
        self.assertEqual([item["relation"] for item in view["aliases"]],
                         ["MUST_ALIAS_WITHIN_SINGLE_EXECUTION", "NO_ALIAS"])
        self.assertEqual(view["effects"], ["write:alloc:fn:mutate/op:2:4/value"])
        with self.assertRaises(ValueError):
            lower(bundle, **EXACT)

    def test_alias_join_does_not_invent_must_alias(self):
        result = inspect("def f(cond: int) -> int:\n a = []\n b = 0\n if cond: b = a\n c = 0\n return c")
        aliases = result["effective_view"]["fn:f"]["aliases"]
        final = [item for item in aliases if item["node"] == "fn:f/op:5:1"]
        self.assertEqual(final[0]["relation"], "MAY_ALIAS")

    def test_T07_parameter_alias_is_conservative(self):
        result = inspect("def f(a: list[int], b: list[int]) -> int:\n b.append(2)\n return 0")
        view = result["effective_view"]["fn:f"]
        self.assertEqual(view["aliases"][0]["relation"], "MAY_ALIAS")
        self.assertIn("unknown_shared_effect", view["effects"])

    def test_T09_dynamic_protocols_are_conservative(self):
        for body in ("if x: return 1\n return 0", "return x < 1", "return x.property"):
            with self.subTest(body=body):
                result = inspect("def f(x) -> int:\n " + body)
                self.assertIn("UNKNOWN", statuses(result, "PY.DYNAMIC"))
                self.assertIn("unknown_shared_effect", result["effective_view"]["fn:f"]["effects"])

    def test_T10_function_kinds_and_assert_optimization(self):
        source = "def g(): yield 1\nasync def a(): yield 2\nasync def c(): return 3\ndef f() -> int:\n assert False\n return 1"
        bundle, _ = translate_source(source)
        self.assertEqual([f["kind"] for f in bundle["bcs"]["functions"].values()],
                         ["generator", "async_generator", "async", "sync"])
        result = validate(bundle)
        self.assertEqual(statuses(result, "PY.KIND"), ["UNKNOWN"] * 3)
        self.assertEqual(statuses(result, "PY.ASSERT"), ["UNKNOWN"])
        self.assertTrue(any(f"optimize={sys.flags.optimize}" in c["message"] for c in result["diagnostics"]))

    def test_T11_malformed_input_fails(self):
        malformed = [
            {"op": "branch", "cond": "x < 2", "then": [], "else": []},
            {"op": "return", "value": {"expr": "invented", "args": []}},
            {"op": "return", "value": {"ref": "missing"}},
            {"op": "return", "value": {"expr": "add", "args": [{"const": 1}]}},
        ]
        for stmt in malformed:
            with self.subTest(stmt=stmt):
                bundle = example()
                bundle["bir"]["fn:f"] = [dict(stmt, id="extra")]
                self.assertEqual(validate(bundle)["gates"]["workspace_commit"], "FAIL")
        bundle = example()
        bundle["bir"]["fn:f"] *= 2
        self.assertEqual(statuses(validate(bundle), "SCHEMA"), ["FAIL"])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "duplicate.json"
            path.write_text('{"version":1,"version":2}')
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                load_bundle(path)

    def test_T12_nominal_and_runtime_domains(self):
        def named(ref):
            return {"named": {"id": ref, "base": INT}}
        self.assertEqual(compatible(named("UserId"), named("OrderId")), "FAIL")
        self.assertEqual(compatible({"unknown": True}, INT), "UNKNOWN")
        self.assertEqual(validate(example())["gates"]["enter_behavior"], "UNKNOWN")
        self.assertEqual(compatible({"builtin": "bool"}, INT), "FAIL")

    def test_T13_contract_results(self):
        bundle = example()
        f = bundle["bcs"]["functions"]["fn:f"]
        f["contracts"] = [
            {"id": "text", "phase": "ensures", "text": "business invariant"},
            {"id": "true", "phase": "requires", "predicate":
                {"expr": "lt", "args": [{"const": 1}, {"const": 2}]}},
            {"id": "false", "phase": "invariant", "predicate": {"const": False}},
        ]
        result = validate(bundle, **EXACT)
        self.assertEqual(statuses(result, "CONTRACT.ENSURES"), ["UNKNOWN"])
        self.assertEqual(statuses(result, "CONTRACT.REQUIRES"), ["PASS"])
        self.assertEqual(statuses(result, "CONTRACT.INVARIANT"), ["FAIL"])

    def test_T14_L0_does_not_read_body_and_L1_reuses_interface(self):
        ref = "int.clamp_nonnegative"
        with patch("behavior_proto.primitive.expand_body", side_effect=AssertionError):
            self.assertEqual(get_summary("clamp")[0]["id"], ref)
        body = expand_body(ref)
        self.assertEqual(body["semantic_ref"], ref)
        self.assertEqual(body["semantic_revision"], CATALOG[ref]["revision"])
        self.assertEqual(set(body), {"semantic_ref", "semantic_revision", "body"})
        bundle = example()
        fn = bundle["bcs"]["functions"]["fn:f"]
        fn["params"] = ["input:0"]
        fn["symbols"] = {"input:0": {"name": "x", "type": CATALOG[ref]["inputs"][0]}}
        fn["returns"] = CATALOG[ref]["output"]
        bundle["bir"]["fn:f"] = body["body"]
        bundle.pop("source_map")
        self.assertEqual(validate(bundle, **EXACT)["gates"]["enter_behavior"], "PASS")
        self.assertIn("return 0", lower(bundle, **EXACT))
        bundle = example()
        bundle["bir"]["fn:f"][0]["value"] = {"expr": "call", "primitive": ref, "args": [{"const": 2}]}
        result = validate(bundle, **EXACT)
        self.assertEqual(statuses(result, "PRIMITIVE.LINK"), ["PASS"])
        self.assertEqual(statuses(result, "PRIMITIVE.LOWER"), ["UNKNOWN"])

    def test_T15_provider_environment_and_dependencies(self):
        ref = "int.increment"
        env = dict(environment(), python="3.13.0")
        self.assertEqual(link_primitives(ref, [INT], env)[0], "FAIL")
        self.assertEqual(link_primitives("db.lookup", [{"builtin": "str"}])[0], "UNKNOWN")
        with patch.dict(PROVIDERS[ref], {"dependencies": ["fixture_dep"]}):
            self.assertEqual(link_primitives(ref, [INT])[0], "UNKNOWN")
        self.assertEqual(link_primitives(ref, [{"builtin": "str"}])[0], "FAIL")

    def test_T16_partial_commit_and_gates(self):
        bundle = example()
        bundle["bcs"]["functions"]["fn:f"]["contracts"] = [
            {"id": "pending", "phase": "ensures", "text": "verify independent postcondition"}]
        result = validate(bundle, **EXACT)
        self.assertEqual(result["gates"], dict(workspace_commit="PASS", enter_behavior="PASS", final_acceptance="UNKNOWN"))
        self.assertIn("UNKNOWN", statuses(result, "CONTRACT.ENSURES"))

    def test_T17_old_evidence_is_stale(self):
        result = validate(example(), **EXACT)
        before = result["versions"]
        updated = dict(before, profile="changed")
        checks = refresh_evidence(result["checks"], updated)
        self.assertTrue(all(c["status"] == "STALE" for c in checks))
        self.assertEqual(checks[0]["historical_status"], "PASS")
        self.assertEqual(gates(checks)["enter_behavior"], "UNKNOWN")
        self.assertEqual(refresh_evidence(result["checks"], before), result["checks"])

    def test_T19_inventory_and_coverage(self):
        source = "def f(x: int) -> int: return x + 1\ndef g(): return open('x')"
        bundle, units = translate_source(source, "source.py")
        self.assertEqual(len(units), 8)
        self.assertEqual(all("end_column" in u and "function" in u for u in units), True)
        self.assertEqual(coverage(units, validate(bundle, **EXACT))["counts"],
                         {"E": 4, "P": 0, "A": 0, "H": 0, "U0": 4})
        self.assertIn("fn:f/sym:x", bundle["source_map"])

    def test_T20_io_and_external_calls_blocked_without_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "untouched"
            source = f"def f() -> int:\n open({str(target)!r}, 'w')\n return 0"
            bundle, _ = translate_source(source)
            with self.assertRaises(ValueError):
                lower(bundle, **EXACT)
            self.assertFalse(target.exists())
            bundle["bcs"]["functions"]["fn:f"]["effects"] = ["file:write"]
            self.assertEqual(statuses(validate(bundle, **EXACT), "EFFECT.POLICY"), ["FAIL"])

    def test_provider_fixtures(self):
        cases = {
            "int.clamp_nonnegative": [((-9,), 0), ((7,), 7)],
            "int.absolute": [((-9,), 9), ((0,), 0)],
            "int.increment": [((0,), 1), ((-3,), -2)],
            "str.strip": [((" a\t",), "a"), (("",), "")],
            "str.upper": [(("straße",), "STRASSE"), (("",), "")],
            "str.length": [(("é👋",), 2), (("",), 0)],
            "int.to_text": [((-91,), "-91"), ((0,), "0")],
            "list.int_count": [(([],), 0), (([1, 2],), 2)],
            "list.int_sum": [(([],), 0), (([2, -4],), -2)],
            "int.checked_divide": [((-7, 3), -3), ((7, 3), 2)],
        }
        self.assertEqual(set(cases), set(IMPLEMENTATIONS))
        for ref, fixtures in cases.items():
            with self.subTest(ref=ref):
                self.assertEqual(link_primitives(ref, CATALOG[ref]["inputs"])[0], "PASS")
                for args, expected in fixtures:
                    self.assertEqual(IMPLEMENTATIONS[ref](*args), expected)
        with self.assertRaises(ZeroDivisionError):
            IMPLEMENTATIONS["int.checked_divide"](7, 0)

    def test_T08_T18_trusted_differential_execution(self):
        source = (ROOT / "examples/roundtrip.py").read_text()
        bundle, _ = translate_source(source)
        generated = lower(bundle, **EXACT)
        with tempfile.TemporaryDirectory() as temp:
            for optimize in ("", "-O"):
                with self.subTest(optimize=optimize):
                    opts = [optimize] if optimize else []
                    run = subprocess.run(
                        [sys.executable, "-I", "-S", "-B", *opts, str(ROOT / "tests/differential_worker.py")],
                        input=json.dumps({"original": source, "generated": generated}), text=True,
                        cwd=temp, env={"PATH": os.defpath}, timeout=5, capture_output=True, check=False)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(run.stdout.strip(), "9 differential fixture cases passed")
