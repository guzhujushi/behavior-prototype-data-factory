"""M2 — supervisor diagnosis interface (route check, limits, structured diagnosis, source labeling).

All cases use a simulated diagnose_fn and isolated temporary Stores;
nothing touches the network, a real model, the real Store, or the env
file. Every simulated artifact is labeled as such; training_eligible is
always False.
"""
import copy
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from data_factory.common.storage import Store
from data_factory.supervisor_diagnosis import (
    DEFAULT_LIMITS,
    DIAGNOSIS_VERSION,
    SupervisorLimits,
    TRAJECTORY_SOURCES,
    check_supervisor_route,
    diagnose,
    label_trajectory,
    should_escalate,
)
from data_factory.supervisor_events import detect_anomalies, make_event
from data_factory.teacher_budget import ModelBudget

REPO_ROOT = Path(__file__).resolve().parent.parent
CURRENT_CONFIG = json.loads((REPO_ROOT / 'configs' / 'data_factory.json').read_text())


def _fresh_state():
    return SupervisorLimits().initial_state()


class CheckRouteCase(unittest.TestCase):
    def test_current_config_pass_with_honest_unverified_items(self):
        with mock.patch.dict(os.environ, {'UNIVERSITY_MODEL': 'SENTINEL_MODEL_VALUE_MUST_NOT_LEAK'}):
            result = check_supervisor_route(CURRENT_CONFIG)
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['provider'], 'reasoning')
        self.assertEqual(result['model_identity'], 'unverified')
        self.assertTrue(result['unverified_items'])
        joined = json.dumps(result, ensure_ascii=False)
        self.assertNotIn('SENTINEL_MODEL_VALUE_MUST_NOT_LEAK', joined)
        self.assertIn('UNIVERSITY_MODEL', joined)  # env variable name reported; value never read

    def test_paid_provider_routed_blocks(self):
        config = copy.deepcopy(CURRENT_CONFIG)
        config['routing']['high_level_decomposition'] = 'precision'
        self.assertEqual(check_supervisor_route(config)['status'], 'BLOCKED')

    def test_paid_provider_on_other_route_blocks(self):
        config = copy.deepcopy(CURRENT_CONFIG)
        config['routing']['project_discovery'] = 'precision'
        result = check_supervisor_route(config)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertIn('precision', result['detail'])

    def test_positive_paid_budget_blocks(self):
        config = copy.deepcopy(CURRENT_CONFIG)
        config['max_paid_budget'] = 10
        self.assertEqual(check_supervisor_route(config)['status'], 'BLOCKED')

    def test_paid_provider_enabled_blocks(self):
        config = copy.deepcopy(CURRENT_CONFIG)
        config['paid_provider_enabled'] = True
        self.assertEqual(check_supervisor_route(config)['status'], 'BLOCKED')

    def test_missing_target_provider_blocks(self):
        config = copy.deepcopy(CURRENT_CONFIG)
        del config['providers']['reasoning']
        result = check_supervisor_route(config)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertEqual(result['provider'], 'reasoning')

    def test_literal_model_verified(self):
        config = copy.deepcopy(CURRENT_CONFIG)
        config['providers']['reasoning']['model'] = 'school-free-model-name'
        result = check_supervisor_route(config)
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['model_identity'], 'verified')


