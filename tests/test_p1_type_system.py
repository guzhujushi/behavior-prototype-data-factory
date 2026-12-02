"""P1 type facts are independent of admission, exactness and execution state."""
import ast
import typing
import unittest
from behavior_proto.profile import (UNKNOWN, annotation_type, compatible, valid_type,
    union_type, join_type, element_type, instantiate_type)
from behavior_proto.input_domain import exact_domain_type
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.validator import FunctionCheck

INT={'builtin':'int'}
STR={'builtin':'str'}
NONE={'builtin':'none'}
def iterator(t): return {'iterator':{'element':t}}
def generator(y,s=NONE,r=NONE): return {'generator':{'yield':y,'send':s,'return':r}}

class P1Types(unittest.TestCase):
    def test_strict_grammar(self):
        for t in [iterator(INT),generator(INT),{'iterable':{'element':INT}},{'type_var':'T'},union_type(INT,STR)]:
            self.assertTrue(valid_type(t),t)
        for t in [{'iterator':INT},{'iterator':{'element':INT,'state':0}}, {'generator':{'yield':INT}}, {'type_var':'bad-name'}, {'union':[INT,INT]}, {'union':[UNKNOWN,INT]}, {'Any':True}]:
            self.assertFalse(valid_type(t),t)
    def test_normalization(self):
        u=union_type(INT,STR)
        self.assertEqual(union_type(u,STR,INT),u)
        self.assertEqual(union_type(INT,NONE),{'optional':INT})
        self.assertEqual(union_type(INT,UNKNOWN),UNKNOWN)
        self.assertEqual(union_type(INT,{'named':{'id':'third.party','base':INT}}),UNKNOWN)
    def test_compatibility(self):
        for a,b,want in [(iterator(INT),iterator(INT),'PASS'),(iterator(UNKNOWN),iterator(INT),'UNKNOWN'),
                         (iterator(STR),iterator(INT),'FAIL'),(generator(INT),iterator(INT),'PASS'),
                         (iterator(INT),generator(INT),'FAIL'),(iterator(INT),{'iterable':{'element':INT}},'PASS'),
                         (INT,union_type(INT,STR),'PASS'),(union_type(INT,STR),INT,'FAIL'),
                         ({'type_var':'T'},{'type_var':'T'},'UNKNOWN')]:
            self.assertEqual(compatible(a,b),want,(a,b))
    def test_named_rules_unchanged(self):
        named=lambda n,b:{'named':{'id':n,'base':b}}
        self.assertEqual(compatible(named('a',UNKNOWN),named('b',INT)),'UNKNOWN')
        self.assertEqual(compatible(named('a',INT),named('b',INT)),'FAIL')
        self.assertEqual(compatible(named('a',INT),INT),'UNKNOWN')
    def test_join(self):
        self.assertEqual(join_type(iterator(INT),iterator(INT)),iterator(INT))
        self.assertEqual(join_type(iterator(INT),iterator(STR)),iterator(UNKNOWN))
        self.assertEqual(join_type(generator(INT),generator(INT,STR)),UNKNOWN)
    def test_annotations(self):
        def resolve(n):
            if isinstance(n,ast.Name): return {'int':int,'str':str,'list':list,'typing':typing}.get(n.id)
            if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=='typing': return getattr(typing,n.attr,None)
        for source,want in [('typing.Iterator[int]',iterator(INT)),('typing.Generator[int,None,str]',generator(INT,NONE,STR)),('int | str',union_type(INT,STR)),('int | None',{'optional':INT}),('typing.Union[str,int]',union_type(INT,STR)),('Mystery[int]',UNKNOWN)]:
            self.assertEqual(annotation_type(ast.parse(source,mode='eval').body,resolve),want)
    def test_variable_scope_and_constraint(self):
        t=iterator({'type_var':'T'})
        self.assertEqual(instantiate_type(t,{'T':INT},{'T':INT}),iterator(INT))
        for declarations,bindings in [({}, {'T':INT}),({'T':INT},{}),({'T':INT},{'T':STR}),({'T':UNKNOWN},{'T':INT})]:
            self.assertEqual(instantiate_type(t,declarations,bindings),iterator(UNKNOWN))
    def test_exact_domain_requires_state_evidence(self):
        for t in [iterator(INT),generator(INT),union_type(INT,STR)]: self.assertFalse(exact_domain_type(t))
        self.assertTrue(exact_domain_type({'list':INT}))
    def test_generator_entry_final_separation(self):
        bundle,_,info=elaborate_reverse('def f():\n yield 1\n return "done"\n','p1.py')
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'],STR)
        # The callable category is not the body terminal value.
        self.assertEqual(element_type(generator(INT,UNKNOWN,STR)),INT)
    def test_default_gate(self):
        checker=FunctionCheck('f',{'symbols':{},'writes':[]},lambda *a:None,{},False,{},frozenset())
        self.assertEqual(checker.type_compatible(iterator(INT),iterator(INT)),'UNKNOWN')
        checker.semantic_kernel=True
        self.assertEqual(checker.type_compatible(iterator(INT),iterator(INT)),'PASS')
    def test_next_static_association_without_admission(self):
        from behavior_proto.reverse_profile import PythonReverseProfile, ReturnInference
        source='def f():\n return next(iter([1]), "stop")\n'
        tree=ast.parse(source);profile=PythonReverseProfile(source,tree,'p1.py')
        profile.module_table=__import__('symtable').symtable(source,'p1.py','exec')
        profile.environment_obligations=[]
        node=tree.body[0]; inference=ReturnInference(node,profile.module_table.get_children()[0],profile)
        result=inference.run()
        self.assertEqual(result['type'],union_type(INT,STR))
        self.assertTrue(all(not c['semantically_modeled'] for c in inference.calls.values()))


