"""M0 trial-production entry and budget verification (isolated, no network).

Runs against the current repo configs for the NO_GO path and against
in-memory green configs for the GO path. No Store is opened, no network is
touched, and the real configs/.env is never read.
"""
import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from data_factory.common.schema import ROOT, canonical, digest, parse
from data_factory.supervisor_trial_entry import assess_trial_entry, build_launch_plan, main
from data_factory.trial_readiness import assess_readiness

CONFIG_PATH = ROOT / 'configs' / 'data_factory.json'
MANIFEST_PATH = ROOT / 'configs' / 'c1_first_batch_manifest.json'
CURRENT_DIGEST = '2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc'
ENTRY_KEYS = {'verdict', 'readiness', 'budget', 'entry_guards', 'pending_user_decisions', 'training_eligible'}
PENDING_IDS = {'network-enabled-true', 'manifest-approval-and-same-store-client', 'school-free-quota'}
LAUNCH_GUARD_IDS = {'client-type-mode', 'no-transcripts', 'same-store-client', 'run-id-separate-store'}


def current_pair():
    return parse(CONFIG_PATH.read_text()), parse(MANIFEST_PATH.read_text())


def green_config():
    return dict(
        network_enabled=True,
        paid_provider_enabled=False,
        max_paid_budget=0,
        max_total_calls=20,
        max_retries=0,
        timeout_seconds=360,
        providers={'school': {'paid': False}},
        routing={'high_level_decomposition': 'school'},
        search={'max_money': 0},
    )


def ok_budget():
    return dict(model_reserved=0, model_limit=10, http_consumed=0, http_limit=20)


class AssessCurrent(unittest.TestCase):
    def setUp(self):
        self.config, self.manifest = current_pair()

    def test_current_config_no_go(self):
        entry = assess_trial_entry(self.config, self.manifest)
        self.assertEqual(entry['verdict'], 'NO_GO')
        self.assertEqual(set(entry), ENTRY_KEYS)
        self.assertFalse(entry['training_eligible'])

    def test_readiness_embedded_verbatim(self):
        entry = assess_trial_entry(self.config, self.manifest)
        self.assertEqual(entry['readiness'],
                         assess_readiness(self.config, self.manifest))
        self.assertEqual(entry['readiness']['verdict'], 'NO_GO')
        self.assertEqual(entry['readiness']['manifest_digest'], CURRENT_DIGEST)

    def test_pending_exactly_three(self):
        entry = assess_trial_entry(self.config, self.manifest)
        decisions = entry['pending_user_decisions']
        self.assertEqual(len(decisions), 3)
        self.assertEqual({d['id'] for d in decisions}, PENDING_IDS)
        for decision in decisions:
            self.assertEqual(set(decision), {'id', 'title', 'what_user_must_do', 'blocks_what'})
        approval = next(d for d in decisions
                        if d['id'] == 'manifest-approval-and-same-store-client')
        self.assertIn(CURRENT_DIGEST, approval['what_user_must_do'])

    def test_budget_missing_unverified_no_fabrication(self):
        entry = assess_trial_entry(self.config, self.manifest)
        self.assertEqual(entry['budget']['status'], 'UNVERIFIED')
        for lane in (entry['budget']['model'], entry['budget']['http']):
            self.assertEqual(lane['status'], 'UNVERIFIED')
            self.assertIsNone(lane['used'])
            self.assertIsNone(lane['limit'])

    def test_entry_guards_eleven_and_labeled(self):
        entry = assess_trial_entry(self.config, self.manifest)
        guards = {g['id']: g for g in entry['entry_guards']}
        self.assertEqual(len(entry['entry_guards']), 11)
        for guard in entry['entry_guards']:
            self.assertEqual(set(guard), {'id', 'status', 'basis', 'detail'})
        self.assertEqual(guards['network-enabled']['status'], 'PENDING_USER')
        self.assertEqual(guards['network-enabled']['basis'], 'user_decision')
        self.assertEqual(guards['manifest-approved']['status'], 'PENDING_USER')
        self.assertEqual(guards['manifest-approved']['basis'], 'user_decision')
        self.assertEqual(guards['paid-closed']['status'], 'PASS')
        self.assertEqual(guards['paid-closed']['basis'], 'config')
        self.assertEqual(guards['routing-free']['status'], 'PASS')
        self.assertEqual(guards['batch-budget']['status'], 'PASS')
        for launch_id in LAUNCH_GUARD_IDS:
            self.assertEqual(guards[launch_id]['basis'], 'launch_injection')
            self.assertEqual(guards[launch_id]['status'], 'UNVERIFIED')


