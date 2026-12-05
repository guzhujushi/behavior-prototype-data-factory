#!/usr/bin/env python3
"""Generate a single-source Markdown table; check evidence, digests and guards."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = Path(__file__).resolve().parent
START = '<!-- p41-transitions:start -->'
END = '<!-- p41-transitions:end -->'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def render(table):
    lines = ['| 现态 | 事件 | 次态 | 效果 | 异常 | 证据/MISSING |', '|---|---|---|---|---|---|']
    for t in table['transitions']:
        evidence = '; '.join(t['evidence'])
        if t['missing']:
            evidence += ('; ' if evidence else '') + 'MISSING: ' + t['missing']
        cells = [t['from'], t['event'], t['to'], '; '.join(t['effects']), t['exception'], evidence]
        lines.append('| ' + ' | '.join(c.replace('|', '&#124;').replace('\n', ' ') for c in cells) + ' |')
    return '\n'.join(lines)

def main():
    table_path = BASE / '01-chain-state-transitions.json'
    table = json.loads(table_path.read_text())
    for t in table['transitions']:
        if set(t) != {'from', 'event', 'to', 'effects', 'exception', 'evidence', 'missing'}:
            raise ValueError('transition shape')
        if not t['evidence'] and not t['missing']:
            raise ValueError('silent missing row')
        if t['from'] not in table['states'] or t['to'] not in table['states'] or t['event'] not in table['events']:
            raise ValueError('undeclared state/event')
    md = BASE / '01-chain.md'
    before, rest = md.read_text().split(START)
    _, after = rest.split(END)
    expected = '\n' + render(table) + '\n'
    if '--write' in sys.argv:
        md.write_text(before + START + expected + END + after)
    elif rest.split(END)[0] != expected:
        raise ValueError('rendered table differs')
    proposal = json.loads((BASE / '01-chain.json').read_text())
    candidates_path = ROOT / 'reports/data_factory/semantic-kernel-v03/primitive-candidates.json'
    candidates = json.loads(candidates_path.read_text())
    certification = proposal['state_certification']
    if certification != candidates[0]['admission_volumes'][0]['state_certification']:
        raise ValueError('certifications differ')
    if certification['transition_table']['sha256'] != digest(table_path):
        raise ValueError('transition digest differs')
    for item in proposal['evidence_manifest']:
        if digest(ROOT / item['path']) != item['sha256']:
            raise ValueError('manifest mismatch: ' + item['path'])
    old = json.loads(subprocess.check_output(['git', 'show', 'de3133f:' + str(candidates_path.relative_to(ROOT))]))
    current = json.loads(candidates_path.read_text())
    del current[0]['admission_volumes'][0]['state_certification']
    if current != old:
        raise ValueError('candidate changed outside permitted field')
    original = json.loads(subprocess.check_output(['git', 'show', 'de3133f:' + str((BASE/'01-chain.json').relative_to(ROOT))]))
    for key in ('admitted', 'status', 'formal_library_modified', 'catalog', 'provider', 'pins', 'non_installable_reasons'):
        if proposal[key] != original[key]:
            raise ValueError('protected proposal field: ' + key)
    if certification['levels'] != {'E1': 'complete', 'E2': 'partial', 'E3': 'NOT_RUN'}:
        raise ValueError('unsupported level claim')
    for kind, summary in [('oracle', 'summary: positive=10 negative=5 failures=0'),
                          ('trace', 'summary: trace=10 failures=0'),
                          ('sharing', 'summary: sharing=6 failures=0')]:
        prefix = 'p41-chain-' if kind != 'sharing' else 'p41-'
        normal = (BASE / (prefix + kind + '.log')).read_text()
        optimized = (BASE / (prefix + kind + '-opt.log')).read_text()
        if normal != optimized or normal.splitlines()[-1] != summary:
            raise ValueError('evidence output differs: ' + kind)
    print(f'checked {len(table["transitions"])} transitions, rendering, manifest, matching certification, protected fields')

if __name__ == '__main__':
    main()
