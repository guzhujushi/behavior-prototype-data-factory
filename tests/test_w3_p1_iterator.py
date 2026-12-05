"""W3 trusted-domain iterator propagation; no provider admission or execution."""
import ast
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from behavior_proto.input_domain import authorize, describe, digest
from behavior_proto.profile import environment, UNKNOWN
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.stateful_certification import bind_calls, certify_stateful, load_dossier
from behavior_proto.validator import validate
from data_factory.adapters.validator import ValidatorAdapter
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports/data_factory'
REF = 'itertools.chain.from_iterable'
INT = {'builtin': 'int'}
STR = {'builtin': 'str'}
NESTED = {'list': {'list': INT}}
ITERATOR = {'iterator': {'element': INT}}


def snapshot():
    return load_dossier(REPORTS/'p4-primitive-admission/01-chain.json', root=ROOT)


def original(name):
    return json.loads(subprocess.check_output([
        'git', 'show', 'fix/g1-flatten-domain-approval:reports/data_factory/'+name], cwd=ROOT))


def helpers():
    spec = importlib.util.spec_from_file_location('w3_pilots', REPORTS/'semantic-kernel-v03/pilots.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def observed_return(report):
    rows = [c for c in report['checks'] if c['rule_id'] == 'TYPE.RETURN']
    return ast.literal_eval(rows[0]['message'].split(', observed ', 1)[1])


def counts(report):
    return (len(report['checks']), sum(c['status'] != 'PASS' for c in report['checks']),
            sum(c['status'] == 'FAIL' for c in report['checks']))


def diagnostics(report):
    return [(c['function'], c['node'], c['rule_id'], c['status'], c['message'])
            for c in report['checks'] if c['status'] != 'PASS']


def fixture(name='relay', param='items', kind=NESTED, *, call=False):
    source = f'from itertools import chain\ndef {name}({param}): return chain.from_iterable({param})\n'
    fid = 'fn:'+name
    functions = {fid: {fid+'/sym:'+param: {'type': deepcopy(kind), 'constraints': {}}}}
    bundle, _, _ = elaborate_reverse(source, 'selected-source.py', parameter_types=functions, semantic_kernel=True)
    if call:
        bundle['bir'][fid][0]['value'] = {'expr': 'call', 'primitive': REF,
            'args': [{'ref': fid+'/sym:'+param}]}
    document = {'version': 1, 'functions': functions, 'source': {'kind': 'fixture', 'reference': 'W3 owned synthetic test'},
                'environment': environment(), 'review': {'state': 'approved', 'reviewer': 'TEST', 'evidence_ref': 'test-only'},
                'bundle_digest': digest(bundle), 'source_hash': hashlib.sha256(source.encode()).hexdigest(),
                'boundary': 'exact-builtin-task-domain'}
    return source, bundle, document, [digest(document)]


def validation(source, bundle, document, approvals, **kwargs):
    return validate(bundle, semantic_kernel=True, source_context=source, input_domain=document,
                    domain_approvals=approvals, stateful_dossiers={REF: snapshot()}, **kwargs)


def real_acceptance():
    """Actual optimize=0 approvals, fresh temporary Stores, and locked pilot sources."""
    check = unittest.TestCase()
    p = helpers()
    locked = Path('/tmp/mi-pilot')
    check.assertEqual(subprocess.check_output(['git', '-C', str(locked), 'rev-parse', 'HEAD'], text=True).strip(),
                      'aa9977698a5e6ae15d3fdfac08a5fc5621c4e179')
    source = (p.BASE/'flatten.py').read_text()
    imported = p.dependency_imports(source, locked/'more_itertools/recipes.py') + source
    prelude = json.loads((REPORTS/'flatten-chain-prelude-pending.json').read_text())
    env_approvals = json.loads((REPORTS/'flatten-environment-approval.json').read_text())['approved_environment_digests']
    g1 = original('flatten-trusted-domain.json')
    g1_approvals = original('flatten-domain-approval.json')['approved_domain_digests']
    check.assertEqual(environment(), g1['environment'])
    check.assertEqual(hashlib.sha256(source.encode()).hexdigest(), g1['source_hash'])
    check.assertEqual(digest(g1), '0fdb4e63691de6f8137c6e2f08557abdf887702bf823d36ad127e5a264102c0f')
    status, types, _ = authorize(g1, g1_approvals, source=source)
    check.assertEqual(status, 'PASS')
    old, _, _ = elaborate_reverse(source, 'selected-source.py', parameter_types=types, semantic_kernel=True)
    check.assertEqual(authorize(g1, g1_approvals, bundle=old, source=source)[0], 'PASS')
    proof_snapshot = snapshot()
    summaries = {}
    default_reports = {}
    for label, text, expected_default in [('prelude', source, (8, 6, 0)), ('imports', imported, (9, 7, 0))]:
        path = REPORTS/f'flatten-trusted-domain-{label}.json'
        approval_path = REPORTS/f'flatten-domain-approval-{label}.json'
        before = (path.read_bytes(), approval_path.read_bytes())
        doc, approval = map(json.loads, before)
        approvals = approval['approved_domain_digests']
        check.assertEqual(approvals, [digest(doc)])
        check.assertEqual(doc['review'], {'state': 'approved', 'reviewer': 'Codex',
            'evidence_ref': '本 W3 报告：两域文档实跑核对 + W3 验收，2026-12-05'})
        describe(doc)
        for key in g1.keys() - {'bundle_digest', 'source_hash', 'review', 'source'}:
            check.assertEqual(doc[key], g1[key])
        check.assertEqual(doc['source']['kind'], g1['source']['kind'])
        if label == 'prelude': check.assertEqual(doc['source'], g1['source'])
        else: check.assertIn('mechanically constructed', doc['source']['reference'])
        context = dict(input_domain=doc, domain_approvals=approvals,
                       definition_environment=prelude, environment_approvals=env_approvals)
        bundle, _, _ = elaborate_reverse(text, 'selected-source.py', parameter_types=types,
            semantic_kernel=True, definition_environment=prelude, environment_approvals=env_approvals)
        check.assertEqual(set(bundle['bcs']['functions']), set(doc['functions']))
        for fid, params in doc['functions'].items():
            check.assertEqual(set(bundle['bcs']['functions'][fid]['params']), set(params))
        status, actual, _ = authorize(doc, approvals, bundle=bundle, source=text)
        check.assertEqual((status, actual), ('PASS', types))
        negative = authorize(doc, approvals, bundle=old, source=text) if label == 'prelude' else authorize(doc, approvals, bundle=bundle, source=source)
        check.assertEqual(negative[0], 'FAIL')
        check.assertEqual(negative[2]['reason'], 'domain bundle revision mismatch' if label == 'prelude' else 'domain source hash mismatch')
        receipts = bind_calls(text, bundle, **context)
        check.assertGreaterEqual(len(receipts), 1)
        receipt = next(iter(receipts.values()))
        check.assertEqual(receipt.ref, REF)
        check.assertIn(digest(bundle), receipt.bundle_digests)
        if label == 'prelude':
            check.assertEqual(bind_calls(text, bundle), {})
            check.assertEqual(bind_calls(text, bundle, input_domain=doc, domain_approvals=approvals), {})
        status, proof = certify_stateful(REF, semantic_kernel=True, snapshot=proof_snapshot,
            types=[NESTED], binding=receipt, bundle_digest=digest(bundle))
        check.assertEqual(status, 'PASS')
        check.assertFalse(proof['admitted'])
        check.assertEqual(proof['ir_equivalence'], 'NOT_RUN')
        with TemporaryDirectory(prefix='w3-') as temp:
            store = Store(temp)
            default = reverse(text, store, context='slice')
            default_report = store.read(default['validation']['report_ref'])
            check.assertEqual(counts(default_report), expected_default)
            # Explicit None has precisely the same report and bundle as omission.
            explicit_none = reverse(text, store, context='slice', stateful_dossiers=None)
            check.assertEqual(explicit_none['validation']['report_ref'], default['validation']['report_ref'])
            default_reports[label] = default_report
            a = reverse(text, store, context='slice', **context)
            ra = store.read(a['validation']['report_ref'])
            check.assertEqual(counts(ra), (10, 6, 0))
            # Driver B isolates the pre-W3 verdict behavior without editing production code.
            with patch('behavior_proto.validator.certified_iterator_type', return_value=UNKNOWN):
                b = reverse(text, store, context='slice', stateful_dossiers={REF: proof_snapshot}, **context)
            rb = store.read(b['validation']['report_ref'])
            check.assertEqual(counts(rb), (9, 4, 0))
            removed = [row for row in diagnostics(ra) if row not in diagnostics(rb)]
            check.assertEqual({row[2] for row in removed}, {'PRIMITIVE.LOWER', 'PY.DYNAMIC'})
            check.assertEqual(len(removed), 2)
            check.assertTrue(any(row[2] == 'PY.DYNAMIC' and 'primitive_admission_pending' in row[4] for row in removed))
            check.assertEqual([row for row in diagnostics(rb) if row not in diagnostics(ra)], [])
            c = reverse(text, store, context='slice', stateful_dossiers={REF: proof_snapshot}, **context)
            rc = store.read(c['validation']['report_ref'])
            check.assertEqual(counts(rc), (9, 3, 0))
            check.assertEqual({row[2] for row in diagnostics(rc)}, {'EFFECT.BOUNDARY', 'FUNCTION.LOCAL', 'EVIDENCE.INDEPENDENT'})
            check.assertEqual(observed_return(rc), ITERATOR)
            check.assertEqual(rc['normalized']['functions']['fn:flatten']['returns'], ITERATOR)
            check.assertTrue(any(row['rule_id'] == 'TYPE.RETURN' and row['status'] == 'PASS' for row in rc['checks']))
            check.assertEqual(c['coverage']['counts']['U0'], c['coverage']['total'])
            check.assertEqual(c['coverage']['total'], 7)
            direct = validate(bundle, semantic_kernel=True, source_context=text, stateful_dossiers={REF: proof_snapshot}, **context)
            check.assertEqual(direct, rc)
            summaries[label] = {'A': counts(ra), 'B': counts(rb), 'C': counts(rc), 'observed_return': observed_return(rc)}
        check.assertEqual(before, (path.read_bytes(), approval_path.read_bytes()))
    for name, file, nonpasses in [('chunked', 'more.py', (16, 20)), ('first', 'more.py', (14, 14))]:
        text = (p.BASE/(name+'.py')).read_text()
        for dependency in (False, True):
            selected = p.dependency_imports(text, locked/'more_itertools'/file)+text if dependency else text
            with TemporaryDirectory(prefix='w3-pilot-') as temp:
                store = Store(temp)
                result = reverse(selected, store, context='slice', stateful_dossiers={REF: proof_snapshot})
                report = store.read(result['validation']['report_ref'])
                check.assertEqual(counts(report)[1:], (nonpasses[dependency], 0))
                check.assertEqual(result['coverage']['counts']['U0'], result['coverage']['total'])
                check.assertEqual(result['coverage']['total'], 56 if name == 'chunked' else 16)
    print('W3 REAL ACCEPTANCE', json.dumps(summaries, sort_keys=True))


class W3Iterator(unittest.TestCase):
    def test_real_documents_contexts_drivers_and_other_pilots(self):
        # Real approval pins optimize=0: run it in a real unoptimized child under -O.
        if environment()['optimize'] == 0:
            real_acceptance()
        else:
            child = subprocess.run([sys.executable, '-B', '-c',
                'from tests.test_w3_p1_iterator import real_acceptance; real_acceptance()'],
                cwd=ROOT, env=dict(os.environ, PYTHONOPTIMIZE='0', PYTHONDONTWRITEBYTECODE='1'),
                capture_output=True, text=True)
            self.assertEqual(child.returncode, 0, child.stdout+child.stderr)

    def test_equivalent_function_and_parameter_renames_both_wire_routes(self):
        for name, param in [('f', 'items'), ('relay', 'rows'), ('reshape_once', 'values')]:
            for call in (False, True):
                with self.subTest(name=name, param=param, call=call):
                    source, bundle, doc, approvals = fixture(name, param, call=call)
                    result = validation(source, bundle, doc, approvals)
                    self.assertEqual(observed_return(result), ITERATOR)
                    self.assertTrue(any(c['rule_id'] == 'PRIMITIVE.LOWER' and c['status'] == 'PASS' for c in result['checks']))

    def test_unknown_parameter_does_not_borrow_dossier_types(self):
        source, bundle, _, _ = fixture()
        result = validate(bundle, semantic_kernel=True, source_context=source, stateful_dossiers={REF: snapshot()})
        self.assertEqual(observed_return(result), UNKNOWN)
        self.assertFalse(any(c['rule_id'] == 'PRIMITIVE.LOWER' and c['status'] == 'PASS' for c in result['checks']))

    def test_shape_operation_tuple_string_deeper_nesting_and_rejections(self):
        from behavior_proto.validator import certified_iterator_type
        for kind, expected in [({'tuple': {'list': STR}}, STR), ({'builtin': 'str'}, STR),
                               ({'list': {'tuple': INT}}, INT), ({'list': {'list': {'list': INT}}}, {'list': INT})]:
            self.assertEqual(certified_iterator_type([kind]), {'iterator': {'element': expected}})
        for types in [[], [NESTED, NESTED], [UNKNOWN], [{'list': INT}],
                      [{'list': {'iterator': {'element': INT}}}], [{'list': {'list': UNKNOWN}}],
                      [{'list': {'list': INT}, 'extra': True}]]:
            self.assertEqual(certified_iterator_type(types), UNKNOWN)

    def test_string_domain_propagates_through_validator(self):
        source, bundle, doc, approvals = fixture(kind=STR)
        result = validation(source, bundle, doc, approvals)
        self.assertEqual(observed_return(result), {'iterator': {'element': STR}})

    def test_nonexact_and_wrongly_authorized_domain_fail_closed(self):
        for kind in [{'list': INT}, {'list': {'list': UNKNOWN}}, {'iterator': {'element': INT}}]:
            source, bundle, doc, approvals = fixture(kind=kind)
            result = validation(source, bundle, doc, approvals)
            self.assertEqual(observed_return(result), UNKNOWN)
            self.assertFalse(any(c['rule_id'] == 'PRIMITIVE.LOWER' and c['status'] == 'PASS' for c in result['checks']))
        source, bundle, doc, _ = fixture()
        self.assertEqual(observed_return(validation(source, bundle, doc, [])), UNKNOWN)

    def test_tampered_dossier_never_grants_return_type_in_either_wire(self):
        for call in (False, True):
            source, bundle, doc, approvals = fixture(call=call)
            bad = snapshot(); bad['proposal'] += b'broken'
            result = validate(bundle, semantic_kernel=True, source_context=source,
                input_domain=doc, domain_approvals=approvals, stateful_dossiers={REF: bad})
            self.assertEqual(observed_return(result), UNKNOWN)

    def test_islice_has_no_verdict_or_borrowed_return(self):
        source = 'from itertools import islice\ndef other(items): return islice(items, 2)\n'
        bundle, _, _ = elaborate_reverse(source, semantic_kernel=True)
        result = validate(bundle, semantic_kernel=True, source_context=source, stateful_dossiers={REF: snapshot()})
        self.assertFalse(any(c['rule_id'] == 'PRIMITIVE.LOWER' and c['status'] == 'PASS' for c in result['checks']))
        self.assertEqual(observed_return(result), UNKNOWN)

    def test_adapter_passes_exact_optional_snapshot_and_default_is_none(self):
        with TemporaryDirectory(prefix='w3-adapter-') as temp:
            store = Store(temp)
            source, bundle, _, _ = fixture()
            dossiers = {REF: snapshot()}
            from data_factory.adapters import validator as module
            for supplied in (None, dossiers):
                with patch.object(module, 'validate', wraps=validate) as checking:
                    ValidatorAdapter(store, semantic_kernel=True, source_context=source,
                                     stateful_dossiers=supplied).check(bundle)
                self.assertIs(checking.call_args.kwargs['stateful_dossiers'], supplied)

    def test_expected_translator_return_never_controls_observed_type(self):
        source, bundle, doc, _ = fixture()
        bundle['bcs']['functions']['fn:relay']['returns'] = {'iterator': {'element': STR}}
        doc['bundle_digest'] = digest(bundle)
        # A changed expected interface is outside the source receipt's projection.
        # It must not grant a verdict merely because a domain pins the new bytes.
        result = validation(source, bundle, doc, [digest(doc)])
        self.assertEqual(observed_return(result), UNKNOWN)
        self.assertFalse(any(c['rule_id'] == 'PRIMITIVE.LOWER' and c['status'] == 'PASS' for c in result['checks']))

    def test_new_shape_code_has_no_candidate_name_dispatch(self):
        import inspect
        from behavior_proto.validator import certified_iterator_type
        for target in (certified_iterator_type, bind_calls):
            tree = ast.parse(inspect.getsource(target))
            for node in ast.walk(tree):
                if isinstance(node, (ast.If, ast.IfExp)):
                    for term in ast.walk(node.test):
                        if isinstance(term, ast.Constant) and isinstance(term.value, str):
                            self.assertFalse(any(name in term.value for name in ('flatten', 'chain', 'itertools.')))


if __name__ == '__main__':
    unittest.main()
