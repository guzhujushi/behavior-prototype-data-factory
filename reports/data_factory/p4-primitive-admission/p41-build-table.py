#!/usr/bin/env python3
"""Reproduce the reviewed draft transition JSON (document evidence only)."""
import json
from pathlib import Path
BASE = Path(__file__).resolve().parent
TEST = 'tests/test_p4_primitive_admission.py::AdmissionEvidence.test_chain_user_exception_timing_and_identity'
rows = []
def row(a, e, b, effects, exception='none', evidence=(), missing=None):
    rows.append(dict(zip(('from','event','to','effects','exception','evidence','missing'),
                         (a,e,b,effects,exception,list(evidence),missing))))
row('input', 'construct', 'outer-acquiring', ['acquire outer iterator'], evidence=['T-01'])
row('outer-acquiring', 'outer.__iter__ returns', 'constructed', ['retain outer iterator; no inner consumption'], evidence=['T-01'])
row('outer-acquiring', 'TypeError', 'error-unknown', ['construction fails; no chain returned'], 'TypeError at construction', ['T-09'])
row('outer-acquiring', 'user_protocol_exception', 'error-unknown', ['propagate original RuntimeError; no chain returned'], 'RuntimeError at construction', [TEST])
row('constructed', 'next(chain)', 'outer-advancing', ['call outer.__next__'], evidence=['T-02','T-05'])
row('outer-advancing', 'outer.__next__ returns inner', 'inner-acquiring', ['retain current inner; acquire inner iterator'], evidence=['T-02','T-03'])
row('inner-acquiring', 'inner.__iter__ returns', 'inner-consuming', ['retain inner iterator'], evidence=['T-02'])
row('inner-acquiring', 'TypeError', 'error-unknown', ['first next fails'], 'TypeError at first advancement', ['T-10'])
row('inner-acquiring', 'user_protocol_exception', 'error-unknown', ['propagate original RuntimeError'], 'RuntimeError at first advancement', [TEST])
row('inner-consuming', 'inner.__next__ returns value', 'inner-consuming', ['advance same inner; yield value; suspend'], evidence=['T-02','T-03','T-07'])
row('inner-consuming', 'inner.StopIteration', 'outer-advancing', ['finish current inner; call outer.__next__ within same chain next'], evidence=['T-03','T-06'])
row('outer-advancing', 'outer.StopIteration', 'exhausted', ['finish chain'], 'StopIteration from next(chain)', ['T-04','T-05'])
row('exhausted', 'next(chain)', 'exhausted', ['no new input protocol calls'], 'StopIteration', ['T-04','T-05'])
row('constructed', 'next(chain), pre-advanced outer', 'outer-advancing', ['do not replay previously consumed inner'], evidence=['T-08','S-05','S-06'])
row('inner-consuming', 'caller advanced shared inner', 'inner-consuming', ['do not replay consumed elements'], evidence=['T-07','S-03','S-04'])
row('outer-advancing', 'user_protocol_exception from outer.__next__', 'error-unknown', ['possible callback reads/writes; propagation UNKNOWN'], 'UNKNOWN', missing='第3项：任意推进时 __next__ 用户异常及身份未观测（外层同样未测）')
row('inner-consuming', 'user_protocol_exception from inner.__next__', 'error-unknown', ['possible callback reads/writes; propagation UNKNOWN'], 'UNKNOWN', missing='第3项：内层 __next__ 用户异常时点/身份未观测')
row('error-unknown', 'next(chain) after error', 'error-unknown', ['recovery and retained state UNKNOWN; no returned chain for construction failure'], 'UNKNOWN', missing='第3项：异常后全部行为未覆盖；此节点是知识边界，不断言吸收态')
row('inner-consuming', 'reentry/concurrency/mutation', 'error-unknown', ['all resulting effects UNKNOWN'], 'UNKNOWN', missing='第4项：单线程顺序轨迹不覆盖重入、并发或消费期修改')
row('outer-advancing', 'reentry/concurrency/mutation', 'error-unknown', ['all resulting effects UNKNOWN'], 'UNKNOWN', missing='第4项：外层的重入、并发或消费期修改未覆盖')
data = {'version':'p41-draft-1','candidate':'itertools.chain.from_iterable',
        'environment':{'implementation':'CPython','python':'3.12.3'},
        'scope':'finite exact builtin inputs: finite nesting of list/tuple/str; generator inner inputs excluded',
        'states': list(dict.fromkeys(x for r in rows for x in (r['from'],r['to']))),
        'events':list(dict.fromkeys(r['event'] for r in rows)), 'transitions':rows}
(BASE/'01-chain-state-transitions.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
