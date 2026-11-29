"""Prepared offline cold-start generator. Never invoked during development.

Output is quarantined candidate material, not training-ready data. No exporter,
model training or teacher API is invoked. Execution of business cases is absent.
"""
import argparse
from pathlib import Path
from .common.schema import ROOT, canonical, digest, parse
from .common.storage import Store
from .protocol_suite import load_catalog, build_jobs, translated_body, contract_for
from .protocol_assembly import assemble
from .adapters.execution_v012 import PureExecution
from .adapters.validator import ValidatorAdapter

KINDS = ('python_bir', 'primitive_composition', 'state_action', 'error_repair')


def sample(kind, payload, **metadata):
    return dict(kind=kind, payload=payload, semantic='NOT_RUN', training_eligible=False,
                formal_export_enabled=False, review='pending', **metadata)


def _candidates(catalog, store, kinds, *, repair_manifest=None, job_id=None, event_sample=None):
    if set(kinds) - set(KINDS):
        raise ValueError('unknown cold-start sample kind')
    jobs, _ = build_jobs(catalog)
    for job in jobs:
        if job_id is not None and job['id'] != job_id:
            continue
        target = job['task']['target']
        contract = job['trusted_contracts'][target]
        if 'python_bir' in kinds and job['fixture'].get('python_file'):
            source = (ROOT / job['fixture']['python_file']).read_text()
            body, translation = translated_body(source, contract, store)
            bundle = assemble(contract, catalog['interfaces'][job['fixture']['interface']]['function'], body)
            validation = ValidatorAdapter(store, exact_fixture_domain=True).check(bundle)
            yield sample('python_bir', dict(source=source, bundle=bundle, translation=translation, validation=validation),
                         origin='operator-python', task=job['id'], contract_sha256=digest(contract))
        if 'primitive_composition' in kinds:
            plans = parse((ROOT / 'examples/protocol-v012/primitive-plans.json').read_text())
            plan = plans.get(job['fixture']['interface'])
            if plan is not None:
                executor = PureExecution(store, job['trusted_contracts'], job['oracle_cases'], allow_execution=False)
                bindings = {step['primitive']: executor.bind(target, step['primitive']) for step in plan['steps']}
                for binding in bindings.values():
                    if binding['status'] == 'PASS':
                        binding['status'] = 'Bound'
                prepared = executor.prepare(target, plan, {target: {'bindings': bindings}})
                yield sample('primitive_composition', dict(plan=plan, preparation=prepared),
                             origin='operator-composition', task=job['id'], contract_sha256=digest(contract))
    if 'state_action' in kinds:
        for event in store.records('raw'):
            if event_sample is not None and event.get('sample_id') != event_sample:
                continue
            if not {'proposal', 'runtime_event_ref', 'sample_id'} <= event.keys():
                continue
            proposal = event['proposal']
            if 'proposal_ref' not in proposal:
                continue
            yield sample('state_action', dict(context_ref=proposal['context_ref'],
                         proposal_ref=proposal['proposal_ref'], feedback=event.get('feedback'),
                         runtime_event_ref=event['runtime_event_ref']),
                         origin='recorded-' + proposal['mode'], sample_id=event['sample_id'])
    if 'error_repair' in kinds:
        manifest = repair_manifest or parse((ROOT / 'examples/protocol-v012/repair-cases.json').read_text())
        for case in manifest['repairs']:
            contract = contract_for(catalog, case['interface'], body_supported=True)
            function = catalog['interfaces'][case['interface']]['function']
            before = assemble(contract, function, case['bad_body'])
            after = assemble(contract, function, parse((ROOT / case['repaired_body_file']).read_text()))
            validator = ValidatorAdapter(store, exact_fixture_domain=True)
            before_result, after_result = validator.check(before), validator.check(after)
            if (before_result['gates']['enter_behavior'] != 'FAIL' or after_result['gates']['enter_behavior'] != 'PASS'
                    or not any(row['status'] == 'FAIL' and row['rule_id'] == case.get('expected_bad_rule', 'REF.SCOPE')
                               for row in before_result['diagnostics'])):
                raise ValueError('repair fixture lacks a validated structural improvement: ' + canonical(dict(
                    interface=case['interface'], before=before_result, after=after_result)))
            yield sample('error_repair', dict(before=before, after=after, before_validation=before_result,
                         after_validation=after_result), origin='operator-repair', scope=case['scope'])


