"""Typed pilot fixtures: approving input facts never approves missing semantics."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
sys.path.insert(0,str(ROOT))
from behavior_proto.input_domain import digest
from data_factory.input_domains import prepare
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse


def main():
 spec=importlib.util.spec_from_file_location('kernel_pilots',OUT/'pilots.py')
 pilots=importlib.util.module_from_spec(spec);spec.loader.exec_module(pilots)
 integer={'builtin':'int'};ints={'list':integer}
 parameters={'flatten':{'list_of_lists':{'list':ints}},
             'first':{'iterable':ints,'default':integer},
             'chunked':{'iterable':ints,'n':{'optional':integer},'strict':{'builtin':'bool'}}}
 rows={}
 for name,path in pilots.CASES:
  source=(OUT/'inputs'/(name+'.py')).read_text()
  # flatten needs its actual locked itertools import. The other two retain the
  # original isolated input; do not fabricate sentinel or closure environments.
  if name=='flatten':source=pilots.dependency_imports(source,path)+source
  fid='fn:'+name
  kinds={fid:{fid+'/sym:'+key:{'type':kind,'constraints':{}} for key,kind in parameters[name].items()}}
  preview=prepare(source,kinds,reference='typed input facts for pilot '+name+'; NOT environment/signature approval',kind='fixture')
  domain=preview['domain'];domain['review']={'state':'approved','reviewer':'fixture input-domain harness, not production task reviewer',
      'evidence_ref':'type-only fixture; missing behavior/definition/Primitive obligations remain active'}
  with tempfile.TemporaryDirectory(dir=OUT) as temp:
   store=Store(temp)
   result=reverse(source,store,context='slice',input_domain=domain,domain_approvals=[digest(domain)])
   rows[name]={'source':source,'domain':domain,'scope':'typed input facts only, no task or Primitive admission',
               'output':result,'bundle':store.read(result['bundle_ref']),
               'validation':store.read(result['validation']['report_ref'])}
 (OUT/'pilot-reviewed-inputs.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
