"""B2 lifecycle mechanisms only: all decisions live in disposable test registries."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from behavior_proto.installation import InstallationRegistry, bind_call, fingerprint, InstalledCall
from behavior_proto.primitive import CATALOG, PROVIDERS, link_primitives
from behavior_proto.primitive_semantics import certify
from behavior_proto.profile import environment
from behavior_proto.validator import validate, digest
from behavior_proto.inventory import translate_source
from behavior_proto.stateful_certification import load_dossier, check_completeness, check_candidate

ROOT = Path(__file__).resolve().parents[1]


class LifecycleTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.registry = InstallationRegistry(self.root)
        self.ref = 'int.absolute'
        self.record, self.admission = self.material(self.ref)
        # Test-only trust root; never created in the formal repository directories.
        self.registry = InstallationRegistry(self.root, admission_approvals=[self.admission['digest']])

    def material(self, ref, *, strategy='semantic_expansion', identity='v1'):
        contract, provider = deepcopy(CATALOG[self.ref]), deepcopy(PROVIDERS[self.ref])
        contract['id'] = ref
        refs = {}
        for kind, obj in [('contract', contract), ('provider', provider),
                ('input_domain', {'type': contract['inputs']}),
                ('effect_policy', dict(effects=contract['effects'], declared=True,
                    supported=True, verified=True, permitted=True, bounded=True))]:
            refs[kind] = self.registry.put(kind, identity + '-' + kind, obj)
        scope = dict(environment=environment(), input_domain=refs['input_domain']['digest'],
                     effects=refs['effect_policy']['digest'])
        evidence = dict(kind='independent', status='PASS', independent=True,
            contract_digest=refs['contract']['digest'], provider_digest=refs['provider']['digest'],
            scope=scope, levels={'E1': 'complete'}, missing=[], method='disposable mechanism fixture')
        refs['evidence'] = self.registry.put('evidence', identity + '-evidence', evidence)
        admission = dict(decision='allow', primitive_id=ref, references=deepcopy(refs), scope=scope,
                         minimum_levels={'E1': 'complete'}, decision_source='unittest-only', decision_quote='test fixture, not user admission', test_only=False)
        auth = self.registry.put('admission', identity + '-admission', admission)
        refs['admission'] = auth
        record = dict(version=1, id=identity, primitive_id=ref, contract_version=contract['revision'],
            certification_strategy=strategy, references=refs, scope=scope, status='active', previous=None)
        return record, auth

    def credential(self, record=None, *, source='trusted test source', bundle=None, node='fn:f/op:1/value'):
        record = self.record if record is None else record
        bundle = {} if bundle is None else bundle
        descriptor = dict(primitive=record['primitive_id'], node=node, bundle_digest=digest(bundle),
            source_digest=hashlib.sha256(source.encode()).hexdigest(), installation_digest=fingerprint(record))
        return bind_call(self.registry, descriptor, approvals=[fingerprint(descriptor)]), descriptor

    def test_immutable_objects_idempotent_and_conflicts_rejected(self):
        value = {'test': 1}
        self.assertEqual(self.registry.put('evidence', 'x', value), self.registry.put('evidence', 'x', value))
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            self.registry.put('evidence', 'x', {'test': 2})

    def test_no_external_approval_cannot_install_and_no_partial_version(self):
        registry = InstallationRegistry(self.root)
        with self.assertRaisesRegex(ValueError, 'external trust root'):
            registry.install(self.record)
        self.assertFalse(registry.contains(self.ref))

    def test_installation_idempotent_and_resolves_without_provider_execution(self):
        self.assertEqual(self.registry.install(self.record), self.registry.install(self.record))
        status, proof = self.registry.resolve(self.ref, observed=environment())
        self.assertEqual(status, 'PASS')
        self.assertEqual(proof['installation_digest'], fingerprint(self.record))

    def test_unknown_strategy_and_incomplete_references_rejected(self):
        for field, value in [('certification_strategy', 'arbitrary'), ('references', {})]:
            bad = dict(self.record, **{field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.registry.install(bad)
            self.assertFalse(self.registry.contains(self.ref))

    def test_scope_and_dependency_reference_cannot_be_substituted(self):
        for key in ['contract', 'provider', 'evidence', 'input_domain', 'effect_policy', 'admission']:
            bad = deepcopy(self.record)
            bad['references'][key]['digest'] = '0' * 64
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.registry.install(bad)
        bad = deepcopy(self.record)
        bad['scope']['environment']['python'] = '0.0.0'
        with self.assertRaisesRegex(ValueError, 'scope'):
            self.registry.install(bad)

    def test_revoke_while_active_rejects_fresh_certification_and_old_credential(self):
        self.registry.install(self.record)
        call, descriptor = self.credential()
        self.assertEqual(certify(self.ref, registry=self.registry, call=call, node=call.node,
            bundle_digest=call.bundle_digest, source_digest=call.source_digest)[0], 'PASS')
        self.registry.revoke(self.admission, reason='test withdrawal')
        self.assertEqual(self.registry.resolve(self.ref)[0], 'UNKNOWN')
        self.assertEqual(certify(self.ref, registry=self.registry, call=call, node=call.node,
            bundle_digest=call.bundle_digest, source_digest=call.source_digest)[0], 'UNKNOWN')
        with self.registry._connect() as db:
            payload = json.loads(db.execute('SELECT payload FROM versions').fetchone()[0])
        self.assertEqual(payload['status'], 'active')

    def test_inactive_and_old_replay_do_not_restore_active(self):
        first = self.registry.install(self.record)
        updated = dict(self.record, id='v2', status='inactive', previous=first)
        self.registry.install(updated)
        self.assertEqual(self.registry.resolve(self.ref)[0], 'UNKNOWN')
        with self.assertRaisesRegex(ValueError, 'historical'):
            self.registry.install(self.record)

    def test_conflicting_version_and_wrong_predecessor_rejected(self):
        self.registry.install(self.record)
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            self.registry.install(dict(self.record, status='inactive'))
        with self.assertRaisesRegex(ValueError, 'predecessor'):
            self.registry.install(dict(self.record, id='v2'))

    def test_tampered_current_bytes_and_dependency_bytes_fail_closed(self):
        self.registry.install(self.record)
        with self.registry._connect() as db:
            db.execute("UPDATE objects SET payload='{}' WHERE kind='provider'")
        self.assertEqual(self.registry.resolve(self.ref)[0], 'UNKNOWN')
        self.assertEqual(self.registry.release_guard()[self.ref]['status'], 'UNKNOWN')

    def test_tampered_version_bytes_fail_closed(self):
        self.registry.install(self.record)
        with self.registry._connect() as db:
            db.execute("UPDATE versions SET payload='{}'")
        self.assertEqual(self.registry.resolve(self.ref)[0], 'UNKNOWN')

    def test_environment_change_rejected(self):
        self.registry.install(self.record)
        self.assertEqual(self.registry.resolve(self.ref, observed={})[0], 'UNKNOWN')

    def test_no_call_wrong_node_source_bundle_and_forged_token_rejected(self):
        self.registry.install(self.record)
        call, descriptor = self.credential()
        context = dict(node=call.node, bundle_digest=call.bundle_digest, source_digest=call.source_digest)
        variants = [({}, None), ({}, InstalledCall(**descriptor)),
                    ({'node': 'wrong'}, call), ({'source_digest': '0'*64}, call),
                    ({'bundle_digest': '0'*64}, call)]
        for changed, value in variants:
            with self.subTest(changed=changed, call=value):
                self.assertEqual(certify(self.ref, registry=self.registry, call=value,
                    **dict(context, **changed))[0], 'UNKNOWN')
                self.assertIsNone(link_primitives(self.ref, CATALOG[self.ref]['inputs'],
                    registry=self.registry, call=value, **dict(context, **changed))[2])
        with self.assertRaisesRegex(ValueError, 'external resolver'):
            bind_call(self.registry, descriptor)

    def test_new_version_invalidates_old_call_even_if_still_authorized(self):
        previous = self.registry.install(self.record)
        call, descriptor = self.credential()
        self.registry.install(dict(self.record, id='v2', previous=previous))
        self.assertEqual(certify(self.ref, registry=self.registry, call=call, node=call.node,
            bundle_digest=call.bundle_digest, source_digest=call.source_digest)[0], 'UNKNOWN')

    def test_isolated_registry_does_not_issue_formal_certification(self):
        self.registry = InstallationRegistry(self.root, admission_approvals=[self.admission['digest']], isolated=True)
        self.registry.install(self.record)
        call, descriptor = self.credential()
        self.assertEqual(certify(self.ref, registry=self.registry, call=call, node=call.node,
            bundle_digest=call.bundle_digest, source_digest=call.source_digest)[0], 'UNKNOWN')
        self.assertFalse(self.registry.release_guard()[self.ref]['formal'])

    def test_stateful_route_never_upgrades_structural_pass_to_formal_pass(self):
        record, admission = self.material('example.iterator', strategy='stateful', identity='other')
        self.registry = InstallationRegistry(self.root, admission_approvals=[admission['digest']])
        self.registry.install(record)
        call, descriptor = self.credential(record)
        status, proof = certify('example.iterator', registry=self.registry, call=call, node=call.node,
            bundle_digest=call.bundle_digest, source_digest=call.source_digest,
            catalog={'example.iterator': self.registry.resolve('example.iterator')[1]['dependencies']['contract']},
            providers={'example.iterator': PROVIDERS[self.ref]})
        self.assertEqual(status, 'UNKNOWN')
        self.assertIn('stateful protocol consumer', proof['reason'])
        self.assertFalse(self.registry.release_guard()['example.iterator']['formal'])

    def test_native_policy_is_not_relaxed_and_seed_fallback_is_preserved(self):
        self.assertEqual(certify('str.upper')[0], 'PASS')
        self.assertEqual(certify('int.absolute', registry=self.registry)[0], 'PASS')
        bad = deepcopy(CATALOG)
        bad['str.upper']['effects'] = ['unsupported']
        self.assertNotEqual(certify('str.upper', catalog=bad)[0], 'PASS')

    def test_symlink_root_and_database_rejected(self):
        target = self.root / 'link'
        target.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            InstallationRegistry(target)
        other = self.root / 'other'
        other.mkdir()
        (other / 'installations.sqlite').symlink_to(self.registry.path)
        with self.assertRaises(ValueError):
            InstallationRegistry(other)

    def test_normal_validator_path_consumes_call_and_rechecks_revocation(self):
        source = 'def f(x: int) -> int:\n return x\n'
        bundle, _ = translate_source(source)
        row = bundle['bir']['fn:f'][0]
        row['value'] = {'expr': 'call', 'primitive': self.ref, 'args': [{'ref': bundle['bcs']['functions']['fn:f']['params'][0]}]}
        self.registry.install(self.record)
        node = row['id'] + '/value'
        call, desc = self.credential(source=source, bundle=bundle, node=node)
        args = dict(semantic_kernel=True, assume_annotations=True, source_context=source,
                    installation_registry=self.registry, installation_calls={node: call})
        good = validate(bundle, **args)
        self.assertEqual([c['status'] for c in good['checks'] if c['rule_id'] == 'PRIMITIVE.LOWER'], ['PASS'])
        self.registry.revoke(self.admission, reason='validator must see live withdrawal')
        revoked = validate(bundle, **args)
        self.assertNotIn('PASS', [c['status'] for c in revoked['checks'] if c['rule_id'] == 'PRIMITIVE.LOWER'])
        self.assertNotEqual(good['versions'], revoked['versions'])

    def test_completeness_is_independent_of_candidate_admission_boundary(self):
        path = ROOT/'reports/data_factory/p4-primitive-admission/01-chain.json'
        snapshot = load_dossier(path, root=ROOT)
        original = snapshot['proposal']
        record = json.loads(original)
        record['admitted'] = True
        snapshot['proposal'] = json.dumps(record).encode()
        self.assertTrue(check_completeness(snapshot, record['catalog']['id'])['admitted'])
        with self.assertRaisesRegex(ValueError, 'admission boundary'):
            check_candidate(snapshot, record['catalog']['id'])
        self.assertEqual(path.read_bytes(), original)

    def test_cache_version_changes_with_new_installation_and_authority(self):
        self.registry.install(self.record)
        before = self.registry.state_digest()
        self.registry.install(dict(self.record, id='v2', previous=fingerprint(self.record)))
        self.assertNotEqual(before, self.registry.state_digest())
        untrusted = InstallationRegistry(self.root)
        self.assertNotEqual(untrusted.state_digest(), self.registry.state_digest())

    def test_negative_control_detects_removed_authorization_check(self):
        untrusted = InstallationRegistry(self.root)
        def accepts():
            try:
                untrusted.install(self.record)
                return True
            except ValueError:
                return False
        self.assertFalse(accepts())
        with mock.patch.object(InstallationRegistry, '_check', return_value={}):
            self.assertTrue(accepts())
        self.assertEqual(untrusted.resolve(self.ref)[0], 'UNKNOWN')

    def test_negative_control_detects_reusing_a_cached_authorization_after_revoke(self):
        self.registry.install(self.record)
        cached = self.registry.resolve(self.ref)
        self.registry.revoke(self.admission, reason='negative control')
        self.assertEqual(self.registry.resolve(self.ref)[0], 'UNKNOWN')
        with mock.patch.object(self.registry, 'resolve', return_value=cached):
            self.assertEqual(self.registry.resolve(self.ref)[0], 'PASS')
        self.assertEqual(self.registry.resolve(self.ref)[0], 'UNKNOWN')

    def test_adapter_replay_reads_current_revocation_state(self):
        from data_factory.adapters.validator import ValidatorAdapter
        from data_factory.common.storage import Store
        source = 'def f(x: int) -> int:\n return x\n'
        bundle, _ = translate_source(source)
        row = bundle['bir']['fn:f'][0]
        row['value'] = {'expr': 'call', 'primitive': self.ref,
                        'args': [{'ref': bundle['bcs']['functions']['fn:f']['params'][0]}]}
        self.registry.install(self.record)
        node = row['id'] + '/value'
        call, desc = self.credential(source=source, bundle=bundle, node=node)
        adapter = ValidatorAdapter(Store(self.root/'store'), exact_fixture_domain=True,
            semantic_kernel=True, source_context=source, installation_registry=self.registry,
            installation_calls={node: call})
        before = adapter.check(bundle)
        self.registry.revoke(self.admission, reason='replay negative')
        after = adapter.check(bundle)
        self.assertNotEqual(before['report_ref'], after['report_ref'])
        self.assertNotEqual(before['versions'], after['versions'])

    def test_fixture_evidence_and_pending_effect_condition_refused_formally(self):
        for kind, change in [('evidence', {'kind': 'fixture'}), ('effect_policy', {'bounded': False})]:
            with self.subTest(kind=kind):
                with self.registry._connect() as db:
                    original = self.registry._object(db, kind, self.record['references'][kind])
                refs = deepcopy(self.record['references'])
                refs[kind] = self.registry.put(kind, 'bad-' + kind, dict(original, **change))
                with self.registry._connect() as db:
                    auth = self.registry._object(db, 'admission', self.admission)
                auth['references'] = {k:v for k,v in refs.items() if k != 'admission'}
                new_auth = self.registry.put('admission', 'bad-' + kind, auth)
                refs['admission'] = new_auth
                registry = InstallationRegistry(self.root, admission_approvals=[new_auth['digest']])
                with self.assertRaises(ValueError):
                    registry.install(dict(self.record, references=refs))

    def test_release_guard_rejects_wrong_strategy_despite_a_valid_seed(self):
        self.registry.install(dict(self.record, certification_strategy='native'))
        self.assertEqual(self.registry.release_guard()[self.ref]['status'], 'UNKNOWN')
        call, descriptor = self.credential(dict(self.record, certification_strategy='native'))
        self.assertEqual(certify(self.ref, registry=self.registry, call=call, node=call.node,
            bundle_digest=call.bundle_digest, source_digest=call.source_digest)[0], 'UNKNOWN')

    def test_admission_cannot_silently_omit_required_evidence_level(self):
        with self.registry._connect() as db:
            auth = self.registry._object(db, 'admission', self.admission)
        auth['minimum_levels'] = {'E3': 'complete'}
        new_auth = self.registry.put('admission', 'requires-E3', auth)
        refs = dict(self.record['references'], admission=new_auth)
        registry = InstallationRegistry(self.root, admission_approvals=[new_auth['digest']])
        with self.assertRaisesRegex(ValueError, 'levels'):
            registry.install(dict(self.record, references=refs))
