"""Acceptance for the C1 first-batch ten tasks (work order 08).

Offline fixture lane only: run_batch with explicit transcripts, separate
private/output Stores, no network client. training_eligible stays False.
Oracle expectations in c1_tasks.py are hand-derived from the task semantics;
these tests verify them through the real Runtime (SearchRunner + PureExecution).
"""
import copy
import json
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
from tempfile import TemporaryDirectory

from data_factory.c1_tasks import BATCH_VERSION, build_first_batch, main as build_main, task_definitions
from data_factory.common.schema import ROOT, canonical, digest, parse
from data_factory.common.storage import Store
from data_factory.protocol_suite import build_jobs, load_catalog
from data_factory.teacher_tools import public
from data_factory.teacher_batch import run_batch

SEARCH = dict(beam_width=1, candidates_per_state=1, rollout_depth=12,
              max_total_calls=12, max_actions=12, max_money=0)

# Last-IMPLEMENT tamper per task: swap the first step's primitive for another
# qualified seed of the same input type so the oracle must reject the result.
FIRST_STEP_SWAPS = {
    'c1-01-combo-slot-index': 'str.upper',
    'c1-02-combo-shipment-total': 'list.int_count',
    'c1-03-combo-buffer-margin': 'int.clamp_nonnegative',
    'c1-04-combo-code-label': 'str.upper',
    'c1-05-query-unit-price': 'int.clamp_nonnegative',
    'c1-06-query-slot-length': 'str.upper',
    'c1-07-recovery-restock-value': 'int.clamp_nonnegative',
    'c1-08-recovery-count-label': 'list.int_sum',
}


def _action(definition, entry):
    params = copy.deepcopy(entry.get('params', {}))
    version = 'protocol-body-0.1.2' if 'function' in params else 'workspace-0.1.2'
    return dict(kind='workspace_action', action=dict(
        version=version, action=entry['action'], target=definition['task']['target'],
        base_revision=definition['base_revision'], obligations=['root'],
        params=params, rationale='c1 first-batch offline fixture'))


def _transcript(definition, *, remove_require=False, truncate_to=None):
    entries = [entry for entry in definition['reference_plan']
               if not (remove_require and entry['action'] == 'REQUIRE')]
    if truncate_to is not None:
        entries = entries[:truncate_to]
    return [_action(definition, entry) for entry in entries]


def _tampered_transcript(definition):
    entries = copy.deepcopy(definition['reference_plan'])
    implement = next(entry for entry in reversed(entries) if entry['action'] == 'IMPLEMENT')
    params = implement['params']
    if 'plan' in params:
        params['plan']['steps'][0]['primitive'] = FIRST_STEP_SWAPS[definition['id']]
    else:
        expected0 = definition['oracle_cases'][definition['task']['target']]['cases'][0]['expected']
        params['body'] = [dict(op='return', value=dict(const=expected0 + 1))]
    return [_action(definition, entry) for entry in entries]


