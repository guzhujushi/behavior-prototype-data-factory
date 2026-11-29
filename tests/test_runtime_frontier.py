"""Runtime repair acceptance cases WRITTEN ONLY. No test was run this turn.

Independent path cases invoke a local pure worker when subsequently authorized.
All policies are explicit Mock fixtures; no teacher/API is used by these tests.
"""
import copy
import sys
import unittest
from tempfile import TemporaryDirectory

from data_factory.common.storage import Store
from data_factory.common.schema import validate
from data_factory.runner_v012 import SearchRunner, ScriptedPolicy
from data_factory.workspace_experiment import build_runner
from data_factory.workspace_v012 import semantic_plan
from data_factory.adapters.stdlib_v012 import registry
from data_factory.retrieval_v012 import CompatibleRetriever
from data_factory.spec_levels import specification
from data_factory.runtime_metrics import selection_gap, legacy_binding_counts
from tests.test_workspace_v012 import WorkspaceFixture, task, plan

STR, INT, FLOAT, BOOL = ({'builtin': name} for name in ('str', 'int', 'float', 'bool'))
LIST_INT = {'list': INT}


def contract(inputs, output, allowed=()):
    return dict(inputs=inputs, output=output, exact_domain=True,
                allowed_primitives=list(allowed), satisfied_requires=['exact_input_domain'])


def action(kind, **params):
    return dict(action=kind, params=params)


def suite(args_expected):
    return dict(covers=['root'], cases=[dict(args=args, expected=expected) for args, expected in args_expected])


def job(description, contracts, cases, actions, **task_changes):
    return dict(task=task(description=description, obligations=['root'], **task_changes),
                base_revision='reviewed-fixture', trusted_contracts=contracts,
                oracle_cases=cases, mock_actions=actions)


def single_plan(identifier):
    return dict(kind='primitives', steps=[dict(id='value', primitive=identifier, args=[{'input': 0}])], output={'step': 'value'})