class ShouldEscalateCase(unittest.TestCase):
    def test_single_ordinary_failure_does_not_escalate(self):
        event = make_event(batch_id='b', task_id='t', attempt_id='a1', stage='verify',
                           failure_category='VALIDATOR_REJECT')
        self.assertEqual(detect_anomalies([event]), [])
        decision = should_escalate([], [event], _fresh_state(), now=1000)
        self.assertFalse(decision['escalate'])
        self.assertEqual(decision['anomaly_kinds'], [])
        self.assertIn('self-repair', decision['reason'])

    def test_mechanical_anomalies_do_not_escalate(self):
        events = [
            make_event(batch_id='b', task_id='t', attempt_id=f'a{i}', stage='verify',
                       failure_category='RATE_LIMIT')
            for i in range(3)
        ]
        events.append(make_event(batch_id='b', task_id='t', attempt_id='a3x', stage='verify',
                                 failure_category='BUDGET_EXHAUSTED'))
        anomalies = detect_anomalies(events)
        self.assertTrue(anomalies)
        self.assertTrue(all(anomaly['disposition'] == 'deterministic' for anomaly in anomalies))
        decision = should_escalate(anomalies, events, _fresh_state(), now=1000)
        self.assertFalse(decision['escalate'])
        self.assertIn('deterministic', decision['reason'])
        self.assertIn('RATE_LIMIT', decision['anomaly_kinds'])

    def test_repeated_error_escalates(self):
        events = [
            make_event(batch_id='b', task_id='t', attempt_id=f'a{i}', stage='verify',
                       failure_category='VALIDATOR_REJECT')
            for i in range(3)
        ]
        anomalies = detect_anomalies(events)
        decision = should_escalate(anomalies, events, _fresh_state(), now=1000)
        self.assertTrue(decision['escalate'])
        self.assertIn('REPEATED_ERROR', decision['anomaly_kinds'])

    def test_stagnation_escalates(self):
        events = [
            make_event(batch_id='b', task_id='t', attempt_id=f'a{i}', stage='verify',
                       failure_category=None, workspace_revision='r1')
            for i in range(3)
        ]
        anomalies = detect_anomalies(events)
        self.assertIn('STAGNATION', [anomaly['kind'] for anomaly in anomalies])
        decision = should_escalate(anomalies, events, _fresh_state(), now=1000)
        self.assertTrue(decision['escalate'])
        self.assertIn('STAGNATION', decision['anomaly_kinds'])

    def test_over_limit_does_not_escalate_and_marks_human(self):
        events = [
            make_event(batch_id='b', task_id='t', attempt_id=f'a{i}', stage='verify',
                       failure_category='VALIDATOR_REJECT')
            for i in range(3)
        ]
        anomalies = detect_anomalies(events)
        state = _fresh_state()
        state['calls'] = state['max_calls']
        decision = should_escalate(anomalies, events, state, now=1000)
        self.assertFalse(decision['escalate'])
        self.assertIn('handoff to human', decision['reason'])

    def test_cooldown_does_not_escalate(self):
        events = [
            make_event(batch_id='b', task_id='t', attempt_id=f'a{i}', stage='verify',
                       failure_category='VALIDATOR_REJECT')
            for i in range(3)
        ]
        anomalies = detect_anomalies(events)
        state = _fresh_state()
        state['last_end_at'] = 1000 - 10  # inside the default cooldown window
        decision = should_escalate(anomalies, events, state, now=1000)
        self.assertFalse(decision['escalate'])
        self.assertIn('cooldown', decision['reason'])
        self.assertIn('handoff to human', decision['reason'])

    def test_systemic_anomaly_goes_to_human_not_ai(self):
        events = [
            make_event(batch_id='b', task_id=f't{i}', attempt_id=f'a{i}', stage='verify',
                       failure_category='ORACLE_REJECT')
            for i in range(3)
        ]
        anomalies = detect_anomalies(events)
        decision = should_escalate(anomalies, events, _fresh_state(), now=1000)
        self.assertFalse(decision['escalate'])
        self.assertIn('handoff to human', decision['reason'])
        self.assertIn('CROSS_TASK_SYSTEMIC', decision['anomaly_kinds'])

    def test_human_precedence_over_escalate_candidate(self):
        repeated = {'kind': 'REPEATED_ERROR', 'disposition': 'escalate_candidate'}
        systemic = {'kind': 'CROSS_TASK_SYSTEMIC', 'disposition': 'human'}
        for pair in ((repeated, systemic), (systemic, repeated)):
            decision = should_escalate(list(pair), [], _fresh_state(), now=1000)
            self.assertFalse(decision['escalate'])
            self.assertIn('handoff to human', decision['reason'])
            self.assertEqual(decision['anomaly_kinds'],
                             ['CROSS_TASK_SYSTEMIC', 'REPEATED_ERROR'])

    def test_human_precedence_before_limits_gate(self):
        pair = [{'kind': 'REPEATED_ERROR', 'disposition': 'escalate_candidate'},
                {'kind': 'CROSS_TASK_SYSTEMIC', 'disposition': 'human'}]
        state = _fresh_state()
        state['calls'] = state['max_calls']  # over the independent call cap
        decision = should_escalate(pair, [], state, now=1000)
        self.assertFalse(decision['escalate'])
        self.assertIn('handoff to human', decision['reason'])
        self.assertNotIn('escalation candidate present', decision['reason'])
        self.assertEqual(decision['anomaly_kinds'],
                         ['CROSS_TASK_SYSTEMIC', 'REPEATED_ERROR'])


