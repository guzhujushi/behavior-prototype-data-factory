"""Executable CPython observations and normalization/boundary regressions."""
import copy
import inspect
import itertools
import sys
import unittest

from behavior_proto import lower, normalize, refresh_evidence, scope_inventory, translate_source, validate
from behavior_proto.profile import compatible
from behavior_proto.validator import gates

EXACT = {"assume_annotations": True}
INT = {"builtin": "int"}


def bundle(source="def f(x: int) -> int: return x"):
    return translate_source(source)[0]


def trusted_fixture(source):
    namespace = {}
    exec(compile(source, "<repository test fixture>", "exec", dont_inherit=True), namespace)
    return namespace


def checks(result, rule):
    return [c for c in result["checks"] if c["rule_id"] == rule]


class NormalizationTests(unittest.TestCase):
    def test_properties_over_bounded_default_combinations(self):
        for task, module, trait, local in itertools.product((None, "a", "b"), repeat=4):
            with self.subTest(task=task, module=module, trait=trait, local=local):
                sparse = bundle()
                context = sparse["bcs"]
                fn = context["functions"]["fn:f"]
                if task:
                    context["defaults"] = {"description": task}
                if module:
                    context["modules"] = {"parent": {"defaults": {"description": "older"}},
                                          "near": {"parent": "parent", "defaults": {"description": module}}}
                    fn["module"] = "near"
                if trait:
                    context["traits"] = {"trait": {"description": trait}}
                    context["classes"] = {"class": {"extends": ["trait"]}}
                    fn["classes"] = ["class"]
                if local:
                    fn["properties"] = {"description": local}
                before = copy.deepcopy(sparse)
                snapshot = normalize(sparse)
                self.assertEqual(normalize(snapshot), snapshot)
                self.assertEqual(normalize(sparse), snapshot)
                self.assertEqual(sparse, before)
                props = snapshot.semantic["functions"]["fn:f"]["properties"]
                self.assertEqual(props.get("description"), local or trait or module or task)
                props["evaluation"] = "edited copy"
                self.assertEqual(snapshot.sparse, before)
                self.assertEqual(sparse, before)

    def test_semantic_equivalence_and_provenance(self):
        implicit = bundle()
        explicit = copy.deepcopy(implicit)
        bcs = explicit["bcs"]
        fn = bcs["functions"]["fn:f"]
        fn["properties"] = {"evaluation": "ordered", "short_circuit": "operand"}
        bcs["types"] = {"Int": INT, "IntAlias": {"type_ref": "Int"}}
        fn["returns"] = {"type_ref": "IntAlias"}
        first, second = normalize(implicit), normalize(explicit)
        self.assertEqual(first.semantic, second.semantic)
        self.assertNotEqual(first.provenance, second.provenance)
        trace = second.provenance["functions"]["fn:f"]
        self.assertEqual(trace["evaluation"]["kind"], "explicit")
        self.assertEqual(trace["type_paths"]["return"]["kind"], "derived")
        self.assertEqual(second.provenance["environment"]["kind"], "observed")

    def test_conflict_order_independent_and_explicit_unknown(self):
        value = bundle()
        bcs = value["bcs"]
        fn = bcs["functions"]["fn:f"]
        bcs["classes"] = {"c": {"description": "one"}, "d": {"description": "two"}}
        bcs["defaults"] = {"evaluation": "ordered"}
        fn["properties"] = {"evaluation": "UNKNOWN", "thread_safe": "UNKNOWN",
                            "short_circuit": "boolean"}
        fn["classes"] = ["c", "d"]
        first = normalize(value)
        fn["classes"].reverse()
        second = normalize(value)
        self.assertEqual(first.semantic, second.semantic)
        self.assertEqual(first.diagnostics, second.diagnostics)
        props = second.semantic["functions"]["fn:f"]["properties"]
        for key in ("evaluation", "thread_safe", "description"):
            self.assertEqual(props[key], "UNKNOWN")
        self.assertEqual(props["short_circuit"], "operand")
        self.assertIn("DEFAULT.INTRINSIC", {row[0] for row in second.diagnostics})
        self.assertEqual(validate(value, **EXACT)["gates"]["enter_behavior"], "FAIL")

    def test_ref_cycles_and_hard_dangling_ids(self):
        cases = [
            ("classes", {"a": {"extends": ["b"]}, "b": {"extends": ["a"]}}, "REF.CYCLE"),
            ("modules", {"a": {"parent": "b"}, "b": {"parent": "a"}}, "REF.CYCLE"),
            ("types", {"a": {"list": {"type_ref": "a"}}}, "REF.CYCLE"),
            ("types", {"a": {"optional": {"type_ref": "missing"}}}, "REF.TYPE"),
            ("resources", {"r": {"kind": "parameter", "parameter": "missing"}}, "REF.RESOURCE"),
        ]
        for section, rows, rule in cases:
            with self.subTest(section=section):
                value = bundle()
                value["bcs"][section] = rows
                result = validate(value, **EXACT)
                self.assertEqual(result["gates"]["enter_behavior"], "FAIL")
                self.assertTrue(checks(result, rule))
        value = bundle()
        value["bir"]["fn:f"][0]["value"] = {"expr": "call", "args": [], "primitive": "nonexistent"}
        self.assertEqual(checks(validate(value, **EXACT), "REF.PRIMITIVE")[0]["level"], "L1")

    def test_unknown_type_cannot_hide_in_named_or_optional_alias(self):
        nominal = {"named": {"id": "Account", "base": {"unknown": True}}}
        self.assertEqual(compatible(nominal, nominal), "UNKNOWN")
        self.assertEqual(compatible(INT, {"optional": INT}), "PASS")
        self.assertEqual(compatible({"optional": INT}, INT), "UNKNOWN")
        value = bundle()
        value["bcs"]["functions"]["fn:f"]["symbols"]["fn:f/sym:x"]["type"] = {"optional": INT}
        self.assertEqual(validate(value, **EXACT)["gates"]["enter_behavior"], "UNKNOWN")


