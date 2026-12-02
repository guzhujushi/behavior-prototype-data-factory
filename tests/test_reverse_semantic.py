"""Semantic elaboration, source-site measurements, type flow and spec gaps."""
import ast
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from behavior_proto import normalize, validate
from behavior_proto.inventory import coverage
from behavior_proto.reverse_ast import elaborate_reverse, kernel_projection
from behavior_proto.reverse_profile import PythonReverseProfile, ReturnInference
from behavior_proto.shape import ShapeError, shape
from behavior_proto.validator import digest as kernel_digest
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse

ROOT = Path(__file__).resolve().parents[1]


def elaborate(source):
    return elaborate_reverse(source, 'fixture.py')


def rows(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from rows(child)
    elif isinstance(value, list):
        for child in value:
            yield from rows(child)


class SemanticElaborationTests(unittest.TestCase):
    def test_delivered_bundle_is_exact_validator_input(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            result = reverse('def f(): return bool(2)', store)
            bundle = store.read(result['bundle_ref'])
            report = store.read(result['validation']['report_ref'])
            self.assertEqual(result['validation']['input_ref'], result['bundle_ref'])
            self.assertEqual(report['versions']['bundle'], kernel_digest(bundle))
            self.assertEqual(report['normalized'], normalize(bundle).semantic)
            self.assertNotIn('projection_ref', result['validation'])
            self.assertGreater(result['coverage']['explicit'], 0)

    def test_real_profile_defaults_and_provenance(self):
        bundle, _, diagnostic = elaborate('def f(): return 1')
        normalized = normalize(bundle)
        provenance = normalized.provenance['functions']['fn:f']
        self.assertEqual(provenance['evaluation']['kind'], 'profile_default')
        self.assertEqual(provenance['scope_model']['kind'], 'profile_rule')
        self.assertEqual(normalized.semantic['functions']['fn:f']['properties']['pure'], 'UNKNOWN')
        self.assertEqual(diagnostic['provenance'], normalized.provenance)

    def test_normalization_determinism_idempotence_and_input_immutability(self):
        source = 'def f():\n x=y=[]\n return bool(x)'
        left, units, diagnostic = elaborate(source)
        snapshot = deepcopy(left)
        right, other_units, other_diagnostic = elaborate(source)
        self.assertEqual((left, units, diagnostic), (right, other_units, other_diagnostic))
        once = normalize(left)
        self.assertEqual(normalize(once), once)
        self.assertEqual(left, snapshot)
        self.assertEqual(kernel_projection(left), left)
        with self.assertRaises(ShapeError):
            kernel_projection(dict(left, version='reverse-ast-1'))

    def test_docstring_is_metadata_and_denominator_is_frozen(self):
        bundle, units, diagnostic = elaborate('def f():\n "retained doc"\n return 1')
        self.assertEqual(bundle['bcs']['functions']['fn:f']['properties']['description'], 'retained doc')
        self.assertFalse(any(row.get('op') == 'unsupported' for row in bundle['bir']['fn:f']))
        self.assertEqual(len(units), 4)
        self.assertEqual(coverage(units, validate(bundle))['counts']['E'], 4)
        self.assertTrue(any('DOCSTRING' in x['rule'] for x in diagnostic['elaboration_trace']))

    def test_generated_source_maps_cover_all_canonical_identities(self):
        bundle, _, diagnostic = elaborate('def f():\n a=1\n b=2\n a,b=(b,a)\n return a')
        ids = {row['id'] for row in rows(bundle['bir']) if 'id' in row}
        ids |= set(bundle['bcs']['functions']['fn:f']['symbols']) | {'fn:f'}
        self.assertEqual(set(bundle['source_map']), ids)
        self.assertTrue(any('evaluation precedes' in x['rule'] for x in diagnostic['elaboration_trace']))

    def test_actual_contract_call_is_distinct_from_known_name(self):
        bundle, _, diagnostic = elaborate('def f(): return abs(-2)')
        call = diagnostic['calls'][0]
        self.assertEqual(call['primitive'], 'int.absolute')
        self.assertTrue(call['semantically_modeled'])
        self.assertEqual(bundle['bir']['fn:f'][0]['value']['expr'], 'call')
        self.assertTrue(any(row['rule_id'] == 'PRIMITIVE.LINK' for row in validate(bundle)['checks']))
        _, _, diagnostic = elaborate('def f(x): return abs(x)')
        self.assertFalse(diagnostic['calls'][0]['semantically_modeled'])
        self.assertNotIn('primitive', diagnostic['calls'][0])
        for constructor in ('str', 'repr'):
            _, _, inferred = elaborate('def f(x): return len(' + constructor + '(x))')
            self.assertFalse(any(c['semantically_modeled'] for c in inferred['calls']))
            self.assertFalse(next(c for c in inferred['calls'] if c['spelling'] == constructor)['return_fact']['exact_normal_return_type'])

    def test_all_import_aliases_resolve_actual_stdlib_target(self):
        for prefix, call in [('import itertools', 'itertools.chain.from_iterable'), ('import itertools as it', 'it.chain.from_iterable'),
                             ('from itertools import chain', 'chain.from_iterable'), ('from itertools import chain as ch', 'ch.from_iterable')]:
            with self.subTest(prefix=prefix):
                bundle, _, diagnostic = elaborate(prefix + '\ndef f(xs): return ' + call + '(xs)')
                self.assertEqual(diagnostic['calls'][0]['target'], 'itertools.chain.from_iterable')
                self.assertFalse(diagnostic['calls'][0]['semantically_modeled'])
                self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'], {'iterator':{'element':{'unknown':True}}})

    def test_iterator_facts_use_actual_factory_identity_not_module_prefix(self):
        for expression in ['itertools.tee(xs)', 'itertools.chain.__init__(xs)']:
            b, _, d = elaborate('import itertools\ndef f(xs): return ' + expression)
            self.assertEqual(b['bcs']['functions']['fn:f']['returns'], {'unknown': True})
        b, _, d = elaborate('from itertools import chain as c\ndef f(xs): return c.from_iterable(xs)')
        self.assertEqual(b['bcs']['functions']['fn:f']['returns'], {'iterator':{'element':{'unknown':True}}})

    def test_same_suffix_foreign_api_and_unrelated_local_shadow(self):
        _, _, d = elaborate('from itertools import chain as ch\ndef other():\n ch = 1\n return ch\ndef f(xs): return ch.from_iterable(xs)')
        self.assertEqual(d['calls'][0]['target'], 'itertools.chain.from_iterable')
        for source in ['def f(ch,xs): return ch.from_iterable(xs)', 'from foreign import chain\ndef f(xs): return chain.from_iterable(xs)',
                       'from itertools import chain\nchain = other\ndef f(xs): return chain.from_iterable(xs)', 'def f(x): return unknown_api(x)']:
            with self.subTest(source=source):
                _, _, d = elaborate(source)
                self.assertIsNone(d['calls'][0]['target'])

    def test_enclosing_unknown_region_never_counts_disappearing_call_as_fixed(self):
        bundle, _, d = elaborate('def f(exc):\n try: return bool(1)\n except exc: return False')
        self.assertFalse(d['calls'][0]['emitted'])
        self.assertFalse(d['calls'][0]['semantically_modeled'])
        self.assertTrue(any(row.get('op') == 'unsupported' for row in bundle['bir']['fn:f']))
        known, _, _ = elaborate('def f():\n try: return bool(1)\n finally: pass')
        self.assertEqual(validate(known, semantic_kernel=True)['gates']['enter_behavior'], 'PASS')

    def test_constant_container_and_local_flow_return_types(self):
        for source, expected in [('def f(): return 3', {'builtin': 'int'}), ('def f(): return [1,2]', {'list': {'builtin': 'int'}}),
                                 ('def f():\n x="a"\n return x', {'builtin': 'str'}),
                                 ('def f():\n x=1\n y="s"\n x,y=(y,x)\n return x', {'builtin': 'str'})]:
            with self.subTest(source=source):
                b, _, d = elaborate(source)
                self.assertEqual(b['bcs']['functions']['fn:f']['returns'], expected)

    def test_multibranch_return_union_optional_and_unknown(self):
        cases = [('def f(flag):\n if flag: return 1\n return "x"', {'unknown': True}),
                 ('def f(flag):\n if flag: return 1', {'optional': {'builtin': 'int'}}),
                 ('def f(flag,x):\n if flag: return x\n return 1', {'unknown': True}),
                 ('def f(flag):\n if flag: return 1\n return 2', {'builtin': 'int'})]
        for source, expected in cases:
            with self.subTest(source=source):
                b, _, d = elaborate(source)
                self.assertEqual(b['bcs']['functions']['fn:f']['returns'], expected)
                self.assertGreaterEqual(len(d['returns']['fn:f']['normal_return_candidates']), 2)

    def test_implicit_none_raise_only_and_unreachable(self):
        b, _, d = elaborate('def f(): pass\ndef g(): raise ValueError()\ndef h():\n return 1\n return "unreachable"')
        self.assertEqual(b['bcs']['functions']['fn:f']['returns'], {'builtin': 'none'})
        self.assertTrue(d['returns']['fn:g']['no_normal_return'])
        self.assertEqual(b['bcs']['functions']['fn:g']['returns'], {'unknown': True})
        self.assertEqual(b['bcs']['functions']['fn:h']['returns'], {'builtin': 'int'})
        self.assertTrue(any(c['rule_id'] == 'FLOW.UNREACHABLE' for c in validate(b)['checks']))

    def test_generator_invocation_and_final_return_are_not_confused(self):
        b, _, d = elaborate('def f():\n yield 1\n return "finished"')
        info = d['returns']['fn:f']
        self.assertEqual(info['type']['named']['id'], 'python.Generator')
        self.assertEqual(info['capability_type'], {'generator':{'yield':{'builtin':'int'},'send':{'unknown':True},'return':{'builtin':'str'}}})
        self.assertEqual(b['bcs']['functions']['fn:f']['kind'], 'generator')
        self.assertEqual(b['bcs']['functions']['fn:f']['returns'], {'builtin': 'str'})
        self.assertEqual(info['yielded_candidates'][0]['type'], {'builtin': 'int'})
        self.assertTrue(any(c['rule_id'] == 'PY.KIND' and c['status'] == 'UNKNOWN' for c in validate(b)['checks']))

    def test_iterator_and_generator_path_merge_uses_normal_python_protocol(self):
        b, _, d = elaborate('def f(flag,xs):\n if flag:\n  def local(): yield 1\n  return local()\n return iter(xs)')
        self.assertEqual(b['bcs']['functions']['fn:f']['returns'], {'iterator':{'element':{'unknown':True}}})
        self.assertTrue(any(row.get('op') == 'define_function' for row in rows(b['bir'])))
        self.assertNotEqual(validate(b,semantic_kernel=True)['gates']['enter_behavior'],'PASS')

    def test_defaults_never_narrow_parameters_and_keep_omission_shared_identity(self):
        for expression in ['1','None','False','_marker','[]']:
            with self.subTest(expression=expression):
                b, _, d = elaborate('def f(x=' + expression + '): return x')
                self.assertEqual(b['bcs']['functions']['fn:f']['returns'], {'unknown': True})
                default = d['signatures']['fn:f'][0]['default']
                self.assertTrue(default['shared_across_calls'])
                self.assertEqual(default['mutable_literal_default'], expression == '[]')
                self.assertEqual(default['state'], 'UNKNOWN' if expression=='_marker' else 'LITERAL_DESCRIPTOR')
                self.assertIn('signature',b['bcs']['functions']['fn:f'])
                self.assertNotEqual(validate(b,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        _, _, diagnostic = elaborate('def f(bool, x=bool(1)): return x')
        self.assertEqual(diagnostic['calls'][0]['evaluation_scope'], 'module definition-time')
        self.assertIsNone(diagnostic['calls'][0]['binding_ref'])
        self.assertEqual(diagnostic['calls'][0]['candidate_target'], 'builtins.bool')
        self.assertFalse(diagnostic['calls'][0]['semantically_modeled'])
        b, _, d = elaborate('def f(*, strict=False): return strict')
        self.assertEqual(d['signatures']['fn:f'][0]['mode'], 'kwonly')

    def test_profile_cannot_erase_unknown_control_or_dynamic_protocols(self):
        for body, reason in [('try:\n  return 1\n finally:\n  pass','exception'), ('return xs[0]','get_item'),
                             ('return xs is None','identity'), ('raise ValueError()','raise')]:
            source = 'def f(xs):\n ' + body
            b, _, d = elaborate(source)
            self.assertTrue(any(reason in x.get('reason', '') or reason in x.get('unsupported','') or (reason == 'exception' and x.get('op') == 'try_catch') or (reason == 'get_item' and x.get('expr') == 'get_item') or (reason == 'raise' and x.get('op') == 'raise') for x in rows(b['bir'])))
            self.assertEqual(d['source'], source)

    def test_coverage_spec_block_is_reproduced_without_changing_formula(self):
        b, units, _ = elaborate('def f(x: int) -> int: return x')
        unknown = validate(b)
        trusted = validate(b, assume_annotations=True)
        self.assertEqual(coverage(units, unknown)['mapped'], 0)
        self.assertEqual(coverage(units, trusted)['mapped'], 1)
        self.assertEqual(coverage(units, unknown)['total'], coverage(units, trusted)['total'])
        self.assertTrue(any(c['rule_id'] == 'TYPE.INPUT' and c['status']=='UNKNOWN' for c in unknown['checks']))

    def test_cli_resume_is_versioned_by_actual_semantic_code(self):
        import io
        from contextlib import redirect_stdout
        from data_factory.cli import _run
        from data_factory.reverse_translate import semantic_revision
        self.assertEqual(semantic_revision(), semantic_revision())
        with patch('behavior_proto.profile.environment', return_value={'optimize': 'different'}):
            alternate = semantic_revision()
        self.assertNotEqual(semantic_revision(), alternate)
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'source.py'
            source.write_text('def f(): return bool(1)')
            argv = ['reverse', '--input', str(source), '--root', directory, '--config', str(ROOT / 'configs/data_factory.json')]
            def invoke(revision):
                output = io.StringIO()
                with patch.object(sys, 'argv', argv), patch('data_factory.reverse_translate.semantic_revision', return_value=revision), redirect_stdout(output):
                    _run('reverse')
                return json.loads(output.getvalue())
            first = invoke('first-code')
            replay = invoke('first-code')
            changed = invoke('new-code')
            self.assertTrue(replay['replay'])
            self.assertNotIn('replay', changed)
            self.assertNotEqual(first['job_signature'], changed['job_signature'])
            self.assertEqual(first['output']['bundle_ref'], changed['output']['bundle_ref'])

    def test_versioned_canonical_source_replay_preserves_guarded_patch_checks(self):
        from data_factory.adapters.validator import ValidatorAdapter
        from data_factory.common.schema import digest
        with TemporaryDirectory() as directory:
            store = Store(directory)
            result = reverse('def f(): return bool(1)', store)
            base = store.read(result['bundle_ref'])
            span = base['source_map']['fn:f']
            proposal = {'base_revision': digest(base), 'target_ids': ['fn:f'],
                        'bir_patch': deepcopy(base['bir']), 'bcs_patch': deepcopy(base['bcs']['functions']),
                        'source_mapping': [{'repo':'local-fixture','commit':'fixture-1','path':span['file'],
                                            'sha256':result['source_ref'],'line':span['line'],'end_line':span['end_line']}],
                        'primitive_candidates':[], 'unknowns':[], 'unsupported':[], 'rationale':'unchanged canonical replay'}
            candidate, checked = ValidatorAdapter(store).apply_patch(base, proposal, ['fn:f'])
            self.assertEqual(candidate, base)
            self.assertEqual(checked['gates']['enter_behavior'], 'PASS')
            stale = store.read(result['source_ref'])
            stale['translator_revision'] = 'stale-code'
            proposal['source_mapping'][0]['sha256'] = store.artifact(stale)
            with self.assertRaisesRegex(ValueError,'revision is stale'):
                ValidatorAdapter(store).apply_patch(base, proposal, ['fn:f'])
            # Default binding cannot be made acceptable just by deleting its
            # unsupported operation, even in an independently trusted int fixture.
            default_result = reverse('def f(x: int=1) -> int: return x', store)
            default_base = store.read(default_result['bundle_ref'])
            default_span = default_base['source_map']['fn:f']
            default_patch = deepcopy(proposal)
            default_patch.update(base_revision=digest(default_base),
                bir_patch={'fn:f':[row for row in default_base['bir']['fn:f'] if row['op'] != 'unsupported']},
                bcs_patch=deepcopy(default_base['bcs']['functions']))
            default_patch['source_mapping'][0].update(sha256=default_result['source_ref'], line=default_span['line'], end_line=default_span['end_line'])
            _, default_checked = ValidatorAdapter(store,exact_fixture_domain=True).apply_patch(default_base,default_patch,['fn:f'])
            self.assertNotEqual(default_checked['gates']['enter_behavior'],'PASS')
            cleaned = deepcopy(default_base)
            cleaned['bir'] = deepcopy(default_patch['bir_patch'])
            self.assertNotIn('fn:f/signature-obligation',cleaned['source_map'])
            self.assertEqual(validate(cleaned, assume_annotations=True)['gates']['enter_behavior'], 'UNKNOWN')
            del default_patch['bcs_patch']['fn:f']['signature']
            with self.assertRaisesRegex(ValueError,'protected interface'):
                ValidatorAdapter(store,exact_fixture_domain=True).apply_patch(default_base,default_patch,['fn:f'])
            tampered = store.read(result['source_ref'])
            tampered['source'] = 'def f(): return bool(0)'
            proposal['source_mapping'][0]['sha256'] = store.artifact(tampered)
            with self.assertRaisesRegex(ValueError,'does not match'):
                ValidatorAdapter(store).apply_patch(base, proposal, ['fn:f'])

    def test_independent_behavior_worker_and_real_corpus_functions(self):
        completed = subprocess.run([sys.executable, '-m', 'tests.reverse_semantic_worker'], cwd=ROOT, text=True, capture_output=True, timeout=20)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertGreater(result['independent_fixture_comparisons'], 25)
        self.assertGreater(result['existing_lower_comparisons'], 0)
        self.assertEqual(len(result['real_corpus_functions']), 2)


class FixedPopulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'reports/data_factory/reverse-semantic/scan.py'
        spec = importlib.util.spec_from_file_location('reverse_semantic_scan', path)
        cls.scan = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.scan)

    def test_nested_repeated_calls_have_stable_distinct_structural_positions(self):
        node = ast.parse('def f(x): return bool(bool(x)), bool(x)').body[0]
        sites = list(self.scan.calls_in(node))
        self.assertEqual(len(sites), 3)
        self.assertEqual(len({x['ast_path'] for x in sites}), 3)
        self.assertEqual(sites, list(self.scan.calls_in(node)))

    def test_denominator_and_missing_call_status_are_not_reinterpreted(self):
        row = {'coverage': {'counts': {'E':0,'P':0,'A':0,'H':0,'U0':2},'total':2,'mapped':0},
               'slice_passed': True, 'canonical': True, 'no_unsupported': True,
               'returns': {'fn:f': {'unknown':True}}, 'calls': [{'state':'CALL_RESOLVED','target':'builtins.iter','semantically_modeled':False}]}
        result = self.scan.summarize([row])
        self.assertEqual(result['total_source_calls'], 1)
        self.assertEqual(result['unmodelable_calls'], 1)
        self.assertEqual(result['fully_covered_functions'], 0)
        self.assertEqual(result['raw_no_unsupported_functions'], 1)
        self.assertEqual(result['coverage_total'], 2)

    def test_population_manifest_is_the_locked_361_sources(self):
        data = json.loads((ROOT / 'reports/data_factory/reverse-semantic/manifest.json').read_text())
        self.assertEqual(len(data['functions']),361)
        self.assertEqual(len({r['id'] for r in data['functions']}),361)
        self.assertEqual(sum(len(r['calls']) for r in data['functions']),2223)
        self.assertEqual(len({c['id'] for r in data['functions'] for c in r['calls']}),2223)
