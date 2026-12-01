"""Verify saved evidence and summarize trusted checks without reclassifying coverage."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT))
from data_factory.reverse_translate import semantic_revision


def main():
    manifest = json.loads((OUT/'manifest.json').read_text())
    for row in manifest['functions']:
        if hashlib.sha256(row['source'].encode()).hexdigest() != row['source_hash']:
            raise ValueError('manifest source mismatch')
    data = json.loads(gzip.decompress((OUT/'current.json.gz').read_bytes()))
    if data['manifest_hash'] != hashlib.sha256((OUT/'manifest.json').read_bytes()).hexdigest():
        raise ValueError('scan manifest mismatch')
    families = {'structure': lambda c: c['rule_id'] == 'SCHEMA',
                'binding': lambda c: c['rule_id'] == 'REF.BODY',
                'type': lambda c: c['rule_id'].startswith('TYPE.'),
                'contract': lambda c: c['rule_id'].startswith('CONTRACT.'),
                'independent_evidence': lambda c: c['rule_id'] == 'EVIDENCE.INDEPENDENT'}
    dimensions = {}
    for name, select in families.items():
        checks = [c for r in data['records'] for c in r['checks'] if select(c)]
        functions = Counter()
        for record in data['records']:
            statuses = [c['status'] for c in record['checks'] if select(c)]
            status = ('FAIL' if 'FAIL' in statuses else 'UNKNOWN' if 'UNKNOWN' in statuses else
                      'UNCHECKED' if 'UNCHECKED' in statuses else 'PASS') if statuses else 'NOT_RUN'
            functions[status] += 1
        dimensions[name] = {'trusted_check_statuses':dict(Counter(c['status'] for c in checks)),
                            'function_statuses':dict(functions),
                            'scope':'only existing checks in this family; not whole-function correctness'}
    (OUT/'evidence-levels.json').write_text(json.dumps(dimensions, indent=2)+'\n')
    pilots = json.loads((OUT/'pilots-current.json').read_text())
    for key, row in pilots.items():
        if row['bundle'] != row['validator_input'] or not row['same_delivered_and_validated_bundle']:
            raise ValueError('delivered/validated mismatch: '+key)
    logs = {'tests-stable.log':335, 'tests-stable-opt.log':335,
            'tests-final-targeted.log':61, 'tests-final-targeted-opt.log':61,
            'round1-scenarios-final.log':10, 'round1-scenarios-final-opt.log':10,
            'd1-acceptance.log':2, 'd1-d2-acceptance.log':6,
            'portable-oracle.log':1, 'portable-oracle-opt.log':1}
    for name, count in logs.items():
        log = (OUT/name).read_text()
        if f'Ran {count} test' not in log or '\nOK' not in log or '\nFAILED' in log:
            raise ValueError('test log not successful: '+name)
    receipt = {'base_commit':subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
               'branch':subprocess.check_output(['git','-C',str(ROOT),'branch','--show-current'],text=True).strip(),
               'python':platform.python_version(), 'final_translator_revision':semantic_revision(),
               'full_test_scope':'335 tests before final default-contract/exact-str guards; final 61-test targeted regressions cover both guards',
               'test_logs':logs, 'frozen_unchanged_files':len(json.loads((OUT/'frozen-surface.json').read_text())),
               'artifacts_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.iterdir()) if p.suffix == '.gz' or p.name in {'manifest.json','comparison.json','pilots-be3b568.json','pilots-5011b5e.json','pilots-current.json','behavior.json','spec-gaps.json','frozen-surface.json','evidence-levels.json'}}}
    (OUT/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__ == '__main__':
    main()
