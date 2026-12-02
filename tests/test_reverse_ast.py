"""Round-one regression scenarios, strengthened for canonical delivery.

The previous projection test explicitly expected the diagnosed bug (invalid
output plus validation of another bundle). Its assertions now require the
round-two input identity invariant. No frozen kernel test is changed.
"""
import tempfile
import unittest

from behavior_proto import lower, validate
from behavior_proto.reverse_ast import elaborate_reverse, kernel_projection
from behavior_proto.shape import shape
from data_factory.common.storage import Store
from data_factory.reverse_translate import analyze_slices, reverse


def translate(source):
    return elaborate_reverse(source, 'example.py')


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
        bundle, _, diagnostic = translate(source)
        signature = diagnostic['signatures']['fn:f']
        self.assertEqual([p['mode'] for p in signature], ['posonly', 'positional', 'kwonly', 'vararg', 'kwarg'])
        self.assertIs(signature[1]['default']['literal'], False)
        self.assertIsNone(signature[2]['default']['literal'])
        self.assertEqual(signature[0]['default']['state'], 'UNKNOWN')
        self.assertIn('definition-time', signature[0]['default']['evaluation'])
        self.assertIn('signature', bundle['bcs']['functions']['fn:f'])
        self.assertFalse(any('signature-obligation' in row['id'] for row in bundle['bir']['fn:f']))
        self.assertEqual(bundle['bcs']['functions']['fn:f']['signature']['definition']['environment'],'UNKNOWN')
        shape(bundle)
        plan = analyze_slices(source)
        self.assertEqual(plan['status'], 'sliced')
        self.assertIn('DEFAULT', plan['slices'][0]['dependency_symbols'])
        self.assertEqual(plan['slices'][0]['dependencies'][0]['kind'], 'assignment')

    def test_sentinel_identity_is_not_fabricated(self):
        bundle, _, diagnostic = translate('def f(default=_marker):\n if default is _marker: return 1\n return default')
        default = diagnostic['signatures']['fn:f'][0]['default']
        self.assertEqual(default['state'], 'UNKNOWN')
        self.assertEqual(default['source'], '_marker')
        self.assertEqual(default['identity'], 'UNKNOWN')
        self.assertTrue(any('identity' in x.get('unsupported', '') for x in walk(bundle['bir'])))

    def test_registry_aliases_keywords_and_missing_import(self):
        bundle, _, diagnostic = translate('from itertools import chain as c\ndef f(xs):\n return c.from_iterable(xs)')
        call = diagnostic['calls'][0]
        self.assertEqual(call['target'], 'itertools.chain.from_iterable')
        self.assertFalse(call['semantically_modeled'])
        self.assertEqual(call['state'], 'CALL_PARTIALLY_MODELED')
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'], {'iterator':{'element':{'unknown':True}}})
        for source in ['def f(xs): return chain.from_iterable(xs)', 'def f(xs): return itertools.chain.from_iterable(xs)']:
            missing, _, diagnostic = translate(source)
            self.assertIsNone(diagnostic['calls'][0]['target'])
            self.assertEqual(missing['bcs']['functions']['fn:f']['returns'], {'unknown': True})
        _, _, diagnostic = translate('def f(xs): return sorted(*xs, reverse=True)')
        self.assertFalse(diagnostic['calls'][0]['semantically_modeled'])
        self.assertEqual(diagnostic['calls'][0]['keywords'][0], {'name': 'reverse', 'value': 'True'})
        self.assertEqual(diagnostic['calls'][0]['argument_binding'], 'UNKNOWN')
        self.assertIn('sorted(*xs, reverse=True)', diagnostic['source'])

    def test_shadowed_and_foreign_calls_remain_unresolved(self):
        for source in ['def f(len, x): return len(x)', 'len = custom\ndef f(x): return len(x)',
                       'from foreign import chain\ndef f(x): return chain.from_iterable(x)',
                       'def f(x):\n global len\n len = x\n return len(x)', 'def f(x): return x.run()']:
            with self.subTest(source=source):
                bundle, _, diagnostic = translate(source)
                self.assertFalse(any(x['semantically_modeled'] for x in diagnostic['calls']))
                self.assertTrue(any('unsupported' in x for x in walk(bundle['bir'])))

    def test_assign_compare_try_and_subscription_keep_structure(self):
        source = 'def f(xs):\n a, b = xs[:2]\n try:\n  return a if a is not None else b\n except ValueError as exc:\n  raise TypeError("bad") from exc\n finally:\n  xs[0] = 1'
        bundle, _, diagnostic = translate(source)
        shape(bundle)
        self.assertEqual(diagnostic['source'], source)
        self.assertTrue(diagnostic['unknowns'])
        self.assertTrue(any(x.get('op') == 'try_catch' for x in walk(bundle['bir'])))
        self.assertTrue(any(x.get('op') == 'raise' and 'cause' in x for x in walk(bundle['bir'])))
        report = validate(bundle)
        self.assertFalse(any(c['status'] == 'FAIL' for c in report['checks']))
        self.assertEqual(report['gates']['enter_behavior'], 'UNKNOWN')
        self.assertEqual(kernel_projection(bundle), bundle)
        with self.assertRaises(ValueError):
            lower(bundle)

    def test_nested_function_has_explicit_closure_reason(self):
        bundle, _, diagnostic = translate('def f(x=False):\n def inner(): return x\n return inner()')
        self.assertTrue(any(row['op']=='define_function' for row in bundle['bir']['fn:f']))
        self.assertTrue(any('closure' in f for f in bundle['bcs']['functions'].values()))
        self.assertEqual(validate(bundle)['gates']['enter_behavior'],'UNKNOWN')

    def test_types_are_evidence_based_not_default_constraints(self):
        bundle, _, _ = translate('def f(x=False):\n y = 2 + 3\n return y\ndef g(): return [1, 2]\ndef h(x): return x == x')
        functions = bundle['bcs']['functions']
        self.assertEqual(functions['fn:f']['returns'], {'builtin': 'int'})
        self.assertEqual(functions['fn:f']['symbols']['fn:f/sym:x']['type'], {'unknown': True})
        self.assertEqual(functions['fn:g']['returns'], {'list': {'builtin': 'int'}})
        self.assertEqual(functions['fn:h']['returns'], {'unknown': True})
        loop, _, _ = translate('def f(xs):\n for y in xs: z = 1\n return z')
        self.assertEqual(loop['bcs']['functions']['fn:f']['returns'], {'unknown': True})

    def test_projection_and_coverage_are_explicitly_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            result = reverse('def f(x=False):\n "doc"\n return len([x])', store, context='slice')
            self.assertEqual(result['context'], 'slice')
            self.assertEqual(result['coverage']['explicit'], 0)
            self.assertGreater(result['syntax_coverage']['explicit'], 0)
            self.assertIn('AST mapping only', result['syntax_coverage']['scope'])
            self.assertEqual(result['bundle_ref'], result['validation']['input_ref'])
            self.assertNotIn('projection_ref', result['validation'])
            bundle = store.read(result['bundle_ref'])
            self.assertEqual(bundle['version'], 'prototype-0.2')
            self.assertEqual(validate(bundle)['gates']['workspace_commit'], 'PASS')
            self.assertEqual(result['validation']['gates']['enter_behavior'], 'UNKNOWN')

    def test_methods_need_an_exact_receiver_and_mutation_widens_elements(self):
        bundle, _, diagnostic = translate('def f():\n xs = [1]\n xs.append("x")\n return xs')
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'], {'list': {'unknown': True}})
        _, _, diagnostic = translate('def f(xs):\n xs.strip()\n xs = ""\n return xs')
        call = next(x for x in diagnostic['calls'] if x['spelling'] == 'xs.strip')
        self.assertFalse(call['semantically_modeled'])

    def test_default_expressions_are_not_executed(self):
        bundle, _, diagnostic = translate('def f(x=__import__("os").system("false")): return x')
        self.assertEqual(diagnostic['signatures']['fn:f'][0]['default']['state'], 'UNKNOWN')
        shape(bundle)
