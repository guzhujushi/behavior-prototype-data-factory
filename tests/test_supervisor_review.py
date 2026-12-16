"""M4 tests: AI primitive review (data_factory/supervisor_review).

All model calls are simulated through an injected diagnose_fn (declared
simulated=True). No network, no teacher call, no configs/.env read. The
Store used is an isolated temporary Store, which also proves that no
promotion record is ever written.
"""
import copy
import json
import tempfile
import unittest
from unittest import mock

from data_factory import primitive_ingest
from data_factory.common.schema import digest
from data_factory.common.storage import Store
from data_factory.supervisor_review import (
    RECOMMENDATIONS,
    deterministic_checks,
    review_candidate,
    review_packet,
)

PRIVILEGED_KEYS = ('oracle_ref', 'oracle_cases', 'hidden_tests',
                   'reference_implementation', 'expected_results', 'api_key')


def _digest(tag):
    return digest({'supervisor-review-test': tag})


def _full_entry():
    candidate_id = _digest('candidate')
    record_sha = _digest('candidate-record')
    source_sha = _digest('source')
    license_sha = _digest('license')
    return {
        'symbol': 'fn_alpha',
        'candidate_id': candidate_id,
        'candidate_sha256': record_sha,
        'execution_row_digest': _digest('execution-row'),
        'provider_digest': _digest('provider'),
        'source': [{'repo': 'example/repo', 'path': 'mod.py', 'line': 1,
                    'end_line': 5, 'commit': 'c' * 40, 'sha256': source_sha}],
        'original_contract': {'id': 'mined.example.fn_alpha', 'revision': 0,
                              'inputs': [{'builtin': 'str'}],
                              'output': {'builtin': 'str'},
                              'expandable': False},
        'restricted_domain': 'exact str input domain',
        'behavior': {'total': 8, 'failed': 0, 'immutable_arguments_unchanged': True},
        'mutation': {'symbol': 'fn_alpha',
                     'mutation': 'replace candidate with constant None',
                     'detected': True},
        'license_evidence': {'candidate_id': candidate_id,
                             'candidate_record_sha256': record_sha,
                             'status': 'CLEARED', 'license_label': 'MIT',
                             'license_sha256': license_sha,
                             'license_file': 'reports/licenses/MIT.txt'},
        'reuse_evidence': {'candidate_id': candidate_id,
                           'candidate_record_sha256': record_sha,
                           'source_sha256': source_sha,
                           'source_file': 'reports/sources/mod.py',
                           'status': 'research-consumer-PASS'},
        'bounded_objects': {_digest('contamination'): {
            'kind': 'contamination',
            'status': 'SATISFIED_BOUNDED_STANDARD'}},
        'review_decision': {'state': 'PENDING_MUSE_REVIEW',
                            'scope': '本地研究与研究复用'},
    }


def _simulating_analysis(extra=None, refs=None):
    def diagnose_fn(projected):
        diagnose_fn.seen = projected
        result = {
            'simulated': True,
            'contract_consistency': {'status': 'consistent',
                                     'notes': 'simulated contract reading'},
            'reuse_value': {'status': 'independent',
                            'notes': 'simulated reuse reading'},
            'evidence_sufficiency': {'status': 'sufficient',
                                     'notes': 'simulated sufficiency reading'},
            'residual_risks': ['simulated: restricted domain only'],
            'fatal_risk': False,
            'evidence_refs': list(refs if refs is not None
                                  else [projected['license_evidence']['license_sha256']]),
            'recommendation': 'RECOMMEND_PROMOTE',
        }
        if extra:
            result.update(extra)
        return result
    return diagnose_fn


def _find_keys(value, found):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in PRIVILEGED_KEYS:
                found.add(key)
            _find_keys(child, found)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _find_keys(child, found)


