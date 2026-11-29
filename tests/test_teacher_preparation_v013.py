"""Written-only P2 acceptance cases. NOT RUN in this development round."""
import copy
import os
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from jsonschema import Draft202012Validator
from data_factory.common.schema import ROOT, parse, digest, schema, validate
from data_factory.common.storage import Store
from data_factory.teacher_schema import exploration_schema
from data_factory.teacher_ablation import permissions
from data_factory.repair_queue import RepairQueue, attribution
from data_factory.repair_teacher import DeepSeekFlashRepair, PaidRepairBlocked
from data_factory.representative_tasks_v013 import build_representative_jobs, plan, RepresentativeReplay
from data_factory.teacher_experiment_v013 import run_experiment
from data_factory.experiment_metrics_v013 import summarize


class PreparationCases(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(temp.name)

    def enqueue(self, **changes):
        queue = RepairQueue(self.store)
        state = dict(root='root', nodes={}, history=[])
        args = dict(run_id='run', task_id='task', target='root', failure_id='bad',
            failure=dict(category='PROTOCOL_ERROR', reason='missing field'),
            before_ref=self.store.artifact(state), after_ref=self.store.artifact(state),
            context_ref=self.store.artifact({'nodes': {'root': {}}, 'root': 'root'}))
        args.update(changes)
        return queue.enqueue(**args)

    def test_closed_configuration_schemas(self):
        for name, filename in [('repair_teacher_v013', 'repair_teacher_v013.json'),
                ('teacher_experiment_v013', 'teacher_experiment_v013.json'),
                ('representative_tasks_v013', 'representative_tasks_v013.json')]:
            Draft202012Validator.check_schema(schema(name))
            value = parse((ROOT / 'configs' / filename).read_text())
            validate(name, value)
            with self.assertRaises(ValueError):
                validate(name, dict(value, teacher_approved=True))

    def test_attribution_does_not_blame_unknown_or_configuration(self):
        for category in ('CONFIGURATION_BLOCKED', 'INFRASTRUCTURE_ERROR', 'PROTOCOL_ERROR'):
            self.assertEqual(attribution({'category': category})[0], category)
        self.assertEqual(attribution({'gate': 'UNKNOWN'})[0], 'REASONABLE_UNKNOWN')
        self.assertEqual(attribution({'reason': 'insufficient information'})[0], 'UNATTRIBUTED')
        self.assertEqual(attribution({'verification': {'status': 'FAIL', 'executed': True}},
                         verification_mode='independent-local-cases')[0], 'MODEL_ERROR')

    def test_queue_immutable_idempotence_and_restart(self):
        item = self.enqueue()
        self.assertEqual(self.enqueue(), item)
        queue = RepairQueue(self.store)
        event = queue.add_candidate(item['item_id'], {'body': []}, operation_id='repair-1')
        self.assertEqual(queue.add_candidate(item['item_id'], {'body': []}, operation_id='repair-1'), event)
        with self.assertRaises(ValueError):
            queue.add_candidate(item['item_id'], {'body': [1]}, operation_id='repair-1')
        reopened = RepairQueue(Store(self.store.root))
        self.assertEqual(len(reopened.pending()), 1)
        self.assertFalse(reopened.pending()[0]['automatic_negative'])
        self.assertEqual(reopened.events(item['item_id']), [event])

    def test_queue_snapshots_are_not_teacher_read_permissions(self):
        item = self.enqueue(before_ref=self.store.artifact({'private_evaluator_material': 'operator only'}))
        packet = RepairQueue(self.store).public_packet(item['item_id'])
        self.assertNotIn('before_ref', packet)
        self.assertNotIn('private_evaluator_material', str(packet))
        self.assertTrue(packet['independent_verification_required'])
        with self.assertRaises(ValueError):
            self.enqueue(failure_id='leak', context_ref=self.store.artifact({'oracle_cases': [1]}))

    def test_execution_case_observations_are_private_but_static_details_survive(self):
        from data_factory.common.feedback import public_feedback
        from data_factory.teacher_tools import public
        original = dict(verification=dict(status='FAIL', executed=True, cases=[{'observed': 123}], oracle_ref='private'),
                        validation={'diagnostics': [{'rule_id': 'REF.SCOPE', 'details': {'actual': 'missing'}}]})
        visible = public_feedback(original)
        self.assertNotIn('cases', visible['verification'])
        self.assertNotIn('oracle_ref', visible['verification'])
        self.assertEqual(visible['validation'], original['validation'])
        self.assertIn('cases', original['verification'])
        public(visible)
        with self.assertRaises(ValueError):
            public(original)

    def test_static_observation_cannot_resolve_queue(self):
        item = self.enqueue()
        queue = RepairQueue(self.store)
        queue.add_static_observation(item['item_id'], {'status': 'PASS'}, operation_id='static')
        self.assertEqual(len(queue.pending()), 1)
        self.assertNotIn('RESOLVED', [e['event_type'] for e in queue.events(item['item_id'])])
        with self.assertRaises(ValueError):
            queue.followup(item['item_id'], 'teacher-invented-evidence')

    def test_followup_with_no_verification_is_retained_without_false_resolution(self):
        state = dict(root='root', nodes={'root': {'status': 'OPEN', 'verification': None}}, history=[])
        item = self.enqueue(before_ref=self.store.artifact(state), after_ref=self.store.artifact(state))
        record = dict(id='local-followup-fixture', action={'action': 'VERIFY', 'target': 'root'},
            before_ref=self.store.artifact(state), after_ref=self.store.artifact(state),
            snapshot_ref=self.store.artifact({'state': state}), terminal='UNKNOWN',
            verification_mode='independent-local-cases')
        record['sha256'] = digest(record)
        self.store.append('workspace_events', record['id'], record)
        self.store.commit('workspace-v012:' + digest('run'), None, {'run_id': 'run', 'records': [record]})
        event = RepairQueue(self.store).followup(item['item_id'], record['id'])
        self.assertEqual(event['event_type'], 'FOLLOWUP')
        self.assertFalse(event['payload']['executed'])
        self.assertFalse(event['payload']['related_candidate'])

    def test_repair_verification_cannot_borrow_an_identical_task_from_another_run(self):
        item = self.enqueue()
        with self.assertRaisesRegex(ValueError, 'original run'):
            RepairQueue(self.store).followup(item['item_id'], 'some-other-run-event')

    def test_paid_adapter_is_constructible_without_credentials_and_never_calls(self):
        with patch.dict(os.environ, {}, clear=True), patch('data_factory.repair_teacher.Client') as client:
            adapter = DeepSeekFlashRepair(self.store)
            self.assertEqual(adapter.status()['status'], 'BLOCKED')
            with self.assertRaises(PaidRepairBlocked):
                adapter.stage('unused', operation_id='one')
            with self.assertRaises(PaidRepairBlocked):
                adapter.stage('unused', operation_id='one', operator_enabled=True)
            client.assert_not_called()
        self.assertFalse(any(row.get('kind') == 'paid-repair-reservation' for row in self.store.records('raw')))

    def test_paid_budget_zero_blocks_even_with_env_presence(self):
        config = parse((ROOT / 'configs/repair_teacher_v013.json').read_text())
        config.update(enabled=True, network_enabled=True, paid_provider_enabled=True, currency='operator-units')
        env = {config['provider'][key]: 'fixture-placeholder' for key in ('model_env', 'base_url_env', 'api_key_env')}
        with patch.dict(os.environ, env), patch('data_factory.repair_teacher.Client') as client:
            with self.assertRaises(PaidRepairBlocked):
                DeepSeekFlashRepair(self.store, config).stage('unused', operation_id='one', operator_enabled=True)
            client.assert_not_called()

    def test_ablation_contract_disallows_disabled_tools(self):
        self.assertEqual(permissions({'default_enabled': False}), ())
        allowed = permissions({'default_enabled': False, 'groups': {'syntax': True}})
        self.assertEqual(set(allowed), {'explore:list_bir_capabilities', 'explore:get_bir_reference'})
        with self.assertRaises(ValueError):
            permissions({'tools': {'invented_tool': True}})
        spec = exploration_schema([], allow_suggestions=False)
        tool_call = dict(kind='tool_call', call_id='one', tool='list_bir_capabilities', arguments={})
        self.assertTrue(list(Draft202012Validator(spec).iter_errors(tool_call)))
        self.assertTrue(list(Draft202012Validator(spec).iter_errors({'kind': 'primitive_suggestion'})))

    def test_representative_tasks_use_existing_literal_oracles(self):
        manifest, jobs = build_representative_jobs()
        catalog = parse((ROOT / manifest['catalog']).read_text())
        self.assertEqual(len(jobs), 10)
        self.assertEqual(sum(job['execution_eligible'] for job in jobs), 9)
        self.assertEqual(len({job['scenario']['interface'] for job in jobs if job['execution_eligible']}), 6)
        for job in jobs:
            if job['execution_eligible']:
                cases = job['oracle_cases'][job['task']['target']]['cases']
                self.assertEqual(cases, catalog['oracles'][job['scenario']['interface']]['cases'])
                self.assertFalse(job['tested'])
        boundary = jobs[-1]
        self.assertFalse(boundary['trusted_contracts'])
        self.assertFalse(boundary['oracle_cases'])
        validate('primitive_suggestion_v012', boundary['suggestion'])
        self.assertEqual(plan()['expansion']['additional_required'], 44)

    def test_primitive_replay_requires_formal_bind_first(self):
        _, jobs = build_representative_jobs()
        for job in jobs:
            if job['scenario']['route'] == 'primitive':
                actions = job['actions']
                self.assertEqual(actions[0]['action'], 'BIND')
                self.assertEqual(actions[-3]['action'], 'IMPLEMENT')

    def test_default_experiment_is_not_run_and_has_null_measured_rates(self):
        with patch('data_factory.teacher_experiment_v013.SearchRunner') as runner:
            result = run_experiment(self.store)
            runner.assert_not_called()
        metrics = result['metrics']
        self.assertEqual(metrics['status'], 'NOT_RUN')
        self.assertEqual(metrics['coverage']['denominator'], 9)
        self.assertIsNone(metrics['business_pass']['value'])
        self.assertIsNone(metrics['shape_pass']['value'])
        self.assertIsNone(metrics['cost_per_success'])
        self.assertFalse(metrics['automatic_negative'])

    def test_execution_and_network_require_separate_explicit_gates(self):
        with self.assertRaises(ValueError):
            run_experiment(self.store, operator_run=True, allow_execution=True)
        with self.assertRaises(ValueError):
            run_experiment(self.store, arm='teacher', producer_factory=lambda job: None)

    def test_mixed_provenance_cannot_be_pooled(self):
        row = dict(job='R01', arm='teacher', provenance='mock', ablation_hash='one', status='NOT_RUN')
        with self.assertRaises(ValueError):
            summarize(self.store, [row, dict(row, job='R02', provenance='real')], configured_executable_ids=['R01', 'R02'])

    @unittest.skipUnless(sys.version_info[:2] == (3, 12), 'frozen validator requires CPython 3.12')
    def test_future_local_differential_execution_is_explicit(self):
        # Future authorized test only: both paths use unchanged literal oracles.
        config = parse((ROOT / 'configs/teacher_experiment_v013.json').read_text())
        config['execution_enabled'] = True
        result = run_experiment(self.store, config=config, operator_run=True, allow_execution=True,
                                run_id='future-local-acceptance')
        measured = {row['job']: row for row in result['rows']}
        for identifier in ('R01', 'R02', 'R03', 'R04', 'R05', 'R06', 'R07', 'R08', 'R09'):
            self.assertTrue(measured[identifier]['result']['business_verified'], identifier)
        self.assertEqual(result['metrics']['coverage']['numerator'], 9)
        self.assertFalse(measured['R10']['result']['business_verified'])
        self.assertEqual(result['metrics']['task_success']['numerator'], 9)

if __name__ == '__main__':
    unittest.main()
