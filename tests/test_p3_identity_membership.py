"""Independent P3 counterexamples; source fixtures alone may be executed."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from behavior_proto import validate, lower
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.identity_membership import identity_relation
from behavior_proto.resolve import Value


def translated(source):
    return elaborate_reverse(source, semantic_kernel=True)


def compiled(source):
    bundle, _, _ = translated(source)
    report = validate(bundle, semantic_kernel=True)
    if report['gates']['enter_behavior'] != 'PASS':
        raise AssertionError(report['checks'])
    namespace = {}
    exec(compile(lower(bundle, semantic_kernel=True), '<P3 fixture>', 'exec'), namespace)
    return namespace['f'], bundle


class IdentityMembership(unittest.TestCase):
    def test_equal_distinct_lists_identity_and_alias_positive_negative(self):
        f, bundle = compiled('def f()->bool:return [1] is [1]')
        self.assertFalse(f())
        self.assertTrue([1] == [1])
        self.assertEqual(bundle['bir']['fn:f'][-1]['value']['expr'], 'identity')
        same, _ = compiled('def f()->bool:\n a=[1]\n return a is a')
        self.assertTrue(same())
        different, _ = compiled('def f()->bool:return [1] is not [1]')
        self.assertTrue(different())

    def test_identity_never_invokes_equality_and_unknown_callbacks_do_not_pass(self):
        events=[]
        class Loud:
            def __eq__(self, other):
                events.append('eq')
                return True
        a,b=Loud(),Loud()
        self.assertFalse(a is b)
        self.assertEqual(events,[])
        self.assertTrue(a == b)
        self.assertEqual(events,['eq'])
        for source in ['def f(a,b)->bool:return a is b', 'def f(a,b)->bool:return a in b',
                       'def f(a,b)->bool:return a == b']:
            bundle,_,_=translated(source)
            self.assertNotEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        pure,_=compiled('def f()->bool:return None is None')
        self.assertTrue(pure())

    def test_sentinel_and_none_omission_are_distinct_and_unresolved(self):
        marker=object()
        def native(x=marker):return x is marker,x is None
        self.assertEqual(native(),(True,False))
        self.assertEqual(native(None),(False,True))
        for source in ['def f(x=_marker)->bool:return x is _marker',
                       'def f(x=None)->bool:return x is None']:
            bundle,_,_=translated(source)
            self.assertNotEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        f,_=compiled('def f()->bool:return None is not None')
        self.assertFalse(f())

    def test_shared_iterator_state_is_not_cached_or_expanded(self):
        it=iter([1,2])
        self.assertTrue(1 in it)
        self.assertFalse(1 in it)
        bundle,_,diagnostic=translated('def f(it)->bool:\n a=1 in it\n return 1 in it')
        self.assertEqual(len(diagnostic['unknowns']),2)
        self.assertEqual(diagnostic['membership_proofs'],[])
        self.assertNotEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        f,_=compiled('def f()->bool:return 1 in [1,2]')
        self.assertTrue(f())

    def test_closed_membership_cases_have_individual_proofs_and_native_oracles(self):
        for expression in ['1 in [1,2]', '3 in (1,2)', '3 not in [1,2]',
                           '"a" in ["a","b"]', '"x" not in ()', '1 in []']:
            source='def f()->bool:return '+expression
            f,bundle=compiled(source)
            namespace={};exec(compile(source,'<native fixture>','exec'),namespace)
            self.assertEqual(f(),namespace['f']())
            _,_,diagnostic=translated(source)
            self.assertEqual(len(diagnostic['membership_proofs']),1)
            proof=diagnostic['membership_proofs'][0]
            self.assertEqual(proof['effects'],[])
            self.assertIn('span',proof)
            self.assertEqual(bundle['bir']['fn:f'][0]['value'],proof['expansion'])

    def test_unsupported_domains_and_default_paths_remain_unknown(self):
        for expression in ['True in [True]', '1 in [1,"x"]', 'None in [None]',
                           '1 in x', 'x in [1,2]', '[1] in [[1]]', '1 in make()']:
            bundle,_,diagnostic=translated('def f(x)->bool:return '+expression)
            self.assertFalse(diagnostic['membership_proofs'])
            self.assertNotEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        for expression in ['None is None','1 in [1,2]']:
            bundle,_,_=elaborate_reverse('def f()->bool:return '+expression)
            self.assertEqual(validate(bundle)['gates']['enter_behavior'],'UNKNOWN')
        _,bundle=compiled('def f()->bool:return None is None')
        self.assertEqual(validate(bundle)['gates']['enter_behavior'],'UNKNOWN')

    def test_source_replay_pins_translation_flag_and_keeps_per_case_proof(self):
        from data_factory.reverse_translate import reverse
        from data_factory.common.storage import Store
        from data_factory.common.schema import digest
        from data_factory.adapters.validator import ValidatorAdapter
        for source in ['def f()->bool:return None is None', 'def f()->bool:return 2 in [1,2]']:
            with TemporaryDirectory() as directory:
                store=Store(Path(directory))
                result=reverse(source,store)
                base=store.read(result['bundle_ref'])
                span=base['source_map']['fn:f']
                self.assertTrue(store.read(result['source_ref'])['semantic_kernel'])
                proposal={'base_revision':digest(base),'target_ids':['fn:f'],
                          'bir_patch':deepcopy(base['bir']),'bcs_patch':deepcopy(base['bcs']['functions']),
                          'source_mapping':[{'repo':'local-fixture','commit':'fixture-1','path':span['file'],
                            'sha256':result['source_ref'],'line':span['line'],'end_line':span['end_line']}],
                          'primitive_candidates':[],'unknowns':[],'unsupported':[],'rationale':'unchanged replay'}
                candidate,checked=ValidatorAdapter(store,semantic_kernel=True).apply_patch(base,proposal,['fn:f'])
                self.assertEqual(candidate,base)
                self.assertEqual(checked['gates']['enter_behavior'],'PASS')
                if ' in ' in source:
                    self.assertEqual(len(store.read(result['analysis_ref'])['membership_proofs']),1)

    def test_identity_shape_and_unknown_instance_evidence(self):
        _,bundle=compiled('def f()->bool:return None is None')
        invalid=deepcopy(bundle);invalid['bir']['fn:f'][0]['value']['args'].pop()
        self.assertEqual(validate(invalid,semantic_kernel=True)['gates']['enter_behavior'],'FAIL')
        ambiguous,_,_=translated('def f()->bool:\n a=[[1],[2]]\n return a[0] is a[1]')
        self.assertNotEqual(validate(ambiguous,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        relation,_=identity_relation([{'ref':'a'},{'ref':'b'}],[Value(locations=frozenset({'repeat:x'})),Value(locations=frozenset({'repeat:x'}))])
        self.assertEqual(relation,'UNKNOWN')


    def test_side_effect_eq_membership_has_no_proof_and_stays_unknown(self):
        # P3.2 gap fixture: a membership whose equality has an OBSERVABLE
        # side effect. The translator must not expand it and the validator
        # must not PASS it: the __eq__ callback is a dynamic protocol that
        # may call, raise or affect shared state.
        source = ('def f():\n'
                  '    class Loud:\n'
                  '        def __eq__(self, other):\n'
                  "            LOG.append('eq')\n"
                  '            return True\n'
                  '    return Loud() in [Loud(), Loud()]\n')
        bundle, _, diagnostic = translated(source)
        # No per-case equivalence proof for this occurrence.
        self.assertEqual(diagnostic['membership_proofs'], [])
        # Exactly the two obligations the translator can name: the nested
        # class definition has no canonical expansion, and the membership
        # has no P3.2 closed-literal proof (general membership needs P3.3).
        self.assertEqual(len(diagnostic['unknowns']), 2)
        kinds = {u['kind'] for u in diagnostic['unknowns']}
        self.assertEqual(kinds, {'syntax_unsupported', 'membership_domain_missing'})
        # The nested class definition is retained as an explicit obligation
        # row, not silently dropped.
        rows = bundle['bir']['fn:f']
        self.assertTrue(any(r.get('op') == 'unsupported'
                            and 'ClassDef' in str(r.get('reason', ''))
                            for r in rows))
        # The return value is the membership obligation itself.
        ret = [r for r in rows if r.get('op') == 'return'][0]
        self.assertIn('membership_domain_missing', str(ret['value']))
        report = validate(bundle, semantic_kernel=True)
        self.assertEqual(report['gates']['enter_behavior'], 'UNKNOWN')
        self.assertFalse(any(c['status'] == 'FAIL' for c in report['checks']))
        # The membership check: PY.DYNAMIC UNKNOWN whose message carries
        # the membership_domain_missing obligation and the dynamic-protocol
        # warning. Note the message names the missing proof, not the
        # callback itself: the system refuses the equivalence because it
        # cannot prove the equality pure -- which is exactly the
        # side-effecting case. Verbatim message (validator.py
        # unknown_protocol): 'membership_domain_missing: P3.2 exact closed
        # literal domain/effect proof absent; general membership and shared
        # iterator state require P3.3 review: dynamic protocol may call,
        # raise or affect shared state'.
        membership = [c for c in report['checks']
                      if c['rule_id'] == 'PY.DYNAMIC'
                      and 'membership_domain_missing' in c['message']]
        self.assertEqual(len(membership), 1)
        self.assertEqual(membership[0]['status'], 'UNKNOWN')
        self.assertIn('P3.2 exact closed literal domain/effect proof absent',
                      membership[0]['message'])
        self.assertIn('dynamic protocol may call, raise or affect shared state',
                      membership[0]['message'])

    def test_side_effect_eq_callback_counts_match_evaluation(self):
        # The same source as the test above, executed natively: the __eq__
        # callback is observable, and its invocation count must match
        # Python's evaluation exactly -- the system may neither drop nor
        # duplicate it. (Native execution only: validation never executes
        # input code.)
        source_true = ('def f():\n'
                       '    class Loud:\n'
                       '        def __eq__(self, other):\n'
                       "            LOG.append('eq')\n"
                       '            return True\n'
                       '    return Loud() in [Loud(), Loud()]\n')
        log = []
        namespace = {'LOG': log}
        exec(compile(source_true, '<native fixture>', 'exec'), namespace)
        self.assertTrue(namespace['f']())
        # First item matches: one __eq__ call, then short-circuit.
        self.assertEqual(log, ['eq'])
        source_false = source_true.replace('def f():', 'def g():').replace(
            'return True', 'return False')
        log.clear()
        exec(compile(source_false, '<native fixture>', 'exec'), namespace)
        self.assertFalse(namespace['g']())
        # No item matches: both items compared, two __eq__ calls.
        self.assertEqual(log, ['eq', 'eq'])

    def test_closed_literal_membership_is_the_established_contrast(self):
        # Control for the side-effect case above: the same `in` operator,
        # but with a closed int-literal needle and closed literal elements,
        # the per-case equivalence CAN be established (P3.2). The proof
        # exists, the verdict is PASS, and the translated function agrees
        # with native execution. The contrast is the point: `in` is not
        # unconditionally unknown -- it is unknown exactly when the
        # equivalence cannot be proven, e.g. when __eq__ may have side
        # effects. (Mirrors the existing closed-membership test; kept here
        # as the explicit contrast to the side-effect case.)
        f, bundle = compiled('def f()->bool:return 1 in [1,2]')
        namespace = {}
        exec(compile('def f()->bool:return 1 in [1,2]', '<native fixture>', 'exec'), namespace)
        self.assertTrue(f())
        self.assertEqual(f(), namespace['f']())
        _, _, diagnostic = translated('def f()->bool:return 1 in [1,2]')
        self.assertEqual(len(diagnostic['membership_proofs']), 1)
        proof = diagnostic['membership_proofs'][0]
        self.assertEqual(proof['effects'], [])
        self.assertIn('span', proof)
        self.assertEqual(bundle['bir']['fn:f'][0]['value'], proof['expansion'])

if __name__=='__main__':unittest.main()
