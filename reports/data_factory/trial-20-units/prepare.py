"""Freeze evaluator-only source provenance and action-free trial definitions."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from data_factory.common.schema import ROOT, digest
from data_factory.reverse_translate import analyze_slices

OUT = ROOT / 'reports/data_factory/trial-20-units'
BUNDLES = ROOT.parents[1] / 'bundles'

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    rows = []
    old = sorted((ROOT / 'reports/data_factory/trial-3-units').glob('trial2-*.json'))
    old += sorted((ROOT / 'reports/data_factory/trial-7-units').glob('trial-7-t*.json'),
                  key=lambda p: int(re.search(r'-t(\d+)', p.name)[1]))
    for i, path in enumerate(old, 1):
        obj = json.loads(path.read_text())
        task = obj.get('task', {k: v for k, v in obj.items() if k != 'base_revision'})
        assert digest(task) == obj['base_revision']
        rows.append(dict(unit=f'T{i}', task=task, base_revision=obj['base_revision'],
                         historical_input=str(path.relative_to(ROOT)),
                         slicing=analyze_slices('', 'historical_input.py'),
                         source_note='Original task has no pinned source; honest full-context fallback.'))
    cosmic = (BUNDLES / 'cosmic-python-ch04/source_bundle.md').read_text()
    sources = {}
    for filename, code in re.findall(r'## File: ([^\n]+)\n\n```python\n(.*?)```', cosmic, re.S):
        sources['cosmic/' + filename] = (code, '17215904806967ee80a71ce0c6f771932382ed0f', filename)
    for project, bundle, files in [
        ('click', 'click-decorator', ['src/click/formatting.py']),
        ('requests', 'requests-api', ['src/requests/utils.py']),
        ('voluptuous', 'voluptuous-schema', ['voluptuous/util.py']),
    ]:
        repo = BUNDLES / bundle / 'repo'
        commit = {
            'click': '08b803cf32ceb2ae6a772c62d5da42757a897d44',
            'requests': '3c7baaa05ab4aa49cc819ce3a819d260de19c157',
            'voluptuous': '92c6bafbfe1dbad2ad0f95a104e2c680bc440252',
        }[project]
        for filename in files:
            # Read the pinned Git object, never execute upstream code.
            code = subprocess.check_output(['git', 'show', f'{commit}:{filename}'], cwd=repo, text=True)
            sources[project + '/' + filename] = (code, commit, filename)
    specs = [
        ('cosmic/services.py', 'is_valid_sku', 'Check whether a SKU occurs among the supplied batches.'),
        ('cosmic/model.py', 'Batch.deallocate', 'Remove an order line allocation from a batch if it is currently allocated.'),
        ('cosmic/model.py', 'Batch.can_allocate', 'Determine whether a batch can allocate an order line using SKU and available quantity.'),
        ('click/src/click/formatting.py', 'measure_table', 'Measure the display widths of columns in a two-column text table.'),
        ('click/src/click/formatting.py', 'join_options', 'Join command-line option spellings for help display and report whether slash-prefixed options occur.'),
        ('requests/src/requests/utils.py', 'guess_filename', 'Infer a usable filename from a file-like object, ignoring placeholder names.'),
        ('requests/src/requests/utils.py', 'dict_from_cookiejar', 'Convert a cookie jar into a dictionary of cookie names and values.'),
        ('requests/src/requests/utils.py', 'dotted_netmask', 'Convert an IPv4 prefix length into a dotted-decimal netmask.'),
        ('voluptuous/voluptuous/util.py', 'Lower', 'Normalize a supplied string to lowercase.'),
        ('voluptuous/voluptuous/util.py', 'Strip', 'Remove leading and trailing whitespace from a supplied string.'),
    ]
    source_dir = OUT / 'sources'
    source_dir.mkdir(exist_ok=True)
    for i, (key, target, description) in enumerate(specs, 11):
        code, commit, filename = sources[key]
        project = key.split('/')[0]
        plan = analyze_slices(code, key)
        unit = next(u for u in plan['units'] if u['name'] == target)
        snapshot = source_dir / key.replace('/', '__')
        snapshot.write_text(code)
        span = unit['range']
        ref = dict(repo=project if project != 'cosmic' else 'cosmic-python', commit=commit,
                   path=filename, sha256=hashlib.sha256(code.encode()).hexdigest(),
                   line=span['line'], end_line=span['end_line'])
        task = dict(target=target, description=description, obligations=['root'],
                    unknowns=[], permissions=[], catalog=[])
        rows.append(dict(unit=f'T{i}', task=task, base_revision=digest(task), slicing=plan,
                         metadata=dict(repo=ref['repo'], commit=commit, source_refs=[ref],
                                       task_family=f'trial20-{project}-{target}'),
                         source_snapshot=str(snapshot.relative_to(OUT)), selected_unit=unit,
                         source_note='Evaluator-only source; unsupported methods retain L0/full fallback.'))
    write(OUT / 'inputs.json', rows)
    print('Frozen 20 task definitions; no expected actions or evaluator source sent to teacher.')

if __name__ == '__main__':
    main()
