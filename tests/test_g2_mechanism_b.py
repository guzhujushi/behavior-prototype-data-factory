"""Scoped definition environments: binding safety and real-source supply chain.

All approvals below are test-only. Source modules are parsed, never imported.
"""
import ast
from copy import deepcopy
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from behavior_proto.definition_environment import analyze, prepare
from behavior_proto.input_domain import digest
from behavior_proto.profile import environment
from behavior_proto.reverse_ast import elaborate_reverse
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse

ROOT = Path(__file__).resolve().parents[1]
PENDING = ROOT / 'reports/data_factory/flatten-chain-prelude-pending.json'
PILOTS = ROOT / 'reports/data_factory/semantic-kernel-v03/pilots.py'
PYTHON = [sys.executable, *(['-O'] if sys.flags.optimize else []), '-B']


def pilot_helpers():
    spec = importlib.util.spec_from_file_location('g2_pilots', PILOTS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def approved(document):
    document = deepcopy(document)
    document['review'] = {'state': 'approved', 'reviewer': 'TEST', 'evidence_ref': 'test-only'}
    return document, [digest(document)]


def real_fixture():
    document = json.loads(PENDING.read_text())
    # Each test-only approval describes the actual interpreter, including -O.
    # Keep the locked source; never reuse an optimize=0 approval under optimize=1.
    document['environment'] = environment()
    document['scope'] = {'more_itertools.recipes': [[19, 36], [301, 310]]}
    document, approvals = approved(document)
    source = (PILOTS.parent / 'inputs/flatten.py').read_text()
    return source, document, approvals


def fixture(extra='', *, dependency=None, scoped_extra=False, import_source='from itertools import chain as link'):
    source = 'def relay(items):\n    return link.from_iterable(items)'
    full = import_source + '\n' + source + '\n' + extra
    document = prepare(full, package='owned-test', version='1', module='pkg.mod', slice_source=source,
                       dependencies={'pkg.__init__': dependency} if dependency is not None else None)
    statements = document['modules']['pkg.mod']['statements']
    document['scope'] = {'pkg.mod': statements if scoped_extra else statements[:2]}
    if dependency is not None:
        document['constraints']['package_initialization'] = 'source-modules'
    document, approvals = approved(document)
    return source, document, approvals


def summary(report):
    return {'checks': report['checks'], 'gates': report['gates']}


class ScopedEnvironment(unittest.TestCase):
    def test_scope_skips_unknown_statements_and_empty_dependency_scope(self):
        source, doc, approvals = fixture('try:\n    missing()\nexcept Exception:\n    pass',
                                         dependency='from .other import *\nsetup()')
        with patch('os.system', side_effect=AssertionError('source must never run')):
            analysis, evidence = analyze(doc, approvals, source=source)
        self.assertEqual(evidence['status'], 'PASS')
        self.assertEqual(analysis.unknowns, [])
        self.assertFalse(analysis.unsafe_initialization)
        self.assertEqual(analysis.modules['pkg.__init__'], {})
        self.assertIs(analysis.global_reference('link'), itertools.chain)
        self.assertIsNotNone(analysis.definition('relay'))

    def test_outside_builtin_attribute_write_does_not_generate_unknown(self):
        source, doc, _ = fixture('import builtins as b\ndef other():\n    b.abs = None')
        # Include the builtins import, leave its attribute write outside scope.
        doc['scope']['pkg.mod'].append(doc['modules']['pkg.mod']['statements'][2])
        doc, approvals = approved(doc)
        analysis, evidence = analyze(doc, approvals, source=source)
        self.assertEqual(evidence['status'], 'PASS')
        self.assertFalse(analysis.unsafe_initialization)
        self.assertIs(analysis.global_reference('link'), itertools.chain)

    def test_bad_scope_spans_are_unknown_and_identify_module_and_span(self):
        source, doc, _ = fixture()
        for module, span in [('pkg.mod', [1, 2]), ('absent', [1, 1]), ('pkg.mod', [True, 1])]:
            with self.subTest(module=module, span=span):
                bad = deepcopy(doc); bad['scope'] = {module: [span]}
                bad, approvals = approved(bad)
                analysis, evidence = analyze(bad, approvals, source=source)
                self.assertIsNone(analysis)
                self.assertEqual(evidence['status'], 'UNKNOWN')
                self.assertIn('scope span does not match a documented statement', evidence['reason'])
                self.assertIn(module, evidence['reason'])
                self.assertIn(str(span), evidence['reason'])

    def test_all_binding_forms_outside_scope_fail_before_analysis(self):
        examples = [
            'link = None', 'del link', 'link += 1', 'link: int = 0',
            '(link := None)', '[link for link in ()]',
            '[x for x in () for link in ()]', '{link: 1 for link in ()}',
            'for link in ():\n    pass', 'with missing() as link:\n    pass',
            'try:\n    pass\nexcept Exception as link:\n    pass',
            'def link(): pass', 'async def link(): pass', 'class link: pass',
            'import os as link', 'import link.submodule', 'from os import path as link',
            'def other():\n    global link',
            'def outer():\n    link = None\n    def inner():\n        nonlocal link',
            'match value:\n    case link: pass',
            'match value:\n    case {"x": x, **link}: pass',
            'match value:\n    case [*link]: pass',
            'match value:\n    case object() as link: pass',
            'def relay(items): return items',
        ]
        for extra in examples:
            with self.subTest(extra=extra):
                source, doc, approvals = fixture(extra)
                with patch('behavior_proto.definition_environment.Analysis',
                           side_effect=AssertionError('B2 must fail before creating bindings')):
                    analysis, evidence = analyze(doc, approvals, source=source)
                self.assertIsNone(analysis)
                self.assertEqual(evidence['status'], 'UNKNOWN')
                self.assertIn('scope violation: pkg.mod:', evidence['reason'])
                self.assertIn('rebound outside scope', evidence['reason'])

    def test_binding_module_star_import_rejected_dependency_star_import_allowed(self):
        source, doc, approvals = fixture('from unknown import *')
        analysis, evidence = analyze(doc, approvals, source=source)
        self.assertIsNone(analysis)
        self.assertEqual(evidence['status'], 'UNKNOWN')
        self.assertIn('star import outside scope', evidence['reason'])
        source, doc, approvals = fixture(dependency='from .recipes import *')
        self.assertEqual(analyze(doc, approvals, source=source)[1]['status'], 'PASS')

    def test_scope_and_authorization_are_bound_by_digest(self):
        source, doc, approvals = fixture()
        self.assertIsNone(analyze(doc, [], source=source)[0])
        doc['scope']['pkg.mod'].pop()
        self.assertIsNone(analyze(doc, approvals, source=source)[0])
        doc['review']['state'] = 'pending'
        self.assertIsNone(analyze(doc, [digest(doc)], source=source)[0])

    def test_no_scope_keeps_full_module_unknowns(self):
        source, doc, _ = fixture('setup()')
        doc.pop('scope'); doc, approvals = approved(doc)
        analysis, evidence = analyze(doc, approvals, source=source)
        self.assertEqual(evidence['status'], 'UNKNOWN')
        self.assertTrue(analysis.unsafe_initialization)
        self.assertIsNone(analysis.global_reference('link'))

    def test_missing_trusted_attribute_is_unknown(self):
        source, doc, approvals = fixture(import_source='from itertools import nonexistent_g2_attribute as link')
        analysis, evidence = analyze(doc, approvals, source=source)
        self.assertEqual(evidence['status'], 'UNKNOWN')
        self.assertIn('import dependency missing', evidence['unknowns'][0]['reason'])
        self.assertIsNone(analysis.global_reference('link'))

    def test_scoped_unknown_effects_still_clear_bindings(self):
        source, doc, approvals = fixture('try:\n    setup()\nexcept Exception:\n    pass', scoped_extra=True)
        analysis, evidence = analyze(doc, approvals, source=source)
        self.assertEqual(evidence['status'], 'UNKNOWN')
        self.assertTrue(analysis.unsafe_initialization)
        self.assertEqual(analysis.modules['pkg.mod'], {})
        self.assertIsNone(analysis.definition('relay'))
        _, _, translation = elaborate_reverse(source, semantic_kernel=True, definition_environment=doc, environment_approvals=approvals)
        self.assertFalse(any(r.get('pending_primitive') for r in translation['calls']))

    def test_s1_documented_import_ast_allowed_extra_statement_rejected(self):
        source, doc, approvals = fixture()
        imported = ast.unparse(ast.parse(doc['modules']['pkg.mod']['source']).body[0]) + '\n' + source
        self.assertEqual(analyze(doc, approvals, source=imported)[1]['status'], 'PASS')
        self.assertEqual(analyze(doc, approvals, source=source)[1]['status'], 'PASS')
        self.assertEqual(analyze(doc, approvals, source='import os\n' + source)[1],
                         {'status': 'FAIL', 'reason': 'slice source mismatch'})
        self.assertEqual(analyze(doc, approvals, source=source.replace('return link.from_iterable(items)', 'return items'))[1]['status'], 'FAIL')

    def test_generic_renamed_import_and_function_reach_pending_primitive(self):
        source, doc, approvals = fixture()
        _, _, translation = elaborate_reverse(source, semantic_kernel=True, definition_environment=doc, environment_approvals=approvals)
        call = next(r for r in translation['calls'] if r.get('pending_primitive'))
        self.assertEqual(call['pending_primitive'], 'itertools.chain.from_iterable')
        self.assertTrue(call['target'])
        self.assertEqual(call['argument_binding'], 'BOUND')


class RealPreludeAndCLI(unittest.TestCase):
    def test_real_prelude_live_chain_no_unknown_and_pending_document_unchanged(self):
        before = PENDING.read_bytes()
        source, doc, approvals = real_fixture()
        analysis, evidence = analyze(doc, approvals, source=source)
        self.assertEqual(evidence['status'], 'PASS')
        self.assertEqual(evidence['unknowns'], [])
        self.assertFalse(analysis.unsafe_initialization)
        self.assertIs(analysis.global_reference('chain'), itertools.chain)
        self.assertEqual(len(analysis.modules['more_itertools.recipes']), 17)
        self.assertEqual(analysis.modules['more_itertools.__init__'], {})
        self.assertEqual(PENDING.read_bytes(), before)
        self.assertEqual(json.loads(before)['review']['state'], 'approved')

    def test_real_four_way_reverse_and_cli_reports(self):
        isolated, doc, approvals = real_fixture()
        helpers = pilot_helpers()
        # Use the document's locked module source if the external checkout is absent.
        with TemporaryDirectory(prefix='g2-real-') as directory:
            base = Path(directory)
            module = base / 'recipes.py'
            module.write_text(doc['modules'][doc['module']]['source'])
            imported = helpers.dependency_imports(isolated, module) + isolated
            reports = {}
            for label, source, use, limit in [('isolated/plain', isolated, False, 6),
                                              ('isolated/prelude', isolated, True, 7),
                                              ('imports/plain', imported, False, 7),
                                              ('imports/prelude', imported, True, 7)]:
                with self.subTest(label=label):
                    store = Store(base / label)
                    kwargs = {'definition_environment': doc, 'environment_approvals': approvals} if use else {}
                    result = reverse(source, store, context='slice', **kwargs)
                    report = store.read(result['validation']['report_ref'])
                    reports[label] = report
                    self.assertFalse(any(c['status'] == 'FAIL' for c in report['checks']))
                    self.assertNotEqual(report['gates']['workspace_commit'], 'FAIL')
                    if use:
                        self.assertEqual(report['definition_environment']['status'], 'PASS')
                        _, _, translation = elaborate_reverse(source, semantic_kernel=True, definition_environment=doc, environment_approvals=approvals)
                        line = 10 if label.startswith('isolated') else 11
                        call = next(r for r in translation['calls'] if r['span'][0] == line)
                        self.assertEqual(call['pending_primitive'], 'itertools.chain.from_iterable')
                        self.assertTrue(call['target'])
                        self.assertEqual(call['argument_binding'], 'BOUND')
                        self.assertTrue(any(c['rule_id'] == 'PRIMITIVE.LOWER' for c in report['checks']))
                    self.assertLessEqual(sum(c['status'] != 'PASS' for c in report['checks']), limit)
                    expected_counts = {'isolated/plain': (8, 6, 0), 'isolated/prelude': (10, 7, 0),
                                       'imports/plain': (9, 7, 0), 'imports/prelude': (10, 7, 0)}
                    nonpass = [c for c in report['checks'] if c['status'] != 'PASS']
                    self.assertEqual((len(report['checks']), len(nonpass),
                                      sum(c['status'] == 'FAIL' for c in report['checks'])), expected_counts[label])
                    if label == 'isolated/prelude':
                        self.assertEqual({c['rule_id'] for c in nonpass},
                                         {'TYPE.INPUT', 'PY.DYNAMIC', 'TYPE.RETURN', 'EFFECT.BOUNDARY',
                                          'FUNCTION.LOCAL', 'EVIDENCE.INDEPENDENT', 'PRIMITIVE.LOWER'})
                        self.assertTrue(all(c['status'] == 'UNKNOWN' for c in nonpass))
                        pending = next(c for c in nonpass if c['rule_id'] == 'PRIMITIVE.LOWER')
                        self.assertIn('admission pending', pending['message'])
            src = base / 'dependency-source.py'; src.write_text(imported)
            env = base / 'environment.json'; env.write_text(json.dumps(doc))
            allow = base / 'approval.json'; allow.write_text(json.dumps({'approved_environment_digests': approvals}))
            cli_root = base / 'cli'
            argv = [*PYTHON, '-m', 'data_factory.reverse_translate', '--config', 'configs/data_factory.json',
                    '--input', str(src), '--root', str(cli_root), '--context', 'slice', '--resume', 'g2-b-cli',
                    '--definition-environment', str(env), '--environment-approval', str(allow)]
            run = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=True)
            record = json.loads(run.stdout)
            cli_report = Store(cli_root).read(record['output']['validation']['report_ref'])
            self.assertEqual(summary(cli_report), summary(reports['imports/prelude']))
            replay = json.loads(subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=True).stdout)
            self.assertTrue(replay['replay'])
            # An altered allowlist must not replay the previous authorized result.
            allow.write_text(json.dumps({'approved_environment_digests': []}))
            changed = json.loads(subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=True).stdout)
            self.assertNotEqual(changed['job_signature'], record['job_signature'])
            self.assertFalse(changed.get('replay', False))
            changed_report = Store(cli_root).read(changed['output']['validation']['report_ref'])
            self.assertEqual(changed_report['definition_environment']['status'], 'UNKNOWN')
            # A different document must also invalidate the CLI task signature.
            doc['review']['evidence_ref'] = 'different-test-only'
            env.write_text(json.dumps(doc))
            mutated = json.loads(subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=True).stdout)
            self.assertNotEqual(mutated['job_signature'], changed['job_signature'])

    def test_cli_rejects_unpaired_live_and_wrong_approval_shape(self):
        with TemporaryDirectory(prefix='g2-cli-invalid-') as directory:
            base = Path(directory)
            source = base / 'source.py'; source.write_text('def f(): return 1')
            doc = base / 'doc.json'; doc.write_text('{}')
            allow = base / 'allow.json'; allow.write_text('{}')
            common = [*PYTHON, '-m', 'data_factory.reverse_translate', '--input', str(source), '--root', str(base / 'store')]
            cases = [(['--definition-environment', str(doc)], 'both'),
                     (['--environment-approval', str(allow)], 'both'),
                     (['--definition-environment', str(doc), '--environment-approval', str(allow)], 'invalid environment approval'),
                     (['--definition-environment', str(doc), '--environment-approval', str(allow), '--live'], 'static reverse')]
            for arguments, message in cases:
                with self.subTest(arguments=arguments):
                    run = subprocess.run(common + arguments, cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 2)
                    self.assertIn(message, run.stderr)
            for value in [{'approved_environment_digests': 'bad'}, {'approved_environment_digests': [], 'extra': []}]:
                allow.write_text(json.dumps(value))
                run = subprocess.run(common + ['--definition-environment', str(doc), '--environment-approval', str(allow)],
                                     cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(run.returncode, 2)
                self.assertIn('invalid environment approval', run.stderr)


if __name__ == '__main__':
    unittest.main()