class DeterministicChecksTest(unittest.TestCase):
    def test_full_entry_passes_all_checks(self):
        entry = _full_entry()
        det = deterministic_checks(entry)
        self.assertFalse(det['hard_blocked'])
        self.assertEqual(det['candidate_id'], entry['candidate_id'])
        for check in det['checks']:
            self.assertIn(check['id'],
                          {'digest_evidence', 'test_evidence', 'version_parent',
                           'contamination', 'license'})
            self.assertEqual(check['status'], 'PASS')

    def test_hard_block_entries_are_hard_blocked(self):
        blocked_entry = _full_entry()
        blocked_entry['license_evidence']['status'] = 'HARD_BLOCK'
        det = deterministic_checks(blocked_entry)
        self.assertTrue(det['hard_blocked'])
        self.assertEqual([c['status'] for c in det['checks']
                          if c['id'] == 'license'], ['BLOCKED'])

        contamination_entry = _full_entry()
        contamination_entry['bounded_objects'] = {_digest('other'): {
            'kind': 'contamination', 'status': 'UNRESOLVED'}}
        det = deterministic_checks(contamination_entry)
        self.assertTrue(det['hard_blocked'])
        self.assertEqual([c['status'] for c in det['checks']
                          if c['id'] == 'contamination'], ['BLOCKED'])

    def test_missing_fields_are_unverified_not_guessed(self):
        entry = _full_entry()
        del entry['execution_row_digest']
        del entry['behavior']
        det = deterministic_checks(entry)
        statuses = {c['id']: c['status'] for c in det['checks']}
        self.assertEqual(statuses['digest_evidence'], 'UNVERIFIED')
        self.assertEqual(statuses['test_evidence'], 'UNVERIFIED')
        self.assertFalse(det['hard_blocked'])

    def test_non_dict_entry_raises(self):
        with self.assertRaises(ValueError):
            deterministic_checks('not a dict')