class FrontierCases(WorkspaceFixture):
    def test_decomposition_schedules_children_and_rebuilds_context_slice(self):
        w = self.workspace()
        self.children(w)
        view = w.decision()
        self.assertEqual(view['active_target'], 'left')
        self.assertEqual(view['context_slice']['target'], 'left')
        self.assertIn('root', view['frontier']['waiting'])
        validate('workspace_context_v012', view)
        self.implement(w, 'left')
        self.act(w, 'VERIFY', target='left')
        self.act(w, 'CLOSE', target='left')
        self.assertEqual(w.decision()['active_target'], 'right')

    def test_local_stall_schedules_unrelated_ready_sibling(self):
        w = self.workspace()
        self.children(w)
        for _ in range(2):
            self.act(w, 'REQUIRE', {'query': 'unregistered'}, target='left')
        self.assertEqual(w.decision()['active_target'], 'right')
        self.assertIn('left', w.state['scheduling'])
        self.assertTrue(w.state['unknown_records'])

    def test_query_reuses_fact_and_resolves_matching_ancestor_unknown(self):
        from data_factory.workspace_v012 import QueryRegistry
        source = dict(value='provided', status='PASS', source='operator', revision='r1')
        w = self.workspace(task(permissions=['policy'], unknowns=['policy']), QueryRegistry({'policy': source}, {'the policy please': 'policy'}))
        self.children(w)
        self.act(w, 'REQUIRE', {'query': 'the policy please'}, target='left')
        self.assertEqual(w.state['unknown_records']['initial:0']['status'], 'PASS')
        self.assertTrue(all(f['owner_node'] == 'root' for f in w.state['facts'].values()))
        feedback = self.act(w, 'REQUIRE', {'query': 'policy'}, target='right')
        self.assertTrue(feedback['duplicate_query'])
        self.assertEqual(feedback['gate'], 'PASS')

    def test_renamed_step_labels_are_not_new_implementation(self):
        left, right = plan(), plan()
        right['steps'][0]['id'] = 'renamed'
        right['output'] = {'step': 'renamed'}
        self.assertEqual(semantic_plan(left), semantic_plan(right))
        w = self.workspace()
        self.implement(w)
        generation = w.state['nodes']['root']['generation']
        result = self.act(w, 'IMPLEMENT', {'plan': right})
        self.assertTrue(result['duplicate_action'])
        self.assertEqual(w.state['nodes']['root']['generation'], generation)
        self.assertIn('VERIFY', result['next_actions'])

    def test_spec_levels_keep_ambiguous_original_and_do_not_infer_gold(self):
        original = task(description='Normalize text', spec_levels={
            '1': {'description': 'Normalize Unicode to lowercase'},
            '2': {'description': 'Apply Python str.lower to an exact string', 'public_requirements': ['preserve whitespace']}})
        self.assertEqual(specification(original, 0)['description'], 'Normalize text')
        self.assertIn('lowercase', specification(original, 1)['description'])
        self.assertEqual(specification(original, 2)['public_requirements'], ['preserve whitespace'])
        self.assertIn('spec_levels', original)
        with self.assertRaises(ValueError):
            specification(task(), 2)

    def test_selection_gap_requires_matched_evaluated_candidate_groups(self):
        result = selection_gap([dict(comparison='same', candidate_outcomes=['PASS', 'FAIL'], selected_index=1),
                                dict(comparison='pending', candidate_outcomes=['PASS', 'UNKNOWN'], selected_index=0)])
        self.assertEqual(result['selection_gap'], 1.0)
        self.assertEqual(result['pending_groups'], 1)
        self.assertIsNone(selection_gap([])['selection_gap'])

    def test_binding_counts_are_per_record_not_number_of_named_components(self):
        rows = [dict(unit='arbitrary', run={'records': [dict(evidence={'review': {'binding_oracle': 'PASS'}})]},
                     verify={'bindings': ['a', 'b']})]
        counts = legacy_binding_counts(rows)
        self.assertEqual(counts['oracle_verdict_steps']['PASS'], 1)
        self.assertEqual(counts['unique_accepted_binding_refs'], 2)


