"""Admission preparation is observational evidence, never provider authority."""
import importlib.util
from pathlib import Path
import unittest
from itertools import chain, islice
from functools import partial
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto import validate

ROOT = Path(__file__).resolve().parents[1]


def evidence(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'reports/data_factory' / (name + '.py'))
    import sys
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class AdmissionEvidence(unittest.TestCase):
    def test_existing_chain_oracle_and_traces(self):
        oracle = evidence('P4_CHAIN_ORACLE_20261202')
        for case in oracle.build_cases():
            with self.subTest(case=case.case_id):
                self.assertTrue(oracle.run_case(case)[0])
        trace = evidence('P4_CHAIN_TRACE_20261202')
        for result in trace.build_results():
            self.assertTrue(result.passed, result.case_id)

    def test_other_independent_oracles(self):
        import runpy
        module = runpy.run_path(str(ROOT / 'reports/data_factory/p4-primitive-admission/other_oracle.py'))
        for volume, cases in module['run']().items():
            for case in cases:
                self.assertTrue(case['positive_pass'], (volume, case))
                self.assertTrue(case['mutation_rejected'], (volume, case))

    def test_finite_plain_value_differential(self):
        # Reference computations use plain list indexing/slicing, no iterator primitives.
        for size in range(5):
            values = list(range(size))
            self.assertEqual(list(iter(values)), values[:])
            if values:
                self.assertEqual(next(iter(values)), values[0])
            self.assertEqual(next(iter(values), 'D'), values[0] if values else 'D')
            for stop in range(6):
                for start in range(5):
                    for step in (1, 2, 3):
                        self.assertEqual(list(islice(values, start, stop, step)), values[start:stop:step])
            for sentinel in range(size + 1):
                # Include the sentinel explicitly so callback never runs past it.
                sequence = list(range(sentinel + 1))
                self.assertEqual(list(iter(iter(sequence).__next__, sentinel)), sequence[:-1])
            self.assertEqual(partial(pow, 2)(size), 2 ** size)
            for other_size in range(4):
                nested = [values, list(range(other_size))]
                reference = [item for group in nested for item in group]
                self.assertEqual(list(chain.from_iterable(nested)), reference)

    def test_chain_user_exception_timing_and_identity(self):
        error = RuntimeError('protocol failure')
        class Bad:
            def __iter__(self):
                raise error
        with self.assertRaises(RuntimeError) as caught:
            chain.from_iterable(Bad())
        self.assertIs(caught.exception, error)
        it = chain.from_iterable([Bad()])
        with self.assertRaises(RuntimeError) as caught:
            next(it)
        self.assertIs(caught.exception, error)

    def test_iter_one_shared_state_and_negative(self):
        source = iter([1, 2])
        self.assertIs(iter(source), source)
        self.assertEqual(next(source), 1)
        remaining = list(iter(source))
        self.assertEqual(remaining, [2])
        self.assertNotEqual(remaining, [1, 2])  # rewind mutation
        with self.assertRaises(TypeError):
            iter(1)

    def test_iter_sentinel_equality_laziness_and_exhaustion(self):
        events = []
        sentinel = [2]
        values = iter([[1], [2], [3]])
        def callback():
            events.append('call')
            return next(values)
        it = iter(callback, sentinel)
        self.assertEqual(events, [])
        self.assertEqual(next(it), [1])
        self.assertEqual(list(it), [])
        self.assertEqual(list(it), [])
        self.assertEqual(events, ['call', 'call'])
        self.assertEqual(next(values), [3])
        self.assertNotEqual(events, [])  # eager/no-call mutation
        with self.assertRaises(TypeError):
            iter(1, sentinel)

    def test_next_one_and_default_independent_contracts(self):
        source = iter([1, 2])
        observed = next(source)
        self.assertEqual(observed, 1)
        self.assertNotEqual(observed, 2)  # skipping mutation
        self.assertEqual(next(source), 2)
        with self.assertRaises(StopIteration):
            next(source)
        with self.assertRaises(StopIteration):
            next(source)
        default = []
        observed = next(source, default)
        self.assertIs(observed, default)
        self.assertIs(next(source, default), default)
        self.assertIsNot(observed, [])  # copied-default mutation
        with self.assertRaises(TypeError):
            next([], default)
        class Bad:
            def __next__(self):
                raise ValueError('not exhaustion')
        with self.assertRaises(ValueError):
            next(Bad(), default)

    def test_partial_identity_binding_and_deferred_call(self):
        events, captured = [], []
        def target(value, *, flag):
            events.append(flag)
            return value
        bound = partial(target, captured, flag=1)
        self.assertEqual(events, [])
        captured.append(7)
        self.assertIs(bound(flag=2), captured)
        self.assertEqual(events, [2])
        self.assertNotEqual(events, [1])  # call-time override mutation
        with self.assertRaises(TypeError):
            bound(8)

    def test_islice_lazy_skip_shared_and_validation(self):
        events = []
        class Probe:
            def __init__(self): self.i = 0
            def __iter__(self): events.append('iter'); return self
            def __next__(self):
                events.append(self.i)
                result = self.i
                self.i += 1
                return result
        source = Probe()
        it = islice(source, 1, 5, 2)
        self.assertEqual(events, ['iter'])
        first = next(it)
        self.assertEqual(first, 1)
        self.assertEqual(events, ['iter', 0, 1])
        rest = list(it)
        self.assertEqual(rest, [3])
        self.assertEqual(next(source), 5)
        self.assertEqual(list(it), [])
        self.assertNotEqual([first, *rest], [0, 2])  # start mutation
        with self.assertRaises(ValueError):
            islice([], 0, 2, 0)

    def test_take_locked_target_and_source_doctests(self):
        import ast
        import hashlib
        import importlib
        import subprocess
        import sys
        root = Path('/tmp/mi-pilot')
        self.assertEqual(subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip(),
                         'aa9977698a5e6ae15d3fdfac08a5fc5621c4e179')
        source = (root / 'more_itertools/recipes.py').read_text()
        node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'take')
        segment = ''.join(source.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
        self.assertEqual(hashlib.sha256(segment.encode()).hexdigest(),
                         'b570dd814cdab8bf0a669c22c3d0998ac74c05b03fd43216c454144fcf792b91')
        # Execute the real pinned target for behavioral evidence only, never for static inference.
        sys.path.insert(0, str(root))
        try:
            recipes = importlib.import_module('more_itertools.recipes')
        finally:
            sys.path.pop(0)
        self.assertEqual(Path(recipes.__file__).resolve(), (root / 'more_itertools/recipes.py').resolve())
        self.assertEqual(recipes.take(3, range(10)), [0, 1, 2])
        self.assertEqual(recipes.take(10, range(3)), [0, 1, 2])
        source_it = iter([1, 2, 3])
        self.assertEqual(recipes.take(0, source_it), [])
        self.assertEqual(next(source_it), 1)
        self.assertEqual(recipes.take(1, source_it), [2])
        self.assertEqual(next(source_it), 3)
        self.assertEqual(recipes.take(1, source_it), [])
        with self.assertRaises(ValueError):
            recipes.take(-1, [])

    def test_pending_chain_reaches_lower_only_with_explicit_context(self):
        source = 'from itertools import chain\ndef f(xs): return chain.from_iterable(xs)\n'
        bundle, _, _ = elaborate_reverse(source, semantic_kernel=True)
        checked = validate(bundle, semantic_kernel=True)
        lower = [c for c in checked['checks'] if c['rule_id'] == 'PRIMITIVE.LOWER']
        self.assertTrue(lower)
        self.assertTrue(all(c['status'] == 'UNKNOWN' for c in lower))
        default = validate(bundle)
        self.assertFalse(any(c['rule_id'] == 'PRIMITIVE.LOWER' for c in default['checks']))
        for bad in ['def f(xs): return chain.from_iterable(xs)',
                    'from itertools import chain\ndef f(chain, xs): return chain.from_iterable(xs)',
                    'from itertools import chain\ndef f(xs): return chain.from_iterable(xs, xs)',
                    'from itertools import chain\ndef f(xs): return chain.from_iterable(*xs)']:
            b, _, _ = elaborate_reverse(bad, semantic_kernel=True)
            r = validate(b, semantic_kernel=True)
            self.assertFalse(any(c['rule_id'] == 'PRIMITIVE.LOWER' for c in r['checks']))
        b, _, _ = elaborate_reverse(source)
        self.assertNotIn('primitive_admission_pending', str(b))

    def test_no_candidate_is_registered_or_admitted(self):
        import json
        from behavior_proto.primitive import CATALOG, PROVIDERS
        for row in json.loads((ROOT / 'reports/data_factory/semantic-kernel-v03/primitive-candidates.json').read_text()):
            self.assertFalse(row['admitted'])
            self.assertFalse(row['formal_library_modified'])
            self.assertNotIn(row['target'], CATALOG)
            self.assertNotIn(row['target'], PROVIDERS)


if __name__ == '__main__':
    unittest.main()
