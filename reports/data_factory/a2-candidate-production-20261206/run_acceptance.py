"""Reproduce A2 pinned-source mining and isolated independent behavior checks.
Run at repository root with PYTHONPATH=. .venv-df/bin/python; requires bwrap and explicit paths.
Source code is never executed in the host process. No promotions or installations.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from data_factory.common.storage import Store
from data_factory.primitive_mining import checked_source, inventory, stage


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--store', type=Path, required=True)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((evidence / 'batch.json').read_text())
    # Complete all integrity/schema checks before writing any Candidate.
    prepared = []
    for spec in manifest['candidates']:
        meta = manifest['sources'][spec['source']]
        raw = (evidence / meta['file']).read_bytes()
        source = checked_source(raw, **{key: meta[key] for key in ('repo', 'commit', 'path', 'git_blob')})
        if source['sha256'] != meta['sha256']:
            raise ValueError('batch source hash mismatch')
        candidates = [c for c in inventory(source)['candidates'] if c['symbol'] == spec['symbol']]
        if len(candidates) != 1:
            raise ValueError('candidate slice unavailable or ambiguous')
        candidate = candidates[0]
        lines = source['source'].splitlines(keepends=True)
        region = '\n\n'.join(''.join(lines[r['line']-1:r['end_line']]).rstrip('\n')
                             for r in candidate['slice']['ranges'])
        work = scratch / spec['symbol']
        work.mkdir(exist_ok=True)
        (work / 'candidate.py').write_text(region + '\n')
        harness = '''import json, sys
from candidate import *
from candidate import ''' + spec['symbol'] + ''' as f
results=[]
def check(args, expected, kwargs=None):
    try:
        actual=f(*args, **(kwargs or {}))
        ok=type(actual) is type(expected) and actual == expected
        results.append({'args':args,'kwargs':kwargs or {},'expected':expected,'actual':actual,'status':'PASS' if ok else 'FAIL'})
    except Exception as error:
        results.append({'args':args,'status':'FAIL','error_type':type(error).__name__})
'''
        for case in spec['cases']:
            harness += 'check(' + repr(case['args']) + ', ' + repr(case['expected']) + ', ' + repr(case.get('kwargs', {})) + ')\n'
        harness += "print(json.dumps(results,ensure_ascii=False));sys.exit(any(r['status']!='PASS' for r in results))\n"
        (work / 'probe.py').write_text(harness)
        cmd = ['bwrap', '--unshare-all', '--new-session', '--die-with-parent', '--cap-drop', 'ALL',
               '--clearenv', '--ro-bind', '/usr', '/usr', '--ro-bind', '/lib', '/lib',
               '--ro-bind', '/lib64', '/lib64', '--symlink', 'usr/bin', '/bin',
               '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
               '--ro-bind', str(work), '/work', '--chdir', '/work',
               '--setenv', 'PYTHONDONTWRITEBYTECODE', '1', '--', '/usr/bin/python3', '-B', '/work/probe.py']
        try:
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            tests = json.loads(run.stdout) if run.returncode in (0, 1) and run.stdout.strip() else []
            execution = {'returncode': run.returncode, 'tests': tests,
                         'passed': sum(t['status'] == 'PASS' for t in tests),
                         'failed': sum(t['status'] != 'PASS' for t in tests),
                         'stderr': run.stderr, 'command': cmd}
        except subprocess.TimeoutExpired:
            execution = {'returncode': 'timeout', 'tests': [], 'passed': 0, 'failed': 1, 'command': cmd}
        prepared.append((source, spec, candidate, region, harness, execution))
    store = Store(args.store)
    before = {c: len(store.records(c)) for c in ('primitives', 'primitive_promotions', 'projects', 'review')}
    rows = []
    for source, spec, candidate, region, harness, execution in prepared:
        staged = stage(source, spec['symbol'], deepcopy(spec['proposal']), store)
        replay = stage(source, spec['symbol'], deepcopy(spec['proposal']), store)
        rows.append({'symbol': spec['symbol'], 'source': spec['source'],
                     'source_refs': candidate['source_refs'], 'dependencies': candidate['slice']['dependencies'],
                     'assessment': spec['assessment'], 'result': staged['result'],
                     'idempotent': staged == replay,
                     'extracted_sha256': hashlib.sha256((region + '\n').encode()).hexdigest(),
                     'harness_sha256': hashlib.sha256(harness.encode()).hexdigest(), 'execution': execution})
    after = {c: len(store.records(c)) for c in before}
    result = {'before': before, 'after': after, 'candidate_count': len(rows),
              'verified': 0, 'reusable': 0, 'formal_admission': 0, 'formal_installation': 0,
              'project_execution': 'not rerun; see A1 historical evidence',
              'module_execution': 'not performed; extracted dependency closures only',
              'function_execution': 'independent fixed expected cases in isolated process',
              'region_execution': 'exact analyze_slices ranges; no source implementation edits',
              'passed': sum(r['execution']['passed'] for r in rows),
              'failed': sum(r['execution']['failed'] for r in rows), 'rows': rows}
    dump(evidence / 'acceptance.json', result)
    print(json.dumps({key: value for key, value in result.items() if key != 'rows'}, ensure_ascii=False))
    return 0 if all(r['execution']['returncode'] == 0 and r['execution']['tests'] and r['idempotent'] for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
