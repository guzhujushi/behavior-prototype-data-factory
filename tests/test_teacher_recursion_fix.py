"""Written-only regression for the pre-HTTP harness cycle. Muse runs acceptance.

HTTP here is MockTransport only; no real teacher, worker or export is needed.
"""
import copy
import unittest
from tempfile import TemporaryDirectory

import httpx

from data_factory.common.client import Client
from data_factory.common.feedback import ProposalError
from data_factory.common.schema import canonical, parse, validate
from data_factory.common.storage import Store
from data_factory.runner_v012 import WorkspacePolicy
from data_factory.protocol_teacher import ProtocolTeacher
from data_factory.teacher_client import ExplorationClient
from data_factory.teacher_harness import TeacherHarness
from tests import test_protocol_direction_v012 as fixtures


class TeacherRecursionCases(unittest.TestCase):
    setUp = fixtures.ProtocolCases.setUp
    visible = fixtures.ProtocolCases.visible

    def final(self):
        visible = self.visible()
        return dict(kind='workspace_action', action=dict(version='workspace-0.1.2', action='DEFER',
            target=self.target, base_revision=visible['base_revision'], obligations=['root'], params={},
            rationale='local fixture response, not business evidence'))

    def errors(self, store=None):
        return [row for row in (store or self.store).records('raw') if row.get('kind') == 'teacher-model-error']

    def test_input_validation_error_does_not_insert_its_prompt_into_its_own_history(self):
        views = []
        class RejectLegacyInput:
            name, mode, fingerprint = 'legacy-schema-rejection-fixture', 'mock', 'v1'
            def propose(inner, visible, **kwargs):
                views.append(visible)
                # Matches the acceptance driver's old WorkspacePolicy failure:
                # its closed context schema rejects protocol/exploration keys.
                validate('workspace_context_v012', visible)
                raise AssertionError('the enriched input must be rejected by the old schema')
        harness = TeacherHarness(self.store, RejectLegacyInput(), self.job['trusted_contracts'],
                                 limits={'max_model_calls': 1})
        with self.assertRaises(ProposalError):
            harness.propose(self.visible(), sample_id='schema-rejection', candidate_index=0, call_index=0)
        receipt = harness.receipt('schema-rejection')
        state = self.store.read(receipt['checkpoint_ref'])
        self.assertIsNone(state['pending'])
        self.assertEqual(state['missing_usage'], 1)
        self.assertEqual(state['model_calls'], 1)
        self.assertEqual(state['history'][0]['error']['error_type'], 'SchemaError')
        # Before the fix these were the same mutable history list. save() then
        # recursed in storage.safe.inspect before any HTTP attempt existed.
        self.assertEqual(views[0]['exploration']['history'], [])
        actual = state['history'][0]['error']['details']['actual']
        self.assertEqual(actual['exploration']['history'], [])
        canonical(state)
        errors = self.errors()
        trace = self.store.read(errors[0]['traceback_ref'])
        self.assertTrue(any(frame['function'] == 'validate' for frame in trace['frames']))
        self.assertTrue(all(set(frame) == {'file', 'line', 'function'} for frame in trace['frames']))
        self.assertNotIn('locals', canonical(trace))
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM ledger').fetchone()[0], 0)

    def test_caller_mutation_cannot_change_a_settled_error_snapshot(self):
        saved = []
        class Reject:
            mode, fingerprint = 'mock', 'snapshot-v1'
            def propose(inner, visible, **kwargs):
                saved.append(visible)
                validate('workspace_context_v012', visible)
        harness = TeacherHarness(self.store, Reject(), self.job['trusted_contracts'], limits={'max_model_calls': 1})
        with self.assertRaises(ProposalError):
            harness.propose(self.visible(), sample_id='snapshot', candidate_index=0, call_index=0)
        ref = harness.receipt('snapshot')['checkpoint_ref']
        before = self.store.read(ref)
        saved[0]['exploration']['history'].append({'caller_mutation': True})
        self.assertEqual(self.store.read(ref), before)

    def test_timeout_is_recorded_and_a_later_budgeted_proposal_can_finish(self):
        final = self.final()
        class TimeoutThenReply:
            mode, fingerprint = 'mock', 'timeout-fixture-v1'
            def propose(inner, visible, **kwargs):
                if kwargs['call_index'] == 0:
                    raise TimeoutError('local injected timeout; no HTTP was attempted')
                return dict(data=copy.deepcopy(final), transport='mock', usage={'total_tokens': 0})
        harness = TeacherHarness(self.store, TimeoutThenReply(), self.job['trusted_contracts'],
                                 limits={'max_model_calls': 2})
        response = harness.propose(self.visible(), sample_id='timeout', candidate_index=0, call_index=0)
        self.assertEqual(response['data']['action'], 'DEFER')
        self.assertEqual(response['exploration_counts']['model_calls'], 2)
        self.assertEqual(response['exploration_counts']['missing_usage'], 1)
        self.assertEqual(self.errors()[0]['error']['category'], 'INFRASTRUCTURE_ERROR')
        state = self.store.read(harness.receipt('timeout')['checkpoint_ref'])
        self.assertEqual(state['history'][0]['error']['error_type'], 'TimeoutError')
        self.assertIsNone(state['pending'])

    def test_a_producer_recursion_error_is_infrastructure_and_has_forensic_frames(self):
        class Broken:
            mode, fingerprint = 'mock', 'injected-recursion-v1'
            def propose(inner, visible, **kwargs):
                raise RecursionError('local injected recursion failure')
        harness = TeacherHarness(self.store, Broken(), self.job['trusted_contracts'], limits={'max_model_calls': 1})
        with self.assertRaises(ProposalError):
            harness.propose(self.visible(), sample_id='recursion', candidate_index=0, call_index=0)
        error = self.errors()[0]
        self.assertEqual(error['error']['category'], 'INFRASTRUCTURE_ERROR')
        self.assertEqual(self.store.read(error['traceback_ref'])['error_type'], 'RecursionError')
        self.assertIsNone(self.store.read(harness.receipt('recursion')['checkpoint_ref'])['pending'])

    def test_authorized_legacy_policies_use_exploration_input_and_output_protocol(self):
        for policy_type in (WorkspacePolicy, ProtocolTeacher):
            for model in ('qwen', 'deepseek-chat'):
                for full in (False, True):
                    with self.subTest(policy=policy_type.__name__, model=model, full=full), TemporaryDirectory() as directory:
                        store, bodies = Store(directory), []
                        final = self.final()
                        def respond(request):
                            bodies.append(parse(request.content.decode()))
                            return httpx.Response(200, json={'model': model, 'usage': {'total_tokens': 7},
                                'choices': [{'finish_reason': 'stop', 'message': {'content': canonical(final)}}]})
                        # Keep this protocol test in EXPLORE; a one-call budget
                        # correctly enters COMMIT and disables tools in both arms.
                        config = dict(network_enabled=True, fixture_transport=True, max_retries=0,
                            max_total_calls=12, max_paid_budget=0, versions={},
                            routing={'high_level_decomposition': 'fixture'},
                            providers={'fixture': dict(base_url='https://fixture.invalid/v1', model=model)})
                        policy = policy_type(Client(config, store, transport=httpx.MockTransport(respond)), allow_network=True)
                        harness = TeacherHarness(store, policy, self.job['trusted_contracts'],
                            tool_permissions=None if full else (), allow_suggestions=full)
                        self.assertIsInstance(harness.producer, ExplorationClient)
                        self.assertEqual(harness.adapted_from, policy_type.__name__)
                        response = harness.propose(self.visible(), sample_id='local-reply', candidate_index=0, call_index=0)
                        self.assertEqual(response['data']['action'], 'DEFER')
                        self.assertEqual(len(bodies), 1)
                        sent = parse(bodies[0]['messages'][1]['content'])
                        self.assertEqual(sent['exploration']['mode'], 'EXPLORE')
                        # Structured JSON carries the response schema once in
                        # the system message, including the enabled tool branch.
                        wire_schema = parse(bodies[0]['messages'][0]['content'].rsplit(
                            '\nRequired JSON Schema:\n', 1)[1])
                        tool_names = {
                            tool['properties']['tool']['const']
                            for branch in wire_schema['oneOf']
                            for tool in branch.get('oneOf', [])
                            if tool.get('properties', {}).get('kind', {}).get('const') == 'tool_call'
                        }
                        self.assertEqual(bool(tool_names), full)
                        self.assertEqual(set(sent['exploration']['enabled_tools']), tool_names)
                        self.assertNotIn('tools', sent['exploration'])
                        self.assertIn('teacher', bodies[0]['messages'][0]['content'].lower())
                        self.assertEqual(self.errors(store), [])
                        replay = harness.propose(self.visible(), sample_id='local-reply', candidate_index=0, call_index=0)
                        self.assertTrue(replay['replay'])
                        self.assertEqual(len(bodies), 1)

    def test_legacy_adaptation_does_not_enable_a_disabled_network(self):
        config = dict(network_enabled=False, versions={}, max_total_calls=1, max_paid_budget=0,
            routing={'high_level_decomposition': 'fixture'}, providers={'fixture': dict(model='fixture')})
        policy = WorkspacePolicy(Client(config, self.store), allow_network=True)
        harness = TeacherHarness(self.store, policy, self.job['trusted_contracts'])
        self.assertFalse(harness.producer.client.config['network_enabled'])

if __name__ == '__main__':
    unittest.main()
