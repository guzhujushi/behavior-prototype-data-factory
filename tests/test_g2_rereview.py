"""Read-only checks of the real G2 source approval, never TEST-derived evidence."""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from behavior_proto.definition_environment import analyze
from behavior_proto.input_domain import digest
from behavior_proto.profile import environment

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / 'reports/data_factory/flatten-chain-prelude-pending.json'
APPROVAL = ROOT / 'reports/data_factory/flatten-environment-approval.json'
SOURCE = ROOT / 'reports/data_factory/semantic-kernel-v03/inputs/flatten.py'
FINAL_DIGEST = '66d1efa64bdb81127f73d002ac667e452519cec5ddd1f491a7c121b16435d2f3'


def verify_real_document():
    """Use the real files and the actual runtime; write no files or approvals."""
    check = unittest.TestCase()
    before = (DOCUMENT.read_bytes(), APPROVAL.read_bytes())
    document, approval = map(json.loads, before)
    check.assertEqual(environment(), document['environment'])
    check.assertEqual(digest(document), FINAL_DIGEST)
    check.assertEqual(approval, {'approved_environment_digests': [FINAL_DIGEST]})
    check.assertEqual(document['review']['state'], 'approved')
    check.assertEqual(document['review']['reviewer'], 'Codex')
    check.assertEqual(document['scope'], {'more_itertools.recipes': [[19, 36], [301, 310]]})
    analysis, evidence = analyze(document, approval['approved_environment_digests'], source=SOURCE.read_text())
    check.assertIsNotNone(analysis, evidence)
    check.assertEqual(evidence['status'], 'PASS')
    check.assertEqual(evidence['unknowns'], [])
    check.assertFalse(analysis.unsafe_initialization)
    check.assertIs(analysis.global_reference('chain'), itertools.chain)
    check.assertEqual(len(analysis.modules['more_itertools.recipes']), 17)
    check.assertEqual(analysis.modules['more_itertools.__init__'], {})
    check.assertEqual((DOCUMENT.read_bytes(), APPROVAL.read_bytes()), before)


class G2SourceApproval(unittest.TestCase):
    def test_real_source_approval_is_pinned_and_analyzed(self):
        before = (DOCUMENT.read_bytes(), APPROVAL.read_bytes())
        document, approval = map(json.loads, before)
        if environment() == document['environment']:
            verify_real_document()
        else:
            # The real approval pins optimize=0. Do not rewrite its environment,
            # forge observed=, or authorize an optimize=1 copy to make -O pass.
            analysis, evidence = analyze(document, approval['approved_environment_digests'], source=SOURCE.read_text())
            self.assertIsNone(analysis)
            self.assertEqual(evidence, {'status': 'FAIL', 'reason': 'stale environment/Profile/runtime evidence'})
            child_environment = dict(os.environ, PYTHONOPTIMIZE='0', PYTHONDONTWRITEBYTECODE='1')
            child = subprocess.run(
                [sys.executable, '-B', '-c',
                 'from tests.test_g2_rereview import verify_real_document; verify_real_document()'],
                cwd=ROOT, env=child_environment, capture_output=True, text=True,
            )
            self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
        self.assertEqual((DOCUMENT.read_bytes(), APPROVAL.read_bytes()), before)


if __name__ == '__main__':
    unittest.main()