class AssessGreen(unittest.TestCase):
    def setUp(self):
        self.config = green_config()
        self.manifest = parse(MANIFEST_PATH.read_text())
        self.approved = (digest(self.manifest),)

    def test_green_go_pending_empty(self):
        entry = assess_trial_entry(self.config, self.manifest,
                                   approved_manifests=self.approved,
                                   budget_snapshot=ok_budget())
        self.assertEqual(entry['verdict'], 'GO')
        self.assertEqual(entry['pending_user_decisions'], [])
        self.assertEqual(entry['readiness']['verdict'], 'GO')
        self.assertEqual(entry['budget']['status'], 'PASS')
        self.assertFalse(entry['training_eligible'])

    def test_unapproved_digest_keeps_no_go(self):
        entry = assess_trial_entry(self.config, self.manifest,
                                   budget_snapshot=ok_budget())
        self.assertEqual(entry['verdict'], 'NO_GO')
        self.assertIn('manifest-approval-and-same-store-client',
                      {d['id'] for d in entry['pending_user_decisions']})


class AssessBudget(unittest.TestCase):
    def setUp(self):
        self.config = green_config()
        self.manifest = parse(MANIFEST_PATH.read_text())
        self.approved = (digest(self.manifest),)

    def _entry(self, snapshot):
        return assess_trial_entry(self.config, self.manifest,
                                  approved_manifests=self.approved,
                                  budget_snapshot=snapshot)

    def test_model_exceeded_no_go(self):
        entry = self._entry(dict(model_reserved=10, model_limit=10,
                                 http_consumed=0, http_limit=20))
        self.assertEqual(entry['verdict'], 'NO_GO')
        self.assertEqual(entry['budget']['status'], 'EXCEEDED')
        self.assertEqual(entry['budget']['model']['status'], 'EXCEEDED')
        self.assertEqual(entry['budget']['http']['status'], 'PASS')

    def test_http_exceeded_no_go(self):
        entry = self._entry(dict(model_reserved=0, model_limit=10,
                                 http_consumed=20, http_limit=20))
        self.assertEqual(entry['verdict'], 'NO_GO')
        self.assertEqual(entry['budget']['status'], 'EXCEEDED')
        self.assertEqual(entry['budget']['http']['status'], 'EXCEEDED')
        self.assertEqual(entry['budget']['model']['status'], 'PASS')

    def test_partial_snapshot_unverified_no_go(self):
        entry = self._entry(dict(model_reserved=0, model_limit=10))
        self.assertEqual(entry['budget']['status'], 'UNVERIFIED')
        self.assertEqual(entry['budget']['model']['status'], 'PASS')
        self.assertEqual(entry['budget']['http']['status'], 'UNVERIFIED')
        self.assertEqual(entry['verdict'], 'NO_GO')

    def test_non_dict_snapshot_unverified(self):
        self.assertEqual(self._entry(None)['budget']['status'], 'UNVERIFIED')
        self.assertEqual(self._entry('nope')['budget']['status'], 'UNVERIFIED')


