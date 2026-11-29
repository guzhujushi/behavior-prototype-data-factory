"""Written-only acceptance cases for protocol direction. NOT RUN this round.

No teacher API in these tests. The local replay case invokes the pure worker
when an operator later authorizes test execution. Static reverse uses compile.
"""
import copy
import io
import sys
import unittest
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from unittest.mock import patch

from data_factory.common.schema import ROOT, digest, parse, validate
from data_factory.common.storage import Store
from data_factory.protocol_suite import load_catalog, build_jobs, matrix, ARMS, translated_body, run_arm, quality
from data_factory.protocol_assembly import assemble, assemble_action, AssemblyPolicy, public_protocol
from data_factory.adapters.execution_v012 import PureExecution
from data_factory.workspace_v012 import Workspace


class ProtocolCases(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()
        self.jobs, self.blocked = build_jobs(self.catalog)
        self.job = next(job for job in self.jobs if job['fixture'].get('body_file'))
        self.target = self.job['task']['target']
        self.contract = self.job['trusted_contracts'][self.target]
        self.function = next(iter(self.contract['bir_context']['functions'].values()))['name']
        self.body = parse((ROOT / self.job['fixture']['body_file']).read_text())
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)

    def proposal(self, **changes):
        result = dict(version='protocol-body-0.1.2', action='IMPLEMENT', target=self.target,
                      base_revision=self.job['base_revision'], obligations=['root'],
                      params={'function': self.function, 'body': self.body}, rationale='operator fixture')
        result.update(changes)
        return result

    def visible(self):
        executor = PureExecution(self.store, self.job['trusted_contracts'], self.job['oracle_cases'])
        return Workspace(self.store, self.job['task'], self.job['base_revision'],
                         context={'used': 'full'}, executor=executor).decision()

    def test_classifies_all_twenty_without_surrogate_contracts(self):
        self.assertEqual(len(self.jobs) + len(self.blocked), 20)
        self.assertEqual(len(self.jobs), 5)
        self.assertEqual(len(self.blocked), 15)
        self.assertTrue(all(row['reason'] for row in self.blocked))

    def test_trusted_hashes_and_all_child_oracles_are_complete(self):
        for job in self.jobs:
            for target, contract in job['trusted_contracts'].items():
                self.assertTrue(job['oracle_cases'][target]['cases'])
                if 'bir_context' in contract:
                    spec = next(iter(contract['bir_context']['functions'].values()))
                    self.assertEqual(contract['bir_bcs_sha256'], digest(contract['bir_context']))
                    self.assertEqual(contract['bir_function_sha256'], digest(spec))
                for subtask in contract.get('subtasks', []):
                    self.assertIn(subtask, job['trusted_contracts'])

    def test_float_domain_is_not_invented_as_a_core_bcs_type(self):
        for job in self.jobs:
            if job['fixture']['interface'] == 'discount_total':
                self.assertNotIn('bir_context', job['trusted_contracts'][job['task']['target']])
                self.assertIn('bir_blocked', job['fixture'])

    def test_body_assembly_preserves_contract_and_assigns_deterministic_metadata(self):
        before = copy.deepcopy(self.contract)
        first = assemble(self.contract, self.function, self.body)
        changed_ids = copy.deepcopy(self.body)
        changed_ids[0]['id'] = 'teacher-arbitrary-id'
        self.assertEqual(first, assemble(self.contract, self.function, changed_ids))
        self.assertEqual(self.contract, before)
        self.assertEqual(first['bcs'], self.contract['bir_context'])
        self.assertEqual(first['source_map'], {})

    def test_teacher_cannot_submit_bcs_or_evidence_in_body_envelope(self):
        for field in ('bcs', 'evidence', 'source_map', 'bir_bcs_sha256', 'expected'):
            proposal = self.proposal()
            proposal['params'][field] = {}
            with self.assertRaises(ValueError):
                assemble_action(proposal, self.job['trusted_contracts'])

    def test_wrong_trusted_hash_is_rejected_without_rewriting_it(self):
        contract = copy.deepcopy(self.contract)
        contract['bir_bcs_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            assemble(contract, self.function, self.body)
        self.assertEqual(contract['bir_bcs_sha256'], '0' * 64)

    def test_outer_and_core_action_schemas_both_accept_assembly(self):
        proposal = self.proposal()
        validate('protocol_action_v012', proposal)
        action = assemble_action(proposal, self.job['trusted_contracts'])
        validate('protocol_action_v012', action)
        validate('workspace_action_v012', action)

    def test_examples_are_disjoint_and_gold_is_not_in_teacher_view(self):
        visible = self.visible()
        without = public_protocol(visible, self.job['trusted_contracts'])
        with_example = public_protocol(visible, self.job['trusted_contracts'], examples=True)
        self.assertNotIn('example', without['protocol'])
        functions = {spec['function'] for spec in self.catalog['interfaces'].values()}
        self.assertNotIn(with_example['protocol']['example']['function'], functions)
        def keys(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    yield key
                    yield from keys(child)
            elif isinstance(value, list):
                for child in value:
                    yield from keys(child)
        self.assertFalse({'oracle_cases', 'cases', 'expected', 'allowed_primitives', 'body_file', 'python_file'} & set(keys(with_example)))

    def test_four_arms_use_identical_contracts_oracles_and_revision(self):
        result = matrix(self.catalog)
        jobs = {row['job'] for row in result['arms']}
        self.assertEqual(len(jobs), 2)
        for job in jobs:
            rows = [row for row in result['arms'] if row['job'] == job]
            self.assertEqual({row['arm'] for row in rows}, set(ARMS))
            for field in ('contract', 'oracle', 'base_revision'):
                self.assertEqual(len({row[field] for row in rows}), 1)

    def test_invalid_actual_proposal_is_retained_before_schema_failure(self):
        class Producer:
            mode = 'mock'
            fingerprint = 'invalid-fixture'
            def propose(inner, *args, **kwargs):
                return {'data': '{malformed json', 'transport': 'mock'}
        policy = AssemblyPolicy(self.store, Producer(), self.job['trusted_contracts'])
        with self.assertRaises(ValueError):
            policy.propose(self.visible(), sample_id='invalid', candidate_index=0, call_index=0)
        event = self.store.get('raw', 'protocol-proposal:invalid')
        self.assertEqual(self.store.read(event['proposal_ref']), '{malformed json')
        self.assertEqual(event['category'], 'PROTOCOL_ERROR')
        self.assertIn('context_ref', event)

    def test_successful_body_proposal_saves_original_and_validator_report(self):
        proposal = self.proposal()
        class Producer:
            mode = 'mock'
            fingerprint = 'body-fixture'
            def propose(inner, *args, **kwargs):
                return {'data': proposal, 'transport': 'mock'}
        policy = AssemblyPolicy(self.store, Producer(), self.job['trusted_contracts'], exact_fixture_domain=True)
        result = policy.propose(self.visible(), sample_id='body', candidate_index=0, call_index=0)
        event = self.store.get('raw', 'protocol-proposal:body')
        self.assertEqual(self.store.read(event['proposal_ref']), proposal)
        self.assertEqual(result['data']['version'], 'workspace-0.1.2')
        self.assertIn('report_ref', event['validation'])

    def test_metrics_do_not_pool_arms_or_call_unmeasured_runs_zero_percent(self):
        empty = quality([], ['a', 'b'], ['a'])
        self.assertIsNone(empty['manual_bir']['all_task_success_rate'])
        self.assertEqual(empty['manual_bir']['configuration_block_rate'], .5)
        rows = [dict(job='a', arm='manual_bir', status='PASS', executed=True, result={},
                     proposal_count=3, protocol_errors=1, verification_attempts=1, business_errors=0)]
        result = quality(rows, ['a', 'b'], ['a'])
        self.assertEqual(result['manual_bir']['all_task_success_rate'], .5)
        self.assertEqual(result['manual_bir']['executable_task_success_rate'], 1.0)
        self.assertIsNone(result['teacher_without_example']['protocol_error_rate'])

    def test_coldstart_default_is_no_generation(self):
        from data_factory.protocol_coldstart import main
        with patch('data_factory.protocol_coldstart.candidates', side_effect=AssertionError('must not generate')):
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main([]), 0)
        self.assertEqual(parse(output.getvalue())['generated_rows'], 0)

    def test_teacher_api_constructor_requires_explicit_authorization(self):
        from data_factory.protocol_teacher import ProtocolTeacher
        with self.assertRaises(ValueError):
            ProtocolTeacher(object())

    @unittest.skipUnless(sys.version_info[:2] == (3, 12), 'existing reverse translator uses Python 3.12 AST')
    def test_python_reverse_reuses_only_body_and_keeps_operator_bcs(self):
        before = copy.deepcopy(self.contract)
        body, receipt = translated_body((ROOT / self.job['fixture']['python_file']).read_text(), self.contract, self.store)
        bundle = assemble(self.contract, self.function, body)
        self.assertEqual(bundle['bcs'], before['bir_context'])
        self.assertEqual(self.contract, before)
        self.assertIn('bundle_ref', receipt)

    @unittest.skipUnless(sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 12), 'local worker requires exact profile')
    def test_manual_replay_to_verify_close_under_frozen_runtime(self):
        config = parse((ROOT / 'configs/protocol_direction_v012.json').read_text())
        config['execution_enabled'] = True
        result = run_arm(self.store, self.job, 'manual_bir', config, allow_execution=True)
        self.assertEqual(result['status'], 'PASS')
        self.assertTrue(result['executed'])
        self.assertTrue(result['validator_refs'])
        self.assertEqual(result['protocol_errors'], 0)
        self.assertTrue(any('runtime_event_ref' in event for event in self.store.records('raw')))


if __name__ == '__main__':
    unittest.main()