class NativeProfileTests(unittest.TestCase):
    def test_native_lexical_identity_and_unknown_values(self):
        source = """value = 10
def parent(x: int) -> int:
    def child():
        nonlocal x
        global value
        x = x + 1
        value = value + 2
        return x + value + len([])
    return child()
"""
        observed = trusted_fixture(source)
        self.assertEqual(observed["parent"](3), 16)
        self.assertEqual(observed["value"], 12)
        scopes = scope_inventory(source)
        by_name = {row["name"]: (key, row) for key, row in scopes.items()}
        parent, child = by_name["parent"][0], by_name["child"][1]["symbols"]
        self.assertEqual(child["x"]["target"], parent + "/sym:x")
        self.assertEqual(child["x"]["role"], "nonlocal")
        self.assertEqual(child["value"]["target"], "scope:module/sym:value")
        self.assertEqual(child["value"]["value_status"], "UNKNOWN")
        self.assertEqual(child["len"]["identity_status"], "UNKNOWN")
        self.assertEqual(validate(bundle(source), **EXACT)["gates"]["enter_behavior"], "UNKNOWN")
        unbound = "def f(x: int) -> int:\n if x: y = 1\n return y"
        with self.assertRaises(UnboundLocalError):
            trusted_fixture(unbound)["f"](0)
        self.assertEqual(checks(validate(bundle(unbound), **EXACT), "PY.BIND")[0]["status"], "UNKNOWN")
        with self.assertRaises(SyntaxError):
            translate_source("def f(): break")

    def test_native_truth_fallback_and_operand_order(self):
        class Flag:
            def __len__(self):
                trace.append("len")
                return 0

        class PreferBool(Flag):
            def __bool__(self):
                trace.append("bool")
                return True

        def right():
            trace.append("right")
            return 17

        trace = []
        left = Flag()
        self.assertIs(left and right(), left)
        self.assertEqual(trace, ["len"])
        trace.clear()
        self.assertEqual(PreferBool() and right(), 17)
        self.assertEqual(trace, ["bool", "right"])
        analysis = validate(bundle("def f(x) -> int:\n if x: return 1\n return 0"), **EXACT)
        self.assertTrue(checks(analysis, "PY.DYNAMIC"))
        self.assertIn("possible_call", analysis["effective_view"]["fn:f"]["effects"])
        mixed = bundle("def f() -> int: return 0 and 'other'")
        self.assertEqual(trusted_fixture(lower(mixed))["f"](), 0)
        self.assertIs(type(trusted_fixture(lower(mixed))["f"]()), int)

    def test_native_reflection_descriptor_iteration_and_callable(self):
        log = []

        class Left:
            def __lt__(self, other):
                log.append("left")
                return NotImplemented

        class Right:
            def __gt__(self, other):
                log.append("right")
                return "rich-result"

            @property
            def value(self):
                log.append("descriptor")
                return 7

            def __iter__(self):
                log.append("iter")
                return iter([2, 4])

            def __call__(self):
                log.append("call")
                raise LookupError("observable call")

            def __getitem__(self, index):
                log.append("getitem")
                return index + 1

        obj = Right()
        self.assertEqual(Left() < obj, "rich-result")
        self.assertEqual(obj.value, 7)
        self.assertEqual([x for x in obj], [2, 4])
        with self.assertRaisesRegex(LookupError, "observable call"):
            obj()
        self.assertEqual(obj[2], 3)
        self.assertEqual(log, ["left", "right", "descriptor", "iter", "call", "getitem"])
        for source in (
            "def f(x, y) -> str: return x < y",
            "def f(x) -> int: return x.value",
            "def f(x) -> int: return x()",
            "def f(x) -> int: return x[2]",
            "def f(x) -> int:\n for v in x: return 1\n return 0",
        ):
            with self.subTest(source=source):
                value = bundle(source)
                result = validate(value, **EXACT)
                effects = result["effective_view"]["fn:f"]["effects"]
                self.assertTrue({"possible_call", "possible_exception", "unknown_shared_effect"} <= set(effects))
                self.assertEqual(result["gates"]["enter_behavior"], "UNKNOWN")
                with self.assertRaises(ValueError):
                    lower(value, **EXACT)

    def test_native_function_kinds_and_assert(self):
        source = """def s() -> int: return 1
def g(): yield 1
async def c(): return 1
async def a(): yield 1
"""
        ns = trusted_fixture(source)
        self.assertTrue(inspect.isgeneratorfunction(ns["g"]))
        self.assertTrue(inspect.iscoroutinefunction(ns["c"]))
        self.assertTrue(inspect.isasyncgenfunction(ns["a"]))
        self.assertEqual(next(ns["g"]()), 1)
        self.assertEqual([x["kind"] for x in bundle(source)["bcs"]["functions"].values()],
                         ["sync", "generator", "async", "async_generator"])
        fixture = "def f() -> int:\n assert False\n return 1"
        for opt in (0, 1, 2):
            ns = {}
            exec(compile(fixture, "<assert fixture>", "exec", optimize=opt), ns)
            if opt == 0:
                with self.assertRaises(AssertionError):
                    ns["f"]()
            else:
                self.assertEqual(ns["f"](), 1)
        result = validate(bundle(fixture))
        self.assertEqual(result["environment"]["optimize"], sys.flags.optimize)
        self.assertEqual(checks(result, "PY.ASSERT")[0]["status"], "UNKNOWN")

    def test_integer_profile_native_domain(self):
        source = """def f(a: int, b: int) -> bool:
    if a >= b:
        return (a % b) != (a // b)
    return -a * b + a - b > 3
"""
        original = trusted_fixture(source)["f"]
        rebuilt = trusted_fixture(lower(bundle(source), **EXACT))["f"]
        for a, b in itertools.product(range(-4, 5), repeat=2):
            with self.subTest(a=a, b=b):
                try:
                    expected = original(a, b)
                except ZeroDivisionError as exc:
                    with self.assertRaises(ZeroDivisionError) as raised:
                        rebuilt(a, b)
                    self.assertEqual(raised.exception.args, exc.args)
                else:
                    self.assertIs(rebuilt(a, b), expected)

    def test_native_mutation_rebinding_and_effect_boundary(self):
        source = """def f(a: list[int], b: list[int]) -> int:
    alias = a
    alias.append(1)
    alias = [9]
    return 0
"""
        original = trusted_fixture(source)["f"]
        same = []
        original(same, same)
        self.assertEqual(same, [1])
        a, b = [], []
        original(a, b)
        self.assertEqual((a, b), ([1], []))
        value = bundle(source)
        result = validate(value, **EXACT)
        self.assertEqual(result["levels"]["L3"]["status"], "FAIL")
        self.assertEqual({c["status"] for c in checks(result, "EFFECT.UNDECLARED")}, {"FAIL", "UNKNOWN"})
        bcs = value["bcs"]
        fn = bcs["functions"]["fn:f"]
        bcs["resources"] = {f"arg-{index}": {"kind": "parameter", "parameter": ref}
                            for index, ref in enumerate(fn["params"])}
        fn["writes"] = ["arg-0", "arg-1"]
        self.assertEqual(validate(value, **EXACT)["gates"]["enter_behavior"], "FAIL")
        supplied = validate(value, allowed_writes=fn["writes"], **EXACT)
        self.assertEqual(supplied["gates"]["enter_behavior"], "UNKNOWN")
        self.assertFalse(checks(supplied, "EFFECT.PERMISSION"))
        self.assertEqual(supplied["effective_view"]["fn:f"]["write_locations"],
                         ["param:fn:f/sym:a", "param:fn:f/sym:b"])
        bcs["resources"]["outside"] = {"kind": "file"}
        fn["writes"].append("outside")
        denied = validate(value, allowed_writes=fn["writes"], **EXACT)
        self.assertEqual(checks(denied, "EFFECT.POLICY")[0]["status"], "FAIL")