class SupervisorLimitsCase(unittest.TestCase):
    def test_call_cap(self):
        limits = SupervisorLimits(cooldown_seconds=0)  # isolate the call cap from the cooldown
        state = limits.initial_state()
        self.assertTrue(limits.check(state, now=1)['allowed'])
        state = limits.record(state, {'ok': True, 'tokens': 10, 'started_at': 1, 'ended_at': 2})
        state = limits.record(state, {'ok': True, 'tokens': 10, 'started_at': 2, 'ended_at': 3})
        self.assertTrue(limits.check(state, now=4)['allowed'])
        state = limits.record(state, {'ok': True, 'tokens': 10, 'started_at': 4, 'ended_at': 5})
        check = limits.check(state, now=6)
        self.assertFalse(check['allowed'])
        self.assertEqual(check['reason_code'], 'max_calls')
        self.assertIn('handoff to human', check['reason'])

    def test_failure_cap(self):
        limits = SupervisorLimits()
        state = limits.initial_state()
        state = limits.record(state, {'ok': False, 'started_at': 1, 'ended_at': 2})
        state = limits.record(state, {'ok': False, 'started_at': 2, 'ended_at': 3})
        check = limits.check(state, now=4)
        self.assertFalse(check['allowed'])
        self.assertEqual(check['reason_code'], 'max_failures')

    def test_token_cap(self):
        limits = SupervisorLimits()
        state = limits.initial_state()
        state = limits.record(state, {'ok': True, 'tokens': DEFAULT_LIMITS['max_tokens']})
        check = limits.check(state, now=1)
        self.assertFalse(check['allowed'])
        self.assertEqual(check['reason_code'], 'max_tokens')

    def test_cooldown_window(self):
        limits = SupervisorLimits()
        state = limits.initial_state()
        state = limits.record(state, {'ok': True, 'started_at': 1, 'ended_at': 100})
        self.assertEqual(limits.check(state, now=200)['reason_code'], 'cooldown')
        self.assertTrue(limits.check(state, now=100 + DEFAULT_LIMITS['cooldown_seconds'])['allowed'])

    def test_config_first_with_defaults(self):
        limits = SupervisorLimits({'supervisor': {'max_calls': 5, 'cooldown_seconds': 0}})
        self.assertEqual(limits.max_calls, 5)
        self.assertEqual(limits.cooldown_seconds, 0)
        self.assertEqual(limits.max_tokens, DEFAULT_LIMITS['max_tokens'])
        explicit = SupervisorLimits({'supervisor': {'max_calls': 5}}, max_calls=7)
        self.assertEqual(explicit.max_calls, 7)

    def test_record_is_pure(self):
        limits = SupervisorLimits()
        state = limits.initial_state()
        snapshot = copy.deepcopy(state)
        limits.record(state, {'ok': True, 'tokens': 5, 'started_at': 1, 'ended_at': 2})
        self.assertEqual(state, snapshot)