class ReviewCandidateTest(unittest.TestCase):
    def test_hard_block_skips_diagnose_fn(self):
        cases = []
        license_blocked_entry = _full_entry()
        license_blocked_entry['license_evidence']['status'] = 'HARD_BLOCK'
        cases.append((license_blocked_entry, 'NEEDS_USER_DECISION'))
        contamination_entry = _full_entry()
        contamination_entry['bounded_objects'] = {_digest('other'): {
            'kind': 'contamination', 'status': 'UNRESOLVED'}}
        cases.append((contamination_entry, 'RECOMMEND_REJECT'))
        for entry, expected_recommendation in cases:
            calls = {'count': 0}

            def diagnose_fn(projected):
                calls['count'] += 1
                return {}

            result = review_candidate(entry, diagnose_fn=diagnose_fn)
            self.assertEqual(calls['count'], 0)
            self.assertTrue(result['deterministic']['hard_blocked'])
            self.assertIsNone(result['analysis'])
            self.assertEqual(result['analysis_status'], 'skipped_hard_block')
            self.assertEqual(result['recommendation'], expected_recommendation)
            self.assertTrue(result['requires_human_signoff'])
            self.assertFalse(result['training_eligible'])

    def test_full_evidence_with_supporting_analysis_promotes(self):
        entry = _full_entry()
        result = review_candidate(entry, diagnose_fn=_simulating_analysis())
        self.assertEqual(result['recommendation'], 'RECOMMEND_PROMOTE')
        self.assertEqual(result['evidence_refs'],
                         [entry['license_evidence']['license_sha256']])
        self.assertIs(result['requires_human_signoff'], True)
        self.assertIs(result['training_eligible'], False)
        self.assertIs(result['simulated'], True)
        self.assertEqual(result['analysis_status'], 'ok')
        self.assertEqual(result['scope'], '本地研究与研究复用')
        self.assertEqual(set(result['analysis']),
                         {'contract_consistency', 'reuse_value',
                          'evidence_sufficiency', 'residual_risks'})

    def test_promotion_without_evidence_citation_downgrades(self):
        result = review_candidate(_full_entry(),
                                  diagnose_fn=_simulating_analysis(refs=[]))
        self.assertEqual(result['recommendation'], 'REQUEST_EVIDENCE')
        self.assertEqual(result['evidence_refs'], [])

        fabricated = _digest('not-present-in-entry')
        result = review_candidate(_full_entry(),
                                  diagnose_fn=_simulating_analysis(refs=[fabricated]))
        self.assertEqual(result['recommendation'], 'REQUEST_EVIDENCE')
        self.assertEqual(result['evidence_refs'], [])

    def test_restricted_domain_recommendation(self):
        result = review_candidate(_full_entry(), diagnose_fn=_simulating_analysis(
            extra={'recommendation': 'RESTRICTED_DOMAIN_NEW_VERSION'}))
        self.assertEqual(result['recommendation'], 'RESTRICTED_DOMAIN_NEW_VERSION')

    def test_unverified_license_caps_promotion_to_user_decision(self):
        entry = _full_entry()
        entry['license_evidence']['status'] = 'REVIEW_REQUIRED'
        entry['license_evidence']['obligations'] = ['保留原版权与许可条件']
        result = review_candidate(entry, diagnose_fn=_simulating_analysis())
        self.assertEqual(result['recommendation'], 'NEEDS_USER_DECISION')
        self.assertEqual([c['status'] for c in result['deterministic']['checks']
                          if c['id'] == 'license'], ['UNVERIFIED'])

    def test_no_diagnose_fn_is_needs_user_decision_not_promote(self):
        result = review_candidate(_full_entry())
        self.assertEqual(result['recommendation'], 'NEEDS_USER_DECISION')
        self.assertIsNone(result['analysis'])
        self.assertFalse(result['simulated'])
        self.assertEqual(result['analysis_status'], 'not_requested')
        self.assertTrue(result['evidence_refs'])

    def test_analysis_error_and_invalid_result_fail_closed(self):
        def raising(projected):
            raise RuntimeError('simulated channel failure')

        result = review_candidate(_full_entry(), diagnose_fn=raising)
        self.assertEqual(result['analysis_status'], 'error')
        self.assertIsNone(result['analysis'])
        self.assertEqual(result['recommendation'], 'NEEDS_USER_DECISION')
        self.assertFalse(result['simulated'])

        result = review_candidate(_full_entry(),
                                  diagnose_fn=lambda p: {'contract_consistency': 'maybe'})
        self.assertEqual(result['analysis_status'], 'invalid_result')
        self.assertIsNone(result['analysis'])

    def test_simulated_flag_follows_declaration(self):
        def real_like(projected):
            return {'simulated': False,
                    'contract_consistency': 'consistent',
                    'reuse_value': 'independent',
                    'evidence_sufficiency': 'sufficient',
                    'residual_risks': [],
                    'evidence_refs': [projected['license_evidence']['license_sha256']]}
        result = review_candidate(_full_entry(), diagnose_fn=real_like)
        self.assertFalse(result['simulated'])
        self.assertEqual(result['recommendation'], 'RECOMMEND_PROMOTE')

    def test_private_fields_never_reach_diagnose_fn(self):
        entry = _full_entry()
        entry['oracle_ref'] = 'private-oracle-ref'
        entry['oracle_cases'] = [{'input': 'x', 'expected': 'y'}]
        entry['hidden_tests'] = ['t1']
        entry['reference_implementation'] = 'def f(): return 1'
        entry['expected_results'] = [1, 2]
        entry['api_key'] = 'sk-test-not-a-real-key'
        entry['verification'] = {'status': 'PASS', 'oracle_ref': 'private',
                                 'detail': 'internal detail'}
        fn = _simulating_analysis(refs=[entry['license_evidence']['license_sha256']])
        result = review_candidate(entry, diagnose_fn=fn)
        found = set()
        _find_keys(fn.seen, found)
        self.assertEqual(found, set())
        self.assertNotIn('api_key', json.dumps(fn.seen))
        self.assertEqual(result['recommendation'], 'RECOMMEND_PROMOTE')


