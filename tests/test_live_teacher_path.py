"""Written-only live-path regression. Muse runs tests/real-provider acceptance.

All HTTP below is MockTransport. Primitive BIND is checked by the real existing
Runtime/executor. Only the explicitly named final test enables a local worker.
"""
import copy
import sys
import unittest
from unittest.mock import patch

import httpx

from data_factory.common.client import Client
from data_factory.common.schema import canonical, digest, parse
from data_factory.teacher_schema import exploration_schema, validate_exploration
from data_factory.teacher_client import ExplorationClient
from data_factory.teacher_harness import TeacherHarness
from data_factory.protocol_suite import run_arm
from tests import test_protocol_direction_v012 as fixtures


class SequenceProducer:
    mode, name = 'mock', 'live-path-sequence-fixture'
    def __init__(self, outputs):
        self.outputs, self.views, self.index = copy.deepcopy(outputs), [], 0
        self.fingerprint = digest(outputs)
    def propose(self, visible, **kwargs):
        self.views.append(copy.deepcopy(visible))
        result = self.outputs[self.index]
        self.index += 1
        result = copy.deepcopy(result)
        if result.get('kind') == 'workspace_action':
            result['action']['base_revision'] = visible['base_revision']
        return dict(data=result, transport='mock', usage={'total_tokens': 0, 'money': 0})


