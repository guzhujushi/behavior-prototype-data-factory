"""P1 acceptance cases WRITTEN ONLY. Not executed in this development round.

All model producers and HTTP transports below are local fixtures. No business
candidate execution, real teacher request, promotion or training is needed.
"""
import copy
import io
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from jsonschema import Draft202012Validator
from behavior_proto.profile import OPS, BUILTINS
from behavior_proto.shape import STATEMENTS
from behavior_proto.primitive import CATALOG
from data_factory.common.client import Client, ClientError
from data_factory.common.schema import ROOT, canonical, digest, schema, validate
from data_factory.common.storage import Store
from data_factory.protocol_assembly import AssemblyPolicy
from data_factory.teacher_schema import core_defs, native_definitions
from data_factory.teacher_tools import TeacherTools
from data_factory.teacher_harness import TeacherHarness
from data_factory.teacher_client import ExplorationClient, native_history
from data_factory.teacher_suggestions import stage_suggestion
from data_factory.workspace_v012 import Workspace, QueryRegistry
from data_factory.adapters.execution_v012 import PureExecution
from tests import test_protocol_direction_v012 as fixtures


class ScriptedExplorer:
    mode, name = 'mock', 'scripted-exploration'
    def __init__(self, outputs):
        self.outputs, self.views = copy.deepcopy(outputs), []
        self.fingerprint = digest(outputs)
    def propose(self, visible, **kwargs):
        self.views.append(copy.deepcopy(visible))
        return dict(data=copy.deepcopy(self.outputs[kwargs['call_index']]), transport='mock', usage={'total_tokens': 0})


