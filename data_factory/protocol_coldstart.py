"""Prepared offline cold-start generator. Never invoked during development.

Output is quarantined candidate material, not training-ready data. No exporter,
model training or teacher API is invoked. Execution of business cases is absent.
"""
import argparse
from pathlib import Path
from .common.schema import ROOT, canonical, digest, parse, validate
from .common.storage import Store
from .protocol_suite import load_catalog, build_jobs, translated_body, contract_for
from .protocol_assembly import assemble, public_protocol
from .adapters.execution_v012 import PureExecution
from .adapters.validator import ValidatorAdapter
from .workspace_v012 import Workspace

KINDS = ('python_bir', 'primitive_composition', 'state_action', 'error_repair')


def sample(kind, payload, **metadata):
    return dict(kind=kind, payload=payload, semantic='NOT_RUN', training_eligible=False,
                formal_export_enabled=False, review='pending', **metadata)


def candidates(catalog, store, kinds, *, repair_manifest=None):
    if set(kinds) - set(KINDS):
        raise ValueError('unknown cold-start sample kind')
    jobs, _ = build_jobs(catalog)
    for job in jobs:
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
            if before_result['gates']['enter_behavior'] == 'PASS' or after_result['gates']['enter_behavior'] != 'PASS':
                raise ValueError('repair fixture lacks a validated structural improvement')
            yield sample('error_repair', dict(before=before, after=after, before_validation=before_result,
                         after_validation=after_result), origin='operator-repair', scope=case['scope'])


def main(argv=None):
    parser = argparse.ArgumentParser(description='Prepare quarantined protocol candidates; no training/API')
    parser.add_argument('--generate', action='store_true')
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
    if args.output.exists():
        parser.error('refuse to overwrite existing material')
    store = Store(args.root)
    rows = candidates(load_catalog(), store, args.kinds)
    with args.output.open('x') as handle:
        for row in rows:
            handle.write(canonical(row) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
