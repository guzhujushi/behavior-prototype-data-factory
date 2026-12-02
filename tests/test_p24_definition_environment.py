"""P2.4 source-approved fixtures and independent state/negative oracles."""
import ast
from copy import deepcopy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from behavior_proto.definition_environment import prepare,analyze,AbstractObject,source_hash
from behavior_proto.input_domain import digest
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto import validate
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse


def fixture(full,selected=None,dependencies=None):
    if selected is None:
        node=next(n for n in ast.parse(full).body if isinstance(n,ast.FunctionDef))
        selected=ast.get_source_segment(full,node)
    doc=prepare(full,package='independent-fixture',version='1',module='pkg.mod',slice_source=selected,dependencies=dependencies)
    doc['review']={'state':'approved','reviewer':'fixture-test','evidence_ref':'independent-owned-source'}
    return selected,doc,[digest(doc)]


def checked(full,selected=None,dependencies=None):
    source,doc,approvals=fixture(full,selected,dependencies)
    analysis,evidence=analyze(doc,approvals,source=source)
    return source,doc,approvals,analysis,evidence


class DefinitionEnvironment(unittest.TestCase):
    def test_approved_object_allocation_retains_actual_abstract_token_and_provenance(self):
        _,doc,_,analysis,evidence=checked('sentinel=object()\ndef f(x=sentinel):return x')
        self.assertEqual(evidence['status'],'PASS')
        ref=analysis.global_reference('sentinel')
        token=analysis.heap.value(ref)
        self.assertIsInstance(token,AbstractObject)
        self.assertIs(token.module_instance,analysis.tokens['pkg.mod'])
        self.assertEqual(evidence['events'][0]['target'],'builtins.object')
        self.assertEqual(analysis.heap.record(ref).evidence,digest(doc))

    def test_unapproved_prelude_never_yields_trusted_state(self):
        source,doc,approval=fixture('a=object()\ndef f(x=a):return x')
        self.assertIsNone(analyze(doc,[],source=source)[0])
        doc['review']['state']='pending'
        self.assertIsNone(analyze(doc,[digest(doc)],source=source)[0])

    def test_missing_name_and_module_dependency_stay_unknown(self):
        for full in ['def f(x=absent):return x','from .dep import a\ndef f(x=a):return x']:
            *_,analysis,evidence=checked(full)
            self.assertEqual(evidence['status'],'UNKNOWN')
            self.assertIsNone(analysis.definition('f'))

    def test_unestablished_prior_path_cannot_mint_later_definition_facts(self):
        *_,a,e=checked('missing_name\na=object()\ndef f(x=a):return x')
        self.assertEqual(e['status'],'UNKNOWN')
        self.assertIsNone(a.definition('f'))
        self.assertIsNone(a.global_reference('a'))

    def test_shadowed_object_and_module_alias_do_not_use_builtin_rule(self):
        for full in ['object=3\na=object()\ndef f(x=a):return x',
                     'def object():return 3\na=object()\ndef f(x=a):return x',
                     'from .dep import object\na=object()\ndef f(x=a):return x',
                     'import builtins as b\nb=3\na=b.object()\ndef f(x=a):return x']:
            selected='def f(x=a):return x'
            *_,analysis,evidence=checked(full,selected)
            self.assertEqual(evidence['status'],'UNKNOWN')
            self.assertFalse(evidence['events'])
        *_,a,e=checked('import builtins as b\na=b.object()\ndef f(x=a):return x')
        self.assertEqual(e['status'],'PASS')

    def test_omission_preserves_definition_default_explicit_none_does_not(self):
        *_,a,e=checked('a=object()\ndef f(x=a):return x')
        definition=a.definition('f')
        first=definition.activate();second=definition.activate()
        sid='fn:f/sym:x'
        self.assertEqual(first.bindings[sid],second.bindings[sid])
        self.assertEqual(first.bindings[sid],a.global_reference('a'))
        self.assertEqual(first.sources[sid],'default')
        explicit=definition.activate((None,))
        self.assertIsNone(a.heap.value(explicit.bindings[sid]))
        self.assertIsNot(a.heap.value(first.bindings[sid]),a.heap.value(explicit.bindings[sid]))

    def test_rebinding_after_definition_keeps_old_default_and_new_global(self):
        full='a=object()\ndef f(x=a):return x\na=object()'
        *_,a,e=checked(full)
        definition=a.definition('f');old=definition.activate().bindings['fn:f/sym:x']
        self.assertIsNot(a.heap.value(old),a.heap.value(a.global_reference('a')))
        # Independent native fixture oracle; analyzer never executes this source.
        scope={};exec(compile(full,'<owned fixture>','exec'),scope)
        self.assertIsNot(scope['f'](),scope['a'])

    def test_module_instances_never_merge_and_aliases_share_same_reference(self):
        source,doc,approval,a,e=checked('a=object()\nb=a\ndef f(x=b):return x')
        other,_=analyze(doc,approval,source=source)
        self.assertEqual(a.global_reference('a'),a.global_reference('b'))
        self.assertIsNot(a.heap.value(a.global_reference('a')),other.heap.value(other.global_reference('a')))
        self.assertEqual(a.heap.relation(a.global_reference('a'),other.global_reference('a')),'UNKNOWN')

    def test_source_runtime_constraints_and_profile_changes_invalidate_evidence(self):
        source,doc,approval,*_=checked('a=object()\ndef f(x=a):return x')
        for mutation in [lambda d:d['modules']['pkg.mod'].update(source='a=None'),
                         lambda d:d['environment'].update(python='0.0'),
                         lambda d:d.update(profile_hash='0'*64),
                         lambda d:d['constraints'].update(builtins='unconstrained')]:
            bad=deepcopy(doc);mutation(bad)
            self.assertIsNone(analyze(bad,approval,source=source)[0])
            self.assertIsNone(analyze(bad,[digest(bad)],source=source)[0])
        self.assertIsNone(analyze(doc,approval,source=source+'\n# changed')[0])

    def test_unknown_initialization_never_runs_and_invalidates_default_facts(self):
        with patch('os.system',side_effect=AssertionError('must never execute')):
            *_,a,e=checked('a=object()\ndef f(x=a):return x\n__import__("os").system("forbidden")')
        self.assertEqual(e['status'],'UNKNOWN')
        self.assertIsNone(a.definition('f'))
        *_,a,e=checked('a=object()\na.append(3)\ndef f(x=a):return x')
        self.assertIsNone(a.definition('f'))

    def test_valueerror_binding_is_independent_of_unresolved_default(self):
        full='def f(x=missing):\n raise ValueError("bad")'
        source,doc,approval,a,e=checked(full)
        self.assertEqual(e['status'],'UNKNOWN')
        self.assertFalse(a.unsafe_initialization)
        bundle,_,info=elaborate_reverse(source,definition_environment=doc,environment_approvals=approval)
        row=next(r for r in bundle['bir']['fn:f'] if r['op']=='raise')
        self.assertEqual(row['exception'],'ValueError')
        self.assertTrue(any(r['id'].endswith('/context-obligation') for r in bundle['bir']['fn:f']))
        report=validate(bundle,semantic_kernel=True,source_context=source,definition_environment=doc,environment_approvals=approval)
        self.assertNotEqual(report['gates']['enter_behavior'],'PASS')
        self.assertTrue(any(c['rule_id']=='BIND.DEFAULT' and c['status']=='UNKNOWN' for c in report['checks']))

    def test_supply_chain_naturally_resolves_context_and_default_not_input_domain(self):
        source,doc,approval,a,e=checked('a=object()\ndef f(x=a):return x')
        bundle,_,_=elaborate_reverse(source,definition_environment=doc,environment_approvals=approval)
        self.assertFalse(any(r['id'].endswith('/context-obligation') for r in bundle['bir']['fn:f']))
        report=validate(bundle,semantic_kernel=True,source_context=source,definition_environment=doc,environment_approvals=approval)
        self.assertTrue(all(c['status']=='PASS' for c in report['checks'] if c['rule_id']=='BIND.DEFAULT'))
        self.assertTrue(any(c['rule_id']=='TYPE.INPUT' and c['status']=='UNKNOWN' for c in report['checks']))
        self.assertNotEqual(report['gates']['enter_behavior'],'PASS')
        wrong=deepcopy(bundle);wrong['bcs']['functions']['fn:f']['signature']['objects']['fn:f/sym:x/default']['expression']={'binding':'other'}
        report=validate(wrong,semantic_kernel=True,source_context=source,definition_environment=doc,environment_approvals=approval)
        self.assertTrue(any(c['rule_id']=='BIND.DEFAULT' and c['status']=='UNKNOWN' for c in report['checks']))

    def test_full_module_shadowing_is_not_lost_when_slice_omits_assignment(self):
        full='ValueError=3\na=object()\ndef f(x=a):raise ValueError("bad")'
        source,doc,approval,*_=checked(full)
        bundle,_,info=elaborate_reverse(source,definition_environment=doc,environment_approvals=approval)
        self.assertFalse(any(row['op']=='raise' for row in bundle['bir']['fn:f']))
        self.assertNotEqual(validate(bundle,semantic_kernel=True,source_context=source,definition_environment=doc,environment_approvals=approval)['gates']['enter_behavior'],'PASS')

    def test_function_rebinding_and_other_function_global_writes_remain_unknown(self):
        for full in ['def f():return 1\nf=3',
                     'def f():return 1\ndef other():\n global f\n f=3']:
            source,doc,approval,a,e=checked(full,'def f():return 1')
            self.assertEqual(e['status'],'UNKNOWN')
            self.assertIsNone(a.definition('f'))
            bundle,_,_=elaborate_reverse(source,definition_environment=doc,environment_approvals=approval)
            report=validate(bundle,semantic_kernel=True,source_context=source,definition_environment=doc,environment_approvals=approval)
            self.assertNotEqual(report['gates']['enter_behavior'],'PASS')

    def test_hidden_builtin_writes_cannot_be_dropped_with_the_module_context(self):
        full='import builtins as b\ndef other():b.abs=None\ndef f():return abs(3)'
        source,doc,approval,a,e=checked(full,'def f():return abs(3)')
        self.assertEqual(e['status'],'UNKNOWN')
        self.assertTrue(a.unsafe_initialization)
        bundle,_,_=elaborate_reverse(source,definition_environment=doc,environment_approvals=approval)
        report=validate(bundle,semantic_kernel=True,source_context=source,definition_environment=doc,environment_approvals=approval)
        self.assertNotEqual(report['gates']['enter_behavior'],'PASS')

    def test_real_dependency_reference_container_literals_and_replay(self):
        full='from .dep import a\nb=[1,"x",None]\ndef f(x=a):\n raise ValueError("bad")'
        source,doc,approval,a,e=checked(full,dependencies={'pkg.dep':'a=object()'})
        self.assertEqual(e['status'],'PASS')
        self.assertIs(a.heap.value(a.global_reference('a')),a.heap.value(a.definition('f').defaults['fn:f/sym:x/default']))
        self.assertEqual(a.heap.value(a.global_reference('b')),[1,'x',None])
        with TemporaryDirectory() as directory:
            store=Store(Path(directory))
            result=reverse(source,store,definition_environment=doc,environment_approvals=approval)
            report=store.read(result['validation']['report_ref'])
            self.assertEqual(report['definition_environment']['status'],'PASS')
            self.assertEqual(store.read(result['source_ref'])['definition_environment'],doc)
            self.assertTrue(any(c['rule_id']=='BIND.DEFAULT' and c['status']=='PASS' for c in report['checks']))
            legacy=validate(store.read(result['bundle_ref']),source_context=source,definition_environment=doc,environment_approvals=approval)
            self.assertNotEqual(legacy['gates']['enter_behavior'],'PASS')


if __name__=='__main__':unittest.main()
