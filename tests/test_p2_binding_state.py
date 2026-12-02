"""P2 independent positive/negative cases and multi-invocation state traces."""
import ast
from copy import deepcopy
import inspect
import unittest
from unittest.mock import patch

from behavior_proto import lower,validate
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.shape import shape,ShapeError
from behavior_proto.binding_state import Heap,bind,literal_wire,signature_shape
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse
from tempfile import TemporaryDirectory

INT={'builtin':'int'}
def translated(source): return elaborate_reverse(source,'p2-fixture.py')[0]
def spec(source): return translated(source)['bcs']['functions']['fn:f']
def compiled(source):
    bundle=translated(source)
    emitted=lower(bundle,semantic_kernel=True,assume_annotations=True)
    namespace={}
    # Only fixed test fixtures execute; production static analysis never executes source.
    exec(compile(emitted,'<independent-p2-lowered-fixture>','exec'),namespace)
    return namespace['f'],bundle,emitted

class P2Binding(unittest.TestCase):
    def test_omission_is_distinct_from_explicit_none(self):
        f=spec('def f(x=[]): return x')
        heap=Heap();definition=heap.define(f,evidence='independent fixture authorization')
        omitted=definition.activate();explicit=definition.activate((None,))
        sid=f['params'][0]
        self.assertEqual(heap.value(omitted.bindings[sid]),[])
        self.assertIsNone(heap.value(explicit.bindings[sid]))
        self.assertEqual(omitted.sources[sid],'default');self.assertEqual(explicit.sources[sid],'explicit')
        self.assertNotEqual(omitted.bindings[sid],explicit.bindings[sid])
    def test_defaults_allocate_once_and_share_mutation_across_calls(self):
        f=spec('def f(x=[], *, y={"a":1}, z={1,2}): return x')
        heap=Heap();definition=heap.define(f,evidence='fixture')
        count=len(heap.records);first=definition.activate();sid=f['params'][0]
        heap.append(first.bindings[sid],7);first.finish();second=definition.activate()
        self.assertEqual(heap.relation(first.bindings[sid],second.bindings[sid]),'MUST_ALIAS_WITHIN_SINGLE_EXECUTION')
        self.assertEqual(heap.value(second.bindings[sid]),[7]);self.assertEqual(len(heap.records),count)
        other=heap.define(f,evidence='new definition execution').activate()
        self.assertEqual(heap.relation(second.bindings[sid],other.bindings[sid]),'NO_ALIAS')
        self.assertEqual(heap.value(other.bindings[sid]),[])
    def test_binding_modes_and_variadics_match_independent_python_fixture(self):
        f=spec('def f(a,/,b=2,*args,c,**kwargs): return a')
        definition=Heap().define(f,evidence='fixture')
        result=definition.activate((1,3,4,5),{'c':6,'a':7,'d':8})
        byname={f['symbols'][k]['name']:result.heap.value(v) for k,v in result.bindings.items()}
        def oracle(a,/,b=2,*args,c,**kwargs): return {'a':a,'b':b,'args':args,'c':c,'kwargs':kwargs}
        self.assertEqual(byname,oracle(1,3,4,5,c=6,a=7,d=8))
        for args,kwargs in [((),{'a':1,'c':2}),((1,),{}),((1,2),{'b':3,'c':4})]:
            with self.assertRaises(TypeError): definition.activate(args,kwargs)
        defaulted=Heap().define(spec('def f(a=1,/,**kw): return a'),evidence='fixture')
        special=defaulted.activate(keywords={'a':2,'z':3})
        self.assertEqual([special.heap.value(v) for v in special.bindings.values()],[1,{'a':2,'z':3}])
        strict=Heap().define(spec('def f(a,/,*,b): return a'),evidence='fixture')
        for args,kwargs in [((1,2),{}),((1,),{'b':2,'extra':3}), ((),{'a':1,'b':2})]:
            with self.assertRaises(TypeError):strict.activate(args,kwargs)
    def test_unknown_environment_cannot_authorize_itself(self):
        f=spec('def f(x=_marker): return x')
        with self.assertRaises(ValueError): Heap().define(f,evidence='fixture')
        known=spec('def f(x=[]): return x')
        with self.assertRaises(ValueError): Heap().define(known)
        report=validate(translated('def f(x=_marker): return x'),semantic_kernel=True)
        self.assertTrue(any(c['rule_id']=='BIND.DEFAULT' and c['status']=='UNKNOWN' for c in report['checks']))
        self.assertNotEqual(report['gates']['enter_behavior'],'PASS')
    def test_no_arbitrary_source_or_default_execution(self):
        source='def f(x=malicious()): return x'
        with patch('builtins.eval',side_effect=AssertionError('eval forbidden')), patch('behavior_proto.binding_state.materialize',side_effect=AssertionError('no allocation during analysis')):
            b=translated(source);validate(b,semantic_kernel=True)
        row=next(iter(b['bcs']['functions']['fn:f']['signature']['objects'].values()))
        self.assertIn('unknown',row['expression']);self.assertEqual(row['status'],'UNKNOWN')
    def test_lowering_preserves_binding_and_native_default_instance(self):
        f,b,emitted=compiled('def f(a:int=3,/,*,b:int=4)->int: return a+b')
        self.assertEqual(f(),7);self.assertEqual(f(5,b=6),11)
        with self.assertRaises(TypeError):f(a=5)
        with self.assertRaises(TypeError):f(5,6)
        self.assertIn('/',emitted);self.assertIn('*, b=4',emitted)
        g,_,_=compiled('def f(x:list[int]=[1])->list[int]: return x')
        first=g();first.append(2);self.assertIs(g(),first);self.assertEqual(g(),[1,2])
        other,_,_=compiled('def f(x:list[int]=[1])->list[int]: return x')
        self.assertIsNot(other(),first)
    def test_default_gate_stays_unknown(self):
        b=translated('def f(x:int=1)->int: return x')
        self.assertEqual(validate(b,assume_annotations=True)['gates']['enter_behavior'],'UNKNOWN')
        self.assertEqual(validate(b,assume_annotations=True,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        with self.assertRaises(ValueError):lower(b,assume_annotations=True)
        for source in ['def f(*args:int)->int: return args','def f(**kwargs:int)->int: return kwargs']:
            self.assertNotEqual(validate(translated(source),assume_annotations=True,semantic_kernel=True)['gates']['enter_behavior'],'PASS')
        wrong=validate(translated('def f(x:int=None)->int: return x'),assume_annotations=True,semantic_kernel=True)
        self.assertTrue(any(c['rule_id']=='TYPE.DEFAULT' and c['status']=='FAIL' for c in wrong['checks']))
    def test_signature_tampering_is_rejected(self):
        original=translated('def f(a=1,/,*,b=2): return a')
        mutations=[lambda f:f['signature']['parameters'][0].update(required=True),
                   lambda f:f['signature']['parameters'][0].update(default='missing'),
                   lambda f:f['signature']['parameters'][0].update(mode='foreign'),
                   lambda f:f['signature']['objects'].pop(next(iter(f['signature']['objects']))),
                   lambda f:f['signature']['parameters'].reverse()]
        for mutation in mutations:
            b=deepcopy(original);mutation(b['bcs']['functions']['fn:f'])
            with self.assertRaises(ShapeError):shape(b)

class P2Cells(unittest.TestCase):
    SOURCE='def f(x):\n def g():\n  nonlocal x\n  return x\n return g\n'
    def test_shared_cell_survives_parent_and_separates_activations(self):
        bundle=translated(self.SOURCE);outer=bundle['bcs']['functions']['fn:f']
        inner=next(f for f in bundle['bcs']['functions'].values() if 'closure' in f)
        heap=Heap();definition=heap.define(outer,evidence='fixture')
        first=definition.activate(([1],));second=definition.activate(([9],))
        capture=inner['closure']['captures'][0];c1=first.cell(capture['outer']);c2=second.cell(capture['outer'])
        left=heap.define(inner,evidence='fixture',captures={capture['local']:c1},parent=first)
        sibling=heap.define(inner,evidence='fixture',captures={capture['local']:c1},parent=first)
        other=heap.define(inner,evidence='fixture',captures={capture['local']:c2},parent=second)
        with self.assertRaises(ValueError):heap.define(inner,evidence='fixture',captures={capture['local']:c2},parent=first)
        first.finish();second.finish()
        a=left.activate();b=sibling.activate();c=other.activate()
        self.assertIs(a.cells[capture['local']],b.cells[capture['local']])
        self.assertIsNot(a.cells[capture['local']],c.cells[capture['local']])
        a.write(c1,[2,3],evidence='explicit state transition')
        self.assertEqual(b.read(c1),[2,3]);self.assertEqual(c.read(c2),[9])
        heap.release()
        with self.assertRaises(ValueError):b.read(c1)
        with self.assertRaises(ValueError):left.activate()
    def test_captured_iterator_is_same_object_without_claiming_p1(self):
        bundle=translated(self.SOURCE);outer=bundle['bcs']['functions']['fn:f']
        inner=next(f for f in bundle['bcs']['functions'].values() if 'closure' in f)
        heap=Heap();frame=heap.define(outer,evidence='fixture').activate((iter([3,4]),))
        capture=inner['closure']['captures'][0];cell=frame.cell(capture['outer'])
        one=heap.define(inner,evidence='fixture',captures={capture['local']:cell},parent=frame).activate()
        two=heap.define(inner,evidence='fixture',captures={capture['local']:cell},parent=frame).activate();frame.finish()
        self.assertIs(one.read(cell),two.read(cell))
        # Independent Python iterator observation; the P2 model never calls next.
        self.assertEqual(next(one.read(cell)),3);self.assertEqual(next(two.read(cell)),4)
        with self.assertRaises(StopIteration):next(one.read(cell))
    def test_unknown_alias_and_foreign_or_forged_refs(self):
        a,b=Heap(),Heap();x=a.adopt([],origin='one',evidence='fixture');y=b.adopt([],origin='two',evidence='fixture')
        self.assertEqual(a.relation(x,y),'UNKNOWN');self.assertEqual(a.relation(x,None),'UNKNOWN')
        with self.assertRaises(ValueError):a.value(y)
        z=a.adopt([],origin='alternative',evidence='fixture')
        self.assertEqual(a.possible_relation([x,z],[x]),'MAY_ALIAS')
        self.assertEqual(a.possible_relation([x],[z]),'NO_ALIAS')
        same=a.adopt(a.value(x),origin='alias',evidence='fixture')
        self.assertEqual(a.relation(x,same),'MUST_ALIAS_WITHIN_SINGLE_EXECUTION')
    def test_native_closure_cells_and_nonlocal_calls_are_not_hoisted(self):
        source='def f(start:int)->int:\n def bump()->int:\n  nonlocal start\n  start = start + 1\n  return start\n a = bump()\n b = bump()\n return a+b\n'
        f,bundle,emitted=compiled(source)
        self.assertEqual(f(10),23);self.assertEqual(f(0),3);self.assertEqual(f(10),23)
        tree=ast.parse(emitted)
        self.assertEqual([n.name for n in tree.body if isinstance(n,ast.FunctionDef)],['f'])
        self.assertIsInstance(tree.body[0].body[0],ast.FunctionDef)
        self.assertIn('nonlocal start',emitted)
        fresh_source='def f()->list[int]:\n def make()->list[int]:\n  return [1]\n a = make()\n b = make()\n return a\n'
        fresh,bundle,_=compiled(fresh_source)
        report=validate(bundle,assume_annotations=True,semantic_kernel=True)
        pairs=[r for r in report['effective_view']['fn:f']['aliases'] if set(r['symbols'])=={'fn:f/sym:a','fn:f/sym:b'}]
        self.assertFalse(any(r['relation']=='MUST_ALIAS_WITHIN_SINGLE_EXECUTION' for r in pairs))
        self.assertIsNot(fresh(),fresh())
    def test_wrong_nested_call_is_rejected_by_validator(self):
        for call in ['g(x=1)','g(1,2)','g(1,extra=3)','g()']:
            source='def f()->int:\n def g(x:int,/,*,y:int=2)->int:\n  return x+y\n return '+call+'\n'
            report=validate(translated(source),semantic_kernel=True)
            self.assertTrue(any(c['rule_id']=='PY.BIND' and c['status']=='FAIL' for c in report['checks']),call)
    def test_nested_slice_keeps_lexical_descendants(self):
        with TemporaryDirectory() as directory:
            store=Store(directory);result=reverse(self.SOURCE,store,context='slice')
            b=store.read(result['bundle_ref']);shape(b)
            self.assertTrue(any('closure' in f for f in b['bcs']['functions'].values()))
            self.assertEqual(result['bundle_ref'],result['validation']['input_ref'])
    def test_capture_tampering_and_cycles_fail_shape(self):
        b=translated(self.SOURCE);child=next(f for f in b['bcs']['functions'].values() if 'closure' in f)
        child['closure']['captures'][0]['outer']='missing'
        with self.assertRaises(ShapeError):shape(b)

if __name__=='__main__':unittest.main()
