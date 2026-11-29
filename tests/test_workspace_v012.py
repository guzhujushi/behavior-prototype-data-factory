"""v0.1.2 acceptance cases WRITTEN ONLY; not executed during development.

Mock state-machine cases are distinct from the opt-in real pure-worker cases.
No test in this file needs a teacher API or exports training data.
"""
import copy
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from data_factory.common.schema import digest, validate
from data_factory.common.storage import Store
from data_factory.workspace_v012 import Workspace, QueryRegistry
from data_factory.runner_v012 import SearchRunner, ScriptedPolicy, audit_checkpoint
from data_factory.scorer import progress_features, rank_progress, progress_preference
from data_factory.adapters.execution_v012 import PureExecution, d1_cases

STR, INT = {'builtin': 'str'}, {'builtin': 'int'}


def task(**changes):
    value = dict(target='root', description='Normalize an exact string', obligations=['root-rule'],
                 unknowns=[], permissions=[], catalog=[{'id': 'str.strip'}])
    value.update(changes)
    return value


def plan(primitive='str.strip', owner=None):
    step = dict(id='result', primitive=primitive, args=[{'input': 0}])
    if owner:
        step['binding_node'] = owner
    return dict(kind='primitives', steps=[step], output={'step': 'result'})


class MockExecutor:
    """State-machine fixture; its PASS is NOT evidence of real code execution."""
    name = 'explicit-mock-executor'
    mode = 'mock'

    def __init__(self):
        self.contracts = {key: {'inputs': [STR], 'output': STR} for key in ['root', 'left', 'right']}
        self.versions = {}
        self.verdict = 'PASS'
        self.execution_calls = 0

    def fingerprint(self, key):
        return digest([key, self.versions.get(key, 0), self.contracts.get(key)])

    def bind(self, node, identifier):
        if identifier != 'str.strip':
            return dict(status='FAIL', reason='Mock rejects unregistered candidate')
        return dict(status='PASS', primitive=identifier, dependency=self.fingerprint(node), reason='Mock compatibility')

    def prepare(self, node, proposed, nodes):
        used = [[s.get('binding_node', node), s['primitive']] for s in proposed['steps']]
        if any(identifier not in nodes[owner]['bindings'] for owner, identifier in used):
            return dict(status='UNKNOWN', reason='Mock binding missing')
        return dict(status='PASS', payload=copy.deepcopy(proposed), used_bindings=used,
                    dependency=self.fingerprint(node), reason='Mock staged implementation')

    def verify(self, node, implementation, obligations, facts=None):
        self.execution_calls += 1
        return dict(status=self.verdict, executed=True, obligations=list(obligations),
                    dependency=self.fingerprint(node), reason='explicit Mock observation', cases=[])


class WorkspaceFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(self.tmp.name)
        self.executor = MockExecutor()

    def workspace(self, value=None, queries=None):
        return Workspace(self.store, value or task(), 'base-0', context={'used': 'full'},
                         executor=self.executor, queries=queries)

    def act(self, workspace, kind, params=None, target='root', obligations=None):
        return workspace.apply(dict(version='workspace-0.1.2', action=kind, target=target,
            base_revision=workspace.state['revision'], params=params or {}, rationale='test fixture',
            obligations=workspace.state['nodes'][target]['obligations'] if obligations is None else obligations))

    def implement(self, workspace, target='root'):
        self.assertEqual(self.act(workspace, 'BIND', {'primitive': 'str.strip'}, target)['gate'], 'PASS')
        self.assertEqual(self.act(workspace, 'IMPLEMENT', {'plan': plan()}, target)['gate'], 'PASS')

    def children(self, workspace):
        return self.act(workspace, 'DECOMPOSE', {'children': [
            dict(id='left', description='Normalize the first part', obligations=['root-rule']),
            dict(id='right', description='Normalize the second part', obligations=['root-rule'])]})


