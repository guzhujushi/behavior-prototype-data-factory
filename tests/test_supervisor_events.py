"""M1 — supervisor event view, failure classification, deterministic anomaly detection.

All cases run against an isolated temporary Store (mock/simulated data only);
nothing touches the real Store, the network, or a model.
"""
import copy
import json
import unittest
from tempfile import TemporaryDirectory

from data_factory.common.feedback import failure
from data_factory.common.storage import Store
from data_factory.supervisor_events import (
    DEFAULT_RULES,
    EVENT_VERSION,
    FAILURE_CATEGORIES,
    classify_failure,
    detect_anomalies,
    load_events,
    make_event,
    record_event,
)


def make(*, batch_id='b', task_id='t', attempt_id='a', stage='verify',
         failure_category=None, workspace_revision=None, evidence_refs=(),
         model=None, provider=None, budget=None, timestamp=None,
         source='deterministic', detail=None):
    return make_event(batch_id=batch_id, task_id=task_id, attempt_id=attempt_id,
                      stage=stage, failure_category=failure_category,
                      workspace_revision=workspace_revision,
                      evidence_refs=evidence_refs, model=model, provider=provider,
                      budget=budget, timestamp=timestamp, source=source, detail=detail)


class MakeEventCase(unittest.TestCase):
    def test_required_ids_raise(self):
        with self.assertRaises(ValueError):
            make(batch_id='', task_id='t', attempt_id='a')
        with self.assertRaises(ValueError):
            make(batch_id='b', task_id=None, attempt_id='a')
        with self.assertRaises(ValueError):
            make(batch_id='b', task_id='t', attempt_id='')

    def test_detail_private_fields_stripped(self):
        event = make(failure_category='VALIDATOR_REJECT',
                     detail={'oracle_cases': [{'id': 1}], 'expected_results': 'secret',
                             'hidden_tests': 'h', 'reference_implementation': 'r',
                             'oracle_ref': 'o', 'public_note': 'safe'})
        detail = event['detail']
        for key in ('oracle_cases', 'expected_results', 'hidden_tests',
                    'reference_implementation', 'oracle_ref'):
            self.assertNotIn(key, detail)
        self.assertEqual(detail['public_note'], 'safe')

    def test_version_and_training_flag(self):
        event = make()
        self.assertEqual(event['version'], EVENT_VERSION)
        self.assertFalse(event['training_eligible'])
        self.assertIsNone(event['timestamp'])

    def test_invalid_failure_category_raises(self):
        with self.assertRaises(ValueError):
            make(failure_category='NOT_A_CATEGORY')

    def test_detail_credential_fields_stripped_recursively(self):
        detail = {
            'safe_field': 'kept',
            'config': {'api_key': 'api-key-value',
                       'nested': [{'Access_Token': 'access-token-value', 'ok': 1}]},
            'AUTHORIZATION': 'auth-value',
            'rows': [{'PASSWORD': 'password-value'}, 'plain'],
            'refresh_token': 'refresh-value',
            'private_key': 'private-key-value',
            'secret': 'secret-value',
            'credential': 'credential-value',
            'credentials': ['credentials-value'],
            'apikey': 'apikey-value',
            'oracle_ref': 'oracle-value',
        }
        event = make(detail=detail)
        rendered = json.dumps(event, sort_keys=True)
        for value in ('api-key-value', 'access-token-value', 'auth-value',
                      'password-value', 'refresh-value', 'private-key-value',
                      'secret-value', 'credential-value', 'credentials-value',
                      'apikey-value', 'oracle-value'):
            self.assertNotIn(value, rendered)
        self.assertEqual(event['detail']['safe_field'], 'kept')
        self.assertEqual(event['detail']['config']['nested'][0]['ok'], 1)
        self.assertEqual(event['detail']['rows'], [{}, 'plain'])


