#!/usr/bin/env python3
"""Replay locked source through existing pilot worker with fresh isolated stores.

Only script relocation/output constants change. Historical baseline artifacts
are read-only. A separate explicit-snapshot validation exercises the new route.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PARENT = 'bb001f6'
LOCK = 'aa9977698a5e6ae15d3fdfac08a5fc5621c4e179'


def checks(value):
    return [(c['function'],c['node'],c['rule_id'],c['status'],c['message'])
            for c in value['validation_report']['checks'] if c['status'] != 'PASS']


def main():
    locked = Path('/tmp/mi-pilot')
    if subprocess.check_output(['git','-C',str(locked),'rev-parse','HEAD'],text=True).strip() != LOCK:
        raise ValueError('pilot checkout is not locked')
    for name in ('recipes.py','more.py'):
        if not (locked/'more_itertools'/name).is_file():
            raise ValueError('pilot source absent')
    baseline_path = ROOT/'reports/data_factory/semantic-kernel-v03/pilots-current.json'
    baseline_bytes = baseline_path.read_bytes()
    yield_path = ROOT/'reports/data_factory/semantic-kernel-v03/yield_results.json'
    yield_bytes = yield_path.read_bytes() if yield_path.exists() else None
    template = (ROOT/'reports/data_factory/semantic-kernel-v03/pilots.py').read_text()
    results = {}
    with tempfile.TemporaryDirectory(prefix='p41-pilots-') as temp:
        temp = Path(temp)
        old = temp/'parent';old.mkdir()
        archive = temp/'parent.tar'
        with archive.open('wb') as handle:
            subprocess.run(['git','-C',str(ROOT),'archive',PARENT],stdout=handle,check=True)
        with tarfile.open(archive) as handle:
            handle.extractall(old,filter='data')
        for label,code in [('baseline',old),('verdict',ROOT)]:
            script = template.replace('REPO = Path(__file__).resolve().parents[3]',f'REPO = Path({str(ROOT)!r})')
            script = script.replace('OUT = Path(__file__).resolve().parent',f'OUT = Path({str(OUT)!r})')
            script = script.replace("BASE = OUT / 'inputs'",f'BASE = Path({str(ROOT / "reports/data_factory/semantic-kernel-v03/inputs")!r})')
            script = script.replace("('pilots-' + label + '.json')",f"'pilots-p41-{label}.json'")
            script_path = temp/f'pilots-{label}.py';script_path.write_text(script)
            subprocess.run([sys.executable,str(script_path),'--worker',str(code),'current'],check=True,cwd=ROOT)
            results[label] = json.loads((OUT/f'pilots-p41-{label}.json').read_text())
    # Revalidate the delivered artifacts with explicit captured experiment inputs.
    sys.path.insert(0,str(ROOT))
    from behavior_proto.stateful_certification import load_dossier, bind_calls
    from behavior_proto.validator import validate
    from behavior_proto.inventory import coverage
    from behavior_proto.reverse_ast import translate_reverse
    import importlib.util
    spec=importlib.util.spec_from_file_location('p41_pilot_helpers',ROOT/'reports/data_factory/semantic-kernel-v03/pilots.py')
    helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
    snapshot=load_dossier(ROOT/'reports/data_factory/p4-primitive-admission/01-chain.json',root=ROOT)
    ref=json.loads(snapshot['proposal'])['catalog']['id']
    explicit={}
    for key, item in results['verdict'].items():
        name,context=key.split(':')
        source=(helpers.BASE/(name+'.py')).read_text()
        if context=='dependency_imports':source=helpers.dependency_imports(source,Path(item['source_file']))+source
        bundle=item['bundle']
        report=validate(bundle,semantic_kernel=True,source_context=source,stateful_dossiers={ref:snapshot})
        _,units=translate_reverse(source,'selected-source.py')
        explicit[key]={'validation_report':report,'identity_checked_calls':len(bind_calls(source,bundle)),
                       'coverage':[coverage([unit],report) for unit in units]}
    (OUT/'pilots-p41-explicit.json').write_text(json.dumps(explicit,ensure_ascii=False,indent=2)+'\n')
    historical=json.loads(baseline_bytes)
    comparison={}
    for key in results['baseline']:
        parent=checks(results['baseline'][key]);current=checks(results['verdict'][key]);experiment=checks(explicit[key])
        if parent != current or parent != experiment:
            raise ValueError('unexpected pilot semantic delta: '+key)
        comparison[key]={'historical_non_pass':len(checks(historical[key])),
            'parent_non_pass':len(parent),'current_non_pass':len(current),'explicit_non_pass':len(experiment),
            'unchanged_parent_vs_current':True,'unchanged_parent_vs_explicit':True,
            'historical_only':[x for x in checks(historical[key]) if x not in parent],
            'parent_only':[x for x in parent if x not in checks(historical[key])],
            'non_pass_checks':parent,'identity_checked_calls':explicit[key]['identity_checked_calls'],
            'coverage':explicit[key]['coverage']}
    if baseline_path.read_bytes()!=baseline_bytes or yield_bytes is not None and yield_path.read_bytes()!=yield_bytes:
        raise ValueError('historical artifact overwritten')
    summary={'baseline_ref':PARENT,'locked_source_commit':LOCK,
        'historical_pilots_sha256':hashlib.sha256(baseline_bytes).hexdigest(),
        'source_sha256':{name:hashlib.sha256((locked/'more_itertools'/name).read_bytes()).hexdigest() for name in ('recipes.py','more.py')},
        'comparisons':comparison}
    (OUT/'pilot-comparison.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({key:{k:v for k,v in row.items() if k.endswith('non_pass') or k.startswith('unchanged') or k=='identity_checked_calls'} for key,row in comparison.items()},indent=2))


if __name__=='__main__':
    main()