class WorkspaceCases(WorkspaceFixture):
    def test_exact_retrieval_never_authorizes_close_any_target_name(self):
        for name in ['root', 'unrelated-task-2026', 'arbitrary-cleaner']:
            w = self.workspace(task(target=name))
            feedback = self.act(w, 'CLOSE', target=name)
            self.assertEqual(feedback['gate'], 'UNKNOWN')
            self.assertNotEqual(w.state['phase'], 'closed')
            self.assertEqual(self.executor.execution_calls, 0)

    def test_lifecycle_needs_bind_implementation_and_independent_evidence(self):
        w = self.workspace()
        self.act(w, 'BIND', {'primitive': 'str.strip'})
        self.assertEqual(w.state['nodes']['root']['bindings']['str.strip']['status'], 'Bound')
        self.assertEqual(self.act(w, 'CLOSE')['gate'], 'UNKNOWN')
        self.act(w, 'IMPLEMENT', {'plan': plan()})
        self.assertEqual(w.state['nodes']['root']['bindings']['str.strip']['status'], 'Implemented')
        self.assertEqual(self.act(w, 'CLOSE')['gate'], 'UNKNOWN')
        self.assertEqual(self.act(w, 'VERIFY')['gate'], 'PASS')
        self.assertEqual(w.state['nodes']['root']['bindings']['str.strip']['status'], 'Verified')
        self.assertEqual(self.act(w, 'CLOSE')['terminal'], 'PASS')

    def test_requirement_removal_and_undeclared_node_rejected(self):
        w = self.workspace()
        self.assertEqual(self.act(w, 'DEFER', obligations=[])['gate'], 'FAIL')
        action = dict(version='workspace-0.1.2', action='CLOSE', target='nonexistent',
                      base_revision=w.state['revision'], obligations=['root-rule'], params={}, rationale='fixture')
        self.assertEqual(w.apply(action)['gate'], 'FAIL')
        self.assertEqual(w.state['obligations'], ['root-rule'])

    def test_partial_oracle_coverage_cannot_be_counted_as_verified_progress(self):
        w = self.workspace()
        self.implement(w)
        self.executor.verify = lambda *args, **kwargs: dict(status='PASS', executed=True, obligations=[])
        before = copy.deepcopy(w.state)
        feedback = self.act(w, 'VERIFY')
        self.assertEqual(feedback['gate'], 'UNKNOWN')
        self.assertEqual(w.state['nodes']['root']['verification']['status'], 'UNKNOWN')
        features = progress_features(before, w.state, feedback, cost={'calls': 1})
        self.assertEqual(features['verified_obligations'], 0)
        self.assertNotEqual(self.act(w, 'CLOSE')['gate'], 'PASS')

    def test_missing_local_types_allow_decompose_then_query(self):
        w = self.workspace(task(unknowns=[dict(id='types', subject='input-types', kind='TYPE')]))
        self.assertEqual(self.children(w)['gate'], 'PASS')
        self.assertEqual(self.act(w, 'BIND', {'primitive': 'str.strip'}, 'left')['gate'], 'UNKNOWN')
        self.assertEqual(self.act(w, 'REQUIRE', {'query': 'input-types'})['gate'], 'UNKNOWN')
        self.assertFalse(w.state['facts'])

    def test_query_before_decompose_does_not_force_one_strategy(self):
        w = self.workspace()
        self.assertEqual(self.act(w, 'REQUIRE', {'query': 'input-shape'})['gate'], 'UNKNOWN')
        self.assertEqual(self.children(w)['gate'], 'PASS')
        self.assertTrue(any(u['status'] == 'UNKNOWN' for u in w.state['unknown_records'].values()))

    def test_true_root_topology_blocker_must_be_queried_first(self):
        sources = QueryRegistry({'policy': dict(value='two branches', source='operator', revision='1', status='PASS')})
        w = self.workspace(task(permissions=['policy'], unknowns=[dict(id='topology', subject='policy',
            necessity='REQUIRED', stages=['decompose', 'bind', 'implement', 'verify', 'close'])]), sources)
        self.assertEqual(self.children(w)['gate'], 'UNKNOWN')
        self.assertEqual(self.act(w, 'REQUIRE', {'query': 'policy'})['gate'], 'PASS')
        self.assertEqual(self.children(w)['gate'], 'PASS')

    def test_query_aliases_deduplicate_without_fabricated_fact(self):
        queries = QueryRegistry(aliases={'What Is The Input?': 'input'})
        w = self.workspace(queries=queries)
        first = self.act(w, 'REQUIRE', {'query': 'What Is The Input?'})
        second = self.act(w, 'REQUIRE', {'query': ' input '})
        self.assertEqual(first['gate'], 'UNKNOWN')
        self.assertTrue(second['duplicate_query'])
        self.assertFalse(w.state['facts'])

    def test_registered_source_requires_exact_permission(self):
        queries = QueryRegistry({'policy': dict(value=True, source='operator', revision='1', status='PASS')})
        w = self.workspace(queries=queries)
        self.assertEqual(self.act(w, 'REQUIRE', {'query': 'policy'})['gate'], 'FAIL')
        self.assertFalse(w.state['facts'])

    def test_child_unknown_does_not_block_independent_sibling(self):
        w = self.workspace()
        self.children(w)
        self.act(w, 'REQUIRE', {'query': 'left-interface'}, 'left')
        self.assertEqual(self.act(w, 'BIND', {'primitive': 'str.strip'}, 'right')['gate'], 'PASS')
        self.assertEqual(self.act(w, 'BIND', {'primitive': 'str.strip'}, 'left')['gate'], 'UNKNOWN')

    def test_decomposition_preserves_requirement_mapping_and_rejects_cycles(self):
        for children in [
            [dict(id='left', description='A', obligations=['other'])],
            [dict(id='left', description='A', obligations=['root-rule'], depends_on=['right']),
             dict(id='right', description='B', obligations=['root-rule'], depends_on=['left'])],
            [dict(id='left', description='same', obligations=['root-rule']),
             dict(id='right', description=' SAME ', obligations=['root-rule'])],
        ]:
            w = self.workspace()
            self.assertEqual(self.act(w, 'DECOMPOSE', {'children': children})['gate'], 'FAIL')
            self.assertEqual(set(w.state['nodes']), {'root'})

    def test_parent_needs_closed_children_and_integration_implementation(self):
        w = self.workspace()
        self.children(w)
        self.assertEqual(self.act(w, 'CLOSE')['gate'], 'UNKNOWN')
        for name in ['left', 'right']:
            self.implement(w, name)
            self.act(w, 'VERIFY', target=name)
            self.assertEqual(self.act(w, 'CLOSE', target=name)['gate'], 'PASS')
        self.assertEqual(self.act(w, 'CLOSE')['gate'], 'UNKNOWN')
        self.assertEqual(self.act(w, 'IMPLEMENT', {'plan': plan(owner='left')})['gate'], 'PASS')
        self.assertEqual(self.act(w, 'VERIFY')['gate'], 'PASS')
        self.assertEqual(self.act(w, 'CLOSE')['terminal'], 'PASS')

    def test_stale_code_or_contract_blocks_closed_root(self):
        w = self.workspace()
        self.implement(w)
        self.act(w, 'VERIFY')
        self.act(w, 'CLOSE')
        self.executor.versions['root'] = 2
        w.refresh()
        self.assertEqual(w.state['nodes']['root']['verification']['status'], 'STALE')
        self.assertEqual(w.state['phase'], 'open')
        self.assertEqual(self.act(w, 'CLOSE')['gate'], 'UNKNOWN')

    def test_unknown_necessity_cannot_be_downgraded_by_model(self):
        w = self.workspace(task(unknowns=[dict(subject='domain-choice', necessity='UNDETERMINED', stages=[])]))
        self.implement(w)
        self.act(w, 'VERIFY')
        self.assertEqual(self.act(w, 'CLOSE')['gate'], 'UNKNOWN')
        self.assertEqual(next(iter(w.state['unknown_records'].values()))['necessity'], 'UNDETERMINED')

    def test_verification_unknown_is_resolved_by_covered_independent_check(self):
        w = self.workspace(task(unknowns=[dict(subject='root-rule', kind='VERIFICATION', requirement_refs=['root-rule'])]))
        self.implement(w)
        self.assertEqual(self.act(w, 'VERIFY')['gate'], 'PASS')
        self.assertEqual(self.act(w, 'CLOSE')['terminal'], 'PASS')

    def test_backtrack_preserves_new_facts_and_counterexamples(self):
        query = QueryRegistry({'policy': dict(value=3, source='operator', revision='r1', status='PASS')})
        w = self.workspace(task(permissions=['policy']), query)
        self.act(w, 'BIND', {'primitive': 'str.strip'})
        checkpoint = w.checkpoint('root')
        self.act(w, 'REQUIRE', {'query': 'policy'})
        self.act(w, 'IMPLEMENT', {'plan': plan()})
        self.executor.verdict = 'FAIL'
        self.assertEqual(self.act(w, 'VERIFY')['gate'], 'FAIL')
        failures = len(w.state['failures'])
        observations = len(w.state['observations'])
        self.assertEqual(self.act(w, 'BACKTRACK', {'checkpoint': checkpoint})['gate'], 'PASS')
        self.assertIsNone(w.state['nodes']['root']['implementation'])
        self.assertTrue(w.state['facts'])
        self.assertGreaterEqual(len(w.state['failures']), failures)
        self.assertGreaterEqual(len(w.state['observations']), observations)

    def test_reliable_observation_invalidates_evidence_but_not_unrelated_sibling(self):
        w = self.workspace()
        self.children(w)
        for name in ['left', 'right']:
            self.implement(w, name)
            self.act(w, 'VERIFY', target=name)
            self.act(w, 'CLOSE', target=name)
        self.executor.versions['left'] = 1
        w.refresh()
        self.assertEqual(w.state['nodes']['left']['verification']['status'], 'STALE')
        self.assertEqual(w.state['nodes']['right']['status'], 'CLOSED')
        self.assertEqual(w.state['nodes']['right']['verification']['status'], 'PASS')

    def test_visible_projection_excludes_evaluator_and_untrusted_fact_answers(self):
        w = self.workspace()
        self.assertNotIn('cases', w.visible())
        validate('workspace_context_v012', w.visible())
        with self.assertRaises(ValueError):
            self.workspace(task(reference='hidden'))
        queries = QueryRegistry({'hidden': dict(value={'hidden_tests': ['answer']}, source='x', revision='1', status='PASS')})
        w = self.workspace(task(permissions=['hidden']), queries)
        self.act(w, 'REQUIRE', {'query': 'hidden'})
        self.assertFalse(w.state['facts'])


