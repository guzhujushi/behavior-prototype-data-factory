"""B3.4 disposable installation fixtures; no real admission, install or export."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
import json
import hashlib

from behavior_proto.installation import InstallationRegistry, fingerprint, InstalledCall
from behavior_proto.iteration_profile import INPUT, OUTPUT, VERSION
from behavior_proto.protocol_analysis import analyze_protocol, digest
from behavior_proto.protocol_installation import project_protocol_calls, bind_protocol_context, InstalledProtocolContext
from behavior_proto.primitive import PROVIDERS, link_primitives
from behavior_proto.primitive_semantics import certify
from behavior_proto.profile import environment
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.validator import validate
from data_factory.adapters.validator import ValidatorAdapter
from data_factory.common.storage import Store
from test_protocol_analysis import domain_for

REF = 'itertools.chain.from_iterable'
SOURCE = 'from itertools import chain\ndef f() -> int:\n a=chain.from_iterable([[1,2]])\n first=next(a)\n return next(a)\n'


class InstalledProtocolTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.registry = InstallationRegistry(self.root, isolated=True)
        self.record, self.admission = self.material()
        self.registry = InstallationRegistry(self.root, isolated=True, admission_approvals=[self.admission['digest']])
        self.registry.install(self.record)

    def material(self, *, formal=False, identity='v1', e3_flags=False, dependencies=None):
        contract = {'id':REF, 'revision':1, 'description':'disposable mechanism contract',
            'inputs':[INPUT], 'output':OUTPUT, 'tags':[], 'errors':[], 'effects':[],
            'contracts':{'requires':['exact_input_domain'], 'ensures':[]}, 'obligations':[],
            'expandable':False, 'provenance':{'source':'self-authored mechanism fixture', 'license':'fixture only'}}
        provider = deepcopy(PROVIDERS['list.int_sum'])
        provider.update(id='fixture:protocol', entry='source-context:' + REF, semantic_revision=1,
                        dependencies=[] if dependencies is None else dependencies)
        domain = {'type':[INPUT], 'protocol_version':VERSION,
                  'finite_bounds':{'outer_max':2,'inner_max':2,'integer_min':-10,'integer_max':10}}
        refs = {}
        for kind, value in [('contract',contract),('provider',provider),('input_domain',domain),
                           ('effect_policy',dict(effects=[], declared=True, supported=True, verified=True, permitted=True, bounded=True))]:
            refs[kind] = self.registry.put(kind, identity+'-'+kind, value)
        scope = {'environment':environment(), 'input_domain':refs['input_domain']['digest'], 'effects':refs['effect_policy']['digest']}
        evidence = {'kind':'independent' if formal else 'fixture', 'status':'PASS', 'independent':True,
            'contract_digest':refs['contract']['digest'], 'provider_digest':refs['provider']['digest'],
            'scope':scope, 'levels':{'E1':'complete','E2':'partial','E3':'NOT_RUN'}, 'missing':[],
            'method':'disposable mechanism fixture'}
        if e3_flags:
            evidence.update(levels={'E1':'complete','E2':'complete','E3':'complete'},
                method='independent-finite-state-exhaustive', ir_equivalence='PASS', protocol_version=VERSION)
        refs['evidence'] = self.registry.put('evidence', identity+'-evidence', evidence)
        admission = {'decision':'allow','primitive_id':REF,'references':deepcopy(refs), 'scope':scope,
            'decision_source':'temporary unittest fixture; not real user admission',
            'decision_quote':'mechanism fixture only', 'minimum_levels':{'E1':'complete'}, 'test_only':not formal}
        approval = self.registry.put('admission', identity+'-admission', admission)
        refs['admission'] = approval
        return {'version':1,'id':identity,'primitive_id':REF,'contract_version':1,
                'certification_strategy':'stateful','references':refs,'scope':scope,'status':'active','previous':None}, approval

    def prepare(self, source=SOURCE, types=None, **authority):
        raw, _, _ = elaborate_reverse(source, semantic_kernel=True, **authority)
        domain = domain_for(source, raw, types) if types else None
        approvals = [digest(domain)] if domain else []
        context = analyze_protocol(source, raw, target='fn:f', primitive=REF,
            input_domain=domain, domain_approvals=approvals, **authority)
        self.assertEqual(context.result['status'], 'PASS', context.result['reason'])
        projected = project_protocol_calls(context, raw, self.registry,
            input_domain=domain, domain_approvals=approvals, **authority)
        # Projection does not forge or implicitly approve a changed task domain.
        domain = domain_for(source, projected, types) if types else None
        approvals = [digest(domain)] if domain else []
        context = analyze_protocol(source, projected, target='fn:f', primitive=REF,
            input_domain=domain, domain_approvals=approvals, **authority)
        bound, calls = bind_protocol_context(context, projected, self.registry,
            input_domain=domain, domain_approvals=approvals, **authority)
        return raw, projected, bound, calls, domain, approvals

    def report(self, bundle, context, calls, source=SOURCE, domain=None, approvals=(), **authority):
        return validate(bundle, semantic_kernel=True, source_context=source,
            input_domain=domain, domain_approvals=approvals, installation_registry=self.registry,
            installation_calls=calls, protocol_context=context, **authority)

    def test_normal_call_consumes_current_protocol_proof_and_keeps_nonformal_scope(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        report = self.report(bundle,context,calls)
        lower = [c for c in report['checks'] if c['rule_id']=='PRIMITIVE.LOWER']
        self.assertEqual([c['status'] for c in lower], ['PASS'])
        self.assertEqual([c['status'] for c in report['checks'] if c['rule_id']=='P4.ADVANCE'], ['PASS','PASS'])
        site = next(iter(calls))
        status, proof = certify(REF, registry=self.registry, call=calls[site], node=site,
            bundle_digest=digest(bundle), source_digest=hashlib.sha256(SOURCE.encode()).hexdigest(),
            protocol_context=context)
        self.assertEqual(status, 'PASS')
        self.assertFalse(proof['formal'])
        self.assertNotEqual(report['gates']['final_acceptance'], 'PASS')
        self.assertEqual(report['effective_view']['fn:f']['protocol_analysis']['formal'], False)

    def test_unsupported_raw_path_does_not_gain_formal_lowering_from_context(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        plain_context = analyze_protocol(SOURCE,raw,target='fn:f',primitive=REF)
        report = self.report(raw,plain_context,{})
        self.assertNotIn('PASS',[c['status'] for c in report['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        self.assertFalse(any(c['rule_id']=='P4.ADVANCE' and c['status']=='PASS' for c in report['checks']))

    def test_revoked_but_active_and_replay_cannot_reuse_context_or_calls(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        before = self.report(bundle,context,calls)
        self.registry.revoke(self.admission, reason='withdrawal fixture')
        after = self.report(bundle,context,calls)
        self.assertNotIn('PASS',[c['status'] for c in after['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        self.assertFalse(any(c['rule_id']=='P4.ADVANCE' and c['status']=='PASS' for c in after['checks']))
        self.assertNotEqual(before['versions'], after['versions'])
        with self.assertRaises(ValueError):
            context.mint_calls(self.registry)

    def test_wrong_node_source_bundle_missing_consumer_and_forged_call_all_refuse(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        site = next(iter(calls))
        original = calls[site]
        base = dict(registry=self.registry,call=original,node=site,bundle_digest=digest(bundle),
            source_digest=hashlib.sha256(SOURCE.encode()).hexdigest(),protocol_context=context)
        for change in [{'node':'wrong'},{'source_digest':'0'*64},{'bundle_digest':'0'*64},{'protocol_context':None},
                       {'call':InstalledCall(REF,site,original.bundle_digest,original.source_digest,original.installation_digest)}]:
            self.assertEqual(certify(REF,**dict(base,**change))[0],'UNKNOWN')
        changed = deepcopy(bundle)
        changed['bir']['fn:f'][-1]['value'] = {'const':999}
        self.assertNotIn('PASS',[c['status'] for c in self.report(changed,context,calls)['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])

    def test_dependency_bytes_and_new_installation_version_invalidate_existing_proof(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        previous = fingerprint(self.record)
        self.registry.install(dict(self.record,id='v2',previous=previous))
        self.assertNotIn('PASS',[c['status'] for c in self.report(bundle,context,calls)['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        fresh = context.mint_calls(self.registry)
        self.assertIn('PASS',[c['status'] for c in self.report(bundle,context,fresh)['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        with self.registry._connect() as db:
            db.execute("UPDATE objects SET payload='{}' WHERE kind='effect_policy'")
        self.assertNotIn('PASS',[c['status'] for c in self.report(bundle,context,fresh)['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])

    def test_adapter_direct_and_restored_context_agree(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        direct = self.report(bundle,context,calls)
        store = Store(self.root/'store')
        adapter = ValidatorAdapter(store,semantic_kernel=True,source_context=SOURCE,
            installation_registry=self.registry,installation_calls=calls,protocol_context=context)
        first = adapter.check(bundle)
        self.assertEqual(store.read(first['report_ref']),direct)
        rebuilt = analyze_protocol(SOURCE,bundle,target='fn:f',primitive=REF)
        restored, new_calls = bind_protocol_context(rebuilt,bundle,self.registry)
        self.assertEqual(self.report(bundle,restored,new_calls),direct)
        self.registry.revoke(self.admission,reason='restore must see withdrawal')
        self.assertNotEqual(adapter.check(bundle)['report_ref'],first['report_ref'])

    def test_explicit_domain_is_reapproved_for_projection_and_current_authority_is_required(self):
        source = 'from itertools import chain\ndef f(data: list[list[int]]) -> int:\n a=chain.from_iterable(data)\n return next(a)\n'
        types = {'fn:f':{'data':INPUT}}
        raw,bundle,context,calls,domain,approvals = self.prepare(source,types)
        report = self.report(bundle,context,calls,source,domain,approvals)
        self.assertIn('PASS',[c['status'] for c in report['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        denied = self.report(bundle,context,calls,source,domain,[])
        self.assertNotIn('PASS',[c['status'] for c in denied['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])

    def test_full_loop_and_break_have_real_consumers_and_distinct_poststates(self):
        sources = [
            'from itertools import chain\ndef f() -> int:\n a=chain.from_iterable([[1,2]])\n total=0\n for x in a:\n  total=total+x\n return total\n',
            'from itertools import chain\ndef f() -> int:\n a=chain.from_iterable([[1,2]])\n for x in a:\n  break\n return next(a)\n',
        ]
        for source in sources:
            raw,bundle,context,calls,domain,approvals = self.prepare(source)
            report = self.report(bundle,context,calls,source)
            self.assertIn('PASS',[c['status'] for c in report['checks'] if c['rule_id']=='P4.LOOP'])
            self.assertNotIn('UNKNOWN',[c['status'] for c in report['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])

    def test_formal_mode_requires_real_independent_e3_not_level_flags(self):
        for flags in [False, True]:
            identity = 'formal-'+str(flags)
            record, approval = self.material(formal=True, identity=identity, e3_flags=flags)
            self.registry = InstallationRegistry(self.root, admission_approvals=[approval['digest']])
            record['previous'] = self.registry.resolve(REF)[1].get('installation_digest')
            # resolve is UNKNOWN because the previous approval is no longer in
            # this fixture trust root; the immutable predecessor is still known.
            with self.registry._connect() as db:
                record['previous'] = db.execute('SELECT v.digest FROM current c JOIN versions v ON c.version=v.id WHERE c.primitive=?',(REF,)).fetchone()[0]
            self.registry.install(record)
            raw,bundle,context,calls,domain,approvals = self.prepare()
            report = self.report(bundle,context,calls)
            self.assertNotIn('PASS',[c['status'] for c in report['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
            self.assertFalse(any(c['rule_id']=='P4.ADVANCE' and c['status']=='PASS' for c in report['checks']))

    def test_removing_consumer_or_lying_about_proof_cannot_preserve_same_result(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        before = self.report(bundle,context,calls)
        disabled = self.report(bundle,None,calls)
        self.assertNotIn('PASS',[c['status'] for c in disabled['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        from behavior_proto.validator import FunctionCheck
        with mock.patch.object(FunctionCheck,'protocol_expression',return_value=None):
            no_consumer = self.report(bundle,context,calls)
            self.assertFalse(any(c['rule_id']=='P4.ADVANCE' and c['status']=='PASS' for c in no_consumer['checks']))
        self.assertNotEqual(before['gates'],no_consumer['gates'])

    def test_missing_optional_registry_keeps_unknown_instead_of_crashing(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        report = validate(bundle,semantic_kernel=True,source_context=SOURCE,protocol_context=context)
        self.assertNotEqual(report['gates']['final_acceptance'],'PASS')

    def test_reference_resolution_is_scoped_to_explicit_current_registry(self):
        from behavior_proto.primitive import CATALOG
        self.assertNotIn(REF,CATALOG)
        raw,bundle,context,calls,domain,approvals = self.prepare()
        default = validate(bundle,semantic_kernel=True,source_context=SOURCE)
        self.assertIn('FAIL',[c['status'] for c in default['checks'] if c['rule_id']=='REF.PRIMITIVE'])
        scoped = self.report(bundle,context,calls)
        self.assertIn('PASS',[c['status'] for c in scoped['checks'] if c['rule_id']=='REF.BODY'])
        self.assertNotIn(REF,CATALOG)
        self.registry.revoke(self.admission,reason='reference is present but no longer authorized')
        revoked = self.report(bundle,context,calls)
        self.assertIn('UNKNOWN',[c['status'] for c in revoked['checks'] if c['rule_id']=='REF.PRIMITIVE'])

    def test_definition_environment_approval_is_current_and_bound(self):
        from behavior_proto.definition_environment import prepare
        source = 'from itertools import chain\ndef f():\n a=chain.from_iterable([[1,2]])\n first=next(a)\n return next(a)\n'
        document = prepare(source, package='fixture', version='1',
                           module='fixture', slice_source=source)
        document['review'] = {'state':'approved','reviewer':'fixture','evidence_ref':'temporary mechanism fixture'}
        authority = dict(definition_environment=document,environment_approvals=[digest(document)])
        raw,bundle,context,calls,domain,approvals = self.prepare(source,**authority)
        good = self.report(bundle,context,calls,source,**authority)
        self.assertIn('PASS',[c['status'] for c in good['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
        denied = self.report(bundle,context,calls,source,definition_environment=document,environment_approvals=[])
        self.assertNotIn('PASS',[c['status'] for c in denied['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])

    def test_inflight_revocation_invalidates_report_epoch_and_later_operations(self):
        from behavior_proto.validator import FunctionCheck
        raw,bundle,context,calls,domain,approvals = self.prepare()
        original = FunctionCheck.protocol_expression
        withdrawn = []
        def change_during_operation(checker,site,state,report):
            result = original(checker,site,state,report)
            if result is not None and not withdrawn:
                self.registry.revoke(self.admission,reason='epoch race fixture')
                withdrawn.append(True)
            return result
        with mock.patch.object(FunctionCheck,'protocol_expression',change_during_operation):
            result = self.report(bundle,context,calls)
        self.assertIn('UNKNOWN',[c['status'] for c in result['checks'] if c['rule_id']=='P4.AUTHORIZATION'])
        self.assertNotEqual(result['gates']['enter_behavior'],'PASS')
        self.assertEqual(len([c for c in result['checks'] if c['rule_id']=='P4.ADVANCE' and c['status']=='PASS']),1)

    def test_provider_dependency_cannot_be_silently_assumed_installed(self):
        record,admission = self.material(identity='dependent',dependencies=['not-installed'])
        record['previous'] = fingerprint(self.record)
        self.registry = InstallationRegistry(self.root,isolated=True,admission_approvals=[admission['digest']])
        self.registry.install(record)
        raw,bundle,context,calls,domain,approvals = self.prepare()
        result = self.report(bundle,context,calls)
        self.assertNotIn('PASS',[c['status'] for c in result['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])

    def test_missing_or_contradictory_context_bytes_cannot_reuse_the_seal(self):
        raw,bundle,context,calls,domain,approvals = self.prepare()
        for payload in ['{}',json.dumps(dict(context.result,status='PASS',calls={}))]:
            damaged = replace(context,_result=payload)
            result = self.report(bundle,damaged,calls)
            self.assertIn('UNKNOWN',[c['status'] for c in result['checks'] if c['rule_id']=='P4.CONTEXT'])
            self.assertNotIn('PASS',[c['status'] for c in result['checks'] if c['rule_id']=='PRIMITIVE.LOWER'])
