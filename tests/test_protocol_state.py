"""B3.1 structural ledger, with independent finite sequence and mutation oracles."""
from itertools import product
from unittest import TestCase, mock
from behavior_proto.protocol_state import StateLedger, TransitionContract, Reference

CURSOR = TransitionContract('two-position', frozenset({'zero', 'one'}),
    (('step', 'zero', 'one'), ('step', 'one', 'zero')))
RESOURCE = TransitionContract('resource', frozenset({'open', 'closed'}),
    (('release', 'open', 'closed'),))


def states(ledger, symbol):
    return [set().union(*a['states'].values()) if a['states'] else set()
            for a in ledger.inspect(symbol)['alternatives']]


class LedgerTests(TestCase):
    def context(self, **options):
        ledger = StateLedger(**options)
        ref = ledger.allocate(CURSOR, 'zero')
        ledger.bind('a', [ref])
        return ledger, ref

    def step(self, ledger, name='a'):
        return ledger.transition(name, 'step', node='operator:step', phase='advance')

    def test_single_instance_strong_update_and_alias_share_cell(self):
        ledger, ref = self.context()
        ledger.alias('b', 'a')
        self.assertEqual(self.step(ledger, 'b'), 'PASS')
        self.assertEqual(states(ledger, 'a'), [{'one'}])
        self.assertEqual(ledger.inspect('b')['alternatives'][0]['references'], frozenset({ref}))

    def test_summary_instance_weak_update_preserves_prior_state(self):
        ledger = StateLedger()
        ref = ledger.allocate(CURSOR, 'zero', single=False)
        ledger.bind('a', [ref])
        self.assertEqual(self.step(ledger), 'PASS')
        self.assertEqual(states(ledger, 'a'), [{'zero', 'one'}])

    def test_multiple_possible_targets_weak_update_each_alternative(self):
        ledger, first = self.context()
        second = ledger.allocate(CURSOR, 'zero')
        ledger.bind('a', [first, second])
        self.step(ledger)
        self.assertTrue(all(v == frozenset({'zero', 'one'}) for v in ledger.inspect('a')['alternatives'][0]['states'].values()))

    def test_shared_data_does_not_create_shared_consumption_state(self):
        ledger, first = self.context()
        data = ledger.allocate(RESOURCE, 'open')
        second = ledger.allocate(CURSOR, 'zero')
        ledger.bind('b', [second])
        ledger.depend(first, data, relation='data')
        ledger.depend(second, data, relation='data')
        self.step(ledger)
        self.assertEqual(states(ledger, 'b'), [{'zero'}])
        self.assertEqual(ledger.inspect('b')['status'], 'PASS')
        ledger.invalidate(data)
        self.assertEqual(ledger.inspect('a')['status'], 'UNKNOWN')
        self.assertEqual(ledger.inspect('b')['status'], 'UNKNOWN')

    def test_consumption_dependency_invalidates_when_source_advances(self):
        ledger, first = self.context()
        dependent = ledger.allocate(CURSOR, 'zero')
        ledger.bind('b', [dependent])
        ledger.depend(dependent, first, relation='consumption')
        self.step(ledger)
        self.assertEqual(ledger.inspect('a')['status'], 'PASS')
        self.assertEqual(ledger.inspect('b')['status'], 'UNKNOWN')

    def test_branch_worlds_retain_alias_state_effect_and_obligation_correlations(self):
        ledger, first = self.context()
        second = ledger.allocate(CURSOR, 'zero')
        ledger.bind('b', [second])
        left, right = ledger.fork('condition', True), ledger.fork('condition', False)
        left.alias('chosen', 'a')
        right.alias('chosen', 'b')
        self.step(left)
        left.obligation('work', first, node='left', phase='advance', detail='pending')
        right.obligation('work', second, node='right', phase='advance', detail='pending')
        joined = left.join(right)
        self.assertEqual(states(joined, 'chosen'), [{'one'}, {'zero'}])
        self.assertEqual([w.obligations['work'].owner for w in joined.worlds], [first, second])
        self.assertEqual([len(w.effects) for w in joined.worlds], [1, 0])
        self.assertEqual(len(left.worlds), 1)
        self.assertEqual(states(ledger, 'a'), [{'zero'}])

    def test_budget_overflow_retains_obligations_but_never_proves_pass(self):
        ledger, ref = self.context(max_worlds=1)
        left, right = ledger.fork('condition', True), ledger.fork('condition', False)
        for part in [left, right]:
            part.obligation('same-id', ref, node='site', phase='advance', detail='must retain')
        self.step(left)
        joined = left.join(right)
        self.assertEqual(joined.inspect('a')['status'], 'UNKNOWN')
        self.assertEqual(len(joined.worlds[0].obligations), 2)
        self.assertEqual(self.step(joined), 'UNKNOWN')
        self.assertEqual(states(joined, 'a'), [{'zero', 'one'}])

    def test_object_budget_and_version_change_fail_closed(self):
        limited = StateLedger(max_states=1)
        self.assertIsNone(limited.allocate(CURSOR, 'zero'))
        self.assertTrue(limited.unknown)
        ledger, ref = self.context(max_objects=1, versions={'contract': 'v1'})
        self.assertIsNone(ledger.allocate(CURSOR, 'zero'))
        self.assertEqual(ledger.inspect('a')['status'], 'UNKNOWN')
        other, ref = self.context(versions={'contract': 'v1'})
        self.assertFalse(other.valid_context({'contract': 'v2'}))
        self.assertEqual(self.step(other), 'UNKNOWN')

    def test_untrusted_reference_and_cross_context_join_are_rejected(self):
        ledger, ref = self.context()
        other, foreign = self.context()
        with self.assertRaises(ValueError):
            ledger.bind('forged', [Reference(123, object())])
        with self.assertRaises(ValueError):
            ledger.bind('foreign', [foreign])
        with self.assertRaises(ValueError):
            ledger.join(other)

    def test_second_distinct_contract_and_conflicting_event(self):
        ledger = StateLedger()
        ref = ledger.allocate(RESOURCE, 'open')
        ledger.bind('resource', [ref])
        self.assertEqual(ledger.transition('resource', 'release', node='release', phase='close'), 'PASS')
        self.assertEqual(states(ledger, 'resource'), [{'closed'}])
        self.assertEqual(ledger.transition('resource', 'release', node='again', phase='close'), 'CONFLICT')
        self.assertEqual(ledger.inspect('resource')['status'], 'UNKNOWN')

    def test_structural_obligation_transfer_preserves_provenance(self):
        ledger, first = self.context()
        second = ledger.allocate(CURSOR, 'zero')
        ledger.obligation('consume', first, node='origin', phase='construct', detail='not discharged')
        ledger.transfer('consume', second)
        fact = ledger.worlds[0].obligations['consume']
        self.assertEqual((fact.owner, fact.node, fact.phase, fact.detail), (second, 'origin', 'construct', 'not discharged'))

    def test_absent_reference_in_branch_and_contradictory_guard_do_not_invent_facts(self):
        ledger, ref = self.context()
        left = ledger.fork('c', True)
        extra = left.allocate(CURSOR, 'zero')
        right = ledger.fork('c', False)
        self.assertEqual(right.bind('missing', [extra]), 'UNKNOWN')
        self.assertEqual(left.fork('c', False).inspect('a')['status'], 'UNKNOWN')

    def test_exhaustive_sequences_match_independent_mutable_bit_objects(self):
        # 6^4 sequences include allocation, aliasing, transition, invalidation,
        # fork and join. Oracle uses real Python aliasing and arithmetic parity.
        actions_set = ('step_a', 'step_b', 'alias', 'allocate_b', 'invalidate_a', 'fork_join')
        for actions in product(actions_set, repeat=4):
            ledger, ref = self.context(max_objects=16)
            b = ledger.allocate(CURSOR, 'zero')
            ledger.bind('b', [b])
            oracle = {'a': [0, True], 'b': [0, True]}
            for index, action in enumerate(actions):
                if action == 'alias':
                    ledger.alias('b', 'a')
                    oracle['b'] = oracle['a']
                elif action == 'allocate_b':
                    ledger.bind('b', [ledger.allocate(CURSOR, 'zero')])
                    oracle['b'] = [0, True]
                elif action == 'invalidate_a':
                    for ref in ledger.worlds[0].bindings['a']:
                        ledger.invalidate(ref)
                    oracle['a'][1] = False
                elif action == 'fork_join':
                    ledger = ledger.fork(str(index), True).join(ledger.fork(str(index), False))
                else:
                    name = action[-1]
                    expected = 'PASS' if oracle[name][1] else 'UNKNOWN'
                    self.assertEqual(self.step(ledger, name), expected, actions)
                    if oracle[name][1]:
                        oracle[name][0] ^= 1
                for name in ['a', 'b']:
                    for actual in states(ledger, name):
                        self.assertEqual(actual, {'zero' if oracle[name][0] == 0 else 'one'}, actions)
                    self.assertEqual(ledger.inspect(name)['status'], 'PASS' if oracle[name][1] else 'UNKNOWN', actions)

    def test_mutation_controls_detect_alias_copy_and_accidental_cursor_merge(self):
        ledger, first = self.context()
        real_alias = ledger.alias
        def alias_copy(target, source):
            ledger.bind(target, [ledger.allocate(CURSOR, 'zero')])
        with mock.patch.object(ledger, 'alias', side_effect=alias_copy):
            ledger.alias('b', 'a')
            self.step(ledger, 'b')
            self.assertNotEqual(states(ledger, 'a'), states(ledger, 'b'))
        real_alias('b', 'a')
        self.step(ledger, 'b')
        self.assertEqual(states(ledger, 'a'), states(ledger, 'b'))
        independent, source = self.context()
        with mock.patch.object(independent, 'allocate', return_value=source):
            second = independent.allocate(CURSOR, 'zero')
            independent.bind('b', [second])
            self.step(independent)
            self.assertEqual(states(independent, 'b'), [{'one'}])
        clean, source = self.context()
        clean.bind('b', [clean.allocate(CURSOR, 'zero')])
        self.step(clean)
        self.assertEqual(states(clean, 'b'), [{'zero'}])

    def test_consumption_dependency_cycle_invalidates_the_root_as_well(self):
        ledger, first = self.context()
        second = ledger.allocate(CURSOR, 'zero')
        ledger.bind('b', [second])
        ledger.depend(second, first, relation='consumption')
        ledger.depend(first, second, relation='consumption')
        self.assertEqual(self.step(ledger), 'UNKNOWN')
        self.assertEqual(ledger.inspect('a')['status'], 'UNKNOWN')
        self.assertEqual(ledger.inspect('b')['status'], 'UNKNOWN')

    def test_overflow_keeps_different_obligation_owners_with_identical_guards(self):
        ledger, first = self.context(max_worlds=1)
        second = ledger.allocate(CURSOR, 'zero')
        ledger.obligation('work', first, node='source', phase='advance', detail='pending')
        left, right = ledger.clone(), ledger.clone()
        right.transfer('work', second)
        joined = left.join(right)
        self.assertEqual(joined.inspect('a')['status'], 'UNKNOWN')
        self.assertEqual({fact.owner for fact in joined.worlds[0].obligations.values()}, {first, second})
