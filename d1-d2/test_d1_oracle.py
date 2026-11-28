"""D1 independent Oracle (unittest, offline, no API key needed).

Run from behavior-prototype/:
    .venv-df/bin/python -B -m unittest discover -s d1-d2 -v

Checks, in order:
  1. Reference behaviour on fixed inputs (real Python, no model).
  2. Reverse translation validates through the real ValidatorAdapter.
  3. Binding is distinguishable: list.int_sum (sum) vs list.int_count
     (count) have different descriptions/signatures, so a sum step bound
     to list.int_count is a rejectable wrong binding. This is a
     candidate-level check; the real retriever is M2 work.
"""

import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

import sys

sys.path.insert(0, str(ROOT))

from d1_order_total import order_total  # noqa: E402

from behavior_proto.inventory import translate_source  # noqa: E402
from data_factory.adapters.validator import ValidatorAdapter  # noqa: E402
from data_factory.common.storage import Store  # noqa: E402

# Fixed input/output cases: (amounts, expected total)
CASES = [
    ([10, 20, 30], 60),
    ([], 0),
    ([-5, 3], 0),
    ([5, -10, 3], 0),
    ([0, 0], 0),
]


class TestReferenceBehaviour(unittest.TestCase):
    def test_fixed_cases(self):
        for amounts, expected in CASES:
            with self.subTest(amounts=amounts):
                self.assertEqual(order_total(list(amounts)), expected)

    def test_count_is_not_sum(self):
        # The rejected binding, spelled out: counting items gives 3,
        # summing them gives 60. An independent test catches the swap.
        self.assertNotEqual(len([10, 20, 30]), order_total([10, 20, 30]))


class TestReverseValidates(unittest.TestCase):
    def test_translate_and_validate(self):
        source = (HERE / "d1_order_total.py").read_text()
        bundle, units = translate_source(source, "d1_order_total.py")
        self.assertTrue(len(units) > 0)
        store = Store("/tmp/df-d1-oracle")
        adapter = ValidatorAdapter(store)
        result = adapter.check(bundle)
        self.assertIn("report_ref", result)
        report = store.read(result["report_ref"])
        self.assertIsInstance(report, dict)


class TestBindingDistinguishable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.primitives = json.loads(
            (ROOT / "behavior_proto" / "data" / "primitives.json").read_text()
        )

    def test_sum_primitive_exists_with_right_signature(self):
        prim = self.primitives["list.int_sum"]
        self.assertEqual(prim["id"], "list.int_sum")
        self.assertEqual(prim["revision"], 1)
        self.assertIn("Sum all items", prim["description"])

    def test_count_primitive_is_different_capability(self):
        count = self.primitives["list.int_count"]
        self.assertIn("Count items", count["description"])
        self.assertNotEqual(
            count["description"], self.primitives["list.int_sum"]["description"]
        )

    def test_clamp_primitive_has_nonnegative_postcondition(self):
        clamp = self.primitives["int.clamp_nonnegative"]
        self.assertIn("result_nonnegative", clamp["contracts"]["ensures"])


if __name__ == "__main__":
    unittest.main()
