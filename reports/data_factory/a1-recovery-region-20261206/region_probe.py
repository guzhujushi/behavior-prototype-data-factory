"""A1 audit-only isolated region probe. No candidate ingestion or certification.
Run from repository root: .venv-df/bin/python <this-file> --scratch <dir>
--archives <pinned-candidate-archives-dir> --previous-runs <a1-followup-dir>.
Requires existing offline fixed-wheel environments for 01/02/08/09 and bwrap.
"""
import argparse, ast, hashlib, json, os, pathlib, subprocess, tarfile, time

def sha(b): return hashlib.sha256(b).hexdigest()
def dump(p,j): p.write_text(json.dumps(j,ensure_ascii=False,indent=2)+'\n')
def span(s,node):
 lines=s.splitlines(True); start=min([node.lineno]+[d.lineno for d in getattr(node,'decorator_list',[])])-1
 return ''.join(lines[start:node.end_lineno])

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--scratch',type=pathlib.Path,required=True);ap.add_argument('--archives',type=pathlib.Path,required=True);ap.add_argument('--previous-runs',type=pathlib.Path,required=True);args=ap.parse_args()
 out=pathlib.Path(__file__).resolve().parent;args.scratch.mkdir(parents=True,exist_ok=True)
 paths={1:('tqdm/std.py','tqdm.format_interval'),2:('cookiecutter/generate.py','apply_overwrites_to_context'),3:('tushare/util/dateu.py','year_qua'),4:('gymnasium/utils/colorize.py','colorize'),5:('src/streamlink/utils/num.py','to_float'),7:('gitsome/utils.py','TextUtils.get_tokens'),8:('src/watchdog/utils/patterns.py','filter_paths'),9:('isort/api.py','sort_code_string')}
 snippets={1:"class tqdm:\n",3:"",7:"import shlex\nimport six\nclass TextUtils:\n"}
 cases={
 1:'''from tqdm import tqdm
f=tqdm.format_interval
for v,e in [(0,'00:00'),(59,'00:59'),(60,'01:00'),(3599,'59:59'),(3600,'1:00:00'),(3661,'1:01:01'),(-1,'-00:01'),(-3601,'-1:00:01'),(1.9,'00:01')]: check(str(v),lambda v=v,e=e:eq(f(v),e))
for v in ('bad',None): check('invalid-'+str(v),lambda v=v:raises((ValueError,TypeError),lambda:f(v)))
''',
 2:'''from cookiecutter.generate import apply_overwrites_to_context as f
for name,c,o,e in [('scalar',{'a':1},{'a':2},{'a':2}),('ignore-new',{'a':1},{'b':2},{'a':1}),('choice',{'a':['x','y']},{'a':'y'},{'a':['y','x']}),('multichoice',{'a':['x','y','z']},{'a':['z','x']},{'a':['z','x']}),('nested',{'a':{'x':1}},{'a':{'y':2}},{'a':{'x':1,'y':2}}),('true',{'a':False},{'a':'yes'},{'a':True}),('false',{'a':True},{'a':'no'},{'a':False})]:
 def run(c=c,o=o,e=e): eq(f(c,o),None);eq(c,e)
 check(name,run)
for name,c,o in [('bad-choice',{'a':['x']},{'a':'y'}),('bad-multichoice',{'a':['x']},{'a':['z']}),('bad-bool',{'a':False},{'a':'perhaps'})]:check(name,lambda c=c,o=o:raises(ValueError,lambda:f(c,o)))
c={'a':['x','y']};alias=c['a'];f(c,{'a':'y'});check('list-alias-preserved',lambda:eq(c['a'] is alias,True))
''',
 3:'''from region import year_qua as f
for m in range(1,13):check('month-'+str(m),lambda m=m:eq(f(f'2024-{m:02d}-15'),['2024',str((m-1)//3+1)]))
for m in (0,13):check('out-of-range-'+str(m),lambda m=m:eq(f(f'2024-{m:02d}-15'),['2024',None]))
check('non-numeric',lambda:raises(ValueError,lambda:f('2024-xx-15')))
check('no-calendar-validation',lambda:eq(f('2024-02-99'),['2024','1']))
''',
 4:'''from region import colorize as f
for c,n in [('gray',30),('red',31),('green',32),('yellow',33),('blue',34),('magenta',35),('cyan',36),('white',37),('crimson',38)]:
 for b in (False,True):
  for h in (False,True):check(f'{c}-{b}-{h}',lambda c=c,n=n,b=b,h=h:eq(f('中文',c,b,h),'\\x1b['+str(n+10*h)+(';1' if b else '')+'m中文\\x1b[0m'))
check('unknown',lambda:raises(KeyError,lambda:f('x','unknown')))
''',
 5:'''from region import to_float as f
import math
for v,e in [('1.5',1.5),(0,0.0),('-2',-2.0),(' 3 ',3.0),(True,1.0)]:check(str(v),lambda v=v,e=e:eq(f(v),e))
for v in ('bad',None,[],{},'nan','inf','-inf'):check('default-'+str(v),lambda v=v:eq(f(v),None))
for v in ('bad',None,'nan','inf'):check('raise-'+str(v),lambda v=v:raises((ValueError,TypeError),lambda:f(v,raise_on_error=True)))
check('allow-nan',lambda:eq(math.isnan(f('nan',allow_nan=True)),True));check('allow-inf',lambda:eq(f('inf',allow_inf=True),math.inf))
check('nan-still-blocked',lambda:eq(f('nan',allow_inf=True),None))
''',
 7:'''from region import TextUtils
f=TextUtils().get_tokens
for v,e in [(None,[]),('',[]),('  one two  ',['one','two']),('a "b c"',['a','b c']),('中文 x',['中文','x']),('  "unterminated  ','"unterminated'),('a\\\\ b',['a b'])]:check(str(v),lambda v=v,e=e:eq(f(v),e))
''',
 8:'''from watchdog.utils.patterns import filter_paths as f
for name,p,k,e in [('default',['a.py','b.txt'],{},['a.py','b.txt']),('include',['a.py','b.txt'],{'included_patterns':['*.py']},['a.py']),('exclude',['a.py','b.py'],{'excluded_patterns':['b.py']},['a.py']),('case-insensitive',['A.PY','b.txt'],{'included_patterns':['*.py'],'case_sensitive':False},['A.PY']),('case-sensitive',['A.PY'],{'included_patterns':['*.py']},[]),('recursive',['a/b.py'],{'included_patterns':['**/*.py']},['a/b.py']),('empty',[],{},[]),('base',['root/a.py'],{'included_patterns':['a.py'],'base_path':'root'},['root/a.py'])]:check(name,lambda p=p,k=k,e=e:eq(list(f(p,**k)),e))
check('conflict',lambda:raises(ValueError,lambda:list(f(['x'],included_patterns=['x'],excluded_patterns=['x']))))
''',
 9:'''from isort.api import sort_code_string as f
from isort.settings import Config
cfg=Config(settings_file='',settings_path='',src_paths=(),known_first_party=(),known_third_party=())
for name,s,e in [('empty','',''),('stdlib','import sys\\nimport os\\n','import os\\nimport sys\\n'),('dedup','import os\\nimport os\\n','import os\\n'),('from','from os import path, getenv\\n','from os import getenv, path\\n'),('body','import sys\\nimport os\\nx=1\\n','import os\\nimport sys\\n\\nx=1\\n')]:
 check(name,lambda s=s,e=e:eq(f(s,config=cfg),e));check(name+'-idempotent',lambda s=s:eq(f(f(s,config=cfg),config=cfg),f(s,config=cfg)))
'''}
 harness='''import sys,json,hashlib,pathlib,platform,importlib.metadata
results=[]
def eq(a,b):
 if a!=b: raise AssertionError((a,b))
def raises(kind,f):
 try:f()
 except kind:return
 raise AssertionError('expected exception')
def check(name,f):
 try:f();results.append({'name':name,'status':'PASS'})
 except Exception as e:results.append({'name':name,'status':'FAIL','error_type':type(e).__name__,'error':str(e)})
'''
 footer='''
mods=[]
for name,m in sorted(sys.modules.copy().items()):
 p=getattr(m,'__file__',None)
 if p and pathlib.Path(p).is_file():
  raw=pathlib.Path(p).read_bytes();mods.append({'module':name,'path':p,'sha256':hashlib.sha256(raw).hexdigest()})
dists=sorted([{'name':d.metadata['Name'],'version':d.version} for d in importlib.metadata.distributions()],key=lambda d:d['name'])
print(json.dumps({'cases':results,'passed':sum(x['status']=='PASS' for x in results),'failed':sum(x['status']=='FAIL' for x in results),'python':sys.version,'platform':platform.platform(),'loaded_module_files':mods,'installed_distributions':dists,'network_interfaces':[p.name for p in pathlib.Path('/sys/class/net').glob('*')] if pathlib.Path('/sys/class/net').exists() else 'sysfs not mounted','host_repo_exists':pathlib.Path('''+repr(str(pathlib.Path.cwd()))+''').exists(),'environment_keys':sorted(__import__('os').environ)},ensure_ascii=False))
sys.exit(any(x['status']=='FAIL' for x in results))
'''
 manifests=[]
 for n,(path,symbol) in paths.items():
  archive=args.archives/f'candidate-{n:02d}.tar.gz'
  with tarfile.open(archive) as t:
   member=next(e for e in t.getmembers() if e.name.endswith('/'+path));raw=t.extractfile(member).read()
  pinned=json.loads((out.parent/'a1-lineage-license-20261206'/f'{n:02d}-tree.json').read_text())
  expected=next(e['sha'] for e in pinned['tree']['tree'] if e['path']==path and e['type']=='blob')
  assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==expected, 'source Git blob mismatch'
  source=raw.decode();tree=ast.parse(source);slices=[]
  if n in (1,3,7):
   nodes={x.name:x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}
   if n==1:selected=[next(x for x in nodes['tqdm'].body if isinstance(x,ast.FunctionDef) and x.name=='format_interval')]
   elif n==3:selected=[nodes['year_qua'],nodes['_quar']]
   else:selected=[x for x in nodes['TextUtils'].body if isinstance(x,ast.FunctionDef) and x.name in ('get_tokens','_safe_split','_shlex_split')]
   region=snippets[n]+''.join(span(source,x)+'\n' for x in selected)
   slices=[{'symbol':x.name,'line':min([x.lineno]+[d.lineno for d in x.decorator_list]),'end_line':x.end_lineno,'sha256':sha(span(source,x).encode()),'quote':source.splitlines()[x.lineno-1]} for x in selected]
  else:region=source
  row={'index':n,'path':path,'symbol':symbol,'git_blob':hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(),'source_sha256':sha(raw),'archive_sha256':sha(archive.read_bytes()),'slices':slices,'region_sha256':sha(region.encode()),'source_implementation_changed':False,'formal_candidate_created':False,'scope':'literal source dependency closure in audit wrapper' if slices else 'complete original module in fixed project environment' if n in (2,8,9) else 'complete original module loaded directly; package initializer excluded'}
  work=args.previous_runs/f'run-{n:02d}-v2' if n in (1,2,8,9) else args.scratch/f'run-{n:02d}'
  work.mkdir(parents=True,exist_ok=True)
  (work/'region.py').write_text(region)
  code=harness+cases[n]+footer
  if n==1:
   # Execute same original static method in a wrapper as well as the complete original package.
   code=harness+cases[n]+"from region import tqdm as bounded_tqdm\ncheck('literal-region-agrees',lambda:eq([bounded_tqdm.format_interval(v) for v in (-3601,0,59,60,3600,1.9)],[tqdm.format_interval(v) for v in (-3601,0,59,60,3600,1.9)]))\n"+footer
  (work/'a1_region_probe.py').write_text(code)
  if n in (1,2,8,9):
   prev=json.loads(pathlib.Path(f'reports/data_factory/a1-followup-20261206/{n:02d}-execution-v2.json').read_text());base=prev['bwrap_prefix'].copy();base+=['--setenv','PYTHONPATH','/work:/work/src:/work/src/src'];exe='/work/venv/bin/python3'
  else:
   base=['bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL','--clearenv','--ro-bind','/usr','/usr','--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64','--symlink','usr/bin','/bin','--proc','/proc','--dev','/dev','--tmpfs','/tmp','--bind',str(work),'/work','--chdir','/work','--setenv','PATH','/usr/bin:/bin','--setenv','PYTHONPATH','/work:/usr/lib/python3/dist-packages','--setenv','PYTHONDONTWRITEBYTECODE','1'];exe='/usr/bin/python3'
  cmd=base+['--',exe,'-B','/work/a1_region_probe.py'];start=time.monotonic();r=subprocess.run(cmd,capture_output=True,text=True,timeout=120,env={'PATH':'/usr/bin:/bin'});row.update(exit_code=r.returncode,seconds=round(time.monotonic()-start,3),command=cmd,harness_sha256=sha(code.encode()),network='unshared',host_repository_mounted=False)
  (out/f'{n:02d}-region-stdout.json').write_text(r.stdout);(out/f'{n:02d}-region-stderr.log').write_text(r.stderr)
  dump(out/f'{n:02d}-region-execution.json',row);manifests.append(row)
  print(n,r.returncode, r.stdout[-100:] if r.returncode else 'executed',r.stderr[-300:],flush=True)
 dump(out/'region-execution-index.json',manifests)
 return int(any(r['exit_code']!=0 for r in manifests))
if __name__=='__main__': raise SystemExit(main())