class ReviewPacketTest(unittest.TestCase):
    def test_summary_counts_and_no_promotion_on_isolated_store(self):
        promote_entry = _full_entry()
        hard_block_entry = _full_entry()
        hard_block_entry['license_evidence']['status'] = 'HARD_BLOCK'
        contamination_entry = _full_entry()
        contamination_entry['bounded_objects'] = {_digest('other'): {
            'kind': 'contamination', 'status': 'UNRESOLVED'}}
        no_citation_entry = _full_entry()
        no_citation_entry['review_marker'] = 'no-citation'
        packet = {'version': 1,
                  'items': [promote_entry, hard_block_entry,
                            contamination_entry, no_citation_entry]}
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            candidate_id = promote_entry['candidate_id']
            store.append('primitives', candidate_id,
                         {'proposal': {'target_ref': 'mined.example.fn_alpha'},
                          'state': 'Candidate', 'candidate_id': candidate_id})
            before = primitive_ingest.primitive_status(store, candidate_id)
            with mock.patch.object(primitive_ingest, 'promote') as promoted:
                def diagnose_fn(projected):
                    if projected.get('review_marker') == 'no-citation':
                        return _simulating_analysis(refs=[])(projected)
                    return _simulating_analysis()(projected)
                summary = review_packet(packet, diagnose_fn=diagnose_fn)
            promoted.assert_not_called()
            after = primitive_ingest.primitive_status(store, candidate_id)
        self.assertEqual(summary['total'], 4)
        self.assertEqual(summary['auto_promoted'], 0)
        self.assertIs(summary['requires_human_signoff'], True)
        self.assertEqual(summary['by_recommendation'],
                         {'RECOMMEND_PROMOTE': 1,
                          'RESTRICTED_DOMAIN_NEW_VERSION': 0,
                          'REQUEST_EVIDENCE': 1,
                          'RECOMMEND_REJECT': 1,
                          'NEEDS_USER_DECISION': 1})
        self.assertEqual([r['recommendation'] for r in summary['results']],
                         ['RECOMMEND_PROMOTE', 'NEEDS_USER_DECISION',
                          'RECOMMEND_REJECT', 'REQUEST_EVIDENCE'])
        for result in summary['results']:
            self.assertIs(result['requires_human_signoff'], True)
            self.assertFalse(result['training_eligible'])
        self.assertEqual(before['state'], 'Candidate')
        self.assertEqual(after['state'], 'Candidate')
        self.assertEqual(after['history'], [])

    def test_invalid_packet_structure_raises_without_partial_result(self):
        with self.assertRaises(ValueError):
            review_packet('not a dict')
        with self.assertRaises(ValueError):
            review_packet({'items': 'not a list'})
        with self.assertRaises(ValueError):
            review_packet({'items': [42]})
        with self.assertRaises(ValueError):
            review_packet({'items': [{'candidate_id': ''}]})
        with self.assertRaises(ValueError):
            review_packet({'items': [{'symbol': 'x'}]})
        with self.assertRaises(ValueError):
            review_packet({'items': [_full_entry()]}, diagnose_fn='not callable')

    def test_recommendations_tuple_is_fixed(self):
        self.assertEqual(RECOMMENDATIONS,
                         ('RECOMMEND_PROMOTE', 'RESTRICTED_DOMAIN_NEW_VERSION',
                          'REQUEST_EVIDENCE', 'RECOMMEND_REJECT',
                          'NEEDS_USER_DECISION'))


