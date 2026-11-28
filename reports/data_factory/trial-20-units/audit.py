"""Offline integrity/scoring/admission audit; does not call a teacher or export rows."""
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path

from data_factory.common.schema import ROOT, digest, validate, prompt, schema
from data_factory.common.storage import Store, safe
from data_factory.runner import verify_run, normalize_slice_context
from data_factory.scorer import features
from data_factory.training_admission import M3Admission
from data_factory.dataset_export import lineage_index

OUT = ROOT / 'reports/data_factory/trial-20-units'

def main():
    store = Store(OUT / 'evidence-store')
    admission = M3Admission(store, {'version': 'm3-admission-0.1', 'reviews': {}})
    inputs = json.loads((OUT / 'inputs.json').read_text())
    assert len(inputs) == 20
    rows = [json.loads((OUT / f'T{i}.json').read_text()) for i in range(1, 21)]
    cached = []
    with store.connect() as db:
        calls, money = db.execute('SELECT COUNT(*), COALESCE(SUM(cost),0) FROM ledger').fetchone()
        cached = [json.loads(item[0]) for item in db.execute('SELECT payload FROM cache')]
    assert calls == 20 and money == 0
    assert len(cached) == sum('run' in row for row in rows)
    for definition, row in zip(inputs, rows):
        assert row['unit'] == definition['unit']
        assert digest(definition['task']) == definition['base_revision']
        assert not any(key in definition['task'] for key in ['action', 'expected_action', 'reference', 'hidden_tests'])
        assert row['context'] == normalize_slice_context(definition['task'], definition['slicing'])
        if 'historical_input' in definition:
            historical = json.loads((ROOT / definition['historical_input']).read_text())
            original = historical.get('task', {k:v for k,v in historical.items() if k != 'base_revision'})
            assert original == definition['task'] and historical['base_revision'] == definition['base_revision']
        if 'source_snapshot' in definition:
            source = (OUT / definition['source_snapshot']).read_bytes()
            assert hashlib.sha256(source).hexdigest() == definition['metadata']['source_refs'][0]['sha256']
        if 'run' not in row:
            assert row['gate'] == 'UNKNOWN' and row['schema'] == 'NOT_RUN'
            assert row['replay_verified'] is False and row['error']
            attempts = [r for r in store.records('raw') if 'attempt' in r
                        and r['request']['visible']['target'] == definition['task']['target']]
            assert len(attempts) == 1
            assert attempts[0]['request']['model'] == 'deepseek-reasoner'
            assert attempts[0]['request']['provider'] == 'reasoning'
            assert attempts[0]['request']['visible']['base_revision'] == definition['base_revision']
            continue
        run = row['run']
        assert verify_run(store, run) is not None
        assert run['max_steps'] == run['steps'] == 1 and run['mode'] == 'real'
        assert run['training_eligible'] is False and run['review_required'] is True
        assert run['input']['base_revision'] == definition['base_revision']
        for key in definition['task']:
            if key != 'catalog':
                assert run['input']['task'][key] == definition['task'][key]
        validate('reasoning_action', row['action'])
        event = run['events'][0]
        assert row['feedback'] == store.read(event['feedback_ref'])
        assert row['action'] == store.read(event['action_ref'])
        record = run['records'][0]['reasoning_action']
        usage = record['usage']
        expected_score = features([{'status': row['gate']}],
                                 [{'status': run['terminal']} for _ in definition['task']['obligations']],
                                 tokens=usage['tokens'], calls=usage['calls'], seconds=usage['seconds'],
                                 terminal=run['terminal'])
        assert row['scorer'] == expected_score
        public = [r for r in cached if r['request_hash'] == run['records'][0]['evidence']['replay']['teacher_request_hash']]
        assert len(public) == 1 and public[0]['data'] == row['action']
        assert public[0]['model'] == 'deepseek-reasoner'
        assert public[0]['provider'] == 'reasoning' and public[0]['transport'] == 'http'
        assert public[0]['visible_ref'] == event['slice_ref']
        assert admission.evidence(record) is None
        assert row['admission']['training_rows'] == 0
        if 'source_snapshot' in definition:
            source = (OUT / definition['source_snapshot']).read_bytes()
            assert hashlib.sha256(source).hexdigest() == definition['metadata']['source_refs'][0]['sha256']
            assert admission.excluded(record)
        else:
            historical = json.loads((ROOT / definition['historical_input']).read_text())
            original = historical.get('task', {k:v for k,v in historical.items() if k != 'base_revision'})
            assert original == definition['task'] and historical['base_revision'] == definition['base_revision']
    records = [row['run']['records'][0]['reasoning_action'] for row in rows if 'run' in row]
    index = lineage_index(records)
    mapping = {key: value['group'] for key, value in index['records'].items()}
    incomplete, blocked = admission.scope(records, mapping)
    scope = dict(incomplete_groups=sorted(incomplete), excluded_groups=sorted(blocked),
                 pending_review_records=[r['record_id'] for r in records if admission.quality(r) is None],
                 policy='empty trusted training approval; unit reviews are audit only',
                 formal_export_enabled=False, training_rows=0)
    safe(index)
    safe(scope)
    (OUT/'lineage-index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n')
    (OUT/'admission-scope.json').write_text(json.dumps(scope,ensure_ascii=False,indent=2)+'\n')
    reviews = json.loads((OUT / 'reviews.json').read_text())
    assert set(reviews) == {r['unit'] for r in rows}
    for row in rows:
        review = reviews[row['unit']]
        assert review['decision'] in ['approved','rejected'] and review['reason']
        if row['gate'] != 'PASS' or row.get('action', {}).get('action') == 'CLOSE':
            assert review['decision'] == 'rejected'
    summary = dict(
        baseline='382b981', branch='codex/trial-20-units',
        input_manifest_sha256=digest(inputs),
        prompt_sha256=digest(prompt('reasoning_action')),
        schema_sha256=digest(schema('reasoning_action')),
        gates=dict(Counter(r['gate'] for r in rows)),
        repeat_gates=dict(Counter(r['gate'] for r in rows[:10])),
        new_gates=dict(Counter(r['gate'] for r in rows[10:])),
        review=dict(Counter(reviews[r['unit']]['decision'] for r in rows)),
        repeat_review=dict(Counter(reviews[r['unit']]['decision'] for r in rows[:10])),
        new_review=dict(Counter(reviews[r['unit']]['decision'] for r in rows[10:])),
        close_count=sum(r.get('action',{}).get('action')=='CLOSE' for r in rows),
        actions=dict(Counter(r.get('action',{}).get('action','NOT_RUN') for r in rows)),
        terminal=dict(Counter(r.get('run',{}).get('terminal','NOT_RUN') for r in rows)),
        runner_status=dict(Counter(r.get('run',{}).get('status','NOT_RUN') for r in rows)),
        context=dict(Counter(r['context']['used'] for r in rows)),
        schema_pass=sum(r['schema']=='PASS' for r in rows),
        replay_verified=sum(r['replay_verified'] for r in rows),
        unavailable=sum('run' not in r for r in rows),
        measured_gates=dict(Counter(r['gate'] for r in rows if 'run' in r)), actual_http_attempts=calls, reserved_money=money,
        tokens=sum(r.get('scorer',{}).get('tokens',0) for r in rows),
        request_seconds=sum(r.get('scorer',{}).get('seconds',0) for r in rows),
        lineage_groups=len(index['groups']), lineage_index_sha256=index['sha256'],
        admission_incomplete_groups=len(incomplete), admission_excluded_groups=len(blocked),
        admission_evidence_count=0, formal_export_enabled=False, training_rows=0,
        comparison=dict(first_round_gates={'PASS':7,'FAIL':0,'UNKNOWN':3},
                        first_round_review={'approved':7,'rejected':3}, first_round_close_count=3,
                        prior_close_units={r['unit']:r.get('action',{}).get('action','NOT_RUN')
                                           for r in rows if r['unit'] in {'T5','T6','T9'}},
                        prior_close_units_observed=sum('run' in r for r in rows
                                                       if r['unit'] in {'T5','T6','T9'})),
        verification='20 frozen definitions and school HTTP attempts verified; all available actions, schemas, scorer outputs, event chains and admission refusals verified offline; unavailable responses kept NOT_RUN')
    safe(summary)
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