class P1ProtocolObligations(unittest.TestCase):
    def test_shared_or_exhausted_state_cannot_be_inferred_from_type(self):
        # Repeated static traversals, including two aliases, cannot prove fresh state.
        from behavior_proto.resolve import Value
        for element in (INT,UNKNOWN):
            checks=[]
            spec={'symbols':{'it':{'name':'it','type':iterator(element)},
                             'x':{'name':'x','type':UNKNOWN}},'writes':[]}
            checker=FunctionCheck('f',spec,lambda *a:checks.append(a),{},False,{},frozenset(),semantic_kernel=True)
            stmt={'op':'foreach','id':'loop','iter':{'ref':'it'},'target':'x','body':[]}
            for _ in range(2):
                checker.flow([stmt],{'it':Value(iterator(element)),'x':Value(UNKNOWN)})
            self.assertIn('possible_call',checker.effects)
            self.assertFalse(any(row[0]=='TYPE.ITERATOR' and row[1]=='PASS' for row in checks))
            self.assertTrue(any(row[0]=='PY.DYNAMIC' and row[1]=='UNKNOWN' for row in checks))

class P1Integration(unittest.TestCase):
    def test_nested_sequence_chain_fact_and_remaining_contract(self):
        source='from itertools import chain\ndef f(items):\n return chain.from_iterable(items)\n'
        params={'fn:f':{'fn:f/sym:items':{'type':{'list':{'list':INT}},'constraints':{}}}}
        bundle,_,_=elaborate_reverse(source,'p1.py',parameter_types=params)
        self.assertEqual(bundle['bcs']['functions']['fn:f']['returns'],iterator(INT))
        # Independent normal-return/ordering oracle; not evidence of Primitive admission.
        from itertools import chain
        for rows,want in [([],[]),([[],[1,2],[],[3]],[1,2,3])]:
            it=chain.from_iterable(rows)
            self.assertEqual(list(it),want)
            self.assertEqual(list(it),[])
        # The non-admitted call still lowers as unsupported; no false behavioral PASS.
        self.assertIn('unsupported',str(bundle['bir']))
    def test_next_unknown_and_no_default(self):
        from behavior_proto.reverse_profile import PythonReverseProfile, ReturnInference
        import symtable
        for expression,want in [('next(iter([1]))',INT),('next(it, "stop")',UNKNOWN)]:
            source='def f(it):\n return '+expression+'\n'
            tree=ast.parse(source);profile=PythonReverseProfile(source,tree,'p1.py')
            profile.module_table=symtable.symtable(source,'p1.py','exec');profile.environment_obligations=[]
            inference=ReturnInference(tree.body[0],profile.module_table.get_children()[0],profile)
            self.assertEqual(inference.run()['type'],want)

if __name__=='__main__': unittest.main()
