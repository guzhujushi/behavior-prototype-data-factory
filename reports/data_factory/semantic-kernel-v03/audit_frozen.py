"""Verify all baseline tracked files outside the explicit implementation allowlist."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[3]
ALLOWED=set('''behavior_proto/data/python-3.12.json behavior_proto/inventory.py
behavior_proto/lowering.py behavior_proto/profile.py behavior_proto/resolve.py
behavior_proto/reverse_ast.py behavior_proto/reverse_profile.py behavior_proto/shape.py
behavior_proto/validator.py data_factory/adapters/validator.py data_factory/cli.py
data_factory/reverse_translate.py data_factory/teacher_schema.py data_factory/teacher_tools.py
tests/test_reverse_ast.py tests/test_reverse_semantic.py'''.split())

def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def tree_function(source,name):
 tree=ast.parse(source)
 return ast.dump(next(n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name),include_attributes=False)

def main():
 files=git('ls-tree','-r','--name-only','f85040a').decode().splitlines()
 unchanged={};violations=[]
 for file in files:
  if file in ALLOWED:continue
  before=git('show','f85040a:'+file)
  path=ROOT/file
  if not path.is_file() or path.read_bytes()!=before:violations.append(file)
  else:unchanged[file]=hashlib.sha256(before).hexdigest()
 checks={}
 for file,names in {'behavior_proto/inventory.py':['coverage'],
                    'behavior_proto/validator.py':['gate_status','gates']}.items():
  old=git('show','f85040a:'+file).decode();new=(ROOT/file).read_text()
  for name in names:
   try:checks[file+':'+name]=tree_function(old,name)==tree_function(new,name)
   except StopIteration:
    # gate_status is nested in Validator; compare the named method independently.
    def method(source):return ast.dump(next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef) and n.name==name),include_attributes=False)
    checks[file+':'+name]=method(old)==method(new)
 if violations or not all(checks.values()):raise AssertionError((violations,checks))
 result={'baseline':'f85040a','status':'PASS','baseline_tracked_files':len(files),
         'unchanged_file_count':len(unchanged),'explicit_implementation_allowlist':sorted(ALLOWED),
         'violations':violations,'frozen_function_ast_equal':checks,'unchanged_sha256':unchanged,
         'scope':'All baseline tracked files outside allowlist; includes frozen specs, schemas, catalog/providers, scorer/runtime, fixtures and original Oracle tests. New files are separately reviewed additions.'}
 (Path(__file__).parent/'frozen-audit.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k!='unchanged_sha256'}))

if __name__=='__main__':main()