class SearchCases(WorkspaceFixture):
    def runner(self, actions, **limits):
        config = dict(beam_width=1, candidates_per_state=1, rollout_depth=12, max_total_calls=20)
        config.update(limits)
        return SearchRunner(self.store, task(), 'base', ScriptedPolicy(actions), executor=self.executor,
                            config=config, run_id='fixture')

    def success_actions(self):
        return [dict(action='BIND', params={'primitive': 'str.strip'}),
                dict(action='IMPLEMENT', params={'plan': plan()}), dict(action='VERIFY'), dict(action='CLOSE')]

    def test_mock_multistep_resume_has_no_new_policy_calls(self):
        runner = self.runner(self.success_actions())
        first = runner.run()
        self.assertEqual(first['status'], 'PASS')
        self.assertEqual(first['network_calls'], 0)
        self.assertFalse(first['training_eligible'])
        self.assertFalse(first['business_verified'])
        self.assertEqual(first['verification_mode'], 'mock')
        outcomes = [r['outcome'] for r in runner.data['records'] if 'outcome' in r]
        self.assertEqual(outcomes[-1], 'mock_success')
        resumed = self.runner(self.success_actions())
        def forbidden(*args, **kwargs):
            raise AssertionError('completed resume must not invoke policy')
        resumed.policy.propose = forbidden
        result = resumed.run()
        self.assertTrue(result['replay'])
        self.assertEqual(first['calls'], result['calls'])
        audit_checkpoint(self.store, resumed.data)

    def test_same_state_candidates_are_isolated_and_failed_proposals_retained(self):
        actions = [dict(action='REQUIRE', params={'query': 'missing'}),
                   dict(action='DECOMPOSE', params={'children': [dict(id='left', description='A distinct goal', obligations=['root-rule'])]})]
        runner = self.runner(actions, candidates_per_state=2, beam_width=2, max_total_calls=2)
        runner.run()
        rows = [r for r in runner.data['records'] if 'gate' in r]
        self.assertEqual(rows[0]['comparison'], rows[1]['comparison'])
        states = [self.store.read(r['after_ref']) for r in rows]
        self.assertFalse(states[0]['nodes']['root']['children'])
        self.assertTrue(states[0]['unknown_records'])
        self.assertEqual(states[1]['nodes']['root']['children'], ['left'])
        self.assertFalse(states[1]['unknown_records'])
        self.assertTrue(all(r['automatic_negative'] is False for r in rows))

    def test_malformed_candidate_consumes_budget_and_is_not_a_positive(self):
        runner = self.runner([dict(action='BIND', params={'primitive': 42})], max_total_calls=1)
        result = runner.run()
        self.assertEqual(result['calls'], 1)
        self.assertEqual(result['failures'], 1)
        self.assertNotEqual(result['status'], 'PASS')
        self.assertEqual(len(self.store.records('workspace_events')), 1)

    def test_interrupted_reservation_is_not_refunded_or_resampled(self):
        runner = self.runner(self.success_actions(), max_total_calls=1)
        runner.data.update(calls=1, tokens_charged=4096, seconds=30,
            pending=dict(sample_id=runner.signature + ':0', calls=1, tokens_reserved=4096),
            round=dict(parent_index=0, candidate_index=0, siblings=[], pool=[], parent_ref=None,
                       comparison=None, decision_budget=None))
        runner._save()
        resumed = self.runner(self.success_actions(), max_total_calls=1)
        result = resumed.run()
        self.assertEqual(result['calls'], 1)
        self.assertEqual(result['interrupted'], 1)
        self.assertEqual(result['candidates'], 0)

    def test_changed_policy_fixture_or_config_rejects_old_run_id(self):
        self.runner(self.success_actions(), max_total_calls=1).run()
        with self.assertRaises(ValueError):
            self.runner([dict(action='CLOSE')], max_total_calls=1).run()

    def test_tampered_candidate_evidence_rejected_offline(self):
        runner = self.runner(self.success_actions(), max_total_calls=1)
        runner.run()
        altered = copy.deepcopy(runner.data)
        altered['records'][0]['terminal'] = 'PASS'
        with self.assertRaises(ValueError):
            audit_checkpoint(self.store, altered)

    def test_unknown_count_is_not_a_failure_penalty(self):
        w = self.workspace()
        before = copy.deepcopy(w.state)
        self.act(w, 'REQUIRE', {'query': 'truthfully unknown'})
        f = progress_features(before, w.state, {'gate': 'PASS'}, cost={'calls': 1, 'tokens': 10, 'seconds': 1, 'money': 0})
        left = dict(id='a', comparison='same', gate='UNKNOWN', terminal='UNKNOWN', features=f, outcome='pending')
        right = copy.deepcopy(left)
        right['id'] = 'b'
        right['features']['honest_unknowns'] += 100
        self.assertEqual([r['id'] for r in rank_progress([right, left])], ['a', 'b'])
        self.assertIsNone(progress_preference(left, right))
        left['outcome'], right['outcome'] = 'mock_success', 'mock_counterexample'
        self.assertIsNone(progress_preference(left, right))
        right['comparison'] = 'other-state'
        with self.assertRaises(ValueError):
            rank_progress([left, right])