class EvidenceCitationAndCompletenessTest(unittest.TestCase):
    """Second-round ds verify (2026-12-17) regression: evidence citations
    must exactly match collected references (no substring spoofing),
    missing evidence fields report UNVERIFIED, and restricted-domain
    recommendations require cited evidence."""

    @staticmethod
    def _digest_status(result):
        return [check['status'] for check in result['deterministic']['checks']
                if check['id'] == 'digest_evidence'][0]

    def test_substring_or_name_refs_do_not_count_as_citations(self):
        entry = _full_entry()
        license_sha = entry['license_evidence']['license_sha256']
        for fake_ref in ('a', 'candidate_id', entry['symbol'],
                         license_sha[:32]):
            with self.subTest(ref=fake_ref):
                result = review_candidate(entry, diagnose_fn=_simulating_analysis(
                    refs=[fake_ref]))
                self.assertEqual(result['evidence_refs'], [])
                self.assertEqual(result['recommendation'], 'REQUEST_EVIDENCE')

    def test_missing_reuse_evidence_block_is_unverified_and_not_promote(self):
        entry = copy.deepcopy(_full_entry())
        license_sha = entry['license_evidence']['license_sha256']
        del entry['reuse_evidence']
        result = review_candidate(entry, diagnose_fn=_simulating_analysis(
            refs=[license_sha]))
        self.assertEqual(self._digest_status(result), 'UNVERIFIED')
        self.assertNotEqual(result['recommendation'], 'RECOMMEND_PROMOTE')

    def test_missing_source_is_unverified_and_not_promote(self):
        entry = copy.deepcopy(_full_entry())
        license_sha = entry['license_evidence']['license_sha256']
        del entry['source']
        result = review_candidate(entry, diagnose_fn=_simulating_analysis(
            refs=[license_sha]))
        self.assertEqual(self._digest_status(result), 'UNVERIFIED')
        self.assertNotEqual(result['recommendation'], 'RECOMMEND_PROMOTE')

    def test_missing_evidence_bindings_are_unverified(self):
        for location, field in (
                ('license_evidence', 'candidate_id'),
                ('license_evidence', 'candidate_record_sha256'),
                ('reuse_evidence', 'candidate_id'),
                ('reuse_evidence', 'candidate_record_sha256')):
            with self.subTest(location=location, field=field):
                entry = copy.deepcopy(_full_entry())
                license_sha = entry['license_evidence']['license_sha256']
                del entry[location][field]
                result = review_candidate(entry, diagnose_fn=_simulating_analysis(
                    refs=[license_sha]))
                self.assertEqual(self._digest_status(result), 'UNVERIFIED')
                self.assertNotEqual(result['recommendation'], 'RECOMMEND_PROMOTE')

    def test_restricted_recommendation_requires_cited_evidence(self):
        entry = _full_entry()
        license_sha = entry['license_evidence']['license_sha256']
        result = review_candidate(entry, diagnose_fn=_simulating_analysis(
            extra={'recommendation': 'RESTRICTED_DOMAIN_NEW_VERSION'},
            refs=[]))
        self.assertEqual(result['recommendation'], 'REQUEST_EVIDENCE')
        result = review_candidate(entry, diagnose_fn=_simulating_analysis(
            extra={'recommendation': 'RESTRICTED_DOMAIN_NEW_VERSION'},
            refs=[license_sha]))
        self.assertEqual(result['recommendation'], 'RESTRICTED_DOMAIN_NEW_VERSION')


class TopLevelCompletenessAndSourceBindingTest(unittest.TestCase):
    """Third-round ds verify (2026-12-17) regression: top-level
    candidate_id / symbol / restricted_domain / review_decision belong to
    the digest_evidence completeness set (missing -> UNVERIFIED, malformed
    -> BLOCKED), and source[0].sha256 must equal
    reuse_evidence.source_sha256 (mismatch -> BLOCKED)."""

    @staticmethod
    def _digest_status(result):
        return [check['status'] for check in result['deterministic']['checks']
                if check['id'] == 'digest_evidence'][0]

    def test_candidate_id_missing_or_malformed_is_not_promote(self):
        for case, expected, mutate in (
                ('missing', 'UNVERIFIED',
                 lambda entry: entry.pop('candidate_id')),
                ('int', 'BLOCKED',
                 lambda entry: entry.update(candidate_id=123))):
            with self.subTest(case=case):
                entry = copy.deepcopy(_full_entry())
                mutate(entry)
                result = review_candidate(entry, diagnose_fn=_simulating_analysis())
                self.assertEqual(self._digest_status(result), expected)
                self.assertNotEqual(result['recommendation'], 'RECOMMEND_PROMOTE')

    def test_source_first_sha_mismatch_is_blocked(self):
        entry = copy.deepcopy(_full_entry())
        entry['source'][0]['sha256'] = 'a' * 64
        result = review_candidate(entry, diagnose_fn=_simulating_analysis())
        checks = {check['id']: check for check in result['deterministic']['checks']}
        self.assertEqual(checks['digest_evidence']['status'], 'BLOCKED')
        self.assertIn('source[0].sha256 != reuse_evidence.source_sha256',
                      checks['digest_evidence']['detail'])
        self.assertNotEqual(result['recommendation'], 'RECOMMEND_PROMOTE')

    def test_missing_top_level_fixed_fields_are_unverified(self):
        for field in ('symbol', 'restricted_domain', 'review_decision'):
            with self.subTest(field=field):
                entry = copy.deepcopy(_full_entry())
                del entry[field]
                result = review_candidate(entry, diagnose_fn=_simulating_analysis())
                self.assertEqual(self._digest_status(result), 'UNVERIFIED')
                self.assertNotEqual(result['recommendation'], 'RECOMMEND_PROMOTE')


if __name__ == '__main__':
    unittest.main()
