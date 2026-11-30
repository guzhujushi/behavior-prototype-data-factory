"""Written-only follow-up cases. No live teacher or paid API is required."""
import copy
import unittest
from unittest.mock import patch

from data_factory.common.feedback import ProposalError
from data_factory.common.schema import validate
from data_factory.protocol_assembly import assemble_action
from data_factory.teacher_budget import commit_reserve
from data_factory.teacher_candidates import candidate_key, resolve_candidate
from data_factory.teacher_harness import TeacherHarness
from data_factory.teacher_schema import exploration_schema, validate_exploration
from data_factory.teacher_tools import TeacherTools
from tests import test_teacher_exploration_v012 as fixtures
from tests import test_live_teacher_path as live


class CandidateFollowupCases(unittest.TestCase):
    setUp = fixtures.ExplorationCases.setUp
    visible = fixtures.ExplorationCases.visible
    candidate = fixtures.ExplorationCases.candidate
    final = fixtures.ExplorationCases.final
    plan = live.LivePathCases.plan

    def tools(self, scope='followup'):
        return TeacherTools(self.store, self.visible(), self.job['trusted_contracts'], scope=scope)

    def reference(self, identifier):
        action = self.final()['action']
        action.update(action='IMPLEMENT', params={'candidate_id': identifier})
        return dict(kind='workspace_action', action=action)

    def test_bir_identity_ignores_alias_and_statement_ids_but_preserves_values(self):
        one = self.candidate('one')
        two = self.candidate('two')
        two['body'][0]['id'] = 'different-tool-assigned-id'
        self.assertEqual(candidate_key(one), candidate_key(two))
        # Metadata-looking fields inside executable constants are still data.
        one['body'] = [{'op': 'return', 'value': {'const': {'id': 'one'}}}]
        two['body'] = [{'op': 'return', 'value': {'const': {'id': 'two'}}}]
        self.assertNotEqual(candidate_key(one), candidate_key(two))

    def test_bir_alias_index_has_one_content_and_two_ids(self):
        tools = self.tools()
        tools.register_candidate(self.candidate('one'))
        tools.register_candidate(self.candidate('two'))
        index = tools.candidate_index()
        self.assertEqual(len(index), 1)
        self.assertEqual(set(index[0]['aliases']), {'one', 'two'})
        self.assertEqual(tools.candidate('two')['candidate_id'], 'two')
        changed = self.candidate('one', body=[{'op': 'return', 'value': {'const': 123}}])
        with self.assertRaises(ValueError):
            tools.register_candidate(changed)

    def test_dag_identity_normalizes_step_names_without_changing_wiring(self):
        one = dict(target=self.target, candidate_id='one', plan=self.plan())
        two = copy.deepcopy(one)
        two['candidate_id'] = 'two'
        two['plan']['steps'][0]['id'] = 'renamed'
        two['plan']['steps'][1]['args'] = [{'step': 'renamed'}]
        self.assertEqual(candidate_key(one), candidate_key(two))
        two['plan']['steps'][1]['args'] = [{'input': 0}]
        self.assertNotEqual(candidate_key(one), candidate_key(two))

    def test_commit_reference_is_outer_only_and_bir_still_assembles(self):
        tools = self.tools()
        tools.register_candidate(self.candidate('chosen'))
        output = self.reference('chosen')
        validate_exploration(output, exploration_schema(commit=True, candidate_ids=['chosen']))
        with self.assertRaises(ValueError):
            validate('workspace_action_v012', output['action'])
        resolved = resolve_candidate(output['action'], tools, self.visible())
        validate('protocol_body_v012', resolved)
        action = assemble_action(resolved, self.job['trusted_contracts'])
        self.assertEqual(action['params']['plan']['kind'], 'bir')

    def test_plan_reference_retains_formal_bind_prerequisites(self):
        tools = self.tools()
        tools.register_plan(dict(target=self.target, candidate_id='plan', plan=self.plan()))
        resolved = resolve_candidate(self.reference('plan')['action'], tools, self.visible())
        validate('workspace_action_v012', resolved)
        harness = TeacherHarness(self.store, fixtures.ScriptedExplorer([]), self.job['trusted_contracts'])
        first = harness.actions.submit(resolved, self.visible(), sample_id='intent')
        self.assertEqual(first['action'], 'BIND')
        self.assertEqual(first['params']['primitive'], 'list.int_sum')

    def test_reference_cannot_cross_session_target_revision_or_override_body(self):
        tools = self.tools()
        tools.register_candidate(self.candidate('chosen'))
        action = self.reference('chosen')['action']
        with self.assertRaises(PermissionError):
            resolve_candidate(action, self.tools('other-session'), self.visible())
        with self.assertRaises(PermissionError):
            resolve_candidate(dict(action, base_revision='stale'), tools, self.visible())
        with self.assertRaises(ValueError):
            resolve_candidate(dict(action, params={'candidate_id': 'chosen', 'body': []}), tools, self.visible())
        foreign = self.candidate('foreign')
        foreign['target'] = 'different-node'
        with self.assertRaises(PermissionError):
            tools.register_candidate(foreign)

    def test_normalized_precheck_cache_registers_alias_and_charges_zero(self):
        tools = self.tools()
        data = dict(candidate_id='one', validation={'status': 'PASS'}, submitted=False, independent_evidence=False)
        call = dict(kind='tool_call', tool='validate_body', arguments={'candidate': self.candidate('one')}, call_id='one')
        with patch.object(tools, '_dispatch', return_value=data) as dispatch:
            tools.call(call)
            second = dict(call, call_id='two', arguments={'candidate': self.candidate('two')})
            self.assertTrue(tools.cached(second))
            result = tools.call(second)
        self.assertEqual(dispatch.call_count, 1)
        self.assertEqual(result['data']['candidate_id'], 'two')
        self.assertEqual(tools.candidate('two')['candidate_id'], 'two')
        record = self.store.get('raw', tools._key('tool', 'two'))
        self.assertEqual(record['charged_cost']['calls'], 0)
        self.assertEqual(record['charged_cost']['units'], 0)
        self.assertTrue(record['cache_hit'])

    def test_commit_reuses_candidate_without_exploration_tools(self):
        class Explorer(fixtures.ScriptedExplorer):
            def propose(inner, visible, **kwargs):
                inner.views.append(copy.deepcopy(visible))
                output = self.reference('chosen') if visible['exploration']['mode'] == 'COMMIT' else self.candidate('chosen')
                return dict(data=output, usage={'total_tokens': 0}, transport='mock')
        producer = Explorer([])
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'])
        result = harness.propose(self.visible(), sample_id='commit', candidate_index=0, call_index=0)
        self.assertEqual(result['data']['version'], 'protocol-body-0.1.2')
        self.assertEqual(result['generated_by'], 'teacher')
        self.assertEqual(result['exploration_counts']['candidates'], 1)
        self.assertEqual(producer.views[-1]['exploration']['enabled_tools'], [])
        self.assertEqual(producer.views[-1]['exploration']['mode'], 'COMMIT')

    def test_reserve_uses_public_implementation_presence(self):
        visible = self.visible()
        before = commit_reserve(visible)
        visible['nodes'][self.target]['implementation_present'] = True
        self.assertEqual(commit_reserve(visible), before - 1)

    def test_budget_overrun_cannot_be_returned_as_successful_formal_action(self):
        producer = fixtures.ScriptedExplorer([self.final()])
        original = producer.propose
        def expensive(*args, **kwargs):
            response = original(*args, **kwargs)
            response['usage'] = {'total_tokens': 33}
            return response
        with patch.object(producer, 'propose', side_effect=expensive):
            harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'],
                limits={'max_tokens': 32, 'token_reservation': 1})
            with self.assertRaises(ProposalError) as caught:
                harness.propose(self.visible(), sample_id='overrun', candidate_index=0, call_index=0)
        self.assertEqual(caught.exception.feedback['category'], 'HARNESS_BUDGET')
        self.assertEqual(caught.exception.feedback['exploration_counts']['known_tokens'], 33)

    def test_crash_after_settlement_recovers_formal_output_without_resampling(self):
        producer = fixtures.ScriptedExplorer([self.final()])
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'])
        commit = self.store.commit
        def interrupt_final_checkpoint(head, previous, value):
            if value.get('status') == 'FINAL':
                raise KeyboardInterrupt('fixture: settlement durable, checkpoint not written')
            return commit(head, previous, value)
        with patch.object(self.store, 'commit', side_effect=interrupt_final_checkpoint):
            with self.assertRaises(KeyboardInterrupt):
                harness.propose(self.visible(), sample_id='after-settlement', candidate_index=0, call_index=0)
        resumed = TeacherHarness(self.store, producer, self.job['trusted_contracts'])
        result = resumed.propose(self.visible(), sample_id='after-settlement', candidate_index=0, call_index=0)
        self.assertEqual(len(producer.views), 1)
        self.assertEqual(result['exploration_counts']['model_calls'], 1)
        self.assertEqual(result['exploration_counts']['known_tokens'], 0)
        self.assertEqual(result['exploration_counts']['tokens'], 0)
        self.assertEqual(result['generated_by'], 'teacher')
        settlements = [row for row in self.store.records('raw') if row.get('kind') == 'teacher-model-settlement']
        self.assertEqual(len(settlements), 1)
        self.assertAlmostEqual(result['exploration_counts']['seconds'], settlements[0]['seconds'])

    def test_live_fact_query_is_not_cached_and_unknown_remains_unknown(self):
        from data_factory.workspace_v012 import QueryRegistry
        visible = self.visible()
        visible['permissions'] = ['public-policy']
        source = dict(value=None, source='operator', revision='one', status='UNKNOWN')
        queries = QueryRegistry({'public-policy': source})
        tools = TeacherTools(self.store, visible, self.job['trusted_contracts'], scope='query', queries=queries)
        call = dict(kind='tool_call', call_id='first', tool='get_task_fact',
                    arguments=dict(target=self.target, query='public-policy'))
        first = tools.call(call)
        self.assertEqual(first['data']['observation']['status'], 'UNKNOWN')
        queries.sources['public-policy'] = dict(source, status='PASS', revision='two', value='operator fact')
        second = tools.call(dict(call, call_id='second'))
        self.assertEqual(second['data']['observation']['revision'], 'two')
        self.assertFalse(second['data']['merged'])
        self.assertEqual(queries.reads, 2)

    def test_mock_wire_has_lightweight_menu_for_both_transports_and_commit(self):
        import httpx
        from data_factory.common.client import Client
        from data_factory.common.schema import canonical, parse
        from data_factory.teacher_client import ExplorationClient
        for native, commit in ((False, False), (True, False), (True, True)):
            with self.subTest(native=native, commit=commit):
                bodies = []
                def respond(request):
                    bodies.append(parse(request.content.decode()))
                    return httpx.Response(200, json=dict(usage={'total_tokens': 0}, choices=[
                        dict(finish_reason='stop', message=dict(content=canonical(self.final()))) ]))
                config = dict(network_enabled=True, fixture_transport=True, max_total_calls=10,
                    max_paid_budget=0, max_retries=0, versions={}, routing={'high_level_decomposition': 'fixture'},
                    providers={'fixture': dict(base_url='https://fixture.invalid/v1', model='fixture')})
                producer = ExplorationClient(Client(config, self.store, transport=httpx.MockTransport(respond)),
                    allow_network=True, native_tools=native)
                menu = [] if commit else self.tools().definitions()
                visible = dict(self.visible(), exploration=dict(tools=menu, mode='COMMIT' if commit else 'EXPLORE',
                    response_schema=exploration_schema([row['function']['name'] for row in menu], commit=commit), history=[]))
                producer.propose(visible, sample_id='wire-' + str(native) + str(commit), candidate_index=0, call_index=0)
                wire = parse(bodies[0]['messages'][1]['content'])['exploration']
                self.assertNotIn('tools', wire)
                self.assertNotIn('response_schema', wire)
                self.assertEqual(wire['mode'], 'COMMIT' if commit else 'EXPLORE')
                self.assertEqual(wire['enabled_tools'], [row['function']['name'] for row in menu])
                if commit:
                    self.assertNotIn('tools', bodies[0])

    def test_no_http_entry_has_zero_tokens_but_keeps_model_reservation(self):
        from data_factory.common.client import ClientError
        class NoHttp:
            mode, fingerprint, client = 'mock', 'no-http-fixture', None
            def propose(inner, visible, **kwargs):
                raise ClientError('credential missing')
            def receipt(inner, attempt_id):
                return dict(request_hash='instrumented-no-http')
        harness = TeacherHarness(self.store, NoHttp(), self.job['trusted_contracts'])
        with self.assertRaises(ProposalError) as caught:
            harness.propose(self.visible(), sample_id='no-http', candidate_index=0, call_index=0)
        self.assertEqual(caught.exception.feedback['category'], 'CONFIGURATION_BLOCKED')
        counts = caught.exception.feedback['exploration_counts']
        self.assertEqual(counts['tokens'], 0)
        self.assertEqual(counts['network_calls'], 0)
        self.assertEqual(counts['model_calls'], 1)
        self.assertEqual(harness.model_budget.remaining(), 11)

    def test_dag_precheck_cache_reuses_content_and_registers_new_alias(self):
        tools = self.tools()
        args = dict(target=self.target, candidate_id='one', plan=self.plan())
        call = dict(kind='tool_call', tool='validate_primitive_plan', call_id='one', arguments=args)
        data = dict(candidate_id='one', preparation={'status': 'PASS'}, submitted=False, independent_evidence=False)
        with patch.object(tools, '_dispatch', return_value=data) as dispatch:
            tools.call(call)
            second = dict(call, call_id='two', arguments=dict(args, candidate_id='two'))
            result = tools.call(second)
        self.assertEqual(dispatch.call_count, 1)
        self.assertEqual(result['data']['candidate_id'], 'two')
        self.assertEqual(tools.candidate('two')['plan'], self.plan())

    def test_reference_schema_keeps_core_obligation_constraints(self):
        output = self.reference('chosen')
        output['action']['obligations'] *= 2
        with self.assertRaises(ValueError):
            validate_exploration(output, exploration_schema(commit=True, candidate_ids=['chosen']))

    def test_failed_dag_preflight_keeps_structured_feedback_without_staging(self):
        tools = self.tools()
        identifier = next(iter(self.contract['allowed_primitives']))
        args = dict(target=self.target, candidate_id='invalid-forward', plan=dict(kind='primitives',
            steps=[dict(id='one', primitive=identifier, args=[{'step': 'future'}])], output={'step': 'one'}))
        result = tools.call(dict(kind='tool_call', call_id='invalid-forward', tool='validate_primitive_plan', arguments=args))
        self.assertIsNotNone(result['data'])
        self.assertFalse(result['data']['submitted'])
        self.assertFalse(result['data']['independent_evidence'])
        self.assertNotEqual(result['data']['preparation']['status'], 'PASS')
        self.assertTrue(result['data']['preparation']['binding_checks'])
        self.assertEqual(tools.candidate_index(), [])
        self.assertFalse(self.visible()['nodes'][self.target]['primitives'])

    def test_harness_passes_invalid_dag_to_structured_preflight(self):
        identifier = next(iter(self.contract['allowed_primitives']))
        call = dict(kind='tool_call', call_id='invalid', tool='validate_primitive_plan', arguments=dict(
            target=self.target, candidate_id='invalid', plan=dict(kind='primitives',
            steps=[dict(id='one', primitive=identifier, args=[{'step': 'future'}])], output={'step': 'one'})))
        producer = fixtures.ScriptedExplorer([call, self.final()])
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'], exact_fixture_domain=True)
        result = harness.propose(self.visible(), sample_id='invalid-preflight', candidate_index=0, call_index=0)
        self.assertEqual(result['data']['action'], 'DEFER')
        observation = producer.views[1]['exploration']['history'][0]['observation']
        self.assertIsNotNone(observation['data'])
        self.assertNotEqual(observation['data']['preparation']['status'], 'PASS')
        self.assertEqual(producer.views[1]['exploration']['candidates'], [])

    def test_empty_index_disables_shorthand_and_unknown_ids_have_repair_hint(self):
        from data_factory.common.feedback import ConstraintError
        output = self.reference('invented')
        for commit in (False, True):
            with self.subTest(commit=commit):
                spec = exploration_schema(commit=commit)
                root = next(branch for branch in spec['oneOf'] if branch.get('properties', {}).get('kind', {}).get('const') == 'workspace_action')
                self.assertEqual(len(root['properties']['action']['oneOf']), 2)
                with self.assertRaises(ConstraintError) as caught:
                    validate_exploration(output, spec)
                self.assertEqual(caught.exception.details['expected'], [])
                self.assertIn('Never invent', caught.exception.details['hint'])
        validate_exploration(self.reference('chosen'), exploration_schema(commit=True, candidate_ids=['chosen']))
        with self.assertRaises(ConstraintError):
            validate_exploration(output, exploration_schema(commit=True, candidate_ids=['chosen']))

    def test_wire_invites_shorthand_only_with_current_staged_ids(self):
        import httpx
        from data_factory.common.client import Client
        from data_factory.common.schema import canonical, parse
        from data_factory.teacher_client import ExplorationClient
        from data_factory.teacher_candidates import CANDIDATE_REFERENCE_GUIDANCE
        for staged in (False, True):
            with self.subTest(staged=staged):
                bodies = []
                def respond(request):
                    bodies.append(parse(request.content.decode()))
                    return httpx.Response(200, json=dict(usage={'total_tokens': 0}, choices=[
                        dict(finish_reason='stop', message=dict(content=canonical(self.final())))]))
                config = dict(network_enabled=True, fixture_transport=True, max_total_calls=10,
                    max_paid_budget=0, versions={}, routing={'high_level_decomposition': 'fixture'},
                    providers={'fixture': dict(base_url='https://fixture.invalid/v1', model='fixture')})
                producer = ExplorationClient(Client(config, self.store, transport=httpx.MockTransport(respond)), allow_network=True)
                candidates = [dict(candidate_id='chosen', aliases=['chosen'], target=self.target)] if staged else []
                visible = dict(self.visible(), exploration=dict(tools=[], mode='COMMIT', history=[], candidates=candidates,
                    response_schema=exploration_schema([], commit=True, candidate_ids=['chosen'] if staged else [])))
                producer.propose(visible, sample_id='conditional-reference-' + str(staged), candidate_index=0, call_index=0)
                self.assertEqual(CANDIDATE_REFERENCE_GUIDANCE in bodies[0]['messages'][0]['content'], staged)
