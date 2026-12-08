"""Offline Gate 1 evidence: exact source slices; no Store writes or promotions.
Run with PYTHONPATH=. .venv-df/bin/python and explicit --batch/--output/--scratch.
This is bounded evidence, not an automatic authority or full-domain proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from data_factory.primitive_mining import checked_source, inventory


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    p = argparse.ArgumentParser()
    for name in ('batch', 'output', 'scratch'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--reuse-output', type=Path)
    args = p.parse_args()
    batch = json.loads(args.batch.read_text())
    rows = []
    for spec in batch['candidates']:
        meta = batch['sources'][spec['source']]
        raw = (args.batch.parent / meta['file']).read_bytes()
        source = checked_source(raw, **{k:meta[k] for k in ('repo','commit','path','git_blob')})
        if sha(raw) != meta['sha256']:
            raise ValueError('source hash mismatch')
        candidate, = [c for c in inventory(source)['candidates'] if c['symbol'] == spec['symbol']]
        lines = source['source'].splitlines(keepends=True)
        region = '\n\n'.join(''.join(lines[r['line']-1:r['end_line']]).rstrip('\n') for r in candidate['slice']['ranges'])+'\n'
        work = args.scratch.resolve() / spec['symbol']
        work.mkdir(parents=True, exist_ok=True)
        (work/'candidate.py').write_text(region)
        (work/'probe.py').write_text(Path(__file__).with_name('probe.py').read_text())
        cmd = ['bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL','--clearenv',
               '--ro-bind','/usr','/usr','--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64',
               '--symlink','usr/bin','/bin','--proc','/proc','--dev','/dev','--tmpfs','/tmp',
               '--ro-bind',str(work),'/work','--chdir','/work','--setenv','PYTHONDONTWRITEBYTECODE','1',
               '--','/usr/bin/python3','-B','/work/probe.py',spec['symbol']]
        try:
            run = subprocess.run(cmd,capture_output=True,text=True,timeout=60)
            result = json.loads(run.stdout) if run.returncode == 0 else {'error':run.stderr,'status':'FAIL'}
            code = run.returncode
        except subprocess.TimeoutExpired:
            result,code = {'status':'FAIL','error':'timeout'},'timeout'
        rows.append({'symbol':spec['symbol'],'source_refs':candidate['source_refs'],
            'source_sha256':sha(raw),'slice_sha256':sha(region.encode()),'dependencies':candidate['slice']['dependencies'],
            'probe_sha256':sha((work/'probe.py').read_bytes()),'command':cmd,'returncode':code,'execution':result})
    if args.reuse_output is not None:
        reuse_work = args.scratch.resolve() / 'reuse'
        reuse_work.mkdir(parents=True, exist_ok=True)
        for row in rows:
            (reuse_work/(row['symbol']+'.py')).write_bytes((args.scratch.resolve()/row['symbol']/'candidate.py').read_bytes())
        (reuse_work/'reuse_consumers.py').write_bytes(Path(__file__).with_name('reuse_consumers.py').read_bytes())
        reuse_cmd = list(rows[0]['command'])
        reuse_cmd[reuse_cmd.index('/work')-1] = str(reuse_work)
        reuse_cmd[-2:] = ['/work/reuse_consumers.py']
        run = subprocess.run(reuse_cmd, capture_output=True, text=True, timeout=60)
        payload = json.loads(run.stdout) if run.returncode == 0 else {'status':'FAIL','error':run.stderr}
        args.reuse_output.write_text(json.dumps({'command':reuse_cmd,'returncode':run.returncode,'execution':payload},ensure_ascii=False,indent=2)+'\n')
        if run.returncode != 0:
            raise ValueError('research reuse validation failed')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({'scope':'bounded self-authored checks; no promotion authority',
        'rows':rows,'formal_admission':0,'formal_installation':0},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'candidates':len(rows),'passed':sum(r['returncode']==0 for r in rows),
        'failed':sum(r['returncode']!=0 for r in rows)}))
    return int(any(r['returncode']!=0 for r in rows))


if __name__ == '__main__':
    raise SystemExit(main())