class RecordLoadCase(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.store = Store(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_roundtrip_and_idempotent_duplicate(self):
        event = make(failure_category='NETWORK', timestamp=111)
        first = record_event(self.store, event)
        second = record_event(self.store, event)
        self.assertEqual(first, second)
        loaded = load_events(self.store)
        self.assertEqual(loaded, [event])

    def test_does_not_pollute_other_channels(self):
        record_event(self.store, make())
        self.assertEqual(self.store.records('raw'), [])
        self.assertEqual(self.store.records('workspace_events'), [])
        self.assertEqual(self.store.records('review'), [])
        self.assertEqual(len(self.store.records('events')), 1)

    def test_load_filters_by_batch_and_task(self):
        record_event(self.store, make(task_id='t1', batch_id='b1'))
        record_event(self.store, make(task_id='t2', batch_id='b1'))
        record_event(self.store, make(task_id='t1', batch_id='b2'))
        self.assertEqual([e['task_id'] for e in load_events(self.store, batch_id='b1')],
                         ['t1', 't2'])
        self.assertEqual([e['batch_id'] for e in load_events(self.store, task_id='t1')],
                         ['b1', 'b2'])

    def test_missing_timestamp_sorted_last(self):
        record_event(self.store, make(attempt_id='no-ts', timestamp=None))
        record_event(self.store, make(attempt_id='with-ts', timestamp=5))
        loaded = load_events(self.store)
        self.assertEqual([e['attempt_id'] for e in loaded], ['with-ts', 'no-ts'])

    def test_shared_channel_isolated_by_version(self):
        # A foreign record (like runner.py) sharing the 'events' channel must
        # not be returned by load_events.
        self.store.append('events', 'external-event-id',
                          {'schema_version': 'df-0.1', 'event_id': 'external-event-id'})
        record_event(self.store, make())
        self.assertEqual(len(load_events(self.store)), 1)


class ClassifyFailureCase(unittest.TestCase):
    def test_429_maps_to_rate_limit(self):
        envelope = {'stage': 'teacher.exploration', 'category': 'INFRASTRUCTURE_ERROR',
                    'reason': 'HTTP 429 Too Many Requests', 'error_type': 'HTTPStatusError'}
        self.assertEqual(classify_failure(envelope), 'RATE_LIMIT')
        self.assertEqual(classify_failure(
            {'category': 'INFRASTRUCTURE_ERROR', 'reason': 'status 429'}), 'RATE_LIMIT')
        self.assertEqual(classify_failure(
            {'category': 'PROTOCOL_ERROR', 'reason': 'rate limited'}), 'RATE_LIMIT')

    def test_budget_maps_to_budget_exhausted(self):
        self.assertEqual(classify_failure(
            {'category': 'HARNESS_BUDGET', 'reason': 'model/HTTP budget exhausted'}),
            'BUDGET_EXHAUSTED')

    def test_retrieval_miss(self):
        self.assertEqual(classify_failure(
            {'category': 'INFRASTRUCTURE_ERROR',
             'reason': 'primitive retrieval miss: no candidate found'}), 'RETRIEVAL_MISS')

    def test_canonical_categories_pass_through(self):
        for category in FAILURE_CATEGORIES:
            self.assertEqual(classify_failure({'category': category, 'reason': 'x'}), category)

    def test_legacy_category_mapping(self):
        self.assertEqual(classify_failure(
            {'category': 'INFRASTRUCTURE_ERROR', 'reason': 'connection timeout'}), 'NETWORK')
        self.assertEqual(classify_failure({'category': 'PERMISSION', 'reason': 'denied'}),
                         'CONFIGURATION_BLOCKED')
        self.assertEqual(classify_failure({'category': 'BUSINESS_ERROR', 'reason': 'fail'}),
                         'VALIDATOR_REJECT')
        self.assertEqual(classify_failure({'category': 'REASONABLE_UNKNOWN', 'reason': 'x'}),
                         'UNKNOWN')

    def test_unknown_never_raises(self):
        self.assertEqual(classify_failure({'category': 'SOMETHING_NEW', 'reason': 'odd'}),
                         'UNKNOWN')
        self.assertEqual(classify_failure('totally-unrecognized'), 'UNKNOWN')
        self.assertEqual(classify_failure(None), 'UNKNOWN')
        self.assertEqual(classify_failure(42), 'UNKNOWN')

    def test_default_envelope_text_overrides_default_category(self):
        budget = failure(ValueError('model/HTTP budget exhausted'), 'trial.production')
        self.assertEqual(budget['category'], 'PROTOCOL_ERROR')
        self.assertEqual(classify_failure(budget), 'BUDGET_EXHAUSTED')
        retrieval = failure(ValueError('retrieval miss: no candidate found'),
                            'trial.production')
        self.assertEqual(retrieval['category'], 'PROTOCOL_ERROR')
        self.assertEqual(classify_failure(retrieval), 'RETRIEVAL_MISS')
        timeout = failure(ValueError('connection timeout while contacting teacher'),
                          'trial.production')
        self.assertEqual(timeout['category'], 'PROTOCOL_ERROR')
        self.assertEqual(classify_failure(timeout), 'NETWORK')

    def test_explicit_non_default_category_not_overridden_by_text(self):
        envelope = failure(ValueError('model/HTTP budget exhausted'),
                           'trial.production', category='NETWORK')
        self.assertEqual(envelope['category'], 'NETWORK')
        self.assertEqual(classify_failure(envelope), 'NETWORK')
        envelope = failure(ValueError('connection timeout'), 'trial.production',
                           category='BUDGET_EXHAUSTED')
        self.assertEqual(envelope['category'], 'BUDGET_EXHAUSTED')
        self.assertEqual(classify_failure(envelope), 'BUDGET_EXHAUSTED')


class DetectAnomaliesCase(unittest.TestCase):
    def ev(self, **kwargs):
        return make(**kwargs)

    def kinds(self, anomalies):
        return [anomaly['kind'] for anomaly in anomalies]

    def test_single_failure_no_anomaly(self):
        self.assertEqual(detect_anomalies([self.ev(failure_category='VALIDATOR_REJECT')]), [])

    def test_repeated_error_at_threshold(self):
        events = [self.ev(attempt_id=f'a{i}', failure_category='PROTOCOL_ERROR')
                  for i in range(3)]
        anomalies = detect_anomalies(events)
        self.assertIn('REPEATED_ERROR', self.kinds(anomalies))
        repeated = next(a for a in anomalies if a['kind'] == 'REPEATED_ERROR')
        self.assertEqual(repeated['count'], 3)
        self.assertEqual(len(repeated['evidence_event_ids']), 3)
        self.assertEqual(repeated['scope']['task_id'], 't')

    def test_stagnation_when_revision_not_progressing(self):
        events = [self.ev(attempt_id=f'a{i}', workspace_revision='r1') for i in range(3)]
        self.assertIn('STAGNATION', self.kinds(detect_anomalies(events)))

    def test_no_stagnation_when_progressing(self):
        events = [self.ev(attempt_id=f'a{i}', workspace_revision=f'r{i}') for i in range(5)]
        self.assertNotIn('STAGNATION', self.kinds(detect_anomalies(events)))

    def test_retrieval_repeated_failure(self):
        events = [self.ev(attempt_id=f'a{i}', failure_category='RETRIEVAL_MISS')
                  for i in range(3)]
        kinds = self.kinds(detect_anomalies(events))
        self.assertIn('RETRIEVAL_REPEATED_FAILURE', kinds)
        self.assertNotIn('REPEATED_ERROR', kinds)

    def test_oracle_repeated_reject(self):
        events = [self.ev(attempt_id=f'a{i}', failure_category='ORACLE_REJECT')
                  for i in range(3)]
        self.assertIn('ORACLE_REPEATED_REJECT', self.kinds(detect_anomalies(events)))

    def test_cross_task_systemic(self):
        events = [self.ev(task_id=f't{i}', failure_category='ORACLE_REJECT')
                  for i in range(3)]
        anomalies = detect_anomalies(events)
        self.assertIn('CROSS_TASK_SYSTEMIC', self.kinds(anomalies))
        systemic = next(a for a in anomalies if a['kind'] == 'CROSS_TASK_SYSTEMIC')
        self.assertIsNone(systemic['scope']['task_id'])
        self.assertEqual(systemic['count'], 3)

    def test_mechanical_disposition_always_deterministic(self):
        events = [self.ev(attempt_id='a1', failure_category='RATE_LIMIT'),
                  self.ev(attempt_id='a2', failure_category='BUDGET_EXHAUSTED'),
                  self.ev(attempt_id='a3', failure_category='NETWORK'),
                  self.ev(attempt_id='a4', failure_category='ENVIRONMENT')]
        by_kind = {a['kind']: a for a in detect_anomalies(events)}
        for kind in ('RATE_LIMIT', 'BUDGET', 'NETWORK', 'ENVIRONMENT'):
            self.assertEqual(by_kind[kind]['disposition'], 'deterministic')

    def test_threshold_configurable(self):
        two = [self.ev(attempt_id=f'a{i}', failure_category='PROTOCOL_ERROR') for i in range(2)]
        self.assertEqual(self.kinds(detect_anomalies(two)), [])
        rules = dict(DEFAULT_RULES)
        rules['repeat_threshold'] = 2
        self.assertIn('REPEATED_ERROR', self.kinds(detect_anomalies(two, rules=rules)))
        # A non-positive/invalid threshold silently falls back to the default.
        self.assertEqual(self.kinds(detect_anomalies(two, rules={'repeat_threshold': 0})), [])

    def test_missing_rule_keys_fall_back_to_defaults(self):
        events = [self.ev(attempt_id=f'a{i}', failure_category='PROTOCOL_ERROR')
                  for i in range(DEFAULT_RULES['repeat_threshold'])]
        self.assertIn('REPEATED_ERROR', self.kinds(detect_anomalies(events, rules={})))

    def test_pure_function_no_mutation(self):
        events = [self.ev(attempt_id=f'a{i}', failure_category='PROTOCOL_ERROR')
                  for i in range(3)]
        snapshot = copy.deepcopy(events)
        rules = dict(DEFAULT_RULES)
        detect_anomalies(events, rules=rules)
        self.assertEqual(events, snapshot)
        self.assertEqual(rules, dict(DEFAULT_RULES))

    def test_deterministic_same_input_same_output(self):
        events = [self.ev(attempt_id=f'a{i}', failure_category='ORACLE_REJECT',
                          task_id=f't{i % 4}') for i in range(8)]
        self.assertEqual(detect_anomalies(events), detect_anomalies(events))

    def test_mechanical_repeats_do_not_repeat_or_escalate(self):
        for category, kind in (('RATE_LIMIT', 'RATE_LIMIT'), ('NETWORK', 'NETWORK'),
                               ('BUDGET_EXHAUSTED', 'BUDGET'),
                               ('ENVIRONMENT', 'ENVIRONMENT')):
            events = [self.ev(attempt_id=f'a{i}', failure_category=category)
                      for i in range(3)]
            anomalies = detect_anomalies(events)
            kinds = self.kinds(anomalies)
            self.assertIn(kind, kinds)
            self.assertNotIn('REPEATED_ERROR', kinds)
            self.assertNotIn('CROSS_TASK_SYSTEMIC', kinds)
            for anomaly in anomalies:
                self.assertEqual(anomaly['disposition'], 'deterministic')

    def test_mechanical_cross_task_not_systemic(self):
        for category in ('RATE_LIMIT', 'NETWORK', 'BUDGET_EXHAUSTED', 'ENVIRONMENT'):
            events = [self.ev(task_id=f't{i}', attempt_id=f'a{i}',
                              failure_category=category) for i in range(3)]
            anomalies = detect_anomalies(events)
            kinds = self.kinds(anomalies)
            self.assertNotIn('CROSS_TASK_SYSTEMIC', kinds)
            self.assertNotIn('REPEATED_ERROR', kinds)
            self.assertEqual({anomaly['disposition'] for anomaly in anomalies},
                             {'deterministic'})

    def test_stagnation_single_attempt_multiple_stages_not_triggered(self):
        events = [self.ev(attempt_id='a0', stage=f'stage{i}',
                          workspace_revision='r1') for i in range(3)]
        self.assertNotIn('STAGNATION', self.kinds(detect_anomalies(events)))

    def test_stagnation_unknown_revision_not_counted(self):
        events = [self.ev(attempt_id=f'a{i}', workspace_revision=None)
                  for i in range(3)]
        self.assertNotIn('STAGNATION', self.kinds(detect_anomalies(events)))

    def test_stagnation_count_is_distinct_attempts(self):
        events = [self.ev(attempt_id=f'a{i}', workspace_revision='r1')
                  for i in range(3)]
        stagnation = next(anomaly for anomaly in detect_anomalies(events)
                          if anomaly['kind'] == 'STAGNATION')
        self.assertEqual(stagnation['count'], 3)

    def test_result_stable_under_permutation(self):
        events = []
        for i in range(3):
            events.append(self.ev(task_id='t1', attempt_id=f'p{i}',
                                  failure_category='PROTOCOL_ERROR'))
        for i in range(3):
            events.append(self.ev(task_id='t2', attempt_id=f's{i}',
                                  workspace_revision='r1'))
        events.append(self.ev(task_id='t2', attempt_id='s1', stage='extra-stage',
                              workspace_revision='r1'))
        for i in range(3):
            events.append(self.ev(task_id='t3', attempt_id=f'm{i}',
                                  failure_category='RATE_LIMIT'))
        for i in range(3):
            events.append(self.ev(task_id='t4', attempt_id=f'o{i}',
                                  failure_category='ORACLE_REJECT'))
        base = detect_anomalies(events)
        base_kinds = self.kinds(base)
        self.assertIn('REPEATED_ERROR', base_kinds)
        self.assertIn('STAGNATION', base_kinds)
        self.assertIn('ORACLE_REPEATED_REJECT', base_kinds)
        self.assertIn('RATE_LIMIT', base_kinds)
        self.assertNotIn('CROSS_TASK_SYSTEMIC', base_kinds)
        for permuted in (list(reversed(events)),
                         events[5:] + events[:5],
                         events[1::2] + events[0::2]):
            self.assertEqual(len(permuted), len(events))
            self.assertEqual(detect_anomalies(permuted), base)


if __name__ == '__main__':
    unittest.main()
