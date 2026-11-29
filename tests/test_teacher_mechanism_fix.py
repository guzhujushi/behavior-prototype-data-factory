"""Mock-only regression cases; intentionally not executed during authoring.

Forensic evidence: trial-prompt-fix-r1/deepseek-chat-F.json reports ledger=12,
real_http_started=12, public_model_responses=12, known_tokens=543148, whereas
its runner reports network_calls=known_tokens=0. The old Runner counted outer
successful transports only and discarded usage on ProposalError. This is an
aggregation omission, not evidence that twelve HTTP reservations were fictitious.
Harness settlement also used max(0, actual-reserved), preventing refunds.
"""
import copy
import unittest
from unittest.mock import patch

from data_factory.common.feedback import ProposalError
from data_factory.teacher_budget import commit_reserve
from data_factory.teacher_harness import TeacherHarness
from data_factory.teacher_schema import exploration_schema, validate_exploration
from data_factory.teacher_tools import TeacherTools
from tests import test_teacher_exploration_v012 as fixtures
ScriptedExplorer = fixtures.ScriptedExplorer


class MechanismCases(unittest.TestCase):
    setUp = fixtures.ExplorationCases.setUp
    visible = fixtures.ExplorationCases.visible
    final = fixtures.ExplorationCases.final
    candidate = fixtures.ExplorationCases.candidate

    def harness(self, producer, **limits):
        return TeacherHarness(self.store, producer, self.job['trusted_contracts'], limits=limits)

    def propose(self, harness, sample='mechanism'):
        return harness.propose(self.visible(), sample_id=sample, candidate_index=0, call_index=0)

    def test_actual_usage_refunds_unused_reservation_and_replay_is_free(self):
        producer = ScriptedExplorer([self.final()])
        harness = self.harness(producer)
        result = self.propose(harness)
        self.assertEqual(result['exploration_counts']['tokens'], 0)
        self.assertEqual(result['generated_by'], 'teacher')
        replay = self.propose(harness)
        self.assertTrue(replay['replay'])
        self.assertEqual(len(producer.views), 1)
        self.assertEqual(harness.model_budget.remaining(), 11)

    def test_unknown_usage_retains_reservation(self):
        producer = ScriptedExplorer([self.final()])
        original = producer.propose
        def unknown(*args, **kwargs):
            result = original(*args, **kwargs)
            result.pop('usage')
            return result
        with patch.object(producer, 'propose', side_effect=unknown):
            result = self.propose(self.harness(producer))
        counts = result['exploration_counts']
        self.assertEqual(counts['tokens'], 4096)
        self.assertEqual(counts['known_tokens'], 0)
        self.assertEqual(counts['missing_usage'], 1)

    def test_interruption_resume_does_not_repeat_reserved_model_turn(self):
        producer = ScriptedExplorer([self.final(), self.final()])
        harness = self.harness(producer)
        with patch.object(producer, 'propose', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.propose(harness)
        result = self.propose(self.harness(producer))
        counts = result['exploration_counts']
        self.assertEqual(counts['model_calls'], 2)
        self.assertEqual(counts['tokens'], 4096)
        self.assertEqual(counts['missing_usage'], 1)
        self.assertEqual(len(producer.views), 1)

    def test_failure_usage_is_settled_and_budget_is_not_configuration(self):
        producer = ScriptedExplorer([self.final()])
        error = RuntimeError('fixture interrupted after response')
        error.usage = {'total_tokens': 17}
        with patch.object(producer, 'propose', side_effect=error):
            with self.assertRaises(ProposalError) as caught:
                self.propose(self.harness(producer, max_model_calls=1))
        self.assertEqual(caught.exception.feedback['category'], 'HARNESS_BUDGET')
        counts = caught.exception.feedback['exploration_counts']
        self.assertEqual(counts['tokens'], 17)
        self.assertEqual(counts['known_tokens'], 17)

    def test_commit_rejects_exploration_then_accepts_teacher_defer(self):
        producer = ScriptedExplorer([self.candidate(), self.final()])
        result = self.propose(self.harness(producer, max_model_calls=2))
        self.assertEqual(result['generated_by'], 'teacher')
        view = producer.views[-1]['exploration']
        self.assertEqual(view['mode'], 'COMMIT')
        self.assertEqual(view['tools'], [])
        self.assertIn('预算将尽', view['history'][-1]['error']['reason'])

    def test_commit_schema_keeps_bir_workspace_implement_branch(self):
        spec = exploration_schema([], allow_suggestions=False, commit=True)
        self.assertEqual(len(spec['oneOf']), 1)
        self.assertEqual(len(spec['oneOf'][0]['properties']['action']['oneOf']), 2)
        validate_exploration(self.final(), spec)
        with self.assertRaises(ValueError):
            validate_exploration(self.candidate(), spec)

    def test_duplicate_query_new_call_id_dispatches_once(self):
        tools = TeacherTools(self.store, self.visible(), self.job['trusted_contracts'], scope='cache')
        call = dict(kind='tool_call', tool='inspect_interface', arguments={'target': self.target}, call_id='first')
        with patch.object(tools, '_dispatch', wraps=tools._dispatch) as dispatch:
            one = tools.call(call)
            two = tools.call(dict(call, call_id='second'))
        self.assertEqual(dispatch.call_count, 1)
        self.assertEqual(one['data'], two['data'])
        self.assertEqual(two['call_id'], 'second')
        self.assertTrue(tools.cached(dict(call, call_id='third')))

    def test_multistep_reserve_grows_with_open_nodes(self):
        visible = self.visible()
        single = commit_reserve(visible)
        expanded = copy.deepcopy(visible)
        expanded['nodes']['extra'] = copy.deepcopy(visible['nodes'][self.target])
        self.assertGreater(commit_reserve(expanded), single)
        expanded['nodes']['extra']['status'] = 'CLOSED'
        self.assertEqual(commit_reserve(expanded), single)

    def test_candidate_and_prevalidation_are_deduplicated(self):
        tools = TeacherTools(self.store, self.visible(), self.job['trusted_contracts'], scope='prevalidation')
        candidate = self.candidate()
        self.assertEqual(tools.register_candidate(candidate), tools.register_candidate(candidate))
        self.assertEqual(len(tools.candidate_index()), 1)
        call = dict(kind='tool_call', tool='validate_body', arguments={'candidate': candidate}, call_id='one')
        data = dict(candidate_id=candidate['candidate_id'], validation={'status': 'PASS'},
                    submitted=False, independent_evidence=False)
        with patch.object(tools, '_dispatch', return_value=data) as dispatch:
            tools.call(call)
            tools.call(dict(call, call_id='two'))
        self.assertEqual(dispatch.call_count, 1)

    def test_explore_switches_to_commit_before_shared_budget_is_spent(self):
        query = dict(kind='tool_call', tool='inspect_interface', arguments={'target': self.target})
        outputs = [dict(query, call_id=str(index)) for index in range(4)] + [self.final()]
        producer = ScriptedExplorer(outputs)
        result = self.propose(self.harness(producer))
        self.assertEqual(producer.views[0]['exploration']['mode'], 'EXPLORE')
        self.assertEqual(producer.views[-1]['exploration']['mode'], 'COMMIT')
        self.assertEqual(result['exploration_counts']['tool_calls'], 1)
        self.assertEqual(result['generated_by'], 'teacher')
        self.assertLess(result['exploration_counts']['model_calls'], 8)