class ExplorationCases(unittest.TestCase):
    setUp = fixtures.ProtocolCases.setUp
    proposal = fixtures.ProtocolCases.proposal
    visible = fixtures.ProtocolCases.visible

    def tools(self, visible=None, **kwargs):
        return TeacherTools(self.store, visible or self.visible(), self.job['trusted_contracts'], scope='test', **kwargs)

    def call(self, tools, name, arguments, call_id='one'):
        result = tools.call(dict(kind='tool_call', tool=name, arguments=arguments, call_id=call_id))
        validate('teacher_tool_result_v012', result)
        return result

    def candidate(self, identifier='candidate-one', body=None):
        return dict(kind='bir_body', target=self.target, candidate_id=identifier,
                    function=self.function, body=copy.deepcopy(self.body if body is None else body))

    def final(self):
        return dict(kind='workspace_action', action=dict(version='workspace-0.1.2', action='DEFER',
            target=self.target, base_revision=self.visible()['base_revision'], obligations=['root'],
            params={}, rationale='Explicit fixture final action'))

    def suggestion(self, **changes):
        result = dict(kind='primitive_suggestion', name='int.fixture_missing', needed_function='A missing reusable function',
            use_case='Fixture capability gap', inputs=[{'builtin': 'int'}], output={'builtin': 'int'},
            requires=['exact_input_domain'], ensures=['Returns the declared result'], effects=[],
            applicability='Exact integers only', gap_reason='No approved primitive provides this operation',
            possible_providers=['hypothetical standard library provider'], validation_plan='Independent unit and boundary tests',
            related_task=self.target, related_failures=[])
        result.update(changes)
        return result

    def test_all_five_envelopes_have_closed_disjoint_roots(self):
        for name in ('teacher_tool_call_v012', 'teacher_tool_result_v012', 'primitive_suggestion_v012',
                     'bir_body_v012', 'teacher_workspace_action_v012', 'teacher_exploration_v012'):
            Draft202012Validator.check_schema(schema(name))
        output = self.suggestion()
        output['approval'] = 'approved'
        with self.assertRaises(ValueError):
            validate('teacher_exploration_v012', output)
        tool = dict(kind='tool_result', tool='inspect_interface', call_id='fake', data={})
        with self.assertRaises(ValueError):
            validate('teacher_exploration_v012', tool)

    def test_generated_grammar_tracks_core_operators_statements_and_arity(self):
        defs = core_defs()
        self.assertEqual({row['properties']['op']['const'] for row in defs['statement']['oneOf']}, set(STATEMENTS))
        variants = {row['properties']['expr']['const']: row for row in defs['expression']['oneOf']
                    if 'const' in row['properties'].get('expr', {})}
        for name, (_, arity) in OPS.items():
            self.assertEqual(variants[name]['properties']['args']['minItems'], arity)
            self.assertEqual(variants[name]['properties']['args']['maxItems'], arity)
        candidate = self.candidate(body=[{'op': 'return', 'value': {'expr': 'add', 'args': [{'const': 1}]}}])
        with self.assertRaises(ValueError):
            validate('bir_body_v012', candidate)
        # Formal protocol body uses the same derived expression grammar.
        with self.assertRaises(ValueError):
            validate('protocol_body_v012', self.proposal(params={'function': self.function, 'body': candidate['body']}))

    def test_capabilities_and_reference_expose_no_hidden_contract_data(self):
        contracts = copy.deepcopy(self.job['trusted_contracts'])
        contracts[self.target]['oracle_cases'] = {'secret': 'ORACLE_SENTINEL'}
        tools = TeacherTools(self.store, self.visible(), contracts, scope='public')
        capabilities = self.call(tools, 'list_bir_capabilities', {})
        self.assertEqual(set(capabilities['data']['capabilities']['builtin_types']), BUILTINS)
        result = self.call(tools, 'inspect_interface', {'target': self.target}, 'interface')
        self.assertNotIn('ORACLE_SENTINEL', canonical(result))
        self.assertNotIn('allowed_primitives', result['data']['interface'])
        reference = self.call(tools, 'get_bir_reference', {'topic': 'add'}, 'reference')
        self.assertEqual(reference['data']['reference_entry']['arity'], 2)

    def test_search_uses_full_library_and_never_authorizes_bind(self):
        tools = self.tools()
        result = self.call(tools, 'search_primitives', dict(target=self.target, query='Unicode casefold', offset=0, limit=50))
        self.assertIn('str.casefold', {row['id'] for row in result['data']['matches']})
        self.assertFalse(result['data']['binding_authorized'])
        inspected = self.call(tools, 'inspect_primitive', dict(target=self.target, primitive='str.casefold'), 'inspect')
        self.assertFalse(inspected['data']['binding_authorized'])
        self.assertNotEqual(inspected['data']['compatibility']['status'], 'PASS')
        self.assertNotIn('evidence', canonical(inspected['data']['providers']))

    def test_bad_symbol_diagnostics_are_scoped_to_candidate(self):
        tools = self.tools()
        candidate = self.candidate(body=[{'op': 'return', 'value': {'ref': 'fn:unapproved/sym:secret'}}])
        result = self.call(tools, 'validate_body', {'candidate': candidate})
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('details', result['error'])
        detail = self.call(tools, 'get_diagnostics', {'candidate_id': candidate['candidate_id']}, 'diagnostics')
        self.assertTrue(detail['data']['diagnostics'].get('observations') or detail['data']['diagnostics'].get('text'))
        other = TeacherTools(self.store, self.visible(), self.job['trusted_contracts'], scope='other')
        denied = self.call(other, 'get_diagnostics', {'call_id': 'one'}, 'denied')
        self.assertEqual(denied['status'], 'FAIL')

    def test_permission_timeout_and_idempotency_are_explicit(self):
        denied = self.call(self.tools(permissions=[]), 'get_bir_reference', {'topic': 'add'})
        self.assertEqual(denied['error']['category'], 'PERMISSION_DENIED')
        tools = self.tools()
        with patch.object(tools, '_dispatch', side_effect=TimeoutError('fixture timeout')):
            timed = self.call(tools, 'get_bir_reference', {'topic': 'add'}, 'timed')
        self.assertEqual(timed['status'], 'UNKNOWN')
        with patch.object(tools, '_dispatch', side_effect=AssertionError('do not repeat')):
            again = self.call(tools, 'get_bir_reference', {'topic': 'add'}, 'timed')
        self.assertEqual(again, timed)
        with self.assertRaises(ValueError):
            self.call(tools, 'get_bir_reference', {'topic': 'sub'}, 'timed')

    def test_fact_observation_requires_formal_workspace_merge(self):
        task = dict(self.job['task'], permissions=['business-source'])
        queries = QueryRegistry({'business-source': dict(status='PASS', source='operator', revision='r1', value=7)})
        executor = PureExecution(self.store, self.job['trusted_contracts'], self.job['oracle_cases'])
        workspace = Workspace(self.store, task, self.job['base_revision'], context={'used': 'full'}, executor=executor, queries=queries)
        before = workspace.snapshot()
        tools = self.tools(workspace.decision(), queries=queries)
        result = self.call(tools, 'get_task_fact', dict(target=self.target, query='business-source'))
        self.assertEqual(result['data']['observation']['value'], 7)
        self.assertFalse(result['data']['merged'])
        self.assertEqual(workspace.snapshot(), before)
        workspace.apply(dict(version='workspace-0.1.2', action='REQUIRE', target=self.target,
            base_revision=workspace.state['revision'], obligations=workspace.state['nodes'][self.target]['obligations'],
            params={'query': 'business-source'}, rationale='Formal source merge'))
        self.assertTrue(workspace.state['facts'])

    @unittest.skipUnless(sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12), 'core validator profile')
    def test_static_precheck_never_installs_or_verifies_an_implementation(self):
        executor = PureExecution(self.store, self.job['trusted_contracts'], self.job['oracle_cases'])
        workspace = Workspace(self.store, self.job['task'], self.job['base_revision'], context={'used': 'full'}, executor=executor)
        before = workspace.snapshot()
        result = self.call(self.tools(workspace.decision(), exact_fixture_domain=True), 'validate_body', {'candidate': self.candidate()})
        self.assertEqual(result['data']['validation']['gates']['enter_behavior'], 'PASS')
        self.assertFalse(result['data']['independent_evidence'])
        self.assertFalse(result['data']['submitted'])
        self.assertEqual(workspace.snapshot(), before)
        self.assertIsNone(workspace.state['nodes'][self.target]['implementation'])

    def test_harness_observe_repair_and_final_action_preserves_all_turns(self):
        bad = self.candidate('bad', body=[{'op': 'return', 'value': {'ref': 'fn:missing/sym:x'}}])
        good = dict(self.candidate('repaired'), repair_of='bad')
        outputs = [bad, dict(kind='tool_call', call_id='bad-check', tool='validate_body', arguments={'candidate_id': 'bad'}),
                   good, self.final()]
        producer = ScriptedExplorer(outputs)
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'])
        policy = AssemblyPolicy(self.store, harness, self.job['trusted_contracts'])
        result = policy.propose(self.visible(), sample_id='explore-one', candidate_index=0, call_index=0)
        self.assertEqual(result['data']['action'], 'DEFER')
        self.assertEqual(result['exploration_counts']['model_calls'], 4)
        self.assertEqual(result['exploration_counts']['tool_calls'], 1)
        self.assertEqual(producer.views[2]['exploration']['history'][1]['observation']['status'], 'FAIL')
        receipt = harness.receipt('explore-one')
        checkpoint = self.store.read(receipt['checkpoint_ref'])
        self.assertEqual(checkpoint['status'], 'FINAL')
        self.assertEqual(len(checkpoint['history']), 4)
        with patch.object(producer, 'propose', side_effect=AssertionError('no completed resample')):
            replay = harness.propose(self.store.read(self.store.get('raw', 'protocol-request:explore-one')['context_ref']),
                                      sample_id='explore-one', candidate_index=0, call_index=0)
        self.assertTrue(replay['replay'])

    def test_model_tool_and_candidate_budgets_are_independent(self):
        outputs = [dict(kind='tool_call', call_id='read-one', tool='list_bir_capabilities', arguments={}),
                   dict(kind='tool_call', call_id='read-two', tool='list_bir_capabilities', arguments={}), self.final()]
        producer = ScriptedExplorer(outputs)
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'], limits={'max_tool_calls': 1})
        result = harness.propose(self.visible(), sample_id='budget', candidate_index=0, call_index=0)
        self.assertEqual(result['exploration_counts']['model_calls'], 3)
        self.assertEqual(result['exploration_counts']['tool_calls'], 1)
        self.assertEqual(result['exploration_counts']['candidates'], 0)
        self.assertEqual(len(producer.views[-1]['exploration']['history']), 2)

    def test_candidate_budget_and_model_budget_stop_new_work(self):
        producer = ScriptedExplorer([self.candidate('one'),
            self.candidate('two', body=[{'op': 'return', 'value': {'const': 99}}]), self.final()])
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'], limits={'max_candidates': 1})
        result = harness.propose(self.visible(), sample_id='candidate-budget', candidate_index=0, call_index=0)
        self.assertEqual(result['exploration_counts']['candidates'], 1)
        self.assertIn('candidate budget', producer.views[-1]['exploration']['history'][-1]['error']['reason'])
        limited = TeacherHarness(self.store, ScriptedExplorer([self.candidate()]), self.job['trusted_contracts'], limits={'max_model_calls': 1})
        with self.assertRaises(ValueError):
            limited.propose(self.visible(), sample_id='model-budget', candidate_index=0, call_index=0)
        with patch.object(limited.producer, 'propose', side_effect=AssertionError('no resumed budget refund')):
            with self.assertRaises(ValueError):
                limited.propose(self.visible(), sample_id='model-budget', candidate_index=0, call_index=0)

    def test_tool_observation_is_recovered_after_checkpoint_interruption(self):
        producer = ScriptedExplorer([dict(kind='tool_call', call_id='recoverable', tool='list_bir_capabilities', arguments={}), self.final()])
        harness = TeacherHarness(self.store, producer, self.job['trusted_contracts'])
        original = TeacherTools.call
        def interrupt_after_observation(tools, *args, **kwargs):
            original(tools, *args, **kwargs)
            raise KeyboardInterrupt('fixture interruption')
        with patch.object(TeacherTools, 'call', interrupt_after_observation):
            with self.assertRaises(KeyboardInterrupt):
                harness.propose(self.visible(), sample_id='interrupted', candidate_index=0, call_index=0)
        resumed = TeacherHarness(self.store, producer, self.job['trusted_contracts'])
        with patch.object(TeacherTools, 'call', side_effect=AssertionError('must reuse persisted observation')):
            result = resumed.propose(self.visible(), sample_id='interrupted', candidate_index=0, call_index=0)
        self.assertEqual(result['exploration_counts']['tool_calls'], 1)
        self.assertEqual(result['exploration_counts']['model_calls'], 2)
        self.assertEqual(producer.views[-1]['exploration']['history'][0]['observation']['call_id'], 'recoverable')

    @unittest.skipUnless(sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12), 'core linker profile')
    def test_plan_preflight_keeps_forward_reference_failure_and_no_bindings(self):
        tools = self.tools(exact_fixture_domain=True)
        identifier = next(iter(self.contract['allowed_primitives']))
        plan = dict(kind='primitives', steps=[dict(id='one', primitive=identifier, args=[{'step': 'future'}])], output={'step': 'one'})
        result = self.call(tools, 'validate_primitive_plan', dict(target=self.target, candidate_id='dag', plan=plan))
        self.assertFalse(result['data']['submitted'])
        self.assertFalse(result['data']['independent_evidence'])
        self.assertNotEqual(result['data']['preparation']['status'], 'PASS')
        self.assertTrue(result['data']['preparation']['binding_checks'])
        self.assertFalse(self.visible()['nodes'][self.target]['primitives'])

    @unittest.skipUnless(sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12), 'static Python translator profile')
    def test_python_translation_never_executes_module_code(self):
        source = (ROOT / self.job['fixture']['python_file']).read_text()
        source += "\nraise RuntimeError('MODULE_MUST_NOT_EXECUTE')\n"
        result = self.call(self.tools(exact_fixture_domain=True), 'translate_python_candidate',
                           dict(target=self.target, candidate_id='translated', source=source))
        self.assertIsNotNone(result['data'])
        self.assertFalse(result['data']['executed'])
        self.assertFalse(result['data']['submitted'])

    def test_suggestions_reuse_ingest_deduplicate_and_never_modify_catalog(self):
        before = copy.deepcopy(CATALOG)
        suggestion = self.suggestion()
        first = stage_suggestion(self.store, suggestion, scope='test', occurrence_id='one', visible=self.visible())
        second = stage_suggestion(self.store, suggestion, scope='test', occurrence_id='two', visible=self.visible())
        self.assertEqual(first['candidate_id'], second['candidate_id'])
        self.assertEqual(first['state'], 'Candidate')
        self.assertEqual(first['approval'], 'pending')
        self.assertFalse(first['available_for_bind'])
        self.assertEqual(CATALOG, before)
        self.assertEqual(len(self.store.records('primitives')), 1)
        self.assertFalse(self.store.records('primitive_promotions'))
        with self.assertRaises(PermissionError):
            stage_suggestion(self.store, self.suggestion(related_failures=['fabricated']),
                             scope='test', occurrence_id='fake', visible=self.visible())

    def test_unsupported_prospective_type_remains_an_unapproved_suggestion(self):
        suggestion = self.suggestion(output={'proposed_type': 'Decimal money'})
        result = stage_suggestion(self.store, suggestion, scope='test', occurrence_id='future', visible=self.visible())
        self.assertEqual(result['state'], 'Suggestion')
        self.assertFalse(result['available_for_bind'])
        self.assertIsNone(result['candidate_id'])

    def test_native_history_pairs_calls_and_results(self):
        call = dict(kind='tool_call', call_id='native-one', tool='list_bir_capabilities', arguments={})
        observation = self.call(self.tools(), 'list_bir_capabilities', {}, 'native-one')
        messages = native_history([dict(output=call, observation=observation)])
        self.assertEqual(messages[0]['tool_calls'][0]['id'], messages[1]['tool_call_id'])
        self.assertEqual(messages[1]['role'], 'tool')

    def test_native_transport_uses_registered_tools_and_normalizes_the_response(self):
        config = dict(network_enabled=True, fixture_transport=True, max_retries=0, max_total_calls=2,
            max_paid_budget=0, versions={}, routing={'high_level_decomposition': 'fixture'},
            providers={'fixture': dict(base_url='https://fixture.invalid/v1', model='fixture')})
        requests = []
        def respond(request):
            requests.append(parse_json(request.content))
            return httpx.Response(200, json={'choices': [{'finish_reason': 'tool_calls', 'message': {
                'tool_calls': [{'id': 'native-one', 'type': 'function', 'function': {'name': 'list_bir_capabilities', 'arguments': '{}'}}]}}]})
        producer = ExplorationClient(Client(config, self.store, transport=httpx.MockTransport(respond)), allow_network=True, native_tools=True)
        visible = dict(self.visible(), exploration=dict(tools=self.tools().definitions(), history=[]))
        result = producer.propose(visible, sample_id='native', candidate_index=0, call_index=0)
        self.assertEqual(result['data']['kind'], 'tool_call')
        self.assertEqual(result['data']['tool'], 'list_bir_capabilities')
        self.assertEqual(requests[0]['tools'], native_definitions())
        self.assertFalse(requests[0]['parallel_tool_calls'])
        inputs = [row for row in self.store.records('raw') if row.get('kind') == 'teacher-wire-input']
        self.assertEqual(self.store.read(inputs[0]['body_ref']), requests[0])
        self.assertNotIn('Authorization', str(inputs))

    def test_native_rejection_uses_a_separate_budgeted_structured_request(self):
        config = dict(network_enabled=True, fixture_transport=True, max_retries=0, max_total_calls=2,
            max_paid_budget=0, versions={}, routing={'high_level_decomposition': 'fixture'},
            providers={'fixture': dict(base_url='https://fixture.invalid/v1', model='fixture')})
        requests = []
        def respond(request):
            requests.append(parse_json(request.content))
            if len(requests) == 1:
                return httpx.Response(400, json={'error': 'tools unsupported'})
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': canonical(self.final())}}]})
        producer = ExplorationClient(Client(config, self.store, transport=httpx.MockTransport(respond)), allow_network=True, native_tools=True)
        visible = dict(self.visible(), exploration=dict(tools=self.tools().definitions(), history=[]))
        with self.assertRaises(ClientError):
            producer.propose(visible, sample_id='native-fails', candidate_index=0, call_index=0)
        self.assertEqual(len(requests), 1)
        self.assertFalse(producer.runtime_state()['native'])
        result = producer.propose(visible, sample_id='structured-next', candidate_index=0, call_index=1)
        self.assertEqual(len(requests), 2)
        self.assertNotIn('tools', requests[1])
        self.assertEqual(requests[1]['response_format']['type'], 'json_object')
        self.assertEqual(result['data']['kind'], 'workspace_action')

    def test_all_tools_disabled_native_adapter_can_still_submit_a_formal_action(self):
        config = dict(network_enabled=True, fixture_transport=True, max_retries=0, max_total_calls=1,
            max_paid_budget=0, versions={}, routing={'high_level_decomposition': 'fixture'},
            providers={'fixture': dict(base_url='https://fixture.invalid/v1', model='fixture')})
        bodies = []
        def respond(request):
            bodies.append(parse_json(request.content))
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': canonical(self.final())}}]})
        producer = ExplorationClient(Client(config, self.store, transport=httpx.MockTransport(respond)), allow_network=True, native_tools=True)
        visible = dict(self.visible(), exploration=dict(tools=[], history=[]))
        result = producer.propose(visible, sample_id='disabled-native', candidate_index=0, call_index=0)
        self.assertEqual(result['data']['kind'], 'workspace_action')
        self.assertNotIn('tools', bodies[0])
        self.assertEqual(bodies[0]['response_format']['type'], 'json_object')

    def test_live_adapter_stays_disabled_by_default(self):
        with self.assertRaises(ValueError):
            ExplorationClient(object())


def parse_json(value):
    from data_factory.common.schema import parse
    return parse(value)
