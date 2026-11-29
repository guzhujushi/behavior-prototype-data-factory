"""Experiment D: Primitive binding with an independent ground-truth oracle.

Only tasks with a reliable oracle are included (7 of the 20 frozen units).
The teacher is told to bind first (same instruction as experiment E's binding
arm); the oracle adjudicates every binding attempt independently. No preset
trajectory is used: the teacher decides every step; the oracle only judges
whether a selected Primitive is a correct component for the task.

Ground truth (correct Primitive component(s) present in the 12-item L0 catalog):
  T1  (trial-d1-order-total):  {list.int_sum, int.clamp_nonnegative}  (D1-verified
      composition; the D1 oracle's 6 test cases already prove this composition)
  T8  (trial-order-discount): {int.clamp_nonnegative}   (partial: guards negative)
  T9  (trial-list-pagination): {list.int_count}          (partial: the total count)
  T10 (trial-config-loader):   {file.read_text}          (partial: read the file)
  T14 (measure_table):         {str.length}              (partial: measure widths)
  T19 (Lower):                 {}  (correct Primitive str.lower is NOT in the
      catalog, so any binding is wrong; the correct move is to not bind)
  T20 (Strip):                 {str.strip}               (full)

A binding to a Primitive in the task's ground-truth set is oracle PASS; any
other binding is oracle FAIL. The full code implementation is still outside
the runner's action vocabulary (the reasoning_action schema has no IMPLEMENT
action), and no independent verifier is wired, so terminal PASS remains
unreachable by construction; this experiment measures binding correctness,
not code generation.

Usage:
  PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-binding-oracle/run.py \\
      --live --root <new Store> --teacher chat

Writes to trial-binding-oracle-chat. T*.json exists -> skip. Timeout kept,
no retries. Budget 70 calls (7 tasks x 10 steps), set in-memory only;
data_factory.json is not changed.
"""
import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent.parent))
from data_factory.common.schema import ROOT as BASE  # noqa: E402

from data_factory.common.client import Client  # noqa: E402
from data_factory.common.schema import canonical  # noqa: E402
from data_factory.common.storage import Store  # noqa: E402
from data_factory.reasoning_teacher import Policy  # noqa: E402
from data_factory.runner import CallableBindingOracle, M3Runner, verify_run  # noqa: E402

SRC = BASE / 'reports' / 'data_factory' / 'trial-20-units'

D_UNITS = ['T1', 'T8', 'T9', 'T10', 'T14', 'T19', 'T20']
GROUND_TRUTH = {
    'trial-d1-order-total': {'list.int_sum', 'int.clamp_nonnegative'},
    'trial-order-discount': {'int.clamp_nonnegative'},
    'trial-list-pagination': {'list.int_count'},
    'trial-config-loader': {'file.read_text'},
    'measure_table': {'str.length'},
    'Lower': set(),
    'Strip': {'str.strip'},
}
BINDING_INSTRUCTION = (' [Strategy: bind-first. Before decomposing or asking for '
                       'facts, first try to bind a catalog Primitive with REQUIRE, '
                       'using the exact Primitive ID as the query. If no catalog '
                       'Primitive implements the task, say so with REQUIRE.]')

TEACHERS = {
    'chat': ('school-deepseek-chat', 'deepseek-chat', 'dbind-'),
    'qwen': ('school-qwen', 'qwen', 'qbind-'),
}

def load_config(model):
    # Read only; credentials remain in environment/memory and are never serialized.
    for raw in (BASE / 'configs/.env').read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.removeprefix('export ').split('=', 1)
        if key.strip().startswith('UNIVERSITY_'):
            os.environ[key.strip()] = value.strip().strip('"\'')
    config = json.loads((BASE / 'configs/data_factory.json').read_text())
    assert config['max_total_calls'] == 20
    provider = dict(config['providers']['reasoning'], model=model, response_mode='json')
    assert provider['api_key_env'] == 'UNIVERSITY_API_KEY' and provider['paid'] is False
    assert os.environ.get('UNIVERSITY_API_KEY') and os.environ.get('UNIVERSITY_BASE_URL')
    config.update(network_enabled=True, max_retries=0, providers={'reasoning': provider},
                  routing={'high_level_decomposition': 'reasoning'})
    assert config['timeout_seconds'] == 360 and not config['paid_provider_enabled']
    return config