def candidates(catalog, store, kinds, *, repair_manifest=None, completed=()):
    """Isolate each unit; failed units are explicit quarantined rows, never positives."""
    if set(kinds) - set(KINDS):
        raise ValueError('unknown cold-start sample kind')
    jobs, _ = build_jobs(catalog)
    manifest = repair_manifest if repair_manifest is not None else parse(
        (ROOT / 'examples/protocol-v012/repair-cases.json').read_text())
    units = [(kind + ':' + job['id'], kind, job['id'], None)
             for job in jobs for kind in ('python_bir', 'primitive_composition') if kind in kinds]
    if 'state_action' in kinds:
        units.extend(('state_action:' + event['sample_id'], 'state_action', event['sample_id'], None)
                     for event in store.records('raw') if {'proposal', 'runtime_event_ref', 'sample_id'} <= event.keys())
    if 'error_repair' in kinds:
        units.extend(('error_repair:' + str(index), 'error_repair', None, {'repairs': [case]})
                     for index, case in enumerate(manifest['repairs']))
    for unit, kind, job_id, repair in units:
        if unit in completed:
            continue
        try:
            rows = list(_candidates(catalog, store, [kind], repair_manifest=repair,
                job_id=job_id if kind != 'state_action' else None,
                event_sample=job_id if kind == 'state_action' else None))
            if not rows:
                yield sample(kind, {}, unit=unit, status='SKIPPED', reason='no configured material')
            for index, row in enumerate(rows):
                yield dict(row, unit=unit, row_index=index, status='GENERATED')
        except (ValueError, KeyError, IndexError, TypeError, OSError, RuntimeError) as error:
            from .common.feedback import failure
            yield sample(kind, {}, unit=unit, status='FAILED',
                         failure=failure(error, 'coldstart.' + kind, 'CONFIGURATION_BLOCKED'))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Prepare quarantined protocol candidates; no training/API')
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--resume', action='store_true', help='resume the same frozen input manifest')
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/protocol_direction_v012.json')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--kinds', nargs='+', choices=KINDS, default=list(KINDS))
    args = parser.parse_args(argv)
    if not args.generate:
        print(canonical(dict(status='prepared-not-run', kinds=args.kinds, generated_rows=0)))
        return 0
    config = parse(args.config.read_text())
    if (config.get('coldstart_generation_enabled') is not True or not args.root or not args.output
            or config.get('network_enabled') is not False or config.get('formal_export_enabled') is not False):
        parser.error('generation requires explicit offline config/root/output; formal export must remain disabled')
    if args.output.exists() and not args.resume:
        parser.error('refuse to overwrite existing material; use --resume for identical inputs')
    catalog = load_catalog()
    store = Store(args.root)
    identity = digest(dict(catalog=catalog, config=config, kinds=args.kinds,
        generator={name: (ROOT / name).read_text() for name in (
            'data_factory/protocol_coldstart.py', 'data_factory/protocol_suite.py',
            'data_factory/protocol_assembly.py', 'data_factory/adapters/validator.py',
            'data_factory/adapters/execution_v012.py', 'behavior_proto/shape.py', 'behavior_proto/validator.py')},
        fixtures={str(p.relative_to(ROOT)): p.read_text() for p in
                  sorted((ROOT / 'examples/protocol-v012').rglob('*')) if p.is_file()},
        recorded=store.records('raw') if 'state_action' in args.kinds else None))
    previous = []
    if args.output.exists():
        text = args.output.read_text()
        if text and not text.endswith('\n'):
            parser.error('incomplete final checkpoint line; preserve this output and use a new output for recovery')
        previous = [parse(line) for line in text.splitlines() if line]
        if any(row.get('generation_id') != identity for row in previous):
            parser.error('resume inputs changed; select a new output')
    # Every unit is one durable checkpoint, including failures and unsupported units.
    completed = {row['unit'] for row in previous if row.get('unit_complete')}
    rows = candidates(catalog, store, args.kinds, completed=completed)
    counts = {status: sum(row['status'] == status for row in previous)
              for status in ('GENERATED', 'FAILED', 'SKIPPED')}
    import os
    with args.output.open('a' if args.resume else 'x') as handle:
        for row in rows:
            row = dict(row, generation_id=identity, unit_complete=True)
            handle.write(canonical(row) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
            counts[row['status']] += 1
    report = dict(generation_id=identity, counts=counts, generated_rows=counts['GENERATED'],
                  failed_rows=counts['FAILED'], checkpoint=str(args.output),
                  semantic='NOT_RUN', review='pending', training_eligible=False)
    print(canonical(report))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
