"""Final evidence consistency checks. Run after both release suites finish."""
import gzip
import hashlib
import json
from pathlib import Path
import re

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]

def load(name):return json.loads((OUT/name).read_text())
def main():
 summaries={}
 for name,count in [('baseline-tests.log',335),('baseline-tests-opt.log',335),
                    ('tests-release.log',350),('tests-release-opt.log',350)]:
  text=(OUT/name).read_text()
  found=re.search(r'Ran (\d+) tests in ([\d.]+)s',text)
  if not found or int(found[1])!=count or 'OK (skipped=1)' not in text or 'FAILED' in text:raise AssertionError(name)
  summaries[name]={'tests':count,'seconds':float(found[2]),'passed':count-1,'skipped':1}
 comparison=load('comparison.json')
 manifest=load('manifest.json')
 identities={r['id']:r['source_hash'] for r in manifest['functions']}
 assert all(hashlib.sha256(r['source'].encode()).hexdigest()==r['source_hash'] for r in manifest['functions'])
 assert len(comparison['fixed_source_call_ids'])==2223
 assert len(comparison['cohorts']['A361'])==361
 for version in ['f85040a','current']:
  data=json.loads(gzip.decompress((OUT/(version+'.json.gz')).read_bytes()))
  assert len(data['records'])==361
  assert {r['id']:r['source_hash'] for r in data['records']}==identities
  stats=comparison['versions'][version]['A361']
  assert stats['coverage_total']==18410 and stats['fully_covered_functions']==0
  assert stats['function_verified_source_calls']==0
 for name,row in load('probes-current.json').items():
  output=row['output']
  assert output['validation']['input_ref']==output['bundle_ref']
  assert output['coverage']['mapped']==(1 if name in {'absolute','text_length'} else 0)
 for row in load('probes-reviewed.json').values():
  assert row['output']['coverage']['mapped']==1
 for row in load('negative-evidence.json').values():
  assert (row['gates']['enter_behavior'] if 'gates' in row else row['status'])!='PASS'
 for name,total in [('flatten',7),('first',16),('chunked',56)]:
  value=load('pilot-reviewed-inputs.json')[name]['output']['coverage']
  assert value['total']==total and value['mapped']==0
 for name in ['behavior.json','behavior-opt.json']:
  value=load(name)
  assert value['comparisons']==32 and len(value['records'])==32
  assert all(r['native']==r['lowered'] for r in value['records'])
  assert value['task_admission']==0 and value['formal_primitive_admissions']==0
 assert load('frozen-audit.json')['status']=='PASS'
 assert all(not row['admitted'] for row in load('primitive-candidates.json'))
 hashes={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest()
         for folder in ['behavior_proto','data_factory'] for path in sorted((ROOT/folder).rglob('*.py'))}
 evidence={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir()
           if p.is_file() and (p.suffix in {'.json','.gz'} or p.name in summaries) and p.name!='release-verification.json'}
 result={'status':'PASS','test_summaries':summaries,'source_sha256':hashes,'evidence_sha256':evidence,
         'population':361,'source_call_positions':2223,'task_admissions':0,
         'default_fully_covered_functions':0,'reviewed_fixture_fully_covered_functions':1,
         'pilots_complete':False,'merge_ready':False,'production_ready':False}
 (OUT/'release-verification.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if not k.endswith('sha256')}))

if __name__=='__main__':main()
