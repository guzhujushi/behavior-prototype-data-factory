"""Unadmitted candidate dossiers and native-only lazy behavior observations."""
import itertools
import functools
import json
from pathlib import Path
import platform

OUT=Path(__file__).resolve().parent


def main():
 events=[]
 def outer():
  events.append('outer-start')
  yield inner()
  events.append('outer-next')
  yield [3]
 def inner():
  events.append('inner-start')
  yield 1
  events.append('inner-next')
  yield 2
 iterator=itertools.chain.from_iterable(outer())
 before=list(events)
 first=next(iterator);after_first=list(events)
 rest=list(iterator);after_all=list(events)
 if before or first!=1 or rest!=[2,3] or after_first!=['outer-start','inner-start']:
  raise AssertionError('native lazy observation changed')
 try:list(itertools.chain.from_iterable([1]))
 except TypeError:error='TypeError'
 else:raise AssertionError('missing native exception')
 observed=[]
 class Outer:
  def __iter__(self):
   observed.append('outer.__iter__')
   return iter([[4]])
 probe=itertools.chain.from_iterable(Outer())
 construction=list(observed)
 if construction!=['outer.__iter__'] or next(probe)!=4:raise AssertionError('outer iterator acquisition timing changed')
 try:itertools.chain.from_iterable(1)
 except TypeError:bad_outer='TypeError during construction'
 else:raise AssertionError('bad outer accepted')
 invalid=itertools.chain.from_iterable([1])
 try:next(invalid)
 except TypeError:bad_inner='TypeError during consumption'
 else:raise AssertionError('bad inner accepted')
 facts={'python':platform.python_version(),'implementation':platform.python_implementation(),
        'ir_equivalence':'NOT_RUN: candidate not admitted and generic iterator semantics pending approval',
        'outer_iterator_acquisition':construction,'bad_outer':bad_outer,'bad_inner':bad_inner,
        'events_before_next':before,'events_after_first':after_first,'events_after_all':after_all,
        'normal_results':[first,*rest],'invalid_inner_exception':error}
 targets=[('itertools.chain.from_iterable',itertools.chain.from_iterable,'Iterable[Iterable[T]]','Iterator[T]',
           'Acquire outer iterator at construction; consume outer and inner lazily; preserve order and exception timing'),
          ('builtins.iter',iter,'Iterable[T]','Iterator[T]','Calls iteration protocol; returned iterator may share input identity/state'),
          ('builtins.next',next,'Iterator[T], optional default D','T or D','Consumes one element; absent default raises StopIteration'),
          ('functools.partial',functools.partial,'Callable, bound positional/keyword values','Callable',
           'Captures argument object identities; invocation performs ordinary Python binding; no eager target invocation'),
          ('itertools.islice',itertools.islice,'Iterable[T], stop or start/stop/step','Iterator[T]',
           'Acquire iterator at construction; consume skipped and selected elements lazily; validate slice parameters'),
          ('more_itertools.recipes.take',None,'nonnegative integer n, Iterable[T]','list[T]',
           'Locked corpus implementation returns list(islice(iterable,n)); consumes at most n elements eagerly')]
 candidates=[]
 for target,obj,inputs,output,contract in targets:
  candidates.append({'target':target,'target_module':getattr(obj,'__module__',None),
    'target_qualname':getattr(obj,'__qualname__',None),'environment':{'implementation':'CPython','python':platform.python_version()},
    'input_notation':inputs,'output_notation':output,'type_notation_is_formal':False,
    'contract':contract,'effects':'Input protocols and callbacks may read/write/raise; no purity assumption',
    'exceptions':'TypeError and exceptions from user protocols/callbacks; next may raise StopIteration',
    'state':'BLOCKED_BY_APPROVAL','admitted':False,'formal_library_modified':False,
    'binding_modes':['one iterable argument','callable plus sentinel (separate contract review)'] if target=='builtins.iter' else ['one iterator argument','iterator plus explicit default'] if target=='builtins.next' else ['fixed/variadic modes must be reviewed'],
    'dependencies':{'CPython':platform.python_version(),'libraries':'stdlib only'},
    'independent_evidence':facts if target=='itertools.chain.from_iterable' else 'NOT_RUN: dossier only',
    'limitations':['generic iterator type relation needs approval','no universal Python dynamic-protocol proof',
                   'no provider binding or task admission']})
 take=next(r for r in json.loads((OUT/'manifest.json').read_text())['functions'] if r['id']=='more-itertools:recipes.py:take')
 import hashlib
 if take['source_hash']!='b570dd814cdab8bf0a669c22c3d0998ac74c05b03fd43216c454144fcf792b91':raise AssertionError('take source drift')
 candidates[-1]['dependencies']['libraries']='more-itertools aa9977698a5e6ae15d3fdfac08a5fc5621c4e179'
 candidates[-1]['source_sha256']=take['source_hash']
 candidates[-1]['target_module']='more_itertools.recipes'
 candidates[-1]['target_qualname']='take'
 candidates[-1]['independent_evidence']='NOT_RUN: source-pinned dossier; no target execution, admission or IR equivalence claim'
 (OUT/'primitive-candidates.json').write_text(json.dumps(candidates,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