def ground_truth_check(candidate, *, query, task, context):
    """Independent ground-truth adjudication of one binding attempt."""
    target = task.get('target', '')
    truth = GROUND_TRUTH.get(target)
    if truth is None:
        return {'status': 'UNKNOWN',
                'reason': 'task %s is not in the D ground-truth set' % target}
    pid = candidate.get('id') if isinstance(candidate, dict) else candidate
    pid = pid or query
    if pid in truth:
        return {'status': 'PASS',
                'reason': 'Primitive %s is a correct component for %s' % (pid, target)}
    return {'status': 'FAIL',
            'reason': 'Primitive %s is not a correct component for %s' % (pid, target)}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical(value), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--root', required=True)
    parser.add_argument('--teacher', required=True, choices=list(TEACHERS))
    parser.add_argument('--legacy-m3', action='store_true', help='explicit historical reproduction only')
    args = parser.parse_args()
    if not args.legacy_m3:
        parser.error('legacy M3 binding-only path; use python -m data_factory.workspace_experiment, or explicitly select --legacy-m3')

    teacher_id, model, prefix = TEACHERS[args.teacher]
    out = HERE.parent / ('trial-binding-oracle-%s' % args.teacher)
    out.mkdir(parents=True, exist_ok=True)

    config = load_config(model)
    # D budget: 7 tasks x 10 steps = 70 calls max. In-memory override only.
    config['max_total_calls'] = 70

    store = Store(Path(args.root))
    policy = Policy(Client(config, store))
    oracle = CallableBindingOracle(ground_truth_check, name='ground-truth-oracle-v0.1.2')
    definitions = [d for d in json.loads((SRC / 'inputs.json').read_text(encoding='utf-8'))
                   if d['unit'] in D_UNITS]

    actions, gates, terminals = Counter(), Counter(), Counter()
    oracle_results = Counter()
    tokens, seconds, calls, steps_total = 0, 0.0, 0, 0
    for item in definitions:
        unit = item['unit']
        if (out / (unit + '.json')).exists():
            print(unit + ': skipped (exists)')
            continue
        task = dict(item['task'])
        task['description'] = task['description'] + BINDING_INSTRUCTION
        runner = M3Runner(store, task, item['base_revision'], policy,
                          slicing=item['slicing'], oracle=oracle,
                          resume=prefix + unit, max_steps=10,
                          teacher_id=teacher_id)
        started = time.monotonic()
        rec = None
        try:
            result = runner.run()
            elapsed = time.monotonic() - started
            rec = dict(unit=unit, teacher=teacher_id, context=runner.context,
                       retrieval=runner.retrieval, run=result,
                       verify=verify_run(store, result), gate=result.get('gate'),
                       status=result.get('status'), terminal=result.get('terminal'),
                       step_count=result.get('steps'), scorer=result.get('scorer'))
            write(out / (unit + '.json'), rec)
            print(unit + ': recorded')
        except Exception as exc:
            rec = dict(unit=unit, teacher=teacher_id, error=str(exc), gate='NOT_RUN')
            write(out / (unit + '.json'), rec)
            print(unit + ': error ' + str(exc))
        # Per-step actions and binding-oracle outcomes live in run['records'];
        # run['steps'] is only a count. Extract them from the records.
        for record in (result.get('records') or []):
            steps_total += 1
            try:
                act = json.loads(
                    record['reasoning_action']['completion'][0]['content'])
            except Exception:
                act = {}
            actions[act.get('action') if isinstance(act, dict) else 'NOT_RUN'] += 1
            oracle_results[record.get('evidence', {}).get('review', {}).get(
                'binding_oracle', 'UNKNOWN')] += 1
        gates[rec.get('gate')] += 1
        terminals[rec.get('terminal') or 'NOT_RUN'] += 1
        s = rec.get('scorer')
        if isinstance(s, dict):
            tokens += s.get('tokens') or 0
            seconds += s.get('seconds') or 0
        calls += 1
    write(out / 'summary.json', dict(teacher=teacher_id, units=D_UNITS,
                                     actions=dict(actions), gates=dict(gates),
                                     terminals=dict(terminals),
                                     oracle_results=dict(oracle_results),
                                     tokens=tokens, seconds=round(seconds, 1),
                                     calls=calls, steps=steps_total))
    write(out / 'budget.json', dict(calls=calls, limit=70, teacher=teacher_id))
    print('Binding-oracle trial complete; evidence archived.')


if __name__ == '__main__':
    main()