@unittest.skipUnless(sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12), 'CPython 3.12 required')
class IndependentPaths(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = Store(self.directory.name)

    def run_job(self, value, **changes):
        runner = build_runner(self.store, value, ScriptedPolicy(value['mock_actions']),
                              allow_execution=True, run_id=changes.pop('run_id', 'case'),
                              limits=dict(beam_width=1, candidates_per_state=1, max_total_calls=32,
                                          rollout_depth=32, max_verifications=16, max_seconds=1200), **changes)
        self.assertIsInstance(runner, SearchRunner)
        result = runner.run()
        self.assertEqual(result['runtime_class'], 'SearchRunner/Workspace')
        self.assertEqual(result['network_calls'], 0)
        self.assertFalse(result['training_eligible'])
        return runner, result

    def test_lower_and_strip_direct_bind_to_actual_verification(self):
        for index, (identifier, expected) in enumerate([('str.lower', ' a '), ('str.strip', 'A')]):
            value = job('Apply ' + identifier + ' to text', {'root': contract([STR], STR, [identifier])},
                        {'root': suite([([' A '], expected)])},
                        [action('BIND', primitive=identifier), action('IMPLEMENT', plan=single_plan(identifier)),
                         action('VERIFY'), action('CLOSE')])
            _, result = self.run_job(value, run_id=str(index))
            self.assertEqual(result['status'], 'PASS')
            self.assertTrue(result['business_verified'])

    def test_new_standard_providers_against_literal_independent_expectations(self):
        catalog, _ = registry()
        cases = {
            'str.lower': (['ÄBC'], 'äbc'), 'str.casefold': (['Straße'], 'strasse'),
            'str.startswith': (['prefix-value', 'prefix'], True),
            'str.in_list': (['pending', ['pending', 'paid']], True),
            'bool.choose_text': ([False, 'yes', 'no'], 'no'),
            'bool_text.pair': ([False, 'pending'], [False, 'pending']),
            'int.add': ([3, -5], -2), 'int.subtract': ([3, -5], 8),
            'int.multiply': ([-3, 5], -15), 'float.subtract': ([4.0, 1.5], 2.5),
            'float.multiply': ([2.5, 2.0], 5.0), 'float.divide': ([5.0, 2.0], 2.5),
            'float.round': ([2.675, 2], 2.67), 'float.clamp_nonnegative': ([-1.5], 0.0)}
        for index, (identifier, (inputs, expected)) in enumerate(cases.items()):
            row = catalog[identifier]
            oracle = suite([(inputs, expected)])
            if identifier == 'bool_text.pair':
                oracle['cases'][0]['expected_type'] = 'tuple'
            implementation = dict(kind='primitives', steps=[dict(id='out', primitive=identifier,
                args=[{'input': i} for i in range(len(inputs))])], output={'step': 'out'})
            value = job('Execute ' + identifier, {'root': contract(row['inputs'], row['output'], [identifier])},
                        {'root': oracle}, [action('BIND', primitive=identifier), action('IMPLEMENT', plan=implementation),
                                          action('VERIFY'), action('CLOSE')])
            _, result = self.run_job(value, run_id='provider-' + str(index))
            self.assertEqual(result['status'], 'PASS', identifier)

    def test_htn_sum_then_clamp_uses_real_children_and_parent_integration(self):
        root = contract([LIST_INT], INT)
        root['subtasks'] = ['sum-interface', 'clamp-interface']
        contracts = {'root': root,
                     'sum-interface': contract([LIST_INT], INT, ['list.int_sum']),
                     'clamp-interface': contract([INT], INT, ['int.clamp_nonnegative'])}
        actions = [action('DECOMPOSE', children=[
            dict(id='aggregate', description='Sum exact integer amounts', obligations=['root'], contract_ref='sum-interface'),
            dict(id='floor', description='Clamp an integer at zero', obligations=['root'], contract_ref='clamp-interface', depends_on=['aggregate'])])]
        for identifier in ['list.int_sum', 'int.clamp_nonnegative']:
            actions += [action('BIND', primitive=identifier), action('IMPLEMENT', plan=single_plan(identifier)), action('VERIFY'), action('CLOSE')]
        combined = dict(kind='primitives', steps=[
            dict(id='sum', primitive='list.int_sum', binding_node='aggregate', args=[{'input': 0}]),
            dict(id='floor', primitive='int.clamp_nonnegative', binding_node='floor', args=[{'step': 'sum'}])], output={'step': 'floor'})
        actions += [action('IMPLEMENT', plan=combined), action('VERIFY'), action('CLOSE')]
        value = job('Sum and clamp a list of integers', contracts,
                    {'sum-interface': suite([([[1, -4]], -3)]), 'clamp-interface': suite([([-3], 0)])}, actions)
        value['case_source'] = 'd1'
        runner, result = self.run_job(value)
        self.assertEqual(result['status'], 'PASS')
        targets = [r['action']['target'] for r in runner.data['records'] if r.get('action')]
        self.assertEqual(targets[1:5], ['aggregate'] * 4)
        self.assertEqual(targets[5:9], ['floor'] * 4)
        restored = runner.workspace.fork()
        restored.restore(runner.data['frontier'][0])
        self.assertEqual(restored.executor.contracts['aggregate']['inputs'], [LIST_INT])

    def test_discount_like_float_composition_not_partial_clamp_success(self):
        identifiers = ['float.subtract', 'float.divide', 'float.multiply', 'float.round', 'float.clamp_nonnegative']
        catalog, _ = registry()
        root = contract([FLOAT, FLOAT], FLOAT, identifiers)
        root['binding_contracts'] = {key: contract(catalog[key]['inputs'], catalog[key]['output'], [key]) for key in identifiers}
        steps = [dict(id='remaining', primitive=identifiers[0], args=[{'const': 100.0}, {'input': 1}]),
                 dict(id='ratio', primitive=identifiers[1], args=[{'step': 'remaining'}, {'const': 100.0}]),
                 dict(id='discounted', primitive=identifiers[2], args=[{'input': 0}, {'step': 'ratio'}]),
                 dict(id='rounded', primitive=identifiers[3], args=[{'step': 'discounted'}, {'const': 2}]),
                 dict(id='result', primitive=identifiers[4], args=[{'step': 'rounded'}])]
        actions = [action('BIND', primitive=key) for key in identifiers]
        actions += [action('IMPLEMENT', plan=dict(kind='primitives', steps=steps, output={'step': 'result'})), action('VERIFY'), action('CLOSE')]
        value = job('Apply a percent discount with Python round to 2 decimals and clamp at zero', {'root': root},
                    {'root': suite([([100.0, 20.0], 80.0), ([-10.0, 0.0], 0.0), ([10.0, 100.0], 0.0)])}, actions)
        _, result = self.run_job(value)
        self.assertEqual(result['status'], 'PASS')

    def test_d2_readonly_policy_fact_to_generic_executable_composition(self):
        query = 'order.cancellation_policy'
        keys = ['str.in_list', 'bool.choose_text', 'bool_text.pair']
        catalog, _ = registry()
        root = contract([STR], {'tuple': [BOOL, STR]}, keys)
        root['binding_contracts'] = {key: contract(catalog[key]['inputs'], catalog[key]['output'], [key]) for key in keys}
        actions = [action('REQUIRE', query=query)] + [action('BIND', primitive=key) for key in keys]
        actions += [action('IMPLEMENT', plan=dict(kind='primitives', steps=[
            dict(id='allowed', primitive=keys[0], args=[{'input': 0}, {'fact': query, 'path': ['cancellable_states']}]),
            dict(id='state', primitive=keys[1], args=[{'step': 'allowed'}, {'const': 'cancelled'}, {'input': 0}]),
            dict(id='result', primitive=keys[2], args=[{'step': 'allowed'}, {'step': 'state'}])], output={'step': 'result'})), action('VERIFY'), action('CLOSE')]
        value = job('Cancel when the registered policy allows the current state; otherwise preserve state', {'root': root},
                    {'root': {'fact_values': {query: {'version': 'd2-policy-0.1', 'cancellable_states': ['pending', 'paid']}}}},
                    actions, permissions=[query], unknowns=[query])
        value.update(case_source='d2', source_adapters={query: {'kind': 'd2-policy'}})
        _, result = self.run_job(value)
        self.assertEqual(result['status'], 'PASS')

    def test_incompatible_retrieval_abstains_instead_of_fallback(self):
        value = job('Parse a database transaction', {'root': contract([STR], INT)}, {}, [])
        runner = build_runner(self.store, value, ScriptedPolicy([]))
        found, details = CompatibleRetriever(runner.executor).for_node('root', 'int absolute database')
        self.assertEqual(found, [])
        self.assertTrue(details['abstained'])
        self.assertIsNone(details['best_of_n'])

    def test_forked_child_contracts_are_not_installed_in_parent_candidate(self):
        value = job('Sum integers', {'root': dict(contract([LIST_INT], INT), subtasks=['sum-template']),
                                    'sum-template': contract([LIST_INT], INT, ['list.int_sum'])}, {}, [])
        runner = build_runner(self.store, value, ScriptedPolicy([]))
        branch = runner.workspace.fork()
        proposal = dict(version='workspace-0.1.2', action='DECOMPOSE', target='root',
                        base_revision=branch.state['revision'], obligations=['root'], rationale='local fixture',
                        params={'children': [dict(id='new-child', description='Sum', obligations=['root'], contract_ref='sum-template')]})
        self.assertEqual(branch.apply(proposal)['gate'], 'PASS')
        self.assertIn('new-child', branch.executor.contracts)
        self.assertNotIn('new-child', runner.workspace.executor.contracts)


if __name__ == '__main__':
    unittest.main()
