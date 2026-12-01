"""Replay minimal hard blockers; never infer correctness from syntax coverage."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
sys.path.insert(0,str(ROOT))
from data_factory.common.storage import Store
from data_factory.reverse_translate import reverse

SOURCES={
 'absolute':'def f() -> int:\n return abs(3)\n',
 'text_length':'def f() -> int:\n return len("abc")\n',
 'typed_parameter':'def f(x: int) -> int:\n return x + 1\n',
 'getitem':'def f(x: list[int]) -> int:\n return x[0]\n',
 'default_parameter':'def f(x=False):\n return x\n',
}


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);args=parser.parse_args()
 records={}
 with tempfile.TemporaryDirectory(dir=OUT) as temp:
  store=Store(temp)
  for name,source in SOURCES.items():
   output=reverse(source,store)
   records[name]={'source':source,'output':output,'bundle':store.read(output['bundle_ref']),
                  'validation':store.read(output['validation']['report_ref'])}
 (OUT/('probes-'+args.label+'.json')).write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