class C1FirstBatchCases(unittest.TestCase):
    def setUp(self):
        self.definitions = task_definitions()
        self.by_id = {definition['id']: definition for definition in self.definitions}
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.vault = Store(self.temp.name + '/vault')
        self.manifest = build_first_batch(self.temp.name + '/vault')

    def fresh_store(self, name):
        return Store(self.temp.name + '/out-' + name)

    def _run_batch(self, store, run_id, manifest=None, transcripts=None, harness_limits=None):
        return run_batch(store, self.vault, manifest if manifest is not None else self.manifest,
                         run_id=run_id, search=dict(SEARCH),
                         harness_limits=dict(harness_limits or {}),
                         transcripts=transcripts, allow_execution=True)

    def single_job_manifest(self, job_id, vault=None):
        row = next(row for row in self.manifest['jobs'] if row['id'] == job_id)
        return dict(version=BATCH_VERSION, jobs=[row])

    # -- construction invariants -------------------------------------------

    def test_ten_unique_ids_and_category_counts(self):
        ids = [definition['id'] for definition in self.definitions]
        self.assertEqual(len(ids), 10)
        self.assertEqual(len(set(ids)), 10)
        counts = {}
        for definition in self.definitions:
            counts[definition['category']] = counts.get(definition['category'], 0) + 1
        self.assertEqual(counts, {'combo': 4, 'query': 2, 'recovery': 2, 'pure_bir': 2})

    def test_public_tasks_pass_public_and_contract_invariants(self):
        for definition in self.definitions:
            task = definition['task']
            public_output = public(task)
            self.assertEqual(public_output['target'], task['target'])
            contract = definition['trusted_contracts'][task['target']]
            self.assertIs(contract['exact_domain'], True)
            suite = definition['oracle_cases'][task['target']]
            self.assertTrue(suite['cases'])
            self.assertTrue(task['obligations'])
            self.assertTrue(set(task['obligations']) <= set(suite['covers']))
            if definition['category'] == 'query':
                subject = task['permissions'][0]
                self.assertIn(subject, definition['query_sources'])
                self.assertEqual(suite['fact_revisions'][subject],
                                 definition['query_sources'][subject]['revision'])
            else:
                self.assertEqual(definition['query_sources'], {})
                self.assertEqual(task['unknowns'], [])

    def test_ids_targets_and_digets_do_not_overlap_reserved_sets(self):
        digests_seen = set()
        for definition in self.definitions:
            task_digest = digest(definition['task'])
            self.assertNotIn(task_digest, digests_seen)
            digests_seen.add(task_digest)
        catalog = load_catalog()
        jobs, blocked = build_jobs(catalog)
        frozen_ids = {row['source_unit'] for row in catalog['tasks']}
        frozen_targets = {job['task']['target'] for job in jobs} | {row['target'] for row in blocked}
        reserved_h = {'H%d' % index for index in range(1, 21)}
        for definition in self.definitions:
            self.assertNotIn(definition['id'], frozen_ids | reserved_h)
            self.assertNotIn(definition['task']['target'], frozen_targets)
            self.assertNotIn(definition['task']['target'], reserved_h)

    # -- manifest -----------------------------------------------------------

    def test_manifest_structure_and_determinism(self):
        first = build_first_batch(self.temp.name + '/det-a')
        second = build_first_batch(self.temp.name + '/det-b')
        self.assertEqual(first, second)
        self.assertEqual(canonical(first), canonical(second))
        self.assertEqual(self.manifest, first)
        self.assertEqual(self.manifest['version'], BATCH_VERSION)
        self.assertEqual(len(self.manifest['jobs']), 10)
        for row in self.manifest['jobs']:
            self.assertEqual(set(row), {'id', 'task', 'base_revision', 'evaluator_ref'})
            private = self.vault.read(row['evaluator_ref'])
            self.assertEqual(private['task_digest'], digest(row['task']))
            self.assertEqual(private['base_revision'], row['base_revision'])

    def test_public_manifest_hides_oracle_expectations_and_facts(self):
        blob = canonical(self.manifest)
        for definition in self.definitions:
            suite = definition['oracle_cases'][definition['task']['target']]
            for case in suite['cases']:
                self.assertNotIn(canonical({'expected': case['expected']}), blob)
                self.assertNotIn(canonical(case), blob)
            for subject, fact in definition['query_sources'].items():
                self.assertNotIn(fact['value'], blob)

    def test_committed_manifest_matches_fresh_build(self):
        committed = parse((ROOT / 'configs/c1_first_batch_manifest.json').read_text(encoding='utf-8'))
        fresh = build_first_batch(self.temp.name + '/committed-check')
        self.assertEqual(committed, fresh)
        self.assertEqual(canonical(committed), canonical(fresh))

    # -- offline Runtime smoke ----------------------------------------------

    def test_reference_plans_pass_every_task_offline(self):
        transcripts = {definition['id']: _transcript(definition) for definition in self.definitions}
        store = self.fresh_store('smoke')
        # The offline batch default caps global fixture model calls at 12;
        # the ten-job batch needs 34, so the test supplies an explicit harness
        # budget. Offline fixtures charge no tokens or money.
        result = self._run_batch(store, 'c1-smoke', transcripts=transcripts,
                                 harness_limits={'max_global_model_calls': 200})
        self.assertEqual(result['mode'], 'offline-fixture')
        self.assertFalse(result['training_eligible'])
        passed = {}
        for row in result['jobs']:
            self.assertEqual(row['status'], 'PASS', row)
            self.assertTrue(row['business_verified'])
            self.assertFalse(row['training_eligible'])
            passed[row['job']] = row
        for category in ('combo', 'query', 'recovery', 'pure_bir'):
            category_ids = [d['id'] for d in self.definitions if d['category'] == category]
            for job_id in category_ids:
                self.assertIn(job_id, passed)

    def test_tampered_reference_rejected_per_task(self):
        statuses = {}
        for definition in self.definitions:
            store = self.fresh_store('neg-' + definition['id'])
            result = self._run_batch(store, 'c1-neg-' + definition['id'],
                              manifest=self.single_job_manifest(definition['id']),
                              transcripts={definition['id']: _tampered_transcript(definition)})
            row = result['jobs'][0]
            self.assertNotEqual(row['status'], 'PASS', definition['id'])
            self.assertFalse(row['business_verified'], definition['id'])
            statuses[definition['id']] = row.get('status')
        self.assertEqual(set(statuses), {d['id'] for d in self.definitions})

    def test_query_tasks_require_query_sources(self):
        from data_factory.c1_tasks import _private_object
        for definition in (d for d in self.definitions if d['category'] == 'query'):
            # (a) private job without query_sources: REQUIRE cannot resolve
            vault = Store(self.temp.name + '/vault-nosrc-' + definition['id'])
            private = _private_object(definition)
            private.pop('query_sources', None)
            reference = vault.artifact(private)
            manifest = dict(version=BATCH_VERSION, jobs=[dict(
                id=definition['id'], task=copy.deepcopy(definition['task']),
                base_revision=definition['base_revision'], evaluator_ref=reference)])
            store = self.fresh_store('nosrc-' + definition['id'])
            result = run_batch(store, vault, manifest, run_id='c1-nosrc-' + definition['id'],
                               search=dict(SEARCH), harness_limits={},
                               transcripts={definition['id']: _transcript(definition)},
                               allow_execution=True)
            self.assertNotEqual(result['jobs'][0]['status'], 'PASS', definition['id'])
            self.assertFalse(result['jobs'][0]['business_verified'])
            # (b) transcript without the REQUIRE action: unknown stays unresolved
            store = self.fresh_store('noreq-' + definition['id'])
            result = self._run_batch(store, 'c1-noreq-' + definition['id'],
                              manifest=self.single_job_manifest(definition['id']),
                              transcripts={definition['id']: _transcript(definition, remove_require=True)})
            self.assertNotEqual(result['jobs'][0]['status'], 'PASS', definition['id'])
            self.assertFalse(result['jobs'][0]['business_verified'])

    def test_recovery_resume_and_interruption_semantics(self):
        recovery = self.by_id['c1-08-recovery-count-label']
        # Completed run replays under the same run_id without re-execution.
        store = self.fresh_store('rec-done')
        first = self._run_batch(store, 'c1-r8-done', manifest=self.single_job_manifest(recovery['id']),
                         transcripts={recovery['id']: _transcript(recovery)})
        self.assertEqual(first['jobs'][0]['status'], 'PASS')
        events = len(store.records('workspace_events'))
        second = self._run_batch(store, 'c1-r8-done', manifest=self.single_job_manifest(recovery['id']),
                          transcripts={recovery['id']: _transcript(recovery)})
        self.assertEqual(second['jobs'], first['jobs'])
        self.assertEqual(len(store.records('workspace_events')), events)
        # Interrupted run (transcript exhausted mid-sequence) records a
        # summary, never re-executes under the same run_id, and a fresh
        # run_id with the complete transcript recovers to PASS.
        interrupted = self.fresh_store('rec-int')
        truncated = {recovery['id']: _transcript(recovery, truncate_to=2)}
        run_a = self._run_batch(interrupted, 'c1-r8-int', manifest=self.single_job_manifest(recovery['id']),
                         transcripts=truncated)
        events_a = len(interrupted.records('workspace_events'))
        run_b = self._run_batch(interrupted, 'c1-r8-int', manifest=self.single_job_manifest(recovery['id']),
                         transcripts=truncated)
        self.assertEqual(run_b['jobs'], run_a['jobs'])
        self.assertEqual(len(interrupted.records('workspace_events')), events_a)
        self.assertNotEqual(run_a['jobs'][0]['status'], 'PASS')
        run_c = self._run_batch(interrupted, 'c1-r8-int-resumed', manifest=self.single_job_manifest(recovery['id']),
                         transcripts={recovery['id']: _transcript(recovery)})
        self.assertEqual(run_c['jobs'][0]['status'], 'PASS')
        self.assertTrue(run_c['jobs'][0]['business_verified'])
        # The wrong-first recovery task records two IMPLEMENT attempts in one run.
        restock = self.by_id['c1-07-recovery-restock-value']
        store = self.fresh_store('rec-fix')
        result = self._run_batch(store, 'c1-r7-fix', manifest=self.single_job_manifest(restock['id']),
                          transcripts={restock['id']: _transcript(restock)})
        self.assertEqual(result['jobs'][0]['status'], 'PASS')
        implements = [event for event in store.records('workspace_events')
                      if event.get('action', {}).get('action') == 'IMPLEMENT']
        self.assertEqual(len(implements), 2)

    # -- CLI ------------------------------------------------------------------

    def test_cli_writes_manifest_and_prints_summary_without_oracle_values(self):
        private_root = self.temp.name + '/cli-private'
        manifest_out = self.temp.name + '/cli-manifest.json'
        buffer = StringIO()
        with redirect_stdout(buffer):
            code = build_main(['--private-store', private_root, '--manifest-out', manifest_out])
        self.assertEqual(code, 0)
        written = parse(Path(manifest_out).read_text(encoding='utf-8'))
        self.assertEqual(written, build_first_batch(self.temp.name + '/cli-rebuild'))
        summary = json.loads(buffer.getvalue())
        self.assertEqual(summary['tasks'], 10)
        self.assertEqual(summary['categories'], {'combo': 4, 'query': 2, 'recovery': 2, 'pure_bir': 2})
        self.assertEqual(summary['manifest_digest'], digest(written))
        for definition in self.definitions:
            suite = definition['oracle_cases'][definition['task']['target']]
            for case in suite['cases']:
                self.assertNotIn(canonical({'expected': case['expected']}), buffer.getvalue())



if __name__ == '__main__':
    unittest.main()
