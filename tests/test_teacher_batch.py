"""Directed acceptance for the C2a offline batch entry (work order 07).

Offline fixture transcripts only; no network client is created. The live
guards are exercised by constructing an ExplorationClient whose config is
never used for a request because run_batch must reject it first.
"""
import copy
import unittest
from tempfile import TemporaryDirectory

from data_factory.common.client import Client
from data_factory.common.schema import canonical, digest
from data_factory.common.storage import Store
from data_factory.protocol_suite import build_jobs, load_catalog
from data_factory.teacher_batch import FixtureTeacher, run_batch
from data_factory.teacher_client import ExplorationClient


class TeacherBatchCases(unittest.TestCase):
    def setUp(self):
        jobs, _ = build_jobs(load_catalog())
        self.job = next(job for job in jobs if job['id'] == 'T1')
        self.target = self.job['task']['target']
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name + '/out')
        self.vault = Store(self.temp.name + '/vault')
        self.search = dict(beam_width=1, candidates_per_state=1, rollout_depth=8,
                           max_total_calls=8, max_actions=8, max_money=0)

    def private(self, **changes):
        result = dict(id=self.job['id'], base_revision=self.job['base_revision'],
                      task_digest=digest(self.job['task']),
                      trusted_contracts=copy.deepcopy(self.job['trusted_contracts']),
                      oracle_cases=copy.deepcopy(self.job['oracle_cases']))
        result.update(changes)
        return result

    def manifest(self, private=None, **row_changes):
        ref = self.vault.artifact(private if private is not None else self.private())
        row = dict(id=self.job['id'], task=copy.deepcopy(self.job['task']),
                   base_revision=self.job['base_revision'], evaluator_ref=ref)
        row.update(row_changes)
        return dict(version='c1-batch-v1', jobs=[row])

    def action(self, kind, params=None):
        return dict(kind='workspace_action', action=dict(
            version='workspace-0.1.2', action=kind, target=self.target,
            base_revision=self.job['base_revision'], obligations=['root'],
            params=params or {}, rationale='offline fixture'))

    def transcript(self):
        plan = dict(kind='primitives', steps=[
            dict(id='sum', primitive='list.int_sum', args=[{'input': 0}]),
            dict(id='clamp', primitive='int.clamp_nonnegative', args=[{'step': 'sum'}])],
            output={'step': 'clamp'})
        return [self.action('IMPLEMENT', {'plan': plan}),
                self.action('VERIFY'), self.action('CLOSE')]

    def run_offline(self, manifest=None, run_id='batch-1', **kwargs):
        kwargs.setdefault('transcripts', {self.job['id']: self.transcript()})
        kwargs.setdefault('allow_execution', True)
        return run_batch(self.store, self.vault,
                         manifest if manifest is not None else self.manifest(),
                         run_id=run_id, search=self.search, harness_limits={}, **kwargs)

    def test_offline_fixture_end_to_end_passes(self):
        result = self.run_offline()
        self.assertEqual(result['mode'], 'offline-fixture')
        self.assertFalse(result['training_eligible'])
        row = result['jobs'][0]
        self.assertEqual(row['status'], 'PASS')
        self.assertTrue(row['business_verified'])
        self.assertFalse(row['training_eligible'])
        full = self.store.read(row['result_ref'])
        self.assertEqual(full['action_counts'],
                         {'BIND': 2, 'IMPLEMENT': 1, 'VERIFY': 1, 'CLOSE': 1})

    def test_same_run_id_resumes_without_reexecution(self):
        first = self.run_offline()
        events = len(self.store.records('workspace_events'))
        second = self.run_offline()
        self.assertEqual(second['jobs'], first['jobs'])
        self.assertEqual(len(self.store.records('workspace_events')), events)

    def test_manifest_validation_rejects_bad_shapes(self):
        good = self.manifest()
        variants = [
            dict(version='c1-batch-v0', jobs=good['jobs']),
            dict(version='c1-batch-v1', jobs=[]),
            dict(version='c1-batch-v1', jobs=good['jobs'] * 2),
            dict(version='c1-batch-v1', jobs=[dict(good['jobs'][0], extra='x')]),
            dict(version='c1-batch-v1', jobs=[{k: v for k, v in good['jobs'][0].items()
                                               if k != 'evaluator_ref'}]),
            dict(version='c1-batch-v1', jobs=[dict(good['jobs'][0], id='')]),
        ]
        for manifest in variants:
            with self.assertRaises(ValueError):
                self.run_offline(manifest=manifest)

    def test_same_store_and_positive_money_rejected(self):
        with self.assertRaises(ValueError):
            run_batch(self.store, self.store, self.manifest(), run_id='x',
                      search=self.search, harness_limits={},
                      transcripts={self.job['id']: self.transcript()})
        with self.assertRaises(ValueError):
            run_batch(self.store, self.vault, self.manifest(), run_id='x',
                      search=dict(self.search, max_money=1), harness_limits={},
                      transcripts={self.job['id']: self.transcript()})
        with self.assertRaises(ValueError):
            self.run_offline(transcripts=None)

    def live_teacher(self, **config_changes):
        config = dict(network_enabled=True, paid_provider_enabled=False,
                      max_paid_budget=0, max_total_calls=8, versions={},
                      routing={'high_level_decomposition': 'school'},
                      providers={'school': dict(base_url='https://fixture.invalid/v1',
                                                model='fixture', paid=False)})
        config.update(config_changes)
        return ExplorationClient(Client(config, self.store), allow_network=True)

    def run_live(self, teacher, manifest=None, **kwargs):
        return run_batch(self.store, self.vault,
                         manifest if manifest is not None else self.manifest(),
                         run_id='live-1', search=self.search, harness_limits={},
                         teacher=teacher, **kwargs)

    def test_live_guards_reject_unapproved_paid_and_mixed(self):
        manifest = self.manifest()
        teacher = self.live_teacher()
        self.assertEqual(teacher.mode, 'real')
        with self.assertRaises(ValueError):  # manifest not approved
            self.run_live(teacher, manifest)
        with self.assertRaises(ValueError):  # transcripts mixed with live
            self.run_live(teacher, manifest,
                          approved_manifests=[digest(manifest)],
                          transcripts={self.job['id']: self.transcript()})
        with self.assertRaises(ValueError):  # not an ExplorationClient
            self.run_live(object(), manifest, approved_manifests=[digest(manifest)])
        paid = self.live_teacher()
        paid.client.config['providers']['school']['paid'] = True
        with self.assertRaises(ValueError):  # paid provider
            self.run_live(paid, manifest, approved_manifests=[digest(manifest)])
        budget = self.live_teacher()
        budget.client.config['max_paid_budget'] = 1
        with self.assertRaises(ValueError):  # positive paid budget
            self.run_live(budget, manifest, approved_manifests=[digest(manifest)])
        offline = self.live_teacher(network_enabled=False)
        with self.assertRaises(ValueError):  # network not explicitly enabled
            self.run_live(offline, manifest, approved_manifests=[digest(manifest)])

    def test_private_binding_mismatch_blocks_without_leaking(self):
        secret = 'expected-answer-must-not-leak'
        cases = self.private()['oracle_cases']
        cases[self.target]['cases'][0]['expected'] = secret
        variants = [
            self.private(task_digest='0' * 64, oracle_cases=cases),
            self.private(base_revision='stale-revision', oracle_cases=cases),
            self.private(oracle_cases={self.target: dict(covers=['other'],
                         cases=cases[self.target]['cases'])}),
        ]
        for index, private in enumerate(variants):
            result = self.run_offline(manifest=self.manifest(private),
                                      run_id='blocked-%d' % index)
            row = result['jobs'][0]
            self.assertEqual(row['status'], 'BLOCKED')
            self.assertFalse(row['business_verified'])
            self.assertEqual(row['category'], 'CONFIGURATION_BLOCKED')
            self.assertNotIn(secret, canonical(result))

    def test_blocked_job_not_retried_under_same_run_id(self):
        manifest = self.manifest(self.private(task_digest='0' * 64))
        first = self.run_offline(manifest=manifest, run_id='blocked-once')
        self.assertEqual(first['jobs'][0]['status'], 'BLOCKED')
        # Identical signature under the same run_id replays the BLOCKED
        # summary; it never blindly resends. Changing the manifest under the
        # same run_id conflicts with the immutable batch-input record and is
        # rejected outright; recovery requires a fresh run_id.
        second = self.run_offline(manifest=manifest, run_id='blocked-once')
        self.assertEqual(second['jobs'], first['jobs'])
        fixed = self.manifest()
        with self.assertRaises(ValueError):
            self.run_offline(manifest=fixed, run_id='blocked-once')
        third = self.run_offline(manifest=fixed, run_id='blocked-retry-new-id')
        self.assertEqual(third['jobs'][0]['status'], 'PASS')

    def test_fixture_teacher_consumes_transcript_in_order(self):
        teacher = FixtureTeacher([self.action('IMPLEMENT'), self.action('VERIFY')])
        visible = dict(base_revision='rev-1')
        first = teacher.propose(visible, call_index=0)
        second = teacher.propose(dict(base_revision='rev-2'), call_index=0)
        self.assertEqual(first['data']['action']['action'], 'IMPLEMENT')
        self.assertEqual(first['data']['action']['base_revision'], 'rev-1')
        self.assertEqual(second['data']['action']['action'], 'VERIFY')
        self.assertEqual(second['data']['action']['base_revision'], 'rev-2')
        state = teacher.runtime_state()
        restored = FixtureTeacher([self.action('IMPLEMENT'), self.action('VERIFY'),
                                   self.action('CLOSE')])
        restored.restore_runtime_state(state)
        third = restored.propose(dict(base_revision='rev-3'), call_index=0)
        self.assertEqual(third['data']['action']['action'], 'CLOSE')
        with self.assertRaises(StopIteration):
            teacher.propose(visible, call_index=0)


if __name__ == '__main__':
    unittest.main()