class LaunchPlan(unittest.TestCase):
    def setUp(self):
        self.config, self.manifest = current_pair()
        self.no_go_entry = assess_trial_entry(self.config, self.manifest)
        self.go_entry = assess_trial_entry(green_config(), self.manifest,
                                           approved_manifests=(digest(self.manifest),),
                                           budget_snapshot=ok_budget())

    def test_no_go_not_executable_with_unmet(self):
        plan = build_launch_plan(self.no_go_entry, run_id='m0-test-run')
        self.assertFalse(plan['executable'])
        self.assertEqual(plan['verdict'], 'NO_GO')
        self.assertTrue(plan['unmet'])
        self.assertIn('readiness: network-enabled (BLOCKED)', plan['unmet'])
        self.assertIn('user_decision: network-enabled-true', plan['unmet'])
        self.assertIn('budget: UNVERIFIED', plan['unmet'])
        self.assertEqual(plan['manifest_digest'], CURRENT_DIGEST)
        self.assertEqual(len(plan['steps']), 7)
        self.assertFalse(plan['training_eligible'])

    def test_go_executable_no_unmet(self):
        plan = build_launch_plan(self.go_entry, run_id='m0-test-run')
        self.assertTrue(plan['executable'])
        self.assertEqual(plan['unmet'], [])

    def test_no_executable_live_command_strings(self):
        for plan in (build_launch_plan(self.no_go_entry, run_id='r1'),
                     build_launch_plan(self.go_entry, run_id='r2')):
            text = canonical(plan)
            for forbidden in ('run_batch(', 'ExplorationClient(', 'python -m', 'python3 -m'):
                self.assertNotIn(forbidden, text)

    def test_empty_run_id_raises(self):
        with self.assertRaises(ValueError):
            build_launch_plan(self.no_go_entry, run_id='')
        with self.assertRaises(ValueError):
            build_launch_plan(self.no_go_entry, run_id=None)


class NoMutation(unittest.TestCase):
    def test_inputs_not_mutated(self):
        config, manifest = current_pair()
        approved = (digest(manifest),)
        snapshot = ok_budget()
        config_copy = copy.deepcopy(config)
        manifest_copy = copy.deepcopy(manifest)
        snapshot_copy = copy.deepcopy(snapshot)
        assess_trial_entry(config, manifest, approved_manifests=approved, budget_snapshot=snapshot)
        self.assertEqual(config, config_copy)
        self.assertEqual(manifest, manifest_copy)
        self.assertEqual(snapshot, snapshot_copy)
        entry = assess_trial_entry(config, manifest, approved_manifests=approved,
                                   budget_snapshot=snapshot)
        entry_copy = copy.deepcopy(entry)
        build_launch_plan(entry, run_id='r')
        self.assertEqual(entry, entry_copy)


class MainCli(unittest.TestCase):
    def _run(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_main_current_config_returns_1(self):
        code, output = self._run(['--config', str(CONFIG_PATH),
                                  '--manifest', str(MANIFEST_PATH)])
        self.assertEqual(code, 1)
        payload = json.loads(output)
        self.assertEqual(payload['verdict'], 'NO_GO')
        self.assertEqual(set(payload), ENTRY_KEYS)
        self.assertFalse(payload['training_eligible'])
        # No self-approval trace and no secret-shaped field in the output.
        self.assertNotIn('"network_enabled":true', output)
        self.assertNotIn('"network_enabled": true', output)
        for key in ('api_key', 'token', 'secret', 'password'):
            self.assertNotIn('"' + key + '"', output)

    def test_main_probe_values_never_echoed(self):
        config = green_config()
        config['providers']['school'].update(
            api_key_env='PROBE_KEY_12345', model_env='PROBE_MODEL_67890')
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / 'config.json'
            config_path.write_text(canonical(config), encoding='utf-8')
            code, output = self._run(['--config', str(config_path),
                                      '--manifest', str(MANIFEST_PATH)])
        # budget_snapshot 缺省（main 不读 Store）→ 预算 UNVERIFIED → NO_GO
        self.assertEqual(code, 1)
        self.assertNotIn('PROBE_KEY_12345', output)
        self.assertNotIn('PROBE_MODEL_67890', output)


if __name__ == '__main__':
    unittest.main()
