"""Translation facts and frozen-kernel boundaries, without executing sources."""
import json
import tempfile
import unittest
from pathlib import Path

from behavior_proto import lower, validate
from behavior_proto.reverse_ast import kernel_projection, translate_reverse
from data_factory.common.storage import Store
from data_factory.reverse_translate import analyze_slices, reverse


def translate(source):
    return translate_reverse(source, 'example.py')[0]


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


class ReverseASTTests(unittest.TestCase):
    def test_default_modes_and_definition_scope_are_preserved(self):
        source = 'DEFAULT = 7\ndef f(a=DEFAULT, /, b=False, *args, c=None, **kwargs):\n return b\n'
        bundle = translate(source)
        signature = bundle['bcs']['functions']['fn:f']['signature']
        self.assertEqual([p['mode'] for p in signature], ['posonly', 'positional', 'kwonly', 'vararg', 'kwarg'])
        self.assertEqual(signature[1]['default'], {'const': False})
        self.assertEqual(signature[2]['default'], {'const': None})
        self.assertTrue(signature[0]['default']['unknown'])
        self.assertIn('definition-time', signature[0]['default']['reason'])
        plan = analyze_slices(source)
        self.assertEqual(plan['status'], 'sliced')
        self.assertIn('DEFAULT', plan['slices'][0]['dependency_symbols'])
        self.assertEqual(plan['slices'][0]['dependencies'][0]['kind'], 'assignment')

    def test_sentinel_identity_is_not_fabricated(self):
        bundle = translate('def f(default=_marker):\n if default is _marker: return 1\n return default')
        signature = bundle['bcs']['functions']['fn:f']['signature']
        self.assertTrue(signature[0]['default']['unknown'])
        values = list(walk(bundle['bir']))
        self.assertTrue(any(x.get('python') == 'compare' and x['operators'] == ['Is'] for x in values))
        self.assertTrue(any(x.get('python') == 'global' and x['semantics'] == 'UNKNOWN' for x in values))

    def test_registry_aliases_keywords_and_missing_import(self):
        bundle = translate('from itertools import chain as c\ndef f(xs):\n return c.from_iterable(xs)')
        call = bundle['bir']['fn:f'][0]['value']
        self.assertEqual(call['target'], 'itertools.chain.from_iterable')
        self.assertEqual(call['resolution'], 'import')
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns']['named']['id'], 'python.iterator')
        missing = translate('def f(xs):\n return chain.from_iterable(xs)')['bir']['fn:f'][0]['value']
        self.assertTrue(missing['resolution'].startswith('UNKNOWN'))
        self.assertEqual(missing['result_type'], {'unknown': True})
        qualified = translate('def f(xs): return itertools.chain.from_iterable(xs)')['bir']['fn:f'][0]['value']
        self.assertTrue(qualified['resolution'].startswith('UNKNOWN'))
        self.assertEqual(qualified['result_type'], {'unknown': True})
        call = translate('def f(xs):\n return sorted(*xs, reverse=True)')['bir']['fn:f'][0]['value']
        self.assertEqual(call['args'][0]['python'], 'starred')
        self.assertEqual(call['keywords'][0], {'name': 'reverse', 'value': {'const': True}})

    def test_shadowed_and_foreign_calls_remain_unresolved(self):
        for source in [
            'def f(len, x): return len(x)',
            'len = custom\ndef f(x): return len(x)',
            'from foreign import chain\ndef f(x): return chain.from_iterable(x)',
            'def f(x):\n global len\n len = x\n return len(x)',
            'def f(x): return x.run()',
        ]:
            with self.subTest(source=source):
                self.assertTrue(any('callable' in x.get('unsupported', '') for x in walk(translate(source)['bir'])))

    def test_assign_compare_try_and_subscription_keep_structure(self):
        bundle = translate('def f(xs):\n a, b = xs[:2]\n try:\n  return a if a is not None else b\n except ValueError as exc:\n  raise TypeError("bad") from exc\n finally:\n  xs[0] = 1')
        operations = {x.get('python') for x in walk(bundle['bir'])}
        self.assertTrue({'assign', 'unpack', 'subscription', 'slice', 'try', 'compare', 'conditional', 'raise'} <= operations)
        projected = kernel_projection(bundle)
        report = validate(projected)
        self.assertFalse(any(c['status'] == 'FAIL' for c in report['checks']))
        self.assertEqual(report['gates']['enter_behavior'], 'UNKNOWN')
        with self.assertRaises(ValueError):
            lower(projected)

    def test_nested_function_has_explicit_closure_reason(self):
        bundle = translate('def f(x=False):\n def inner(): return x\n return inner()')
        row = bundle['bir']['fn:f'][0]
        self.assertEqual(row['op'], 'unsupported')
        self.assertIn('closure', row['reason'])
        self.assertIn('def inner', row['source'])

    def test_types_are_evidence_based_not_default_constraints(self):
        bundle = translate('def f(x=False):\n y = 2 + 3\n return y\ndef g(): return [1, 2]\ndef h(x): return x == x')
        functions = bundle['bcs']['functions']
        self.assertEqual(functions['fn:f']['returns'], {'builtin': 'int'})
        self.assertEqual(functions['fn:f']['symbols']['fn:f/sym:x']['type'], {'unknown': True})
        self.assertEqual(functions['fn:g']['returns'], {'list': {'builtin': 'int'}})
        self.assertEqual(functions['fn:h']['returns'], {'unknown': True})
        loop = translate('def f(xs):\n for y in xs: z = 1\n return z')
        self.assertEqual(loop['bcs']['functions']['fn:f']['returns'], {'unknown': True})

    def test_projection_and_coverage_are_explicitly_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            result = reverse('def f(x=False):\n "doc"\n return len([x])', store, context='slice')
            self.assertEqual(result['context'], 'slice')
            self.assertEqual(result['coverage']['explicit'], 0)
            self.assertGreater(result['syntax_coverage']['explicit'], 0)
            self.assertIn('AST mapping only', result['syntax_coverage']['scope'])
            self.assertNotEqual(result['bundle_ref'], result['validation']['projection_ref'])
            bundle = store.read(result['bundle_ref'])
            self.assertEqual(bundle['version'], 'reverse-ast-1')
            self.assertEqual(validate(bundle)['gates']['workspace_commit'], 'FAIL')
            self.assertEqual(result['validation']['gates']['enter_behavior'], 'UNKNOWN')
            self.assertNotIn('PASS', json.dumps({k: result[k] for k in ('mode', 'semantic', 'syntax_coverage')}))

    def test_methods_need_an_exact_receiver_and_mutation_widens_elements(self):
        bundle = translate('def f(xs):\n result = []\n result.append(xs)\n return result\ndef g(xs): return ",".join(xs)\ndef h(xs): return xs.join(xs)')
        calls = [x for x in walk(bundle['bir']) if x.get('python') == 'method_call']
        self.assertEqual({x['method'] for x in calls}, {'append', 'join'})
        self.assertTrue(any('callable' in x.get('unsupported', '') for x in walk(bundle['bir']['fn:h'])))
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'], {'list': {'unknown': True}})
        bundle = translate('def f():\n xs = [1]\n xs.append("x")\n return xs')
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'], {'list': {'unknown': True}})
        before_assignment = translate('def f(xs):\n xs.append(1)\n xs = []\n return xs')
        self.assertTrue(any('callable' in x.get('unsupported', '') for x in walk(before_assignment['bir'])))

    def test_default_expressions_are_not_executed(self):
        bundle = translate('def f(x=__import__("os").system("false")): return x')
        self.assertTrue(bundle['bcs']['functions']['fn:f']['signature'][0]['default']['unknown'])