class LivePathCases(unittest.TestCase):
    setUp = fixtures.ProtocolCases.setUp
    visible = fixtures.ProtocolCases.visible

    def action(self, kind, params=None):
        return dict(kind='workspace_action', action=dict(version='workspace-0.1.2', action=kind,
            target=self.target, base_revision=self.visible()['base_revision'], obligations=['root'],
            params=params or {}, rationale='explicit local fixture'))

    def plan(self):
        return dict(kind='primitives', steps=[
            dict(id='sum', primitive='list.int_sum', args=[{'input': 0}]),
            dict(id='clamp', primitive='int.clamp_nonnegative', args=[{'step': 'sum'}])], output={'step': 'clamp'})

    def config(self, *, execute=False):
        return dict(execution_enabled=execute, trusted_fixture_domain=True,
            search=dict(beam_width=1, candidates_per_state=1, rollout_depth=8, max_total_calls=8, max_actions=8))

    def harness(self, producer, **kwargs):
        return TeacherHarness(self.store, producer, self.job['trusted_contracts'], tool_permissions=(),
                              allow_suggestions=False, exact_fixture_domain=True, **kwargs)

    def test_all_tools_disabled_schema_still_accepts_real_bir_body(self):
        body = dict(kind='bir_body', candidate_id='valid', target=self.target,
                    function=self.function, body=self.body)
        spec = exploration_schema([], allow_suggestions=False)
        self.assertEqual(validate_exploration(body, spec), body)
        self.assertEqual(validate_exploration(self.action('IMPLEMENT', {'plan': self.plan()}), spec)['kind'], 'workspace_action')

    def test_dag_input_reference_does_not_become_a_bir_expression(self):
        candidate = dict(kind='bir_body', candidate_id='wrong-grammar', target=self.target,
            function=self.function, body=[dict(op='return', value={'input': 0})])
        with self.assertRaises(ValueError) as caught:
            validate_exploration(candidate, exploration_schema([]))
        self.assertIn('BIR', caught.exception.details['hint'])
        self.assertIn('body', caught.exception.details['field'])

    def test_wrapped_tool_error_is_in_the_next_actual_wire_prompt(self):
        sent = []
        final = self.action('DEFER')
        wrapped = {'tool_call': {'call_id': 'one', 'tool': 'list_bir_capabilities', 'arguments': {}}}
        def respond(request):
            sent.append(parse(request.content.decode()))
            output = wrapped if len(sent) == 1 else final
            return httpx.Response(200, json={'usage': {'total_tokens': 7}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': canonical(output)}}]})
        config = dict(network_enabled=True, fixture_transport=True, max_total_calls=2, max_paid_budget=0,
            versions={}, routing={'high_level_decomposition': 'fixture'}, providers={'fixture':
                dict(base_url='https://fixture.invalid/v1', model='fixture')})
        producer = ExplorationClient(Client(config, self.store, transport=httpx.MockTransport(respond)), allow_network=True)
        harness = self.harness(producer)
        response = harness.propose(self.visible(), sample_id='feedback', candidate_index=0, call_index=0)
        self.assertEqual(response['data']['action'], 'DEFER')
        second = parse(sent[1]['messages'][1]['content'])
        previous = second['exploration']['history'][-1]['error']
        self.assertEqual(previous['stage'], 'client.response')
        self.assertIn('do not wrap', previous['reason'])
        self.assertEqual(previous['details']['actual'], wrapped)
        self.assertEqual(response['exploration_counts']['known_tokens'], 14)
        self.assertEqual(response['exploration_counts']['missing_usage'], 0)
        self.assertIn('"kind":"tool_call"', sent[0]['messages'][0]['content'])
        self.assertEqual(len(sent), 2)
        from data_factory.teacher_live_evidence import summarize_live_store
        evidence = summarize_live_store(self.store)
        self.assertEqual(evidence['ledger_reservations'], 2)
        self.assertEqual(evidence['fixture_http_started'], 2)
        self.assertEqual(evidence['real_http_started'], 0)
        self.assertEqual(evidence['protocol_passes'], 1)

    def test_store_model_budget_survives_new_samples_and_harness_restart(self):
        producer = SequenceProducer([self.action('DEFER'), self.action('DEFER')])
        harness = self.harness(producer, limits={'max_global_model_calls': 2})
        for identifier in ('one', 'two'):
            harness.propose(self.visible(), sample_id=identifier, candidate_index=0, call_index=0)
        restarted = self.harness(producer, limits={'max_global_model_calls': 2})
        with patch.object(producer, 'propose', side_effect=AssertionError('must stop before producer')):
            result = restarted.propose(self.visible(), sample_id='three', candidate_index=0, call_index=0)
            self.assertEqual(result['data']['action'], 'DEFER')
            self.assertEqual(result['generated_by'], 'harness')
            self.assertEqual(result['budget_stop']['model_reserved'], 2)
            self.assertEqual(result['exploration_counts']['model_calls'], 0)
            replay = restarted.propose(self.visible(), sample_id='three', candidate_index=0, call_index=0)
            self.assertTrue(replay['replay'])
        reservations = [row for row in self.store.records('raw') if row.get('kind') == 'teacher-global-model-reservation']
        self.assertEqual(len(reservations), 2)

    def test_consumed_client_ledger_stops_without_a_thirteenth_attempt(self):
        config = dict(network_enabled=False, versions={}, max_total_calls=1, max_paid_budget=0,
            routing={'high_level_decomposition': 'fixture'}, providers={'fixture': dict(model='fixture')})
        producer = ExplorationClient(Client(config, self.store), allow_network=True)
        with self.store.connect() as db:
            db.execute('INSERT INTO ledger(endpoint,cost) VALUES(?,?)', ('local-prior-attempt-fixture', 0))
        harness = self.harness(producer)
        with patch.object(producer, 'propose', side_effect=AssertionError('no call after ledger exhaustion')):
            response = harness.propose(self.visible(), sample_id='ledger-full', candidate_index=0, call_index=0)
        self.assertEqual(response['data']['action'], 'DEFER')
        self.assertEqual(response['budget_stop']['http_consumed'], 1)
        self.assertEqual(response['exploration_counts']['model_calls'], 0)

    def test_missing_primitives_are_formally_bound_then_implemented_without_extra_model_calls(self):
        producer = SequenceProducer([self.action('IMPLEMENT', {'plan': self.plan()})])
        harness = self.harness(producer, limits={'max_global_model_calls': 1})
        result = run_arm(self.store, self.job, 'teacher_without_example', self.config(), producer=harness,
                         run_id='formal-prerequisites')
        records = self.store.records('workspace_events')
        records.sort(key=lambda row: len(self.store.read(row['before_ref'])['history']))
        self.assertEqual([row['action']['action'] for row in records], ['BIND', 'BIND', 'IMPLEMENT', 'DEFER'])
        self.assertEqual([row['gate'] for row in records[:3]], ['PASS', 'PASS', 'PASS'])
        self.assertEqual([row['action']['params']['primitive'] for row in records[:2]], ['list.int_sum', 'int.clamp_nonnegative'])
        self.assertEqual(producer.index, 1)
        self.assertFalse(result['executed'])
        self.assertEqual(result['result']['exploration_model_calls'], 1)
        self.assertTrue(all(row['training_eligible'] is False for row in records))
        from data_factory.teacher_live_evidence import summarize_live_store
        evidence = summarize_live_store(self.store)
        self.assertEqual(evidence['automatic_formal_actions'], 4)
        self.assertEqual(evidence['workspace_gate_passes'], 3)
        self.assertFalse(evidence['business_verified'])
        self.assertEqual(evidence['last_stop']['stage'], 'global-model-budget')
        with patch.object(producer, 'propose', side_effect=AssertionError('no model resample on replay')):
            replay = run_arm(self.store, self.job, 'teacher_without_example', self.config(), producer=harness,
                             run_id='formal-prerequisites')
        self.assertTrue(replay['result']['replay'])
        self.assertEqual(len(self.store.records('workspace_events')), 4)

    def test_formal_bind_failure_prevents_implement_and_reaches_the_next_teacher_prompt(self):
        job = copy.deepcopy(self.job)
        job['trusted_contracts'][self.target]['binding_contracts']['list.int_sum']['inputs'] = [{'builtin': 'str'}]
        producer = SequenceProducer([self.action('IMPLEMENT', {'plan': self.plan()}), self.action('DEFER')])
        harness = TeacherHarness(self.store, producer, job['trusted_contracts'], tool_permissions=(),
                                 allow_suggestions=False, exact_fixture_domain=True)
        run_arm(self.store, job, 'teacher_without_example', self.config(), producer=harness, run_id='bind-rejected')
        records = self.store.records('workspace_events')
        self.assertNotIn('IMPLEMENT', [row['action']['action'] for row in records])
        self.assertTrue(any(row['action']['action'] == 'BIND' and row['gate'] != 'PASS' for row in records))
        feedback = producer.views[1]['workflow_feedback']
        self.assertEqual(feedback['binding_action']['params']['primitive'], 'list.int_sum')
        self.assertIn('did not pass', feedback['reason'])
        self.assertEqual(feedback['original_candidate']['plan'], self.plan())

    @unittest.skipUnless(sys.version_info[:2] == (3, 12), 'frozen acceptance environment is CPython 3.12')
    def test_future_independent_primitive_execution_after_formal_bindings(self):
        # Future authorized test: uses existing literal Oracle and pure worker.
        class FreshActions(SequenceProducer):
            def propose(inner, visible, **kwargs):
                response = super().propose(visible, **kwargs)
                response['data']['action']['base_revision'] = visible['base_revision']
                return response
        producer = FreshActions([self.action('IMPLEMENT', {'plan': self.plan()}), self.action('VERIFY'), self.action('CLOSE')])
        result = run_arm(self.store, self.job, 'teacher_without_example', self.config(execute=True),
            producer=self.harness(producer), allow_execution=True, run_id='future-independent-success')
        self.assertTrue(result['result']['business_verified'])
        self.assertTrue(result['executed'])
        self.assertEqual(producer.index, 3)
        self.assertEqual(result['result']['action_counts'], {'BIND': 2, 'IMPLEMENT': 1, 'VERIFY': 1, 'CLOSE': 1})

if __name__ == '__main__':
    unittest.main()
