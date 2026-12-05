"""P4.1 bounded demonstrations and rejection boundaries; no provider execution."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.stateful_certification import (bind_calls, certify_stateful,
    check_completeness, check_dossier, check_transition_table, fingerprint,
    in_domain, load_dossier, CallBinding)
from behavior_proto.validator import validate

ROOT = Path(__file__).resolve().parents[1]
REF = 'itertools.chain.from_iterable'
SOURCE = 'from itertools import chain\ndef renamed(): return chain.from_iterable([[1, 2], [3]])\n'


class StatefulCertification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = load_dossier(ROOT/'reports/data_factory/p4-primitive-admission/01-chain.json',root=ROOT)
        cls.bundle, _, _ = elaborate_reverse(SOURCE,semantic_kernel=True)
        cls.calls = bind_calls(SOURCE,cls.bundle)
        cls.binding = next(iter(cls.calls.values()))
        cls.types = [{'list':{'list':{'builtin':'int'}}}]

    def verdict(self, snapshot=None, **kwargs):
        args = dict(semantic_kernel=True,snapshot=self.snapshot if snapshot is None else snapshot,
                    types=self.types,binding=self.binding,bundle_digest=fingerprint(self.bundle))
        args.update(kwargs)
        return certify_stateful(REF,**args)

    def validation(self, bundle=None, source=SOURCE, snapshot=None, **kwargs):
        args = dict(semantic_kernel=True,source_context=source,
                    stateful_dossiers={REF:self.snapshot if snapshot is None else snapshot})
        args.update(kwargs)
        return validate(self.bundle if bundle is None else bundle,**args)

    def test_direct_verdict_records_bounded_proof_and_retains_non_admission(self):
        status, proof = self.verdict()
        self.assertEqual(status,'PASS')
        self.assertEqual(proof['contract_checks'],{'exact_input_domain':'PASS'})
        self.assertEqual(len(proof['dossier_digest']),64)
        self.assertEqual(len(proof['transition_table_digest']),64)
        self.assertEqual(proof['levels']['E2'],'partial')
        self.assertFalse(proof['admitted'])
        self.assertEqual(proof['ir_equivalence'],'NOT_RUN')

    def test_default_context_never_grants_verdict(self):
        self.assertEqual(self.verdict(semantic_kernel=False)[0],'UNKNOWN')
        self.assertFalse(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS'
                             for c in self.validation(semantic_kernel=False)['checks']))
        self.assertFalse(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS'
                             for c in validate(self.bundle,semantic_kernel=True)['checks']))

    def test_domain_exact_sequences_and_scalar_leaves(self):
        for kind in self.types + [{'tuple':{'builtin':'str'}},{'builtin':'str'}]:
            self.assertTrue(in_domain([kind]))
        for kind in ({'list':{'generator':{'element':{'builtin':'int'}}}},
                     {'list':{'iterator':{'element':{'builtin':'int'}}}},
                     {'named':{'id':'UserIterable'}},{'unknown':True},
                     {'list':{'builtin':'int'}},{'list':{'list':{'unknown':True}}}):
            with self.subTest(kind=kind):
                self.assertFalse(in_domain([kind]))
                self.assertEqual(self.verdict(types=[kind])[0],'UNKNOWN')
        self.assertEqual(self.verdict(keywords=['items'])[0],'UNKNOWN')
        self.assertEqual(self.verdict(starred=True)[0],'UNKNOWN')

    def test_unknown_parameter_cannot_borrow_types_from_dossier(self):
        source='from itertools import chain\ndef arbitrary(items): return chain.from_iterable(items)\n'
        bundle,_,_=elaborate_reverse(source,semantic_kernel=True)
        result=self.validation(bundle,source)
        self.assertTrue(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='UNKNOWN' for c in result['checks']))
        self.assertTrue(any(c['rule_id']=='PY.DYNAMIC' and 'primitive_admission_pending' in c['message'] for c in result['checks']))

    def test_generator_custom_keyword_starred_and_shadowed_source_do_not_bind(self):
        sources=[
            'from itertools import chain\ndef f(): return chain.from_iterable((x for x in [[1]]))',
            'from itertools import chain\ndef f(): return chain.from_iterable([iter([1])])',
            'from itertools import chain\ndef f(items): return chain.from_iterable(iterable=items)',
            'from itertools import chain\ndef f(items): return chain.from_iterable(*items)',
            'from itertools import chain\ndef f(chain): return chain.from_iterable([[1]])',
            'def f(): return chain.from_iterable([[1]])',
            'class Custom:\n def __iter__(self): return iter([[1]])\nfrom itertools import chain\ndef f(): return chain.from_iterable(Custom())']
        for source in sources:
            with self.subTest(source=source):
                bundle,_,_=elaborate_reverse(source,semantic_kernel=True)
                self.assertFalse(bind_calls(source,bundle))
                self.assertFalse(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS'
                                     for c in self.validation(bundle,source)['checks']))

    def test_pending_success_removes_only_companion_and_keeps_unknown_return(self):
        result=self.validation()
        self.assertTrue(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS' for c in result['checks']))
        self.assertFalse(any(c['rule_id']=='PY.DYNAMIC' and 'primitive_admission_pending' in c['message'] for c in result['checks']))
        self.assertTrue(any(c['rule_id']=='TYPE.RETURN' and c['status']=='UNKNOWN' for c in result['checks']))
        self.assertEqual(result['gates']['final_acceptance'],'UNKNOWN')

    def call_bundle(self):
        bundle=deepcopy(self.bundle)
        row=bundle['bir']['fn:renamed'][0]
        row['value']={'expr':'call','primitive':REF,'args':list(self.binding.args)}
        return bundle

    def test_call_wire_uses_same_checked_route_without_catalog_install(self):
        result=self.validation(self.call_bundle())
        self.assertTrue(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS' for c in result['checks']))
        from behavior_proto.primitive import CATALOG, PROVIDERS
        self.assertNotIn(REF,CATALOG)
        self.assertNotIn(REF,PROVIDERS)

    def test_unverified_or_changed_source_bundle_has_no_identity_receipt(self):
        self.assertEqual(self.verdict(binding=None)[0],'UNKNOWN')
        forged=CallBinding(REF,self.binding.args,self.binding.source_digest,self.binding.bundle_digests)
        self.assertEqual(self.verdict(binding=forged)[0],'UNKNOWN')
        self.assertEqual(self.verdict(bundle_digest='0'*64)[0],'UNKNOWN')
        changed=deepcopy(self.bundle)
        changed['bir']['fn:renamed'][0]['value']={'expr':'call','primitive':REF,'args':[{'const':'unrelated'}]}
        self.assertFalse(bind_calls(SOURCE,changed))
        self.assertFalse(bind_calls('def f(): return 1',self.bundle))

    def test_missing_certification_and_each_stateful_section_fail_closed(self):
        bad=deepcopy(self.snapshot)
        proposal=json.loads(bad['proposal']);del proposal['state_certification']
        bad['proposal']=json.dumps(proposal).encode()
        self.assertEqual(self.verdict(bad)[0],'UNKNOWN')
        for number in '一二三四五六七':
            bad=deepcopy(self.snapshot)
            bad['dossier']=bad['dossier'].replace(('### （'+number+'）').encode(),b'### removed ',1)
            with self.subTest(section=number):
                self.assertEqual(self.verdict(bad)[0],'UNKNOWN')
                result=self.validation(snapshot=bad)
                self.assertTrue(any(c['rule_id']=='PY.DYNAMIC' and 'primitive_admission_pending' in c['message'] for c in result['checks']))

    def test_missing_c0_and_mismatching_candidate_certification_rejected(self):
        for token in ('## C0 ','| 独立验证 |'):
            bad=deepcopy(self.snapshot);bad['dossier']=bad['dossier'].replace(token.encode(),b'removed ',1)
            self.assertEqual(self.verdict(bad)[0],'UNKNOWN')
        bad=deepcopy(self.snapshot);bad['candidates']=b'[]'
        self.assertEqual(self.verdict(bad)[0],'UNKNOWN')

    def test_tampered_table_byte_or_manifest_fails_both_entry_points(self):
        proposal=json.loads(self.snapshot['proposal'])
        table_path=proposal['state_certification']['transition_table']['path']
        bad_table=deepcopy(self.snapshot);bad_table['files'][table_path]+=b' '
        bad_manifest=deepcopy(self.snapshot)
        proposal['evidence_manifest'][0]['sha256']='0'*64
        bad_manifest['proposal']=json.dumps(proposal).encode()
        for bad in (bad_table,bad_manifest):
            self.assertEqual(self.verdict(bad)[0],'UNKNOWN')
            for bundle in (self.bundle,self.call_bundle()):
                result=self.validation(bundle,snapshot=bad)
                self.assertFalse(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS' for c in result['checks']))

    def table(self):
        record=json.loads(self.snapshot['proposal'])
        return json.loads(self.snapshot['files'][record['state_certification']['transition_table']['path']])

    def test_checker_rejects_silent_rows_bad_schema_and_missing_references(self):
        check_transition_table(self.table(),files=self.snapshot['files'])
        mutations=[lambda t:t['transitions'][0].update(evidence=[],missing=None),
                   lambda t:t['transitions'][0].update(evidence=['T-99']),
                   lambda t:t['transitions'][0].update(evidence=['missing.py::test_nope']),
                   lambda t:t['transitions'][0].update(evidence=['tests/test_p4_primitive_admission.py::AdmissionEvidence.test_absent']),
                   lambda t:t['transitions'][0].update(to='undeclared'),
                   lambda t:t.update(states=[])]
        for mutate in mutations:
            table=self.table();mutate(table)
            with self.assertRaises(ValueError):check_transition_table(table,files=self.snapshot['files'])

    def test_changed_catalog_provider_or_fixture_pin_rejected(self):
        for section in ('catalog','provider','pins'):
            bad=deepcopy(self.snapshot)
            record=json.loads(bad['proposal'])
            if section=='pins':record['pins'][REF]['independent_fixture_digest']='0'*64
            else:record[section]['revision']='tampered'
            bad['proposal']=json.dumps(record).encode()
            with self.subTest(section=section):
                self.assertEqual(self.verdict(bad)[0],'UNKNOWN')

    def test_environment_pin_and_partial_level_are_not_general_equivalence(self):
        self.assertEqual(self.verdict(observed={'implementation':'PyPy','python':'3.12.3'})[0],'UNKNOWN')
        self.assertEqual(self.verdict(observed={'implementation':'CPython','python':'3.12.4'})[0],'UNKNOWN')
        check_completeness(self.snapshot,REF)

    def test_validation_does_not_reopen_evidence_or_invoke_provider(self):
        with patch('pathlib.Path.read_bytes',side_effect=AssertionError('no validation file I/O')):
            self.assertEqual(self.verdict()[0],'PASS')
            self.assertTrue(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS' for c in self.validation()['checks']))

    def test_schema_expresses_second_candidate_without_granting_verdict(self):
        table=json.loads((ROOT/'reports/data_factory/p41-verdict-impl/islice-schema-example.json').read_text())
        self.assertTrue(check_transition_table(table,files=self.snapshot['files']))
        self.assertEqual(certify_stateful('itertools.islice',semantic_kernel=True,
            snapshot=self.snapshot,types=self.types,binding=self.binding,bundle_digest=fingerprint(self.bundle))[0],'UNKNOWN')
        source='from itertools import islice\ndef f(): return islice([1,2,3],2)'
        bundle,_,_=elaborate_reverse(source,semantic_kernel=True)
        self.assertFalse(any(c['rule_id']=='PRIMITIVE.LOWER' and c['status']=='PASS' for c in self.validation(bundle,source)['checks']))
        tree=__import__('ast').parse((ROOT/'behavior_proto/stateful_certification.py').read_text())
        # No candidate-specific conditional dispatch. Reference lookup remains data.
        for node in __import__('ast').walk(tree):
            if isinstance(node,__import__('ast').If):
                for child in __import__('ast').walk(node.test):
                    if isinstance(child,__import__('ast').Constant) and isinstance(child.value,str):
                        self.assertNotIn('itertools.',child.value)


if __name__ == '__main__':
    unittest.main()
