"""One explicitly reviewed fixture domain, with an honest legacy bridge.

No annotations are bulk trusted. The other 360 functions retain the ordinary
conservative context. This fixture authorization is not production task review.
"""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
INT={'builtin':'int'}
STR={'builtin':'str'}
IDENTITY='boltons:timeutils.py:_cardinalize_time_unit'
EXPECTED='395159b35e6ae382951e8b57ae2d50c6cecf191712b184f47622d1a626f0868d'


def selected():
 manifest=json.loads((OUT/'manifest.json').read_text())
 row=next(row for row in manifest['functions'] if row['id']==IDENTITY)
 if row['source_hash']!=EXPECTED or hashlib.sha256(row['source'].encode()).hexdigest()!=EXPECTED:
  raise ValueError('fixed reviewed fixture source mismatch')
 return row


def legacy_worker(code):
 sys.path.insert(0,str(code))
 from behavior_proto.reverse_ast import elaborate_reverse
 from behavior_proto import validate
 from behavior_proto.inventory import coverage
 row=selected();bundle,units,_=elaborate_reverse(row['source'],'selected-source.py')
 raw=validate(bundle)
 bridged=deepcopy(bundle)
 spec=bridged['bcs']['functions']['fn:_cardinalize_time_unit']
 for name,kind in [('unit',STR),('value',INT)]:spec['symbols']['fn:_cardinalize_time_unit/sym:'+name]['type']=kind
 spec['returns']=STR
 checked=validate(bridged,assume_annotations=True)
 data={'kind':'controlled legacy fixture-domain bridge; NOT the raw f85040a output',
       'reason':'legacy public interface has no reviewed-domain API; supply identical reviewed fixture interface facts explicitly',
       'source_hash':EXPECTED,'raw_bundle':bundle,'raw_validation':raw,'raw_coverage':coverage(units,raw),
       'bridged_bundle':bridged,'bridged_validation':checked,'bridged_coverage':coverage(units,checked)}
 (OUT/'reviewed-fixture-legacy-bridge.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--legacy-worker',type=Path);args=parser.parse_args()
 if args.legacy_worker:legacy_worker(args.legacy_worker);return
 sys.path.insert(0,str(ROOT))
 from behavior_proto.input_domain import digest
 from behavior_proto.inventory import coverage
 from behavior_proto.reverse_ast import elaborate_reverse
 from data_factory.input_domains import prepare
 from data_factory.common.storage import Store
 from data_factory.reverse_translate import reverse
 row=selected();fid='fn:_cardinalize_time_unit'
 domains={fid:{fid+'/sym:unit':{'type':STR,'constraints':{}},fid+'/sym:value':{'type':INT,'constraints':{}}}}
 preview=prepare(row['source'],domains,reference='locked repository fixture '+IDENTITY,kind='fixture')
 domain=preview['domain']
 domain['review']={'state':'approved','reviewer':'repository fixture author; NOT production/human task admission',
                   'evidence_ref':'tests/semantic_kernel_worker_v03.py; finite cases plus exact-domain kernel checks'}
 approval=[digest(domain)]
 (OUT/'reviewed-fixture-domain.json').write_text(json.dumps(domain,ensure_ascii=False,indent=2)+'\n')
 (OUT/'fixture-domain-approval.json').write_text(json.dumps({'approved_domain_digests':approval},indent=2)+'\n')
 with tempfile.TemporaryDirectory(dir=OUT) as temp:
  store=Store(temp)
  output=reverse(row['source'],store,context='slice',input_domain=domain,domain_approvals=approval)
  bundle=store.read(output['bundle_ref']);checked=store.read(output['validation']['report_ref'])
  _,units,_=elaborate_reverse(row['source'],'selected-source.py',parameter_types=domains)
  positions=[dict(unit,validated=coverage([unit],checked)['mapped']==1) for unit in units]
  data={'id':IDENTITY,'source_hash':EXPECTED,'domain_digest':digest(domain),'output':output,'bundle':bundle,
        'validation':checked,'coverage_positions':positions,
        'scope':'one explicit fixture domain; other 360 functions remain unchanged; no production admission'}
  (OUT/'reviewed-fixture-current.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 with tempfile.TemporaryDirectory(dir=OUT) as temp:
  archive=Path(temp)/'code.tar'
  with archive.open('wb') as f:subprocess.run(['git','-C',str(ROOT),'archive','f85040a'],stdout=f,check=True)
  with tarfile.open(archive) as f:f.extractall(temp,filter='data')
  subprocess.run([sys.executable,__file__,'--legacy-worker',temp],check=True)


if __name__=='__main__':main()
