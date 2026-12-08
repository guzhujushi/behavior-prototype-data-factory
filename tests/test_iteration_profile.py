"""B3.2 independent CPython event/value/termination observations; no admission."""
from itertools import chain, product
from unittest import TestCase, mock

from behavior_proto.iteration_profile import IterationProfile, INPUT


def observation(iterator):
    try:
        return 'normal', next(iterator)
    except StopIteration:
        return 'exception', None


def select(profile, symbol, observed):
    result = profile.advance(symbol, node='observed-next')
    if result.status != 'PASS':
        return None
    return result.normal if observed == 'normal' else result.exception


class ProfileTests(TestCase):
    def construct(self, groups, *, symbolic=False, **options):
        profile = IterationProfile(**options)
        self.assertEqual(profile.guard(groups), 'PASS')
        literal = None if symbolic else tuple(tuple(g) for g in groups)
        status, ref = profile.construct('a', INPUT, node='construct', provenance=('owned:data',), literal_groups=literal)
        self.assertEqual(status, 'PASS')
        return profile, ref

    def test_empty_outer_inner_and_finite_values_match_independent_cpython(self):
        cases = [[], [[]], [[], []], [[0]], [[-3, 8], [], [5]], [[], [10**50], []]]
        for groups in cases:
            profile, ref = self.construct(groups)
            actual = chain.from_iterable(groups)
            expected_steps = sum(map(len, groups)) + 3
            for index in range(expected_steps):
                event, value = observation(actual)
                result = profile.advance('a', node='next:' + str(index))
                self.assertEqual(result.status, 'PASS')
                if event == 'normal':
                    self.assertIsNotNone(result.normal)
                    self.assertIsNone(result.exception)
                    self.assertEqual(result.values, frozenset({value}))
                    profile = result.normal
                else:
                    self.assertIsNone(result.normal)
                    self.assertIsNotNone(result.exception)
                    profile = result.exception
            self.assertEqual(profile.ledger.inspect('a')['alternatives'][0]['states'][ref], frozenset({'exhausted'}))

    def test_symbolic_domain_overapproximates_all_bounded_cpython_traces(self):
        # 1 + 3 + 9 exact nested inputs, observed independently through CPython.
        groups_set = [[], [0], [1, -1]]
        for count in range(3):
            for groups in product(groups_set, repeat=count):
                data = [list(g) for g in groups]
                profile, ref = self.construct(data, symbolic=True)
                actual = chain.from_iterable(data)
                for index in range(sum(map(len, data)) + 2):
                    event, value = observation(actual)
                    result = profile.advance('a', node='symbolic:' + str(index))
                    self.assertEqual(result.status, 'PASS')
                    self.assertIsNone(result.values)
                    profile = result.normal if event == 'normal' else result.exception
                    self.assertIsNotNone(profile)

    def test_constructor_does_not_advance_inner_state(self):
        profile, ref = self.construct([[1, 2], [3]])
        self.assertEqual(profile.ledger.inspect('a')['alternatives'][0]['states'][ref], frozenset({'fresh:3'}))
        self.assertEqual([f.phase for f in profile.ledger.worlds[0].effects], ['construct'])
        self.assertEqual(profile.advance('a', node='first').values, frozenset({1}))

    def test_interleaved_aliases_share_cursor_but_independent_constructions_do_not(self):
        data = [[1, 2], [3]]
        profile, ref = self.construct(data)
        profile.ledger.alias('alias', 'a')
        status, second = profile.construct('b', INPUT, node='independent', provenance=('owned:data',), literal_groups=((1, 2), (3,)))
        self.assertEqual(status, 'PASS')
        self.assertNotEqual(ref, second)
        actual = chain.from_iterable(data)
        oracle = {'a': actual, 'alias': actual, 'b': chain.from_iterable(data)}
        for name in ['a', 'alias', 'b', 'alias', 'a', 'b', 'b', 'b']:
            event, value = observation(oracle[name])
            result = profile.advance(name, node='interleaved:' + name)
            if event == 'normal':
                self.assertEqual(result.values, frozenset({value}))
            profile = result.normal if event == 'normal' else result.exception
            self.assertIsNotNone(profile)

    def test_repeated_inner_reference_is_data_sharing_not_a_shared_cursor(self):
        shared = [4, 6]
        data = [shared, shared]
        profile, ref = self.construct(data)
        actual = chain.from_iterable(data)
        values = []
        for index in range(4):
            event, value = observation(actual)
            result = profile.advance('a', node='repeat:' + str(index))
            self.assertEqual(result.values, frozenset({value}))
            values.append(value)
            profile = result.normal
        self.assertEqual(values, [4, 6, 4, 6])
        self.assertIsNone(profile.advance('a', node='done').normal)

    def test_exact_runtime_guard_rejects_all_wider_protocols_without_callbacks(self):
        called = []
        class Subclass(list):
            def __iter__(self):
                called.append('executed')
                raise AssertionError('must not execute')
        def generator():
            called.append('generator')
            yield [1]
        profile = IterationProfile()
        invalid = [(), '', [1], [[True]], [[[1]]], [(1,)], Subclass([[1]]), [Subclass([1])], generator()]
        for value in invalid:
            self.assertEqual(profile.guard(value), 'UNKNOWN')
        self.assertEqual(called, [])

    def test_parameter_may_alias_invalidation_is_conservative(self):
        profile = IterationProfile()
        for name in ['a', 'b']:
            self.assertEqual(profile.construct(name, INPUT, node='construct:' + name, provenance=('param:' + name,))[0], 'PASS')
        profile.interfere(['param:a'])
        self.assertEqual(profile.advance('a', node='after-write').status, 'UNKNOWN')
        self.assertEqual(profile.advance('b', node='after-write').status, 'UNKNOWN')
        self.assertEqual(profile.summary()['status'], 'UNKNOWN')

    def test_owned_data_interference_does_not_invalidate_proven_disjoint_source(self):
        profile, ref = self.construct([[1]])
        profile.construct('b', INPUT, node='other', provenance=('owned:other',), literal_groups=((8,),))
        profile.interfere(['owned:data'])
        self.assertEqual(profile.advance('a', node='invalid').status, 'UNKNOWN')
        self.assertEqual(profile.advance('b', node='valid').status, 'PASS')

    def test_full_normal_loop_exhaustion_differs_from_early_exit(self):
        profile, ref = self.construct([[1, 2]])
        after_one = profile.advance('a', node='body').normal
        self.assertIsNotNone(after_one.advance('a', node='after-break').normal)
        completed = profile.clone()
        self.assertEqual(completed.drain('a', node='normal-loop-completion'), 'PASS')
        self.assertIsNone(completed.advance('a', node='after-completion').normal)
        actual = chain.from_iterable([[1, 2]])
        self.assertEqual(list(actual), [1, 2])
        self.assertEqual(observation(actual)[0], 'exception')

    def test_unknown_interference_stays_unknown_without_assuming_error_absorption_or_reset(self):
        profile, ref = self.construct([[1, 2]])
        profile = profile.advance('a', node='first').normal
        before = profile.ledger.inspect('a')['alternatives'][0]['states'][ref]
        profile.interfere()
        self.assertEqual(profile.advance('a', node='after-unknown').status, 'UNKNOWN')
        self.assertEqual(profile.ledger.inspect('a')['alternatives'][0]['states'][ref], before)
        self.assertNotEqual(before, frozenset({'exhausted'}))

    def test_summary_cursor_and_explicit_budgets_fail_closed(self):
        profile = IterationProfile(max_literal_items=1)
        self.assertEqual(profile.construct('a', INPUT, node='too-many', literal_groups=((1, 2),))[0], 'UNKNOWN')
        profile = IterationProfile(max_guard_items=1)
        self.assertEqual(profile.guard([[1]]), 'UNKNOWN')
        profile = IterationProfile()
        status, ref = profile.construct('a', INPUT, node='summary', repeated=True)
        self.assertEqual(status, 'PASS')
        self.assertEqual(profile.advance('a', node='no-strong-update').status, 'UNKNOWN')

    def test_clones_branches_and_joins_preserve_protocol_state_correlations(self):
        profile, ref = self.construct([[1]])
        left = profile.fork('c', True).advance('a', node='left').normal
        right = profile.fork('c', False)
        combined = left.join(right)
        self.assertEqual([next(iter(w.cells[ref].states)) for w in combined.ledger.worlds], ['remain:0', 'fresh:1'])
        result = combined.advance('a', node='after-join')
        self.assertEqual(len(result.normal.ledger.worlds), 1)
        self.assertEqual(len(result.exception.ledger.worlds), 1)
        self.assertEqual(next(iter(result.normal.ledger.worlds[0].guards)), ('c', False))
        self.assertEqual(next(iter(result.exception.ledger.worlds[0].guards)), ('c', True))

    def test_negative_controls_detect_early_exhaustion_and_constructor_consumption(self):
        profile, ref = self.construct([[10, 20]])
        actual = chain.from_iterable([[10, 20]])
        event, value = observation(actual)
        for world in profile.ledger.worlds:
            world.cells[ref].states = frozenset({'exhausted'})
        self.assertIsNone(select(profile, 'a', event))
        profile, ref = self.construct([[10, 20]])
        # Mutated constructor has already consumed one value.
        for world in profile.ledger.worlds:
            world.cells[ref].states = frozenset({'remain:1'})
        self.assertNotEqual(profile.advance('a', node='first-after-mutated-constructor').values, frozenset({value}))
        profile, ref = self.construct([[10, 20]])
        self.assertEqual(profile.advance('a', node='unmutated').values, frozenset({value}))
        normal = profile.advance('a', node='first').normal
        normal.interfere()
        self.assertEqual(normal.advance('a', node='unproved-post-error').status, 'UNKNOWN')
        mutated = normal.clone()
        mutated.ledger.unknown = False
        for world in mutated.ledger.worlds:
            for cell in world.cells.values():
                cell.valid = True
            world.cells[ref].states = frozenset({'fresh:2'})
        expected_second = observation(actual)[1]
        self.assertNotEqual(mutated.advance('a', node='wrong-reset').values, frozenset({expected_second}))

    def test_environment_pin_and_summary_do_not_expose_literal_values(self):
        profile, ref = self.construct([[123456789]])
        self.assertNotIn('123456789', str(profile.summary()))
        with mock.patch('behavior_proto.iteration_profile.environment', return_value={}):
            self.assertEqual(profile.advance('a', node='changed-runtime').status, 'UNKNOWN')
