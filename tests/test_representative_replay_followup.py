"""Prepared offline Replay cases. Human review remains separate from tests.

Muse can execute these on the supported CPython 3.12 environment. No test in
this file grants manual admission to the 50-task corpus, even when it passes.
"""
import copy
import sys
import unittest
from tempfile import TemporaryDirectory

from data_factory.common.schema import ROOT, parse
from data_factory.common.storage import Store
from data_factory.representative_tasks_v013 import build_representative_jobs, replay_review_packet
from data_factory.teacher_experiment_v013 import run_experiment


class RepresentativeReplayFollowupCases(unittest.TestCase):
    def test_packet_is_ten_recipes_six_semantic_tasks_with_manual_review_pending(self):
        packet = replay_review_packet()
        self.assertEqual(len(packet['recipes']), 10)
        self.assertEqual(packet['semantic_tasks'], 6)
        self.assertEqual(packet['manual_replay_confirmed'], 0)
        self.assertFalse(packet['expansion_allowed'])
        self.assertEqual(packet['regression']['id'], 'T1')
        self.assertTrue(all(row['review_status'] == 'PENDING_MANUAL_REPLAY' for row in packet['recipes']))
        features = {feature for row in packet['recipes'] for feature in row['features']}
        self.assertTrue({'unknown-query', 'repair', 'multi-primitive', 'primitive-suggestion'} <= features)
        self.assertFalse(packet['formal_export_enabled'])

    def test_unknown_and_recovery_recipes_preserve_explicit_formal_actions(self):
        _, jobs = build_representative_jobs()
        jobs = {job['id']: job for job in jobs}
        self.assertEqual(jobs['R08']['actions'][0]['action'], 'REQUIRE')
        self.assertTrue(jobs['R08']['task']['unknowns'])
        self.assertEqual([row['action'] for row in jobs['R09']['actions'][:3]],
                         ['IMPLEMENT', 'IMPLEMENT', 'BACKTRACK'])
        self.assertFalse(jobs['R10']['execution_eligible'])
        self.assertEqual(jobs['R10']['actions'][-1]['action'], 'DEFER')

    @unittest.skipUnless(sys.version_info[:2] == (3, 12), 'frozen worker requires CPython 3.12')
    def test_offline_replay_covers_bir_dag_unknown_repair_and_honest_gap(self):
        config = parse((ROOT / 'configs/teacher_experiment_v013.json').read_text())
        config['execution_enabled'] = True
        self.assertFalse(config['network_enabled'])
        with TemporaryDirectory() as root:
            store = Store(root)
            result = run_experiment(store, config=config, operator_run=True, allow_execution=True,
                                    run_id='manual-replay-preparation')
            rows = {row['job']: row for row in result['rows']}
            for identifier in ('R01', 'R02', 'R03', 'R04', 'R05', 'R06', 'R07', 'R08', 'R09'):
                with self.subTest(job=identifier):
                    self.assertTrue(rows[identifier]['result']['business_verified'])
            events = [store.get('workspace_events', identifier) for identifier in rows['R09']['record_ids']]
            self.assertTrue(any(row['gate'] != 'PASS' for row in events))
            self.assertTrue(any((row.get('action') or {}).get('action') == 'BACKTRACK' for row in events))
            self.assertFalse(rows['R10']['result']['business_verified'])
            self.assertEqual(rows['R10']['result']['action_counts'].get('DEFER'), 1)
            self.assertFalse(any(row.get('kind') == 'teacher-http-attempt' for row in store.records('raw')))
            self.assertEqual(replay_review_packet()['manual_replay_confirmed'], 0)

    @unittest.skipUnless(sys.version_info[:2] == (3, 12), 'frozen worker requires CPython 3.12')
    def test_original_t1_remains_an_independent_offline_regression(self):
        from data_factory.protocol_suite import build_jobs, load_catalog, run_arm
        from data_factory.representative_tasks_v013 import RepresentativeReplay
        catalog = load_catalog()
        jobs, _ = build_jobs(catalog)
        original = next(job for job in jobs if job['id'] == 'T1')
        # Replay T1's original trusted interface/oracle using the existing plan.
        plans = parse((ROOT / 'examples/protocol-v012/primitive-plans.json').read_text())
        plan = copy.deepcopy(plans['order_total'])
        actions = [dict(action='BIND', params={'primitive': name})
                   for name in dict.fromkeys(step['primitive'] for step in plan['steps'])]
        actions += [dict(action='IMPLEMENT', params={'plan': plan}), dict(action='VERIFY'), dict(action='CLOSE')]
        producer = RepresentativeReplay(dict(actions=actions))
        config = parse((ROOT / 'configs/protocol_direction_v012.json').read_text())
        config['execution_enabled'] = True
        with TemporaryDirectory() as root:
            result = run_arm(Store(root), original, 'teacher_without_example', config,
                producer=producer, allow_execution=True, run_id='original-T1-regression')
        self.assertTrue(result['result']['business_verified'])
