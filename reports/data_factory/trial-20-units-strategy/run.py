"""Experiment E: strategy comparison, single step, one teacher.

Four arms, each a controlled change to the task description only (the system
prompt is never touched: verify_run() fails if the stored prompt differs, and
the strategy must stay a controlled input change, not a prompt change).
Everything else is fixed: same 20 frozen inputs, same chain, same 360s
timeout, same catalog limit (5), one step per unit, no retries, no fallback.

Arm instructions (appended to the task description):
  default     -- no instruction (control; reproduces the earlier single-step runs)
  query       -- ask-first: REQUIRE for missing facts before decomposing or binding
  decompose   -- decompose-first: DECOMPOSE before asking or binding
  binding     -- bind-first: REQUIRE with an exact Primitive ID before decomposing
                 or asking; if no catalog Primitive implements the task, say so
                 with REQUIRE

Usage:
  PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-strategy/run.py \\
      --live --root <new Store> --teacher chat --strategy <default|query|decompose|binding>

Reads inputs.json from trial-20-units. Writes to a per-arm OUT directory.
T*.json exists -> skip that unit (including error results). Timeout is kept and
the run continues; no retries.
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
from data_factory.common.schema import canonical, digest  # noqa: E402
from data_factory.common.storage import Store  # noqa: E402
from data_factory.reasoning_teacher import Policy  # noqa: E402
from data_factory.runner import M3Runner, verify_run  # noqa: E402

SRC = BASE / 'reports' / 'data_factory' / 'trial-20-units'

STRATEGIES = {
    'default': '',
    'query': ' [Strategy: ask-first. Before decomposing or binding, first ask for '
             'any missing facts with REQUIRE.]',
    'decompose': ' [Strategy: decompose-first. Before asking for facts or binding, '
                 'first decompose the task into subtasks with DECOMPOSE.]',
    'binding': ' [Strategy: bind-first. Before decomposing or asking for facts, '
                'first try to bind a catalog Primitive with REQUIRE, using the exact '
                'Primitive ID as the query. If no catalog Primitive implements the '
                'task, say so with REQUIRE.]',
}

TEACHERS = {
    'chat': ('school-deepseek-chat', 'deepseek-chat', 'chatstrat-'),
    'qwen': ('school-qwen', 'qwen', 'qwenstrat-'),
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



def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical(value), encoding='utf-8')


def load_inputs():
    return json.loads((SRC / 'inputs.json').read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--root', required=True)
    parser.add_argument('--teacher', required=True, choices=list(TEACHERS))
    parser.add_argument('--strategy', required=True, choices=list(STRATEGIES))
    parser.add_argument('--legacy-m3', action='store_true', help='explicit historical reproduction only')
    args = parser.parse_args()
    if not args.legacy_m3:
        parser.error('legacy single-step strategy experiment; use python -m data_factory.workspace_experiment, or explicitly select --legacy-m3')

    teacher_id, model, prefix = TEACHERS[args.teacher]
    suffix = STRATEGIES[args.strategy]
    out = HERE.parent / ('trial-20-units-strategy-%s-%s' % (args.teacher, args.strategy))
    out.mkdir(parents=True, exist_ok=True)

    config = load_config(model)

    store = Store(Path(args.root))
    policy = Policy(Client(config, store))
    definitions = load_inputs()

    actions, gates, terminals = Counter(), Counter(), Counter()
    tokens, seconds, calls = 0, 0.0, 0
    for item in definitions:
        unit = item['unit']
        if (out / (unit + '.json')).exists():
            print(unit + ': skipped (exists)')
            continue
        task = dict(item['task'])
        task['description'] = task['description'] + suffix
        runner = M3Runner(store, task, item['base_revision'], policy,
                          slicing=item['slicing'], resume=prefix + unit,
                          max_steps=1, teacher_id=teacher_id)
        started = time.monotonic()
        rec = None
        try:
            result = runner.run()
            elapsed = time.monotonic() - started
            # The run result's 'steps' is a count; the per-step actions live in
            # run['records'][i]['reasoning_action']['completion'][0]['content'].
            # Extract the first action here so the summary can count it.
            first_action = 'NOT_RUN'
            records = result.get('records') or []
            if records:
                try:
                    first_action = json.loads(
                        records[0]['reasoning_action']['completion'][0]['content']).get('action', 'NOT_RUN')
                except Exception:
                    first_action = 'NOT_RUN'
            rec = dict(unit=unit, strategy=args.strategy, teacher=teacher_id,
                       context=runner.context, retrieval=runner.retrieval,
                       run=result, verify=verify_run(store, result),
                       gate=result.get('gate'), status=result.get('status'),
                       terminal=result.get('terminal'),
                       action=first_action, scorer=result.get('scorer'))
            write(out / (unit + '.json'), rec)
            print(unit + ': recorded')
        except Exception as exc:  # keep the run going; the error is the record
            rec = dict(unit=unit, strategy=args.strategy, teacher=teacher_id,
                       error=str(exc), gate='NOT_RUN')
            write(out / (unit + '.json'), rec)
            print(unit + ': error ' + str(exc))
        actions[rec.get('action') or 'NOT_RUN'] += 1
        gates[rec.get('gate')] += 1
        terminals[rec.get('terminal') or 'NOT_RUN'] += 1
        s = rec.get('scorer')
        if isinstance(s, dict):
            tokens += s.get('tokens') or 0
            seconds += s.get('seconds') or 0
        calls += 1
    write(out / 'summary.json', dict(strategy=args.strategy, teacher=teacher_id,
                                     actions=dict(actions), gates=dict(gates),
                                     terminals=dict(terminals), tokens=tokens,
                                     seconds=round(seconds, 1), calls=calls))
    write(out / 'budget.json', dict(calls=calls, limit=20, teacher=teacher_id,
                                    strategy=args.strategy))
    print('Strategy trial complete; evidence archived.')


if __name__ == '__main__':
    main()
