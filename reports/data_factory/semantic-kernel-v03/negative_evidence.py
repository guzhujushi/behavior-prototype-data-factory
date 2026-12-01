"""Executable rejection probes; no Provider or target code is run by validate."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
sys.path.insert(0,str(ROOT))
from behavior_proto import validate
from behavior_proto.primitive import CATALOG,PROVIDERS
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.primitive_semantics import certify


def main():
 base,_,_=elaborate_reverse('def f()->int:return abs(3)')
 cases={}
 for name,args in [('bad_type',[{'const':'bad'}]),('bad_arity',[])]:
  bundle=deepcopy(base);bundle['bir']['fn:f'][0]['value']['args']=args
  cases[name]=validate(bundle,semantic_kernel=True)
 for name,record in [('missing_contract',dict(CATALOG['int.absolute'],contracts={})),
                     ('illegal_semantic_effect',dict(CATALOG['int.absolute'],effects=['io:file']))]:
  with patch.dict(CATALOG,{'int.absolute':record}):cases[name]=validate(base,semantic_kernel=True)
 with patch.dict(PROVIDERS,{'int.absolute':dict(PROVIDERS['int.absolute'],semantic_revision=999)}):
  cases['provider_revision_conflict']=validate(base,semantic_kernel=True)
 bundle=deepcopy(base);bundle['bcs']['functions']['fn:f']['effects']=['file:write']
 cases['illegal_declared_effect']=validate(bundle,semantic_kernel=True)
 for ref in ['db.lookup','file.read_text']:
  status,proof=certify(ref);cases['unbound:'+ref]={'status':status,'proof':proof}
 if any(r['gates']['enter_behavior']=='PASS' for r in cases.values() if 'gates' in r):raise AssertionError('negative probe passed')
 (OUT/'negative-evidence.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
