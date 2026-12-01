"""General kernel semantics, explicit reviewed domains and independent execution."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from behavior_proto import lower, validate
from behavior_proto.input_domain import authorize, digest, enforce_arguments, environment
from behavior_proto.inventory import coverage
from behavior_proto.primitive import CATALOG, PROVIDERS
from behavior_proto.primitive_semantics import SOURCES, certify, expansion
from behavior_proto.reverse_ast import elaborate_reverse
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse

ROOT=Path(__file__).resolve().parents[1]
INT={'builtin':'int'}
STR={'builtin':'str'}


def task_domain(source, types, constraints=None):
    parameters={'fn:f/sym:'+name:{'type':kind,'constraints':(constraints or {}).get(name,{})}
                for name,kind in types.items()}
    bundle,_,_=elaborate_reverse(source,'selected-source.py',parameter_types={'fn:f':parameters})
    document={'version':1,'functions':{'fn:f':parameters},
              'source':{'kind':'fixture','reference':'tests/test_semantic_kernel_v03.py'},
              'environment':environment(), 'review':{'state':'approved','reviewer':'repository-fixture',
                'evidence_ref':'independent CPython differential cases'},
              'bundle_digest':digest(bundle),'source_hash':hashlib.sha256(source.encode()).hexdigest(),
              'boundary':'exact-builtin-task-domain'}
    return bundle,document,[digest(document)]


def compile_function(bundle,**kwargs):
    namespace={}
    exec(compile(lower(bundle,semantic_kernel=True,**kwargs),'<validated-lowering>','exec'),namespace)
    return namespace['f']


class PrimitiveSemantics(unittest.TestCase):
    def test_abs_and_length_have_verified_expansions_and_original_coverage(self):
        for source,expected in [('def f() -> int: return abs(-9)',9),('def f() -> int: return len("λ🙂")',2), ('def f() -> str: return "  λ  ".strip()','λ'), ('def f() -> str: return "straße".upper()','STRASSE'), ('def f() -> str: return str(-12)','-12')]:
            with TemporaryDirectory() as root:
                store=Store(root); result=reverse(source,store); bundle=store.read(result['bundle_ref'])
                checked=store.read(result['validation']['report_ref'])
                self.assertEqual(result['coverage']['mapped'],1)
                self.assertEqual(result['validation']['input_ref'],result['bundle_ref'])
                self.assertEqual([c['status'] for c in checked['checks'] if c['rule_id']=='PRIMITIVE.LOWER'],['PASS'])
                self.assertEqual(compile_function(bundle)(),expected)
                self.assertEqual(checked['gates']['final_acceptance'],'UNKNOWN')

    def test_every_expansion_has_same_kernel_validation_and_independent_behavior(self):
        cases={'int.absolute':[(-10,), (0,), (10**50,)],'int.increment':[(-1,),(2,)],
               'int.clamp_nonnegative':[(-8,),(9,)],'str.length':[('',),('aλ🙂',)],
               'list.int_count':[([],),([1,2,-3],)],'list.int_sum':[([],),([1,2,-3],)],
               'int.checked_divide':[(7,2),(-7,2),(1,0)]}
        # Native independent oracles are separate from both BIR and providers.
        oracles={'int.absolute':abs,'int.increment':lambda x:x+1,'int.clamp_nonnegative':lambda x:0 if x<0 else x,
                 'str.length':len,'list.int_count':len,'list.int_sum':sum,'int.checked_divide':lambda a,b:a//b}
        for ref in SOURCES:
            status,proof=certify(ref)
            self.assertEqual(status,'PASS',(ref,proof))
            self.assertIn('verification',proof)
            bundle=expansion(ref); bundle['bcs']['functions']['fn:primitive']['name']='f'
            actual=compile_function(bundle,assume_annotations=True)
            for args in cases[ref]:
                try: expected=oracles[ref](*args)
                except ZeroDivisionError:
                    with self.assertRaises(ZeroDivisionError): actual(*args)
                else: self.assertEqual(actual(*args),expected)
        command=[sys.executable,*(['-O'] if sys.flags.optimize else []),'-m','tests.semantic_kernel_worker_v03']
        completed=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=30)
        self.assertEqual(completed.returncode,0,completed.stderr)
        self.assertGreaterEqual(json.loads(completed.stdout)['comparisons'],20)


    def test_bad_types_versions_contracts_effects_and_unadmitted_calls_never_pass(self):
        bundle,_,_=elaborate_reverse('def f(): return abs(3)')
        bundle['bir']['fn:f'][0]['value']['args']=[{'const':'bad'}]
        self.assertEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'FAIL')
        for field,value in [('revision',900),('effects',['io:file']),('contracts',{}),('output',STR)]:
            catalog=deepcopy(CATALOG);catalog['int.absolute'][field]=value
            self.assertNotEqual(certify('int.absolute',catalog=catalog)[0],'PASS')
        providers=deepcopy(PROVIDERS);providers['int.absolute']['semantic_revision']=400
        self.assertNotEqual(certify('int.absolute',providers=providers)[0],'PASS')
        self.assertNotEqual(certify('db.lookup')[0],'PASS')
        from behavior_proto.primitive_semantics import prove_nonnegative
        invalid=expansion('int.clamp_nonnegative')
        invalid['bir']['fn:primitive']=[{'id':'bad','op':'return','value':{'const':-1}}]
        self.assertFalse(prove_nonnegative(invalid))
        with patch('behavior_proto.providers.IMPLEMENTATIONS',{'int.absolute':lambda x:1/0}):
            self.assertEqual(certify('int.absolute')[0],'PASS') # Provider is not the execution target.
        with patch('behavior_proto.providers.IMPLEMENTATIONS',{'str.upper':lambda x:x}):
            self.assertNotEqual(certify('str.upper')[0],'PASS')

    def test_semantic_lowering_is_an_explicit_context_not_a_weakened_legacy_gate(self):
        bundle,_,_=elaborate_reverse('def f(): return abs(3)')
        self.assertEqual(validate(bundle)['gates']['enter_behavior'],'UNKNOWN')
        self.assertEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')


class TrustedDomains(unittest.TestCase):
    def test_annotations_and_self_asserted_review_do_not_grant_trust(self):
        source='def f(x: int) -> int: return x + 1'
        bundle,domain,approval=task_domain(source,{'x':INT})
        for opts in [{},{'input_domain':domain}]:
            self.assertEqual(validate(bundle,semantic_kernel=True,**opts)['gates']['enter_behavior'],'UNKNOWN')
        checked=validate(bundle,semantic_kernel=True,input_domain=domain,domain_approvals=approval)
        self.assertEqual(checked['gates']['enter_behavior'],'PASS')
        actual=compile_function(bundle,input_domain=domain,domain_approvals=approval)
        self.assertEqual(actual(3),4)
        with patch('behavior_proto.input_domain.environment',return_value=dict(environment(),python='other')):
            with self.assertRaises(RuntimeError):actual(3)
        with self.assertRaises(TypeError): compile_function(bundle,input_domain=domain,domain_approvals=approval)(True)
        for prefix,annotation in [('', 'int | None'),('from typing import Optional\n','Optional[int]'),('import typing as t\n','t.Optional[int]')]:
            optional_source=prefix+'def f(x: '+annotation+')->int:\n if x:return x+1\n return 0'
            optional,scope,approved=task_domain(optional_source,{'x':{'optional':INT}})
            checked=validate(optional,semantic_kernel=True,input_domain=scope,domain_approvals=approved)
            self.assertEqual(checked['gates']['enter_behavior'],'PASS',checked['diagnostics'])
            actual=compile_function(optional,input_domain=scope,domain_approvals=approved)
            self.assertEqual([actual(value) for value in (None,0,3)],[0,0,4])
        poisoned='import builtins\nbuiltins.abs=lambda x:0\ndef f()->int:return abs(3)'
        untrusted,_,diagnostic=elaborate_reverse(poisoned)
        self.assertNotEqual(validate(untrusted,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        self.assertFalse(any(c['semantically_modeled'] for c in diagnostic['calls']))
        self.assertEqual(abs(3),3)


    def test_conflict_staleness_environment_and_parameter_identity_block(self):
        source='def f(x: int) -> int: return x'
        bundle,domain,approval=task_domain(source,{'x':STR})
        self.assertEqual(validate(bundle,semantic_kernel=True,input_domain=domain,domain_approvals=approval)['gates']['enter_behavior'],'FAIL')
        for mutate in [lambda d:d.update(bundle_digest='0'*64), lambda d:d['environment'].update(python='0.0'),
                       lambda d:d['functions']['fn:f'].update({'foreign':{'type':INT,'constraints':{}}})]:
            invalid=deepcopy(domain);mutate(invalid)
            self.assertNotEqual(authorize(invalid,[digest(invalid)],bundle=bundle)[0],'PASS')

    def test_nested_containers_constraints_and_runtime_boundary(self):
        source='def f(x: list[list[int]]) -> int: return x[0][0]'
        bundle,domain,approval=task_domain(source,{'x':{'list':{'list':INT}}},{'x':{'min_length':1}})
        checked=validate(bundle,semantic_kernel=True,input_domain=domain,domain_approvals=approval)
        self.assertEqual(checked['gates']['enter_behavior'],'PASS',checked['diagnostics'])
        actual=compile_function(bundle,input_domain=domain,domain_approvals=approval)
        self.assertEqual(actual([[4]]),4)
        with self.assertRaises(ValueError):actual([])
        with self.assertRaises(TypeError):actual([[True]])
        with self.assertRaises(IndexError):actual([[]]) # Declared possibility, not a fabricated totality guarantee.

    def test_reverse_and_cli_propagate_approved_domain_and_replay_key(self):
        source='def f(x: int) -> int: return abs(x)'
        bundle,domain,approval=task_domain(source,{'x':INT})
        with TemporaryDirectory() as root:
            store=Store(Path(root)/'api')
            result=reverse(source,store,input_domain=domain,domain_approvals=approval)
            self.assertEqual(result['coverage']['mapped'],1)
            self.assertIn('input_domain',result)
            wrong_source=reverse(source+' # changed',store,input_domain=domain,domain_approvals=approval)
            self.assertNotEqual(wrong_source['validation']['gates']['enter_behavior'],'PASS')
            files={'source.py':source,'domain.json':json.dumps(domain),'approval.json':json.dumps({'approved_domain_digests':approval})}
            for name,text in files.items():(Path(root)/name).write_text(text)
            command=[sys.executable,*(['-O'] if sys.flags.optimize else []),'-m','data_factory.reverse_translate','--input',root+'/source.py','--root',root+'/cli',
                     '--input-domain',root+'/domain.json','--domain-approval',root+'/approval.json']
            completed=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=20)
            self.assertEqual(completed.returncode,0,completed.stdout+completed.stderr)
            output=json.loads(completed.stdout)['output']
            self.assertEqual(output['coverage']['mapped'],1)
            self.assertEqual(output['bundle_ref'],result['bundle_ref'])


class ExistingOperators(unittest.TestCase):
    def test_get_item_static_types_normal_and_exception_behavior(self):
        for source,args,expected in [('def f() -> int: return [4,5][-1]',(),5),
             ('def f() -> str: return "λ🙂"[1]',(),'🙂')]:
            bundle,units,_=elaborate_reverse(source)
            self.assertEqual(coverage(units,validate(bundle,semantic_kernel=True))['mapped'],1)
            self.assertEqual(compile_function(bundle)(*args),expected)
            from data_factory.teacher_schema import core_defs
            from jsonschema import Draft202012Validator
            Draft202012Validator({'$ref':'#/$defs/body','$defs':core_defs()}).validate(bundle['bir']['fn:f'])
        bundle,_,_=elaborate_reverse('def f() -> int: return [1][5]')
        with self.assertRaises(IndexError):compile_function(bundle)()

    def test_string_domain_propagates_through_branch_to_returns(self):
        source="def f(unit, value):\n if value == 1: return unit\n return unit + 's'"
        bundle,domain,approval=task_domain(source,{'unit':STR,'value':INT})
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'],STR)
        self.assertEqual(validate(bundle,semantic_kernel=True,input_domain=domain,domain_approvals=approval)['gates']['enter_behavior'],'PASS')
        actual=compile_function(bundle,input_domain=domain,domain_approvals=approval)
        self.assertEqual(actual('day',1),'day');self.assertEqual(actual('day',2),'days')

    def test_default_binding_identity_and_iterator_gaps_remain_explicit(self):
        for source in ['def f(x=False): return x','def f(x=None): return x is None',
                       'def f(x=[]): return x','from itertools import chain\ndef f(x): return chain.from_iterable(x)']:
            bundle,_,_=elaborate_reverse(source)
            self.assertNotEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')


class ControlFlow(unittest.TestCase):
    def compare(self, source, cases):
        bundle,units,_=elaborate_reverse(source)
        checked=validate(bundle,semantic_kernel=True)
        self.assertEqual(checked['gates']['enter_behavior'],'PASS',checked['diagnostics'])
        self.assertEqual(coverage(units,checked)['mapped'],1)
        actual=compile_function(bundle)
        namespace={};exec(compile(source,'<independent-native>','exec'),namespace)
        for args in cases:
            try:expected=('return',namespace['f'](*args))
            except (ValueError,IndexError,ZeroDivisionError,TypeError) as error:expected=('raise',type(error).__name__,error.args)
            try:observed=('return',actual(*args))
            except (ValueError,IndexError,ZeroDivisionError,TypeError) as error:observed=('raise',type(error).__name__,error.args)
            self.assertEqual(observed,expected)
        return checked

    def test_while_break_continue_and_else_execute_native_control(self):
        self.compare('def f()->int:\n x=0\n while x < 5:\n  x += 1\n  if x == 2: continue\n  if x == 4: break\n else: x=99\n return x',[()])
        self.compare('def f()->int:\n x=0\n while x < 2: x=x+1\n else: x=x+5\n return x',[()])
        self.compare('def f()->int:\n x=0\n for y in [1,2,3]:\n  if y == 2: continue\n  x=x+y\n  if y == 3: break\n return x',[()])

    def test_try_raise_handler_else_finally_and_unhandled_errors(self):
        self.compare('def f()->int:\n try: return [1][5]\n except IndexError: return 7',[()])
        self.compare('def f()->int:\n try:raise ValueError(\"caught\")\n except ValueError as err:return 4',[()])
        cleared,_,_=elaborate_reverse('def f()->int:\n err=1\n try:raise ValueError()\n except ValueError as err:pass\n return err')
        self.assertNotEqual(validate(cleared,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        self.compare('def f()->int:\n try:raise ValueError("again")\n except ValueError:raise',[()])
        self.compare('def f()->int:\n try:raise ValueError("cause")\n except ValueError as err:raise TypeError("outer") from err',[()])
        wrong,_,_=elaborate_reverse('def f()->int:\n x=1\n try:\n  try:return 0\n  finally:x="wrong"\n finally:return x')
        self.assertEqual(validate(wrong,semantic_kernel=True)['gates']['enter_behavior'],'FAIL')
        wrong_error,_,_=elaborate_reverse('def f()->int:\n x=1\n try:\n  try:raise ValueError()\n  finally:x="bad"\n except ValueError:return x')
        self.assertEqual(validate(wrong_error,semantic_kernel=True)['gates']['enter_behavior'],'FAIL')
        deleted,_,_=elaborate_reverse('def f()->int:\n x=1\n try:\n  try:raise ValueError()\n  except ValueError as x:raise IndexError()\n except IndexError:\n  y=x\n  return 1')
        checked=validate(deleted,semantic_kernel=True)
        self.assertEqual(checked['gates']['enter_behavior'],'UNKNOWN')
        self.assertTrue(any(c['rule_id']=='PY.BIND' and c['status']=='UNKNOWN' for c in checked['checks']))

        # Two distinct raises of the same class must remain separate flow events.
        repeat='def f(x:int)->int:\n y=1//x\n try:raise ZeroDivisionError()\n finally:return "wrong"'
        repeated,domain,approval=task_domain(repeat,{'x':INT})
        self.assertEqual(validate(repeated,semantic_kernel=True,input_domain=domain,domain_approvals=approval)['gates']['enter_behavior'],'FAIL')

        self.compare('def f()->int:\n try:return \"discarded\"\n finally:return 1',[()])
        self.compare('def f()->int:\n x=1\n try:return x\n finally:x=2',[()])
        self.compare('def f()->int:\n try:raise IndexError(\"replaced\")\n finally:return 5',[()])
        self.compare('def f()->int:\n try: raise ValueError("bad")\n except ValueError: return 8\n finally: pass',[()])
        self.compare('def f()->int:\n x=1\n try: x=x+1\n except ValueError: x=4\n else: x=x+5\n finally: x=x+9\n return x',[()])
        checked=self.compare('def f()->int:\n try: raise ValueError("bad")\n except ValueError: raise IndexError("handler")',[()])
        effects=checked['effective_view']['fn:f']['effects']
        self.assertIn('raises:IndexError',effects)
        self.assertNotIn('raises:ValueError',effects)

    def test_finally_pending_loop_transfer_and_dynamic_exception_binding_stay_unknown(self):
        source='def f()->int:\n x=0\n while x < 2:\n  try: break\n  finally: x=1\n return x'
        bundle,_,_=elaborate_reverse(source)
        self.assertEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        for source in ['def f()->int:\n global error\n try:raise ValueError()\n except ValueError as error:return 1', 'def f(ValueError): raise ValueError("x")',
                       'def f(exc):\n try: return 1\n except exc as err: return 2']:
            bundle,_,_=elaborate_reverse(source)
            self.assertNotEqual(validate(bundle,semantic_kernel=True)['gates']['enter_behavior'],'PASS')

    def test_optional_join_and_nominal_unknown_are_not_guessed_compatible(self):
        from behavior_proto.profile import compatible,join_type
        self.assertEqual(join_type(INT,{'builtin':'none'}),{'optional':INT})
        self.assertEqual(join_type({'list':INT},{'list':STR}),{'list':{'unknown':True}})
        self.assertEqual(compatible({'named':{'id':'Opaque','base':{'unknown':True}}},INT),'UNKNOWN')
        self.assertEqual(compatible({'list':{'unknown':True}},{'list':INT}),'UNKNOWN')
        self.assertEqual(compatible(STR,INT),'FAIL')
        self.assertEqual(compatible({'named':{'id':'Iterator','base':{'unknown':True}}},{'named':{'id':'Iterable','base':{'unknown':True}}}),'UNKNOWN')
        from data_factory.input_domains import prepare
        preview=prepare('def f(x): return x',{'fn:f':{'fn:f/sym:x':{'type':INT,'constraints':{}}}},reference='fixture')
        self.assertFalse(preview['trusted'])
        self.assertEqual(preview['domain']['review']['state'],'pending')
        self.assertNotEqual(authorize(preview['domain'],[digest(preview['domain'])],bundle=preview['bundle'])[0],'PASS')
