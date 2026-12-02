"""Reproducible P2.4 evidence; no approval of real package sources is fabricated."""
import ast
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from behavior_proto.definition_environment import prepare,source_hash,analyze
from behavior_proto.input_domain import digest
from data_factory.reverse_translate import reverse
from data_factory.common.storage import Store
from data_factory.common.schema import digest as bundle_digest
from data_factory.adapters.validator import ValidatorAdapter

OUT=Path(__file__).parent
PACKAGE=Path('/tmp/mi-pilot/more_itertools')
source=(PACKAGE/'more.py').read_text()
node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='first')
selected=ast.get_source_segment(source,node)
init=(PACKAGE/'__init__.py').read_text()
version=next(n.value.value for n in ast.parse(init).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='__version__' for t in n.targets))
real=prepare(source,package='more-itertools',version=version,module='more_itertools.more',slice_source=selected,
    dependencies={'more_itertools.recipes':(PACKAGE/'recipes.py').read_text(),'more_itertools.__init__':init})
real['constraints']['package_initialization']='source-modules'
(OUT/'first-real-environment-pending.json').write_text(json.dumps(real,indent=2)+'\n')

# An owned minimum program using the unchanged function slice is separate from
# the real package environment. This fixture never claims real module provenance.
owned='_marker=object()\n'+selected
fixture=prepare(owned,package='owned-first-integration-fixture',version='1',module='fixture.module',slice_source=selected)
fixture['review']={'state':'approved','reviewer':'owned-fixture-runner','evidence_ref':'this-script-owned-minimum-program'}
(OUT/'first-owned-fixture-environment.json').write_text(json.dumps(fixture,indent=2)+'\n')

results={}
with tempfile.TemporaryDirectory(prefix='p24-first-',dir=OUT) as directory:
    for label,doc,approvals in [('p2-no-environment',None,[]),('real-source-pending',real,[]),('owned-minimum-program',fixture,[digest(fixture)])]:
        store=Store(Path(directory)/label)
        output=reverse(selected,store,context='slice',definition_environment=doc,environment_approvals=approvals)
        bundle=store.read(output['bundle_ref']);report=store.read(output['validation']['report_ref'])
        results[label]={'coverage':output['coverage'],'bundle':bundle,'report':report,'translation':output['translation'],
                        'source_hash':source_hash(selected),'approvals':approvals}
    # Source-bound guarded replay must use the externally supplied environment
    # approval, not a status or an allowlist read from the artifact.
    store=Store(Path(directory)/'replay')
    output=reverse(selected,store,definition_environment=fixture,environment_approvals=[digest(fixture)])
    bundle=store.read(output['bundle_ref']);span=bundle['source_map']['fn:first']
    proposal={'base_revision':bundle_digest(bundle),'target_ids':['fn:first'],'bir_patch':deepcopy(bundle['bir']),
              'bcs_patch':deepcopy(bundle['bcs']['functions']),
              'source_mapping':[{'repo':'owned-fixture','commit':'1','path':span['file'],'line':span['line'],
                                'end_line':span['end_line'],'sha256':output['source_ref']}],
              'primitive_candidates':[],'unknowns':[],'unsupported':[],'rationale':'unchanged source-bound replay'}
    adapter=ValidatorAdapter(store,semantic_kernel=True,source_context=selected,
                             definition_environment=fixture,environment_approvals=[digest(fixture)])
    candidate,_=adapter.apply_patch(bundle,proposal,['fn:first'])
    assert candidate==bundle
    try:ValidatorAdapter(store,semantic_kernel=True).apply_patch(bundle,proposal,['fn:first'])
    except ValueError:unapproved_replay_rejected=True
    else:raise AssertionError('unapproved environment replay accepted')
    results['replay']={'approved_exact_replay':candidate==bundle,'unapproved_replay_rejected':unapproved_replay_rejected}

comparison={}
for label,row in results.items():
    if 'report' not in row:continue
    report=row['report']
    comparison[label]={'coverage':row['coverage'],'context_obligation':any(r['id'].endswith('/context-obligation') for r in row['bundle']['bir']['fn:first']),
        'defaults':[c for c in report['checks'] if c['rule_id']=='BIND.DEFAULT'],
        'valueerror_constructor':any(r.get('exception')=='ValueError' for r in row['bundle']['bir']['fn:first'][1].get('then',[])) if len(row['bundle']['bir']['fn:first'])>1 else False,
        'calls':row['translation']['calls'],
        'nonpass':[c for c in report['checks'] if c['status']!='PASS']}
    def walk(value):
        if isinstance(value,dict):
            yield value
            for child in value.values():yield from walk(child)
        elif isinstance(value,list):
            for child in value:yield from walk(child)
    comparison[label]['valueerror_constructor']=any(r.get('op')=='raise' and r.get('exception')=='ValueError' for r in walk(row['bundle']['bir']))
assert comparison['owned-minimum-program']['context_obligation'] is False
assert comparison['owned-minimum-program']['valueerror_constructor'] is True
assert all(c['status']=='PASS' for c in comparison['owned-minimum-program']['defaults'])
assert all(c['status']=='UNKNOWN' for c in comparison['real-source-pending']['defaults'])
assert comparison['real-source-pending']['coverage']['mapped']==0
(OUT/'first-results.json').write_text(json.dumps(results,indent=2)+'\n')
(OUT/'first-comparison.json').write_text(json.dumps(comparison,indent=2)+'\n')
print(json.dumps({key:{k:v for k,v in row.items() if k in ['context_obligation','valueerror_constructor','coverage']} for key,row in comparison.items()},indent=2))
