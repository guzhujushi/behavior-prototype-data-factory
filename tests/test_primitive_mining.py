"""Source integrity and Candidate-only mining boundaries."""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import httpx

from data_factory.common.storage import Store
from data_factory.primitive_mining import SourceReader, checked_source, inventory, stage


class MiningTests(unittest.TestCase):
    def setUp(self):
        self.raw = b'def inc(x):\n    return x + 1\n'
        self.blob = hashlib.sha1(b'blob ' + str(len(self.raw)).encode() + b'\0' + self.raw).hexdigest()
        self.source = checked_source(self.raw, repo='example/util', commit='a' * 40,
                                     path='util.py', git_blob=self.blob)
        self.proposal = json.loads(Path('tests/df_fixtures/primitive.json').read_text())
        self.proposal.update(operation='new', target_ref=None)

    def client(self, *, content=None, size=None, truncated=False, mode='100644'):
        def respond(request):
            if '/git/trees/' in request.url.path:
                return httpx.Response(200, json={'truncated': truncated, 'tree': [
                    {'path': 'util.py', 'sha': self.blob, 'type': 'blob', 'mode': mode}]})
            return httpx.Response(200, json={'encoding': 'base64',
                'size': len(self.raw) if size is None else size,
                'content': base64.b64encode(self.raw).decode() if content is None else content})
        return httpx.Client(transport=httpx.MockTransport(respond))

    def test_pinned_fetch_and_shared_budget(self):
        with self.client() as client:
            reader = SourceReader({'network_enabled': True, 'max_total_calls': 2}, client=client)
            self.assertEqual(reader.read('example/util', 'a'*40, 'util.py'), self.source)
            self.assertEqual(reader.calls, 2)
            with self.assertRaisesRegex(ValueError, 'budget'):
                reader.read('example/util', 'a'*40, 'util.py')

    def test_disabled_network_does_not_request(self):
        with self.client() as client:
            reader = SourceReader({}, client=client)
            with self.assertRaisesRegex(ValueError, 'disabled'):
                reader.read('example/util', 'a'*40, 'util.py')
            self.assertEqual(reader.calls, 0)

    def test_untrusted_blob_rejections(self):
        for kwargs in ({'content': '!!!!'}, {'size': 200001}, {'size': 1},
                       {'content': base64.b64encode(b'wrong').decode(), 'size': 5},
                       {'truncated': True}, {'mode': '120000'}):
            with self.subTest(kwargs=kwargs), self.client(**kwargs) as client:
                with self.assertRaises(ValueError):
                    SourceReader({'network_enabled': True}, client=client).read(
                        'example/util', 'a'*40, 'util.py')

    def test_identity_traversal_rejected(self):
        for repo, commit, path in [('bad/../owner', 'a'*40, 'util.py'),
                                   ('example/util', 'main', 'util.py'),
                                   ('example/util', 'a'*40, '../util.py')]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                checked_source(self.raw, repo=repo, commit=commit, path=path, git_blob=self.blob)

    def test_unknown_effects_and_exact_source(self):
        candidate = inventory(self.source)['candidates'][0]
        self.assertEqual(candidate['assessment']['effects'], 'UNKNOWN')
        self.assertEqual(candidate['source_refs'][0]['sha256'], self.source['sha256'])
        self.assertEqual((candidate['source_refs'][0]['line'], candidate['source_refs'][0]['end_line']), (1, 2))

    def test_tampered_source_rejected(self):
        for key in ('source', 'sha256'):
            changed = deepcopy(self.source)
            changed[key] += 'x'
            with self.subTest(key=key), self.assertRaises(ValueError):
                inventory(changed)

    def test_duplicate_definitions_and_unsafe_modules_not_mined(self):
        for raw in (b'def f(x):\n return x\ndef f(x):\n return x+1\n',
                    b'print("side effect")\ndef f(x):\n return x\n'):
            blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
            source = checked_source(raw, repo='example/util', commit='a'*40,
                                    path='util.py', git_blob=blob)
            with self.subTest(raw=raw):
                self.assertEqual(inventory(source)['candidates'], [])

    def test_staging_idempotent_never_promotes(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            first = stage(self.source, 'inc', self.proposal, store)
            second = stage(self.source, 'inc', self.proposal, store)
            self.assertEqual(first, second)
            self.assertEqual(first['result']['state'], 'Candidate')
            self.assertEqual(len(store.records('primitives')), 1)
            self.assertEqual(store.records('primitive_promotions'), [])
            self.assertEqual(self.proposal['source_refs'], [])

    def test_forged_source_reference_rejected_before_store(self):
        with tempfile.TemporaryDirectory() as directory:
            proposal = deepcopy(self.proposal)
            proposal['source_refs'] = [{'repo': 'washed/source'}]
            store = Store(directory)
            with self.assertRaisesRegex(ValueError, 'source references'):
                stage(self.source, 'inc', proposal, store)
            self.assertEqual(store.records('primitives'), [])

    def test_unavailable_symbol_not_extracted(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'supported'):
                stage(self.source, 'missing', self.proposal, Store(directory))

    def test_existing_exclusion_gate_applies_to_mined_source(self):
        from data_factory.contamination import ExclusionTable
        table = ExclusionTable.load()
        # Reuse an actual frozen identity rather than guessing benchmark names.
        source = deepcopy(self.source)
        source['repo'] = 'example/' + next(name for name in table.names if name.isidentifier())
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            result = stage(source, 'inc', self.proposal, store)['result']
            self.assertEqual(result['state'], 'Excluded')
            self.assertEqual(store.records('primitives'), [])
            self.assertEqual(len(store.records('quarantine')), 1)


if __name__ == '__main__':
    unittest.main()
