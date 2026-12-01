"""Explicit fixture domains for the two required parameterized probes."""
import json
from pathlib import Path
import sys
import tempfile

OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parents[2]))
from behavior_proto.input_domain import digest
from data_factory.input_domains import prepare
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse

def main():
 results={}
 for name,source,kind in [
  ('typed_parameter','def f(x: int) -> int:\n    return x + 1\n',{'builtin':'int'}),
  ('getitem','def f(x: list[int]) -> int:\n    return x[0]\n',{'list':{'builtin':'int'}})]:
  facts={'fn:f':{'fn:f/sym:x':{'type':kind,'constraints':{}}}}
  preview=prepare(source,facts,reference='repository-owned required probe '+name,kind='fixture')
  domain=preview['domain'];domain['review']={'state':'approved','reviewer':'test fixture harness; not task admission',
          'evidence_ref':'tests/test_semantic_kernel_v03.py and bounded independent worker'}
  with tempfile.TemporaryDirectory(dir=OUT) as temp:
   store=Store(temp);output=reverse(source,store,context='slice',input_domain=domain,domain_approvals=[digest(domain)])
   assert output['coverage']['mapped']==1
   results[name]={'source':source,'domain':domain,'approved_domain_digest':digest(domain),'output':output,
                  'bundle':store.read(output['bundle_ref']),'validation':store.read(output['validation']['report_ref']),
                  'scope':'exact fixture domain only; task admission remains zero'}
 (OUT/'probes-reviewed.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
