"""Bounded independent CPython-vs-lowered-IR tests of fixed repository fixtures."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import resource
import sys

from behavior_proto import lower,validate
from behavior_proto.input_domain import digest
from behavior_proto.reverse_ast import elaborate_reverse
from data_factory.input_domains import prepare

INT={'builtin':'int'}
STR={'builtin':'str'}
fixtures=[
 ('def f()->int: return abs(-17)',{},[()]),
 ('def f()->int: return abs(10**2)',{},[]), # Pow is explicitly not in the supported opcode set.
 ('def f()->int: return len("λ🙂")',{},[()]),
 ('def f()->str: return \"  λ  \".strip()',{},[()]),
 ('def f()->str: return \"straße\".upper()',{},[()]),
 ('def f()->str: return str(-12)',{},[()]),
 ('def f()->int:\n try:return \"discarded\"\n finally:return 1',{},[()]),
 ('def f()->int:\n try:raise ValueError(\"caught\")\n except ValueError as err:return 4',{},[()]),
 ('def f(x:int)->int: return abs(x)',{'x':INT},[(-100,), (0,), (10**50,)]),
 ('def f(x:str)->int: return len(x)',{'x':STR},[('',),('λ🙂a',)]),
 ('def f(x:list[int])->int: return x[0]',{'x':{'list':INT}},[([],),([1],),([-4,2],)]),
 ('def f(x:list[list[int]])->int: return x[0][0]',{'x':{'list':{'list':INT}}},[([[2]],),([[]],)]),
 ('def f(x:int)->int: return x+1',{'x':INT},[(-5,),(0,),(5,)]),
 ('def f()->int:\n x=0\n while x < 5:\n  x+=1\n  if x==2:continue\n  if x==4:break\n else:x=99\n return x',{},[()]),
 ('def f()->int:\n x=0\n for y in [1,2,3]:\n  if y==2:continue\n  x=x+y\n  if y==3:break\n return x',{},[()]),
 ('def f()->int:\n try:return [1][5]\n except IndexError:return 7',{},[()]),
 ('def f()->int:\n try:raise ValueError("bad")\n except ValueError:raise IndexError("handler")',{},[()]),
 ('def f()->int:\n x=1\n try:x=x+1\n except ValueError:x=4\n else:x=x+5\n finally:x=x+9\n return x',{},[()]),
 ('def f(x:int)->int:\n try:return 4//x\n except ZeroDivisionError:return 9',{'x':INT},[(0,),(2,),(-2,)]),
]
manifest=json.loads((Path(__file__).resolve().parents[1]/'reports/data_factory/reverse-semantic/manifest.json').read_text())
real=next(r for r in manifest['functions'] if r['id']=='boltons:timeutils.py:_cardinalize_time_unit')
if real['source_hash']!='395159b35e6ae382951e8b57ae2d50c6cecf191712b184f47622d1a626f0868d':raise RuntimeError('reviewed corpus source changed')
fixtures.append((real['source'],{'unit':STR,'value':INT},[('day',1),('day',2),('',0),('λ',-1)]))
prepared=[];not_run=[]
for source,types,cases in fixtures:
 if not cases:
  not_run.append({'source':source,'reason':'unsupported power; no equivalence claim'});continue
 name=ast.parse(source).body[0].name;fid='fn:'+name
 if types:
  domains={fid:{fid+'/sym:'+n:{'type':t,'constraints':{}} for n,t in types.items()}}
  preview=prepare(source,domains,reference='repository-owned finite differential fixture',kind='fixture')
  bundle,domain=preview['bundle'],preview['domain']
  domain['review']={'state':'approved','reviewer':'test-harness (not task admission)','evidence_ref':'tests/semantic_kernel_worker_v03.py'}
  kwargs={'input_domain':domain,'domain_approvals':[digest(domain)]}
 else:
  bundle,_,_=elaborate_reverse(source);kwargs={}
 checked=validate(bundle,semantic_kernel=True,**kwargs)
 if checked['gates']['enter_behavior']!='PASS':raise AssertionError((source,checked['diagnostics']))
 generated=lower(bundle,semantic_kernel=True,**kwargs)
 prepared.append((source,generated,name,cases))

resource.setrlimit(resource.RLIMIT_CPU,(7,7))
resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
resource.setrlimit(resource.RLIMIT_AS,(192*1024**2,192*1024**2))


def audit(event,args):
 if event=='open' or event.startswith(('os.','socket.','subprocess.','ctypes.')):raise RuntimeError('fixed fixture attempted external I/O')


sys.addaudithook(audit)

def observe(fn,args):
 copied=deepcopy(args)
 try:result=('return',type(value:=fn(*copied)).__name__,value)
 except (ValueError,IndexError,ZeroDivisionError,TypeError) as error:result=('raise',type(error).__name__,error.args)
 return result,copied


records=[]
for source,generated,name,cases in prepared:
 original={};compiled={}
 exec(compile(source,'<fixed-native>','exec'),original)
 exec(compile(generated,'<validated-canonical-lowering>','exec'),compiled)
 for args in cases:
  expected=observe(original[name],args);actual=observe(compiled[name],args)
  if expected!=actual:raise AssertionError((name,args,expected,actual))
  records.append({'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'name':name,'args':args,
                  'native':expected,'lowered':actual,'comparison':'PASS (finite fixture only)'})
print(json.dumps({'comparisons':len(records),'records':records,'not_run':not_run,
 'real_corpus_function':real['id'],'source_sha256':real['source_hash'],
 'oracle':'independent CPython original source; no Provider execution used as evidence',
 'universal_equivalence':'NOT_PROVEN','task_admission':0,'formal_primitive_admissions':0},ensure_ascii=False))
