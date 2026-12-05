"""Real P42 audit drivers. Run from repository: .venv-df/bin/python -B <this file>.
Synthetic domain allowlists below are audit fixtures, never user admission records.
No provider/catalog patches; no source execution by the validator.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from behavior_proto.input_domain import digest
from behavior_proto.profile import environment
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.stateful_certification import load_dossier
from behavior_proto.validator import validate
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse
from data_factory.adapters.validator import ValidatorAdapter

OUT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('audit_pilots', ROOT/'reports/data_factory/semantic-kernel-v03/pilots.py')
pilots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilots)
REF = 'itertools.chain.from_iterable'
INT = {'builtin':'int'}
NESTED = {'list':{'list':INT}}
CASES = {
 'construct': 'def probe():\n    return chain.from_iterable([[1, 2], [3, 4]])\n',
 'advance': 'def probe(data):\n    a = chain.from_iterable(data)\n    x = next(a)\n    y = next(a)\n    return y\n',
 'alias': 'def probe(data):\n    a = chain.from_iterable(data)\n    b = a\n    x = next(a)\n    y = next(b)\n    return a is b\n',
 'exhaust': 'def probe():\n    a = chain.from_iterable([[1]])\n    x = next(a)\n    y = next(a)\n    z = next(a)\n    return z\n',
 'exception': 'def probe(data):\n    a = chain.from_iterable(data)\n    try:\n        x = next(a)\n    except RuntimeError:\n        pass\n    return next(a)\n',
 'return': 'def probe(data):\n    return chain.from_iterable(data)\n',
 'relay': 'def probe(data):\n    def consume(a):\n        return next(a)\n    a = chain.from_iterable(data)\n    b = a\n    return consume(b)\n',
 'generator': 'def probe():\n    return chain.from_iterable([(x for x in [1, 2])])\n',
 'deep': 'def probe():\n    return chain.from_iterable([[[1, 2]]])\n',
 'tuple': 'def probe():\n    return chain.from_iterable(((1, 2), (3, 4)))\n',
 'scalar': 'def probe():\n    return chain.from_iterable(42)\n',
 'lifecycle': 'def probe(data):\n    a = chain.from_iterable(data)\n    a.close()\n    return next(a)\n',
 'identity_control': 'def probe():\n    a = [1, 2]\n    b = a\n    return a is b\n',
}

CASES.update({'foreach_exhaust': 'def probe():\n    a = chain.from_iterable([[1]])\n    for x in a:\n        pass\n    return next(a)\n', 'reentry': 'def probe():\n    def inner():\n        yield next(a)\n    a = chain.from_iterable([inner()])\n    return next(a)\n', 'concurrency': 'def probe(data):\n    a = chain.from_iterable(data)\n    t = Thread(target=next, args=(a,))\n    t.start()\n    return next(a)\n', 'release': 'def probe(data):\n    a = chain.from_iterable(data)\n    b = a\n    del a\n    return next(b)\n', 'exception_user': '"""CPython observation only; separate from static-validator evidence."""\nfrom itertools import chain\nimport platform\n\nclass Inner:\n    def __init__(self, events): self.events, self.n = events, 0\n    def __iter__(self): self.events.append(\'inner.iter\'); return self\n    def __next__(self):\n        self.n += 1\n        self.events.append(\'inner.next:\'+str(self.n))\n        if self.n == 1: raise RuntimeError(\'audit-inner\')\n        if self.n == 2: return 7\n        raise StopIteration\n\nclass Outer:\n    def __init__(self, events): self.events, self.n = events, 0\n    def __iter__(self): self.events.append(\'outer.iter\'); return self\n    def __next__(self):\n        self.n += 1\n        self.events.append(\'outer.next:\'+str(self.n))\n        if self.n == 1: return Inner(self.events)\n        raise StopIteration\n\ndef probe():\n    events = []\n    a = chain.from_iterable(Outer(events))\n    try:\n        x = next(a)\n    except RuntimeError:\n        pass\n    return next(a)\n', 'identity_same': 'def probe():\n    a = [1]\n    return a is a\n'})

def main():
    # Mechanical dependency selection uses the exact helper from pilots.py.
    module = OUT/'dependency_module.py'
    results = {}
    snapshot = load_dossier(ROOT/'reports/data_factory/p4-primitive-admission/01-chain.json', root=ROOT)
    for name, isolated in CASES.items():
        for context, source in [('isolated', isolated), ('dependency_imports', pilots.dependency_imports(isolated,module)+isolated)]:
            with tempfile.TemporaryDirectory(prefix='p42-') as temp:
                store = Store(temp)
                ordinary = reverse(source, store, context='slice')
                default_report = store.read(ordinary['validation']['report_ref'])
                functions = {'fn:probe': {'fn:probe/sym:data': {'type':NESTED,'constraints':{}}}} if 'def probe(data)' in source else {}
                bundle, _, diagnostics = elaborate_reverse(source, 'selected-source.py', parameter_types=functions, semantic_kernel=True)
                doc = {'version':1,'functions':functions,'source':{'kind':'fixture','reference':'P42 synthetic audit only'},
                       'environment':environment(),'review':{'state':'approved','reviewer':'AUDIT_FIXTURE','evidence_ref':'not admission'},
                       'bundle_digest':digest(bundle),'source_hash':hashlib.sha256(source.encode()).hexdigest(),'boundary':'exact-builtin-task-domain'}
                context_args = dict(input_domain=doc, domain_approvals=[digest(doc)]) if functions else {}
                kwargs = dict(semantic_kernel=True, source_context=source, stateful_dossiers={REF:snapshot}, **context_args)
                direct = validate(bundle, **kwargs)
                adapter = ValidatorAdapter(store, **kwargs).check(bundle)
                adapted = store.read(adapter['report_ref'])
                if direct != adapted:
                    raise RuntimeError('adapter/direct report mismatch')
                replay = reverse(source, store, context='slice', stateful_dossiers={REF:snapshot}, **context_args)
                reverse_demo = store.read(replay['validation']['report_ref'])
                key = name+':'+context
                results[key] = dict(source=source, bundle=bundle, diagnostics=diagnostics, default=default_report,
                                    demonstration=direct, reverse_demonstration=reverse_demo, adapter_matches_direct=True,
                                    delivered_equals_validated=store.read(replay['bundle_ref']) == store.read(replay['validation'].get('input_ref', replay['validation'].get('projection_ref',replay['bundle_ref']))))
                selected = [(c['rule_id'],c['status'],c['message']) for c in direct['checks'] if c['rule_id'] in {'PRIMITIVE.LOWER','P3.IDENTITY','EFFECT.BOUNDARY','TYPE.RETURN','INPUT.DOMAIN'}]
                print(key, json.dumps({'checks':selected, 'analysis':direct['effective_view']},ensure_ascii=False,sort_keys=True))
    (OUT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    print('environment',json.dumps(environment(),sort_keys=True))
    print('cases',len(results),'adapter/direct equality verified')

if __name__ == '__main__':
    main()