class DiagnoseCase(unittest.TestCase):
    def _store_budget(self, limit=1, used=0):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = Store(temp.name)
        budget = ModelBudget(store, limit)
        for index in range(used):
            self.assertTrue(budget.reserve(f'pre-attempt-{index}')['allowed'])
        return budget

    def test_simulated_success_structured(self):
        def fake_diagnose(projected):
            return {
                'diagnosis': 'teacher repeats the same validator rejection; change exploration strategy',
                'root_cause_category': 'REPEATED_OUTPUT',
                'recovery_suggestions': ['switch binding strategy', 'add an intermediate verification step'],
                'takeover_recommended': True,
                'simulated': True,
                'model_identity': 'mock-supervisor-v1',
                'cost': {'tokens': 42},
            }
        state = _fresh_state()
        result = diagnose({'task_id': 't', 'anomalies': []},
                          diagnose_fn=fake_diagnose, limits_state=state, now=100)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['version'], DIAGNOSIS_VERSION)
        self.assertEqual(result['source'], 'supervisor_diagnosis')
        self.assertTrue(result['simulated'])
        self.assertEqual(result['model_identity'], 'mock-supervisor-v1')
        self.assertTrue(result['takeover_recommended'])
        self.assertEqual(result['cost'], {'calls': 1, 'tokens': 42})
        self.assertFalse(result['training_eligible'])
        self.assertEqual(result['limits_state']['calls'], 1)
        self.assertEqual(result['limits_state']['tokens'], 42)

    def test_context_projected_before_call(self):
        seen = {}

        def fake_diagnose(projected):
            seen['context'] = projected
            return {'diagnosis': 'ok', 'simulated': True}

        context = {
            'task_id': 't',
            'oracle_ref': 'oracle-secret-ref',
            'hidden_tests': [{'case': 'private-case-input'}],
            'expected_results': [1, 2, 3],
            'reference_implementation': 'def f(): ...',
            'verification': {'status': 'FAIL', 'oracle_cases': 'private', 'reason': 'mismatch'},
            'api_key': 'sk-should-not-leak',
            'nested': {'Authorization': 'Bearer secret', 'note': 'keep me'},
        }
        result = diagnose(context, diagnose_fn=fake_diagnose)
        self.assertEqual(result['status'], 'ok')
        projected = seen['context']
        joined = json.dumps(projected, ensure_ascii=False, sort_keys=True)
        for forbidden in ('oracle-secret-ref', 'private-case-input', 'sk-should-not-leak', 'Bearer secret'):
            self.assertNotIn(forbidden, joined)
        self.assertNotIn('oracle_ref', projected)
        self.assertNotIn('hidden_tests', projected)
        self.assertNotIn('reference_implementation', projected)
        self.assertNotIn('expected_results', projected)
        self.assertNotIn('api_key', projected)
        self.assertNotIn('Authorization', projected['nested'])
        self.assertIn('note', projected['nested'])
        self.assertEqual(projected['verification'], {'status': 'FAIL', 'reason': 'mismatch'})

    def test_context_projection_strips_private_fields_inside_tuples(self):
        seen = {}

        def fake_diagnose(projected):
            seen['context'] = projected
            return {'diagnosis': 'ok', 'simulated': True}

        context = {
            'task_id': 't',
            'tuple': ({'hidden_tests': [{'case': 'private-case-input'}],
                       'oracle_ref': 'oracle-secret-ref',
                       'api_key': 'sk-should-not-leak',
                       'label': 'tuple-dict'},
                      {'expected_results': [1, 2, 3], 'ok': True}),
            'nested_tuple': (
                {'password': 'hunter2', 'safe': 'keep'},
                (({'secret': 'deep-secret'},),),
            ),
            'items': [{'credentials': 'cred-value', 'public': 'keep'}],
        }
        snapshot = copy.deepcopy(context)
        result = diagnose(context, diagnose_fn=fake_diagnose)
        self.assertEqual(result['status'], 'ok')
        projected = seen['context']
        self.assertIsInstance(projected['tuple'], tuple)
        self.assertIsInstance(projected['tuple'][0], dict)
        joined = json.dumps(projected, ensure_ascii=False, sort_keys=True)
        for forbidden in ('private-case-input', 'oracle-secret-ref',
                          'sk-should-not-leak', 'hunter2', 'deep-secret',
                          'cred-value'):
            self.assertNotIn(forbidden, joined)
        self.assertNotIn('hidden_tests', projected['tuple'][0])
        self.assertNotIn('oracle_ref', projected['tuple'][0])
        self.assertNotIn('api_key', projected['tuple'][0])
        self.assertNotIn('expected_results', projected['tuple'][1])
        self.assertNotIn('password', projected['nested_tuple'][0])
        self.assertNotIn('secret', projected['nested_tuple'][1][0])
        self.assertNotIn('credentials', projected['items'][0])
        self.assertEqual(projected['tuple'][0]['label'], 'tuple-dict')
        self.assertTrue(projected['tuple'][1]['ok'])
        self.assertEqual(projected['nested_tuple'][0]['safe'], 'keep')
        self.assertEqual(projected['items'][0]['public'], 'keep')
        self.assertEqual(context, snapshot)

    def test_budget_reservation_denied_skips_call(self):
        def fake_diagnose(projected):
            raise AssertionError('diagnose_fn must not be called when reservation is refused')

        budget = self._store_budget(limit=1, used=1)
        result = diagnose({'task_id': 't'}, diagnose_fn=fake_diagnose, budget=budget)
        self.assertEqual(result['status'], 'budget_blocked')
        self.assertEqual(result['cost'], {'calls': 0, 'tokens': None})
        self.assertIn('DEFER', result['reason'])
        self.assertIn('handoff to human', result['reason'])
        self.assertIn('handoff to human', ' '.join(result['recovery_suggestions']))
        self.assertFalse(result['training_eligible'])

    def test_error_not_retried(self):
        calls = {'n': 0}

        def fake_diagnose(projected):
            calls['n'] += 1
            raise RuntimeError('simulated model crash')

        state = _fresh_state()
        result = diagnose({'task_id': 't'}, diagnose_fn=fake_diagnose,
                          limits_state=state, now=100)
        self.assertEqual(calls['n'], 1)
        self.assertEqual(result['status'], 'diagnosis_error')
        self.assertIn('simulated model crash', result['reason'])
        self.assertEqual(result['cost'], {'calls': 1, 'tokens': None})
        self.assertFalse(result['takeover_recommended'])
        self.assertIn('handoff to human', ' '.join(result['recovery_suggestions']))
        self.assertEqual(result['limits_state']['failures'], 1)
        self.assertFalse(result['training_eligible'])

    def test_invalid_result_not_retried(self):
        calls = {'n': 0}

        def fake_diagnose(projected):
            calls['n'] += 1
            return {'not_a_diagnosis': True}

        result = diagnose({'task_id': 't'}, diagnose_fn=fake_diagnose)
        self.assertEqual(calls['n'], 1)
        self.assertEqual(result['status'], 'invalid_result')
        self.assertIn('handoff to human', ' '.join(result['recovery_suggestions']))
        self.assertEqual(result['cost'], {'calls': 1, 'tokens': None})
        self.assertFalse(result['training_eligible'])

    def test_limits_gate_blocks_call(self):
        def fake_diagnose(projected):
            raise AssertionError('diagnose_fn must not be called when limits are exhausted')

        state = _fresh_state()
        state['calls'] = state['max_calls']
        result = diagnose({'task_id': 't'}, diagnose_fn=fake_diagnose,
                          limits_state=state, now=100)
        self.assertEqual(result['status'], 'limits_blocked')
        self.assertEqual(result['cost'], {'calls': 0, 'tokens': None})
        self.assertIn('handoff to human', result['reason'])
        self.assertEqual(result['limits_state']['calls'], state['max_calls'])

    def test_plain_string_result(self):
        result = diagnose({'task_id': 't'}, diagnose_fn=lambda projected: 'free-form diagnosis text')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['diagnosis'], 'free-form diagnosis text')
        self.assertEqual(result['root_cause_category'], 'UNKNOWN')
        self.assertFalse(result['simulated'])
        self.assertEqual(result['cost'], {'calls': 1, 'tokens': None})


