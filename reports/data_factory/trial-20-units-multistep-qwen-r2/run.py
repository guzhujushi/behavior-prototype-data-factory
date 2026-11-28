"""Multi-step live trial, qwen retry for the 13 units that hit the school
API 429 rate limit in the first qwen multi-step run (T8-T20). Same frozen
inputs, same chain, same 360s timeout, max 10 steps per task;
never invokes dataset export.

Same frozen inputs as the single-step trials, same full chain (slicing ->
BM25 -> M3 Runner -> admission), same 360s timeout, no retries, no provider
fallback. Only the step budget differs: max_steps=10 instead of 1. The
teacher is chosen with --teacher {chat,qwen}. Each teacher writes to its
own output directory and Store. Records the full trajectory (every step's
action, gate, feedback, terminal, usage) plus the run status/terminal.

Expected structural finding (to verify, not assume): no verifier is wired
in the trial runs, so VERIFY always returns UNKNOWN and CLOSE can never
reach terminal PASS; runs should end in BUDGET or UNKNOWN, never PASS.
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

SRC = ROOT / 'reports/data_factory/trial-20-units'
TEACHERS = {
    'chat': dict(model='deepseek-chat', teacher_id='school-deepseek-chat',
                 resume='chatmulti', out='trial-20-units-multistep-chat'),
    'qwen': dict(model='qwen', teacher_id='school-qwen',
                 resume='qwenmulti', out='trial-20-units-multistep-qwen'),
}

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def load_config(model):
    # Read only; credentials remain in environment/memory and are never serialized.
    for raw in (ROOT / 'configs/.env').read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.removeprefix('export ').split('=', 1)
        if key.strip().startswith('UNIVERSITY_'):
            os.environ[key.strip()] = value.strip().strip('"\'')
    config = json.loads((ROOT / 'configs/data_factory.json').read_text())
    # Experiment C budget: 10 steps x 20 tasks = 200 calls max. This overrides
    # the repo default (20) in-memory only; data_factory.json is not changed.
    assert config['max_total_calls'] == 20
    config['max_total_calls'] = 135  # 130 + 5 interrupted T18 calls
    provider = dict(config['providers']['reasoning'], model=model, response_mode='json')
    assert provider['api_key_env'] == 'UNIVERSITY_API_KEY' and provider['paid'] is False
    assert os.environ.get('UNIVERSITY_API_KEY') and os.environ.get('UNIVERSITY_BASE_URL')
    config.update(network_enabled=True, max_retries=0, providers={'reasoning': provider},
                  routing={'high_level_decomposition': 'reasoning'})
    assert config['timeout_seconds'] == 360 and not config['paid_provider_enabled']
    return config


class ResumePolicy(Policy):
    """Recover a cached HTTP answer after evaluator-only metadata is renamed."""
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
                    and result.get('model') == self.model):
                return dict(result, replay=True)
        return super().propose(task, base_revision=base_revision, sample_id=sample_id)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--teacher', choices=['chat', 'qwen'], required=True)
    parser.add_argument('--units', default='',
                        help='comma-separated units to run, e.g. T8,T9,T10 (default: all)')
    parser.add_argument('--out', default='',
                        help='output dir name under reports/data_factory (default: spec out)')
    args = parser.parse_args()
    spec = TEACHERS[args.teacher]
    OUT = ROOT / 'reports/data_factory' / (args.out or spec['out'])
    OUT.mkdir(parents=True, exist_ok=True)
    definitions = json.loads((SRC / 'inputs.json').read_text())
    assert len(definitions) == 20
    if args.units:
        wanted = set(args.units.split(','))
        definitions = [d for d in definitions if d['unit'] in wanted]
        assert definitions, 'no matching units'
        print('retry units:', sorted(wanted))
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
    config = load_config(spec['model'])
    if any(not (OUT / (item['unit'] + '.json')).exists() for item in definitions):
        endpoint = os.environ['UNIVERSITY_BASE_URL']
        socket.getaddrinfo(urlsplit(endpoint).hostname, 443)
    store = Store(args.root)
    policy = ResumePolicy(Client(config, store))
    policy.model = spec['model']
    admission = M3Admission(store, {'version': 'm3-admission-0.1', 'reviews': {}})
    for item in definitions:
        unit = item['unit']
        path = OUT / f'{unit}.json'
        if path.exists():
            continue
        task = dict(item['task'], **item.get('metadata', {}))
        runner = M3Runner(store, task, item['base_revision'], policy, slicing=item['slicing'],
                          resume=f"{spec['resume']}-{unit}", max_steps=10,
                          teacher_id=spec['teacher_id'])
        safe(runner.workspace.state)
        row = dict(unit=unit, context=runner.context, retrieval=runner.retrieval,
                   max_steps=10)
        try:
            run = runner.run()
            assert verify_run(store, run) is not None
            steps = []
            total_tokens, total_seconds = 0, 0
            for event, record in zip(run['events'], run['records']):
                feedback = store.read(event['feedback_ref'])
                action = store.read(event['action_ref'])
                usage = record['reasoning_action']['usage']
                total_tokens += usage['tokens'] or 0
                total_seconds += usage['seconds'] or 0
                steps.append(dict(step=record['step'],
                                  action=action.get('action'),
                                  target=action.get('target'),
                                  gate=feedback.get('gate'),
                                  reason=feedback.get('reason'),
                                  terminal=event.get('terminal'),
                                  tokens=usage['tokens'],
                                  seconds=usage['seconds'],
                                  rationale=(action.get('rationale') or '')[:200],
                                  params=action.get('params')))
            checks = [{'status': s['gate']} for s in steps]
            obligations = [{'status': run['terminal']} for _ in task['obligations']]
            score = features(checks, obligations, tokens=total_tokens, calls=len(steps),
                             seconds=total_seconds, terminal=run['terminal'])
            row.update(run_status=run['status'], terminal=run['terminal'],
                       steps=steps, step_count=len(steps), scorer=score,
                       replay_verified=True, run=run,
                       admission=dict(formal_export_enabled=False, training_rows=0))
        except (ClientError, ValueError) as error:
            row.update(run_status='NOT_RUN', terminal='NOT_RUN', replay_verified=False,
                       error=str(error), observation='Teacher run unavailable; not a measured gate.',
                       admission=dict(formal_export_enabled=False, training_rows=0))
        write(path, row)
        if 'error' in row:
            print(f'{unit}: no valid run; retain failure without retry', flush=True)
        print(f'{unit}: recorded ({row.get("step_count", 0)} steps, {row.get("run_status")})', flush=True)
    with store.connect() as db:
        calls, money = db.execute('SELECT COUNT(*), COALESCE(SUM(cost),0) FROM ledger').fetchone()
    write(OUT / 'budget.json', dict(calls=calls, limit=135, reserved_money=money,
                                    teacher=spec['teacher_id'], timeout_seconds=360,
                                    max_steps=10, retries=0,
                                    response_mode='json with local schema in prompt',
                                    store_root=str(store.root), formal_export_enabled=False,
                                    training_rows=0))
    import shutil
    archive = OUT / 'evidence-store'
    archive.mkdir(exist_ok=True)
    with store.connect() as db:
        import sqlite3
        with sqlite3.connect(archive / 'index.sqlite') as backup:
            db.backup(backup)
    if (store.root / 'artifacts').exists():
        shutil.copytree(store.root / 'artifacts', archive / 'artifacts', dirs_exist_ok=True)
    print('Multi-step trial complete; evidence archived.', flush=True)

if __name__ == '__main__':
    main()