class BatchCases(unittest.TestCase):
    def test_dry_plan_never_constructs_policy_or_executor(self):
        from unittest.mock import patch
        from data_factory.workspace_batch import main
        from data_factory.common.schema import ROOT
        with TemporaryDirectory() as directory:
            output = io.StringIO()
            with patch('data_factory.workspace_batch.PureExecution', side_effect=AssertionError('no evaluator')):
                with patch('data_factory.workspace_batch.ScriptedPolicy', side_effect=AssertionError('no policy')):
                    with redirect_stdout(output):
                        status = main(['--root', directory, '--run-id', 'dry', '--dry-run',
                                       '--manifest', str(ROOT / 'examples/workspace-v012/mock-batch.json')])
            self.assertEqual(status, 0)
            result = json.loads(output.getvalue())
            self.assertFalse(result['executed'])
            self.assertEqual(result['network_calls'], 0)
            self.assertFalse((Path(directory) / 'index.sqlite').exists())


@unittest.skipUnless(sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12), 'exact CPython 3.12 provider profile required')
class IndependentExecutionCases(unittest.TestCase):
    """Actual subprocess cases for later authorization; NOT executed this session."""
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(self.tmp.name)

    def contract(self, identifier, input_type=INT, output_type=INT):
        return dict(inputs=[input_type], output=output_type, exact_domain=True,
                    allowed_primitives=[identifier], satisfied_requires=['exact_input_domain'])

    def test_same_types_do_not_prove_semantic_compatibility(self):
        executor = PureExecution(self.store, {'root': self.contract('list.int_sum', {'list': INT})})
        self.assertNotEqual(executor.bind('root', 'list.int_count')['status'], 'PASS')

    def test_independent_counterexample_catches_fixture_tested_wrong_semantics(self):
        executor = PureExecution(self.store, {'root': self.contract('int.absolute')},
            {'root': dict(covers=['root-rule'], cases=[dict(args=[-3], expected=0)])}, allow_execution=True)
        bound = executor.bind('root', 'int.absolute')
        self.assertEqual(bound['status'], 'PASS')
        nodes = {'root': dict(bindings={'int.absolute': dict(bound, status='Bound')})}
        implementation = executor.prepare('root', plan('int.absolute'), nodes)
        self.assertEqual(implementation['status'], 'PASS')
        checked = executor.verify('root', implementation, ['root-rule'])
        self.assertEqual(checked['status'], 'FAIL')
        self.assertTrue(checked['executed'])

    def test_default_disabled_execution_is_unknown_not_business_failure(self):
        executor = PureExecution(self.store, {'root': self.contract('int.absolute')})
        result = executor.verify('root', {}, ['root-rule'])
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertFalse(result['executed'])

    def test_d1_gold_validates_composition_without_recomputing_expectations(self):
        contract = self.contract('list.int_sum', {'list': INT})
        contract['allowed_primitives'].append('int.clamp_nonnegative')
        contract['binding_contracts'] = {'int.clamp_nonnegative': self.contract('int.clamp_nonnegative')}
        executor = PureExecution(self.store, {'root': contract}, {'root': d1_cases(['root-rule'])}, allow_execution=True)
        bindings = {}
        for name in contract['allowed_primitives']:
            result = executor.bind('root', name)
            self.assertEqual(result['status'], 'PASS')
            bindings[name] = dict(result, status='Bound')
        composition = dict(kind='primitives', steps=[
            dict(id='sum', primitive='list.int_sum', args=[{'input': 0}]),
            dict(id='clamp', primitive='int.clamp_nonnegative', args=[{'step': 'sum'}])], output={'step': 'clamp'})
        implementation = executor.prepare('root', composition, {'root': dict(bindings=bindings)})
        self.assertEqual(implementation['status'], 'PASS')
        self.assertEqual(executor.verify('root', implementation, ['root-rule'])['status'], 'PASS')

    def test_old_gold_cannot_verify_updated_query_fact(self):
        executor = PureExecution(self.store, {'root': self.contract('int.absolute')},
            {'root': dict(covers=['root-rule'], fact_revisions={'policy': 'old'}, cases=[dict(args=[3], expected=3)])},
            allow_execution=True)
        implementation = dict(dependency=executor.fingerprint('root'))
        checked = executor.verify('root', implementation, ['root-rule'],
            facts={'fact': dict(query='policy', revision='new', status='PASS')})
        self.assertEqual(checked['status'], 'UNKNOWN')
        self.assertFalse(checked['executed'])

    def test_supported_bir_uses_original_validator_lowerer_and_independent_cases(self):
        from behavior_proto import translate_source
        bundle, _ = translate_source('def plus_one(value: int) -> int:\n    return value + 1\n', 'operator-fixture.py')
        spec = next(iter(bundle['bcs']['functions'].values()))
        contract = dict(self.contract('int.increment'), bir_function_sha256=digest(spec),
                        bir_bcs_sha256=digest(bundle['bcs']), bir_context=bundle['bcs'])
        executor = PureExecution(self.store, {'root': contract},
            {'root': dict(covers=['root-rule'], cases=[dict(args=[0], expected=1), dict(args=[-1], expected=0)])},
            allow_execution=True, exact_fixture_domain=True)
        candidate = dict(kind='bir', bundle_ref=self.store.artifact(bundle), function='plus_one')
        implementation = executor.prepare('root', candidate, {'root': dict(bindings={})})
        self.assertEqual(implementation['status'], 'PASS')
        self.assertEqual(executor.verify('root', implementation, ['root-rule'])['status'], 'PASS')


if __name__ == '__main__':
    unittest.main()
