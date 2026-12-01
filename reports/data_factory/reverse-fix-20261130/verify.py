"""Reproduce AST-only pilot and yield evidence without overwriting the baseline.

Run with .venv-df/bin/python reports/data_factory/reverse-fix-20261130/verify.py
Requires the approved /tmp/mi-pilot and /tmp/boltons-pilot checkouts and original
reverse-pilot inputs/scan script. No credentials or run-df.sh are needed.
"""
import ast
from collections import Counter
from contextlib import redirect_stdout
import json
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
BASE = ROOT / 'reports/data_factory/reverse-pilot'
sys.path.insert(0, str(ROOT))
from data_factory.common.storage import Store  # noqa: E402


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for path in ('/tmp/mi-pilot/more_itertools', '/tmp/boltons-pilot/boltons'):
        if not Path(path).is_dir():
            raise SystemExit('missing approved source checkout: ' + path)
    results = {}
    code_hash = hashlib.sha256(b''.join((ROOT / name).read_bytes() for name in ('behavior_proto/reverse_ast.py', 'data_factory/reverse_translate.py'))).hexdigest()[:12]
    pilot_store = OUT / ('pilot-cli-store-' + code_hash)
    store = Store(pilot_store)
    for name in ('flatten', 'chunked', 'first', 'flatten-with-imports'):
        args = [sys.executable, '-m', 'data_factory.reverse_translate', '--input', str(BASE / 'inputs' / (name + '.py')),
                '--root', str(pilot_store), '--context', 'slice', '--resume', 'fix-' + name]
        completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=True)
        record = json.loads(completed.stdout)
        output = record["output"]
        results[name] = {'argv': args[1:], 'output': output, 'bundle': store.read(output['bundle_ref'])}
    (OUT / 'pilot-results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')

    scan = runpy.run_path(str(BASE / 'yield_scan.py'), run_name='reverse_fix_scan')
    function = scan['main']
    function.__globals__['RESULTS_PATH'] = OUT / 'yield_results.json'
    function.__globals__['YIELD_STORE_DIR'] = OUT / 'yield-store'
    with (OUT / 'yield-scan.txt').open('w') as log, redirect_stdout(log):
        function()
    before = json.loads((BASE / 'yield_results.json').read_text())
    after = json.loads((OUT / 'yield_results.json').read_text())
    identity = lambda record: (record['library'], record['file'], record['name'])
    old = {identity(record): record for record in before['records']}
    if len(old) != 361 or set(old) != {identity(record) for record in after['records']}:
        raise SystemExit('source population differs from 361-function baseline')
    cohort = [r for r in after['records'] if old[identity(r)]['category'] == 'unmodelable call']
    call_hits = lambda records: sum('callable' in h['reason'] for r in records for h in r.get('bir_unsupported_hits', []))
    calls = Counter()
    for _, root in scan['LIBS']:
        for path in root.rglob('*.py'):
            if 'test' in str(path.relative_to(root)).lower():
                continue
            for node in ast.parse(path.read_text()).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    calls.update(ast.unparse(item.func) for item in ast.walk(node) if isinstance(item, ast.Call))
    comparison = {
        'meaning': 'raw scanner fully_lowerable means no unsupported marker; reverse-ast-1 also contains analysis-only UNKNOWN operations, not executable/validated kernel support',
        'before': before['summary'], 'after': after['summary'],
        'original_call_rejection_cohort': {'size': len(cohort), 'remaining_call_rejections': sum(r['category'] == 'unmodelable call' for r in cohort), 'now_without_unsupported': sum(r['verdict'] == 'fully_lowerable' for r in cohort)},
        'original_sliced_cohort_call_hits': {'before': call_hits([r for r in before['records'] if r['sliced']]), 'after': call_hits([r for r in after['records'] if old[identity(r)]['sliced']])},
        'source_call_frequency': calls.most_common(65),
        'pilot_rows_by_library': [r for r in after['records'] if r['name'] in {'flatten', 'chunked', 'first'}],
    }
    (OUT / 'comparison.json').write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: comparison[key] for key in ('original_call_rejection_cohort', 'original_sliced_cohort_call_hits')}, indent=2))
    print(json.dumps(after['summary'], indent=2))


if __name__ == '__main__':
    main()
