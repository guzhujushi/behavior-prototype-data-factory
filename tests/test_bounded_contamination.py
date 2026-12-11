"""Bounded approvals are out-of-band capabilities, never payload assertions."""
import copy
from unittest.mock import patch

from data_factory.common.schema import digest
from data_factory.contamination import ExclusionTable
from data_factory.primitive_ingest import (
    BoundedContaminationApproval, HumanReviewer, ingest, promote,
)
from tests.test_chain_promotion_export import StoreCase


class BoundedContaminationTests(StoreCase):
    def bundle(self):
        cid = ingest(self.proposal(), self.store)['candidate_id']
        result = self.artifact({'checks': 'finite fixture result'})
        decision = dict(candidate_id=cid,
                        candidate_sha256=digest(self.store.get('primitives', cid)),
                        exclusion_table_sha256=ExclusionTable.load().sha256,
                        scope='local research only', method='fixture identities',
                        gaps=['unavailable historical revisions'], result_ref=result)
        dr = self.artifact(decision)
        payload = dict(decision, kind='contamination',
                       status='SATISFIED_BOUNDED_STANDARD', matches=[], decision_ref=dr)
        refs = self.verified_evidence(cid)[:2] + [result, dr, self.artifact(payload)]
        approval = BoundedContaminationApproval(HumanReviewer('fixture reviewer'), digest(payload))
        return cid, payload, refs, approval

    def advance(self, cid, refs, approvals=(), target='Verified'):
        return promote(self.store, cid, target, authority=HumanReviewer('fixture operator'),
                       evidence=refs, reason='fixture bounded review', bounded_approvals=approvals)

    def test_positive_and_reusable_requires_reapproval(self):
        cid, payload, refs, approval = self.bundle()
        self.advance(cid, refs, [approval])
        reuse = self.artifact(dict(kind='reuse', candidate_id=cid, status='PASS', independent=True))
        with self.assertRaises(ValueError):
            self.advance(cid, [reuse], target='Reusable')
        self.advance(cid, [reuse], [approval], target='Reusable')

    def test_missing_or_forged_authority(self):
        cid, payload, refs, approval = self.bundle()
        for approvals in ([], [True], [dict(authority='reviewer', evidence_sha256=digest(payload))]):
            with self.subTest(approvals=approvals), self.assertRaises(ValueError):
                self.advance(cid, refs, approvals)
        with self.assertRaises(TypeError):
            BoundedContaminationApproval({'kind': 'human-reviewer'}, digest(payload))

    def test_missing_and_mutated_fields_fail_even_with_new_hash_approval(self):
        cid, payload, refs, approval = self.bundle()
        mutations = [(k, None) for k in payload] + [
            ('matches', ['excluded']), ('gaps', []), ('gaps', ['changed']),
            ('candidate_id', 'wrong'), ('candidate_sha256', '0'*64),
            ('exclusion_table_sha256', '0'*64), ('scope', 'other use'),
            ('result_ref', '0'*64), ('decision_ref', '0'*64)]
        for key, value in mutations:
            altered = copy.deepcopy(payload)
            if value is None:
                del altered[key]
            else:
                altered[key] = value
            ar = self.artifact(altered)
            new_approval = BoundedContaminationApproval(HumanReviewer('fixture'), digest(altered))
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.advance(cid, refs[:-1]+[ar], [new_approval])

    def test_rehashed_evidence_does_not_reuse_approval(self):
        cid, payload, refs, approval = self.bundle()
        payload['method'] = 'different checks'
        with self.assertRaises(ValueError):
            self.advance(cid, refs[:-1]+[self.artifact(payload)], [approval])

    def test_artifact_tampering_detected(self):
        cid, payload, refs, approval = self.bundle()
        path = self.store.root/'artifacts'/(refs[-1]+'.json')
        path.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            self.advance(cid, refs, [approval])

    def test_current_real_matches_override_approval_and_no_skipping(self):
        cid, payload, refs, approval = self.bundle()
        with self.assertRaises(ValueError):
            self.advance(cid, refs, [approval], target='Reusable')
        with patch.object(ExclusionTable, 'matches', return_value=['excluded']):
            with self.assertRaisesRegex(ValueError, 'source now matches'):
                self.advance(cid, refs, [approval])