class LabelTrajectoryCase(unittest.TestCase):
    def test_all_sources_labeled_and_preserved(self):
        segments = [
            {
                'source': source,
                'stage': 'verify',
                'raw_failure': {'stage': 'verify', 'category': 'VALIDATOR_REJECT', 'reason': 'boom'},
                'handoff_to': source,
                'model_identity': None,
                'cost': None,
            }
            for source in TRAJECTORY_SOURCES
        ]
        labeled = label_trajectory(segments)
        self.assertEqual([segment['source'] for segment in labeled], list(TRAJECTORY_SOURCES))
        for original, got in zip(segments, labeled):
            self.assertEqual(got, original)
            self.assertIsNot(got, original)

    def test_takeover_mislabeled_as_teacher_raises(self):
        with self.assertRaises(ValueError):
            label_trajectory([{'source': 'teacher', 'takeover': True, 'action': 'fix'}])

    def test_takeover_mislabeled_other_source_raises(self):
        with self.assertRaises(ValueError):
            label_trajectory([{'source': 'deterministic_tool', 'takeover_by': 'supervisor'}])

    def test_missing_or_unknown_source_raises(self):
        with self.assertRaises(ValueError):
            label_trajectory([{'stage': 'verify'}])
        with self.assertRaises(ValueError):
            label_trajectory([{'source': 'model', 'stage': 'verify'}])

    def test_non_dict_segment_raises(self):
        with self.assertRaises(ValueError):
            label_trajectory(['teacher'])

    def test_input_not_mutated(self):
        segments = [{'source': 'teacher', 'note': 'x'}]
        snapshot = copy.deepcopy(segments)
        label_trajectory(segments)
        self.assertEqual(segments, snapshot)


class ModuleGuardCase(unittest.TestCase):
    def test_no_network_no_env_value_access_no_pilot_hardcoding(self):
        source = (REPO_ROOT / 'data_factory' / 'supervisor_diagnosis.py').read_text()
        for forbidden in ('import os', 'os.environ', 'requests', 'httpx', 'urlopen', '.env'):
            self.assertNotIn(forbidden, source)
        for pilot in ('flatten', 'chain', 'from_iterable'):
            self.assertNotIn(pilot, source)


if __name__ == '__main__':
    unittest.main()
