"""Compare identical populations and call IDs; keep conditional scopes separate."""
from collections import Counter
import gzip
import importlib.util
import json
from pathlib import Path

OUT=Path(__file__).resolve().parent


def load(path):return json.loads(gzip.decompress(path.read_bytes()))


def main():
 spec=importlib.util.spec_from_file_location('fixed_scan',OUT/'scan.py')
 scan=importlib.util.module_from_spec(spec);spec.loader.exec_module(scan)
 versions={name:load(OUT/(name+'.json.gz')) for name in ('f85040a','current')}
 original=load(OUT.parent/'reverse-semantic/be3b568.json.gz')['records']
 cohorts={'A361':{r['id'] for r in original},'B149':{r['id'] for r in original if r['slice_passed']}}
 cohorts['C211']={r['id'] for r in versions['f85040a']['records'] if r['id'] not in cohorts['B149'] and r['slice_passed']}
 source_ids={r['id']:r['source_hash'] for r in original}
 call_ids={c['id'] for r in original for c in r['calls']}
 result={'cohorts':{k:sorted(v) for k,v in cohorts.items()},'versions':{},'fixed_source_call_ids':sorted(call_ids),
 'definitions':{'diagnostic_semantically_modeled_calls':'existing translator category: operation has a canonical semantic implementation under its stated context; NOT proof the source function/call passed its input/effect/environment checks',
 'function_verified_source_calls':'same source-site category AND existing enter_behavior PASS for its function; missing/skipped output never repaired',
 'reviewed_fixture_scope':'one explicit task-domain override plus 360 unchanged conservative records; not bulk annotation trust and not unconditional default-scan yield'}}
 for label,data in versions.items():
  if {r['id']:r['source_hash'] for r in data['records']}!=source_ids:raise ValueError('source population/hash drift')
  if {c['id'] for r in data['records'] for c in r['calls']}!=call_ids:raise ValueError('call-site drift')
  result['versions'][label]={}
  for name,ids in cohorts.items():
   rows=[r for r in data['records'] if r['id'] in ids]
   value=scan.summarize(rows)
   value['function_verified_source_calls']=sum(c.get('semantically_modeled',False) for r in rows if r.get('gates',{}).get('enter_behavior')=='PASS' for c in r['calls'])
   result['versions'][label][name]=value
  result['versions'][label]['validator_check_rules']={rule:dict(counts) for rule,counts in sorted(
      ((rule,Counter(c['status'] for r in data['records'] for c in r['checks'] if c['rule_id']==rule))
       for rule in {c['rule_id'] for r in data['records'] for c in r['checks']}))}
 fixture=json.loads((OUT/'reviewed-fixture-current.json').read_text())
 legacy=json.loads((OUT/'reviewed-fixture-legacy-bridge.json').read_text())
 default=result['versions']['current']['A361']
 old=next(r for r in versions['current']['records'] if r['id']==fixture['id'])
 counts=Counter(default['coverage_counts']);counts.subtract(old['coverage']['counts']);counts.update(fixture['output']['coverage']['counts'])
 result['reviewed_fixture_scope']={'reviewed_functions':[fixture['id']],'population':361,
     'fully_covered_functions':default['fully_covered_functions']+int(fixture['output']['coverage']['mapped']==1)-int(old['coverage']['mapped']==1),
     'coverage_counts':dict(counts),'total':default['coverage_total'],
     'explicit':counts['E']/default['coverage_total'],
     'fixture_coverage':fixture['output']['coverage'],'legacy_controlled_bridge_coverage':legacy['bridged_coverage'],
     'legacy_bridge_is_raw_baseline':False,'actual_task_admissions':0}
 (OUT/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