class EvidenceTests(unittest.TestCase):
    def test_scoped_contracts_stable_obligations_evidence_and_stale(self):
        value = bundle()
        fn = value["bcs"]["functions"]["fn:f"]
        fn["contract_refs"] = ["closed", "pending", "manual"]
        value["bcs"]["contracts"] = {
            "closed": {"scope": "fn:f", "phase": "requires", "predicate": {"const": True}},
            "pending": {"scope": "fn:f", "phase": "ensures", "predicate": {"const": True}, "deferred": True},
            "manual": {"scope": "fn:f", "phase": "ensures", "text": "check externally"},
        }
        result = validate(value, **EXACT)
        rows = {o["id"]: o for o in result["obligations"]}
        passed = rows["obligation:contract:closed"]
        self.assertEqual(passed["status"], "PASS")
        self.assertIn(passed["evidence_id"], {check["evidence_id"] for check in result["evidence"]})
        self.assertEqual(rows["obligation:contract:pending"]["status"], "UNCHECKED")
        self.assertEqual(rows["obligation:contract:manual"]["status"], "UNKNOWN")
        self.assertEqual(result["gates"]["enter_behavior"], "PASS")
        self.assertEqual(result["gates"]["final_acceptance"], "UNKNOWN")
        self.assertEqual({*result["levels"]}, {"L0", "L1", "L2", "L3", "L4"})
        changed = dict(result["versions"], validator="other")
        stale = refresh_evidence(result["checks"], changed)
        self.assertTrue(all(c["status"] == "STALE" for c in stale))
        self.assertEqual(gates(stale)["final_acceptance"], "UNKNOWN")
        value["bcs"]["contracts"]["closed"]["predicate"] = {"const": False}
        self.assertEqual(checks(validate(value, **EXACT), "CONTRACT.REQUIRES")[0]["status"], "FAIL")
        fn["contract_refs"].remove("closed")
        self.assertEqual(checks(validate(value, **EXACT), "REF.CONTRACT")[0]["status"], "FAIL")
