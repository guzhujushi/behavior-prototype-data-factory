import copy
import hashlib
import tempfile
import unittest

from behavior_proto.inventory import translate_source
from behavior_proto.validator import digest as approved_digest
from data_factory.adapters.execution_v012 import PureExecution
from data_factory.adapters.validator import ValidatorAdapter
from data_factory.common.schema import digest
from data_factory.common.storage import Store


class BusinessReceipts(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(directory.name)
        self.source = 'def sample() -> int: return 2 + 1'
        self.bundle, _ = translate_source(self.source)
        bcs = self.bundle['bcs']
        self.contract = dict(inputs=[], output={'builtin': 'int'}, exact_domain=True,
                             business_source_sha256=hashlib.sha256(self.source.encode()).hexdigest(),
                             business_bundle_sha256=digest(self.bundle), bir_bcs_sha256=digest(bcs),
                             bir_function_sha256=digest(bcs['functions']['fn:sample']))

    def execute(self, expected, *, semantic_kernel=False):
        executor = PureExecution(self.store, {'task': self.contract}, {'task': {
            'covers': ['business-output'], 'cases': [dict(args=[], expected=expected)]}},
            allow_execution=True)
        result = executor.business_receipt('task', self.bundle, self.source, 'sample', ['business-output'], semantic_kernel=semantic_kernel)
        self.scope = executor.business_scope('task', ['business-output'])
        receipt = self.store.read(result['receipt_ref'])
        self.assertEqual(result['receipt'], receipt)
        self.assertNotIn('expected', receipt['results'][0])
        return receipt

    def check(self, receipt, approvals, **context):
        adapter = ValidatorAdapter(self.store, source_context=context.pop('source', self.source),
                                   oracle_receipt=receipt, oracle_approvals=approvals, oracle_scope=self.scope, **context)
        return adapter.check(self.bundle)['gates']['final_acceptance']

    def test_real_worker_and_counterexample(self):
        for expected, status in [(3, 'PASS'), (4, 'FAIL')]:
            receipt = self.execute(expected)
            self.assertEqual(self.check(receipt, [approved_digest(receipt)]), status)

    def test_core_seed_uses_scoped_validation_path(self):
        self.source = 'def sample() -> int: return 2 + 1'
        self.bundle['bir']['fn:sample'][0]['value'] = {
            'expr': 'call', 'primitive': 'int.increment', 'args': [{'const': 2}]}
        self.contract['business_bundle_sha256'] = digest(self.bundle)
        receipt = self.execute(3, semantic_kernel=True)
        approvals = [approved_digest(receipt)]
        self.assertEqual(self.check(receipt, approvals, semantic_kernel=True), 'PASS')
        self.assertEqual(self.check(receipt, approvals), 'UNKNOWN')

    def test_revoked_tampered_and_fixture_receipts(self):
        receipt = self.execute(3)
        approvals = [approved_digest(receipt)]
        self.assertEqual(self.check(receipt, []), 'UNKNOWN')
        self.assertEqual(self.check(receipt, approvals, source=self.source + '\n'), 'UNKNOWN')
        self.assertEqual(self.check(receipt, approvals, exact_fixture_domain=True), 'UNKNOWN')
        altered = copy.deepcopy(receipt)
        altered['oracle'] = '1' * 64
        self.assertEqual(self.check(altered, approvals), 'UNKNOWN')
        altered['expected_cases'] = 2
        self.assertEqual(self.check(altered, [approved_digest(altered)]), 'UNKNOWN')
        self.scope['provider'] = '2' * 64
        self.assertEqual(self.check(receipt, approvals), 'UNKNOWN')
