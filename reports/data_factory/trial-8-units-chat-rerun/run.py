"""Bounded school-only one-step live rerun of the 8 timed-out units with
deepseek-chat; never invokes dataset export.

Re-runs exactly the 8 units that timed out at 360s in the 20-unit trial
(T4, T5, T6, T7, T9, T17, T18, T19) through the same full chain
(slicing -> BM25 -> M3 Runner -> admission), changing only the teacher
model from deepseek-reasoner to deepseek-chat. Same frozen inputs, same
360s timeout, same one step per unit, no retries, no provider fallback.
Output goes to a new directory and a new Store; the original 20-unit
results are never overwritten.
"""
import argparse
import json
import os
import socket
from urllib.parse import urlsplit
from pathlib import Path

from data_factory.common.client import Client, ClientError
from data_factory.common.schema import ROOT, digest
from data_factory.common.storage import Store, safe
from data_factory.reasoning_teacher import Policy
from data_factory.runner import M3Runner, verify_run
from data_factory.scorer import features
from data_factory.training_admission import M3Admission

OUT = ROOT / 'reports/data_factory/trial-8-units-chat-rerun'
SRC = ROOT / 'reports/data_factory/trial-20-units'
UNITS = ['T4', 'T5', 'T6', 'T7', 'T9', 'T17', 'T18', 'T19']

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def load_config():
    # Read only; credentials remain in environment/memory and are never serialized.
    for raw in (ROOT / 'configs/.env').read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.removeprefix('export ').split('=', 1)
        if key.strip().startswith('UNIVERSITY_'):
            os.environ[key.strip()] = value.strip().strip('"\'')
    config = json.loads((ROOT / 'configs/data_factory.json').read_text())
    assert config['max_total_calls'] == 20
    provider = dict(config['providers']['reasoning'], model='deepseek-chat', response_mode='json')
    assert provider['api_key_env'] == 'UNIVERSITY_API_KEY' and provider['paid'] is False
    assert os.environ.get('UNIVERSITY_API_KEY') and os.environ.get('UNIVERSITY_BASE_URL')
    config.update(network_enabled=True, max_retries=0, providers={'reasoning': provider},
                  routing={'high_level_decomposition': 'reasoning'})
    assert config['timeout_seconds'] == 360 and not config['paid_provider_enabled']
    return config


class ResumePolicy(Policy):
    """Recover a cached HTTP answer after evaluator-only metadata is renamed.

    Visible input and unit identity must match exactly. The original response
    sample ID remains in evidence; no teacher answer is resampled.
    """
    def propose(self, task, *, base_revision, sample_id):
        visible = dict(task, base_revision=base_revision)
        prefix = sample_id.split(':')[0] + ':'
        with self.client.store.connect() as db:
            cached = [json.loads(row[0]) for row in db.execute('SELECT payload FROM cache')]
        for result in cached:
            if (result.get('sample_id', '').startswith(prefix)
                    and result.get('visible_ref') == digest(visible)
                    and result.get('transport') == 'http'
                    and result.get('provider') == 'reasoning'
                    and result.get('model') == 'deepseek-chat'):
                return dict(result, replay=True)
        return super().propose(task, base_revision=base_revision, sample_id=sample_id)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--live', action='store_true', required=True)
    args = parser.parse_args()
    definitions = [item for item in json.loads((SRC / 'inputs.json').read_text())
                   if item['unit'] in UNITS]
    assert [item['unit'] for item in definitions] == UNITS
    existing = [(OUT / (item['unit'] + '.json')).exists() for item in definitions]
    if all(existing):
        print('All unit results already captured; use audit for offline verification.')
        return
    if any(existing):
        if not (args.root / 'index.sqlite').exists():
            parser.error('partial results require their original Store, not an empty root')
        budget_path = OUT / 'budget.json'
        if budget_path.exists() and json.loads(budget_path.read_text())['store_root'] != str(args.root.resolve()):
            parser.error('partial results belong to a different Store')
    config = load_config()
    if any(not (OUT / (item['unit'] + '.json')).exists() for item in definitions):
        endpoint = os.environ['UNIVERSITY_BASE_URL']
        # Fail before reserving any calls when DNS is unavailable.
        socket.getaddrinfo(urlsplit(endpoint).hostname, 443)
    store = Store(args.root)
    policy = ResumePolicy(Client(config, store))
    admission = M3Admission(store, {'version': 'm3-admission-0.1', 'reviews': {}})
    for item in definitions:
        unit = item['unit']
        path = OUT / f'{unit}.json'
        if path.exists():
            continue  # Includes failed attempts: no budget-consuming implicit retry.
        task = dict(item['task'], **item.get('metadata', {}))
        runner = M3Runner(store, task, item['base_revision'], policy, slicing=item['slicing'],
                          resume=f'chatrerun-{unit}', max_steps=1, teacher_id='school-deepseek-chat')
        safe(runner.workspace.state)
        row = dict(unit=unit, context=runner.context, retrieval=runner.retrieval)
        try:
            run = runner.run()
            assert verify_run(store, run) is not None
            event = run['events'][0]
            feedback = store.read(event['feedback_ref'])
            record = run['records'][0]['reasoning_action']
            action = store.read(event['action_ref'])
            usage = record['usage']
            # Root semantics remain unresolved for every one-step proposal.
            checks = [{'status': feedback['gate']}]
            obligations = [{'status': run['terminal']} for _ in task['obligations']]
            score = features(checks, obligations, tokens=usage['tokens'], calls=usage['calls'],
                             seconds=usage['seconds'], terminal=run['terminal'])
            row.update(gate=feedback['gate'], feedback=feedback, action=action,
                       schema='PASS', replay_verified=True, run=run, scorer=score,
                       admission=dict(excluded=admission.excluded(record),
                                      quality=admission.quality(record),
                                      evidence=admission.evidence(record),
                                      formal_export_enabled=False, training_rows=0))
        except (ClientError, ValueError) as error:
            # Client errors are already sanitized; do not log transport bodies or credentials.
            row.update(gate='UNKNOWN', schema='NOT_RUN', replay_verified=False,
                       error=str(error), observation='Teacher action unavailable; not a measured action gate.',
                       admission=dict(formal_export_enabled=False, training_rows=0))
        write(path, row)
        if 'error' in row:
            print(f'{unit}: no valid action; retain failure without retry', flush=True)
        print(f'{unit}: recorded', flush=True)
    with store.connect() as db:
        calls, money = db.execute('SELECT COUNT(*), COALESCE(SUM(cost),0) FROM ledger').fetchone()
    write(OUT / 'budget.json', dict(calls=calls, limit=20, reserved_money=money,
                                    teacher='school deepseek-chat', timeout_seconds=360,
                                    retries=0, response_mode='json with local schema in prompt',
                                    store_root=str(store.root), formal_export_enabled=False, training_rows=0))
    # Portable Store backup without credentials or endpoint lock files.
    import shutil
    archive = OUT / 'evidence-store'
    archive.mkdir(exist_ok=True)
    with store.connect() as db:
        import sqlite3
        with sqlite3.connect(archive / 'index.sqlite') as backup:
            db.backup(backup)
    if (store.root / 'artifacts').exists():
        shutil.copytree(store.root / 'artifacts', archive / 'artifacts', dirs_exist_ok=True)
    print('Rerun complete; evidence archived.', flush=True)

if __name__ == '__main__':
    main()
