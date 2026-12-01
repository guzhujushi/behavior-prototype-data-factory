"""Executable minimal reproductions and unchanged-frozen-surface receipts."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from behavior_proto import validate
from behavior_proto.inventory import coverage
from behavior_proto.primitive import CATALOG
from behavior_proto.profile import UNKNOWN, valid_type
from behavior_proto.reverse_ast import elaborate_reverse

OUT = Path(__file__).resolve().parent


def main():
    sources = {
        'untrusted_input_blocks_entire_function': 'def f(x: int) -> int: return x',
        'resolved_unadmitted_iterator_call': 'from itertools import chain\ndef f(): return chain.from_iterable(())',
        'generator_entry_vs_final_return': 'def f():\n yield 1\n return "done"',
        'exception_region_exit_obligation': 'def f():\n try: return 1\n except ValueError: return 2',
        'subscription_protocol': 'def f(xs): return xs[0]',
        'default_binding_not_property_default': 'def f(x=[]): return x',
        'generic_element_or_default': 'def f(xs, default=None):\n for item in xs: return item\n return default',
    }
    cases = {}
    for name, source in sources.items():
        bundle, units, analysis = elaborate_reverse(source, name + '.py')
        report = validate(bundle)
        item = {'source': source, 'bundle': bundle, 'coverage': coverage(units, report),
                'analysis': analysis, 'report': report}
        if name == 'untrusted_input_blocks_entire_function':
            fixture_report = validate(bundle, assume_annotations=True)
            item['separately_trusted_exact_int_fixture_only'] = {'report': fixture_report,
                'coverage': coverage(units, fixture_report),
                'restriction': 'diagnostic fixed fixture; not enabled for the corpus or CLI'}
        cases[name] = item
    base, _, _ = elaborate_reverse('def f(): return 1')
    probes = {}
    for name in ('try_catch', 'raise'):
        candidate = deepcopy(base)
        candidate['bir']['fn:f'][0] = {'id':'fn:f/probe', 'op':name}
        candidate['source_map'] = {'fn:f':base['source_map']['fn:f']}
        probes[name] = validate(candidate)
    candidate = deepcopy(base)
    candidate['bir']['fn:f'][0]['value'] = {'expr':'get_item','args':[{'expr':'list','args':[{'const':1}]},{'const':0}]}
    probes['get_item'] = validate(candidate)
    candidate = deepcopy(base)
    candidate['bir']['fn:f'][0]['value'] = {'expr':'call','primitive':'itertools.chain.from_iterable','args':[{'expr':'tuple','args':[]}]}
    probes['unadmitted_primitive_ref'] = validate(candidate)
    candidate = deepcopy(base)
    candidate['bcs']['functions']['fn:f']['signature'] = []
    probes['signature_field'] = validate(candidate)
    data = {'cases': cases, 'frozen_rejection_probes': probes,
            'type_grammar': {'union_supported':valid_type({'union':[{'builtin':'int'},{'builtin':'str'}]}),
                             'structural_iterator_supported':valid_type({'iterator':UNKNOWN}),
                             'opaque_nominal_iterator_allowed':valid_type({'named':{'id':'python.Iterator','base':UNKNOWN}}),
                             'restriction':'opaque nominal identity is not an implemented iteration protocol'},
            'existing_catalog_ids':sorted(CATALOG)}
    (OUT/'spec-gaps.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')

    tracked = subprocess.check_output(['git','-C',str(REPO),'ls-tree','-r','--name-only','5011b5e'],text=True).splitlines()
    frozen = []
    for path in tracked:
        selected = (path.startswith('behavior_proto/') and path != 'behavior_proto/reverse_ast.py')
        selected |= path.startswith('data_factory/') and path.endswith('.py') and any(token in path for token in ('runtime','scorer','workspace','representative_tasks','execution','stdlib'))
        selected |= path.startswith('tests/') and path != 'tests/test_reverse_ast.py'
        selected |= path.startswith(('examples/', 'schemas/')) and path.endswith(('.json', '.py'))
        selected |= path.startswith('configs/') and path.endswith('.json')
        if selected:
            original = subprocess.run(['git','-C',str(REPO),'show','5011b5e:'+path],capture_output=True,check=True).stdout
            current = (REPO/path).read_bytes()
            frozen.append({'path':path,'historical_sha256':hashlib.sha256(original).hexdigest(),
                           'current_sha256':hashlib.sha256(current).hexdigest(),'unchanged':original==current})
    if not all(row['unchanged'] for row in frozen):
        raise RuntimeError('frozen surface was modified')
    (OUT/'frozen-surface.json').write_text(json.dumps(frozen,indent=2)+'\n')


if __name__ == '__main__':
    main()
