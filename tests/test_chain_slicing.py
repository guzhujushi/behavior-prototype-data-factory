import unittest
from tempfile import TemporaryDirectory

from data_factory.common.storage import Store
from data_factory.reverse_translate import analyze_slices, reverse


SOURCE = '''"""Fixture module."""

import math

LIMIT = 3


def helper(value: int) -> int:
    return value + LIMIT


def main(value: int) -> int:
    return helper(value) + int(math.sqrt(value))


@math.cache
def wrapped() -> int:
    return LIMIT


class Box:
    def size(self) -> int:
        return LIMIT
'''


class SliceAnalysisTests(unittest.TestCase):
    def test_dependency_component_carries_symbols_and_ranges(self):
        plan = analyze_slices(SOURCE, "fixture.py")

        self.assertEqual(plan["status"], "sliced")
        self.assertFalse(plan["fallback"]["used"])
        self.assertEqual(len(plan["slices"]), 1)
        item = plan["slices"][0]
        self.assertEqual(item["targets"], ["fn:helper", "fn:main"])
        self.assertEqual([row["line"] for row in item["ranges"]], [3, 5, 8, 12])
        self.assertTrue(all(row["file"] == "fixture.py" for row in item["ranges"]))
        self.assertRegex(item["source_sha256"], r"^[0-9a-f]{64}$")

        dependencies = {(row["kind"], row["name"]): row for row in item["dependencies"]}
        self.assertEqual(dependencies[("function", "helper")]["target"], "fn:helper")
        self.assertEqual(dependencies[("assignment", "LIMIT")]["definition_range"]["line"], 5)
        self.assertEqual(dependencies[("import", "math")]["definition_range"]["line"], 3)
        self.assertIn(("builtin", "int"), dependencies)
        self.assertEqual(item["symbols"]["fn:main"]["parameters"][0]["name"], "value")
        main_globals = {entry["name"] for entry in item["symbols"]["fn:main"]["globals"]}
        self.assertIn("helper", main_globals)
        self.assertEqual(item["slice_id"], analyze_slices(SOURCE, "fixture.py")["slices"][0]["slice_id"])

    def test_unsupported_methods_and_decorated_functions_are_reported(self):
        plan = analyze_slices(SOURCE, "fixture.py")

        self.assertEqual([unit["name"] for unit in plan["units"]],
                         ["helper", "main", "wrapped", "Box", "Box.size"])
        unsupported = {(row["name"], row["kind"]) for row in plan["unsupported"]}
        self.assertIn(("wrapped", "function"), unsupported)
        self.assertIn(("Box", "class"), unsupported)
        self.assertIn(("Box.size", "nested-function"), unsupported)

    def test_no_supported_function_marks_explicit_fallback(self):
        plan = analyze_slices("class Box:\n    def size(self):\n        return 1\n", "class-only.py")

        self.assertEqual(plan["status"], "fallback-full")
        self.assertTrue(plan["fallback"]["used"])
        self.assertEqual(plan["slices"], [])
        self.assertIn("no top-level function", plan["fallback"]["reason"])

    def test_module_side_effect_marks_explicit_fallback(self):
        source = "CONFIG = load_config()\n\ndef identity(value: int) -> int:\n    return value\n"
        plan = analyze_slices(source, "side-effect.py")

        self.assertEqual(plan["status"], "fallback-full")
        self.assertIn("executes code at module scope", plan["fallback"]["reason"])


class ReverseSlicingTests(unittest.TestCase):
    def test_slice_context_validates_only_supported_component(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            result = reverse(SOURCE, store, context="slice")
            bundle = store.read(result["bundle_ref"])

        self.assertEqual(result["requested_context"], "slice")
        self.assertEqual(result["context"], "slice")
        self.assertEqual(result["target_ids"], ["fn:helper", "fn:main"])
        self.assertIn("dependency-safe slices selected", result["context_note"])
        self.assertEqual(sorted(bundle["bcs"]["functions"]), ["fn:helper", "fn:main"])
        selected = {unit["name"]: (unit["selected"], unit["selection_status"])
                    for unit in result["inventory"]["units"]}
        self.assertEqual(selected["helper"], (True, "selected"))
        self.assertEqual(selected["main"], (True, "selected"))
        self.assertEqual(selected["wrapped"], (False, "not_selected"))
        self.assertEqual(selected["Box.size"], (False, "not_selected"))

    def test_slice_context_uses_explicit_full_fallback(self):
        source = "CONFIG = load_config()\n\ndef identity(value: int) -> int:\n    return value\n"
        with TemporaryDirectory() as directory:
            store = Store(directory)
            result = reverse(source, store, context="slice")
            bundle = store.read(result["bundle_ref"])

        self.assertEqual(result["requested_context"], "slice")
        self.assertEqual(result["context"], "full")
        self.assertEqual(result["slicing"]["status"], "fallback-full")
        self.assertTrue(result["slicing"]["fallback"]["used"])
        self.assertIn("dependency-safe slice unavailable", result["context_note"])
        self.assertEqual(result["target_ids"], [])
        self.assertEqual(sorted(bundle["bcs"]["functions"]), ["fn:identity"])


if __name__ == "__main__":
    unittest.main()
