"""Configuration and four-arm harness outside frozen Runtime implementation."""
import argparse
import copy
from pathlib import Path
from .common.schema import ROOT, canonical, digest, parse
from .common.storage import Store
from .protocol_assembly import AssemblyPolicy, assemble, capture_feedback, trusted_interface
from .adapters.execution_v012 import PureExecution
from .runner_v012 import SearchRunner, ScriptedPolicy
from .reverse_translate import reverse

ARMS = ('manual_bir', 'python_to_bir', 'teacher_without_example', 'teacher_with_example')


def load_catalog(path=None):
    return parse((Path(path) if path else ROOT / 'configs/protocol_tasks_v012.json').read_text())


def contract_for(catalog, key, *, body_supported=None, subtasks=()):
    spec = catalog['interfaces'][key]
    result = dict(inputs=[p['type'] for p in spec['params']], output=spec['returns'], exact_domain=True,
                  allowed_primitives=spec.get('allowed_primitives', []), satisfied_requires=['exact_input_domain'],
                  binding_contracts={identifier: dict(catalog['binding_interfaces'][identifier],
                      satisfied_requires=['exact_input_domain']) for identifier in spec.get('allowed_primitives', [])},
                  interface_summary=spec['summary'], description=spec['summary'],
                  body_supported=spec.get('bir_body_supported', False) if body_supported is None else body_supported,
                  subtasks=list(subtasks))
    # Do not invent a float BCS type in the frozen core profile.
    from behavior_proto.profile import valid_type
    if all(valid_type(p['type']) for p in spec['params'] + spec.get('locals', [])) and valid_type(spec['returns']):
        bcs = trusted_interface(spec)
        function = next(iter(bcs['functions'].values()))
        result.update(bir_context=bcs, bir_bcs_sha256=digest(bcs), bir_function_sha256=digest(function))
    return result


def build_jobs(catalog):
    source = parse((ROOT / catalog['source_manifest']).read_text())
    definitions = {row['unit']: row for row in source}
    if len(definitions) != len(source) or {e['source_unit'] for e in catalog['tasks']} != set(definitions):
        raise ValueError('configuration must classify every frozen unit exactly once')
    if len(catalog['tasks']) != len(definitions):
        raise ValueError('duplicate configured unit')
    jobs, blocked = [], []
    for entry in catalog['tasks']:
        frozen = definitions[entry['source_unit']]
        if entry.get('blocked'):
            blocked.append(dict(unit=entry['source_unit'], target=frozen['task']['target'], reason=entry['blocked']))
            continue
        key, target = entry['interface'], frozen['task']['target']
        subkeys = entry.get('subtasks', [])
        contracts = {target: contract_for(catalog, key, body_supported='bir' in entry['routes'], subtasks=subkeys)}
        cases = {target: copy.deepcopy(catalog['oracles'][entry['oracle']])}
        for subkey in subkeys:
            contracts[subkey] = contract_for(catalog, subkey)
            cases[subkey] = copy.deepcopy(catalog['oracles'][subkey])
        task = copy.deepcopy(frozen['task'])
        # Public profile is explicit, not inferred from the hidden Oracle.
        task['description'] += '\nOperator execution profile: ' + catalog['interfaces'][key]['summary']
        jobs.append(dict(id=entry['source_unit'], task=task, base_revision=frozen['base_revision'],
            trusted_contracts=contracts, oracle_cases=cases, fixture=copy.deepcopy(entry),
            profile='operator-authored-pure-fixture', tested=False))
    return jobs, blocked


def translated_body(source, contract, store):
    """Reuse reverse(); copy only BIR, never its inferred BCS or evidence."""
    result = reverse(source, store, context='slice', trusted_fixture=True)
    translated = store.read(result['bundle_ref'])
    bcs = contract['bir_context']
    fid, approved = next(iter(bcs['functions'].items()))
    actual = translated['bcs']['functions'].get(fid)
    if actual is None or len(translated['bir']) != 1:
        raise ValueError('Python must contain exactly the approved function')
    if (actual['params'] != approved['params'] or actual['returns'] != approved['returns'] or
            set(actual['symbols']) != set(approved['symbols']) or actual['kind'] != approved['kind']):
        raise ValueError('Python interface/symbol declarations differ')
    for param in approved['params']:
        if actual['symbols'][param] != approved['symbols'][param]:
            raise ValueError('Python parameter type/name differs')
    return translated['bir'][fid], result


def matrix(catalog):
    jobs, blocked = build_jobs(catalog)
    return dict(status='prepared-not-run', all_tasks=len(jobs) + len(blocked),
                executable_profile_tasks=len(jobs), blocked=blocked,
                arms=[dict(job=job['id'], arm=arm, contract=digest(job['trusted_contracts']),
                           oracle=digest(job['oracle_cases']), base_revision=job['base_revision'])
                      for job in jobs if 'bir' in job['fixture']['routes'] for arm in ARMS],
                excluded_from_bir=[dict(job=job['id'], reason=job['fixture']['bir_blocked'])
                                   for job in jobs if 'bir' not in job['fixture']['routes']])


def run_arm(store, job, arm, config, *, producer=None, allow_execution=False, run_id='protocol'):
    if arm not in ARMS or 'bir' not in job['fixture']['routes']:
        raise ValueError('arm/task is not in BIR matrix')
    if allow_execution and config.get('execution_enabled') is not True:
        raise ValueError('execution requires operator config plus explicit opt-in')
    target = job['task']['target']
    contracts = job['trusted_contracts']
    contract = contracts[target]
    function = next(iter(contract['bir_context']['functions'].values()))['name']
    preparation = None
    if arm in ('manual_bir', 'python_to_bir'):
        if arm == 'manual_bir':
            body = parse((ROOT / job['fixture']['body_file']).read_text())
        else:
            body, preparation = translated_body((ROOT / job['fixture']['python_file']).read_text(), contract, store)
        bundle = assemble(contract, function, body)
        producer = ScriptedPolicy([dict(action='IMPLEMENT', params={'plan': {
            'kind': 'bir', 'function': function, 'bundle': bundle}}),
            dict(action='VERIFY'), dict(action='CLOSE')])
    elif producer is None:
        return dict(job=job['id'], arm=arm, status='NOT_RUN', reason='teacher producer not supplied',
                    configuration_blocked=False, protocol_errors=0, business_errors=0, executed=False)
    policy = AssemblyPolicy(store, producer, contracts, examples=arm == 'teacher_with_example',
                            exact_fixture_domain=config.get('trusted_fixture_domain') is True)
    executor = PureExecution(store, contracts, job['oracle_cases'], allow_execution=allow_execution,
                             exact_fixture_domain=config.get('trusted_fixture_domain') is True)
    runner = SearchRunner(store, job['task'], job['base_revision'], policy, executor=executor,
                          config=config['search'], run_id=run_id + ':' + job['id'] + ':' + arm)
    try:
        result = runner.run()
    finally:
        # Save full events/Validator feedback even when a later harness step fails.
        capture_feedback(store, runner.data['records'])
    events = [store.get('raw', 'protocol-proposal:' + record['id']) for record in runner.data['records']]
    protocol_errors = sum(bool(e and e.get('category') in {'PROTOCOL_ERROR', 'STATIC_SEMANTIC_ERROR'}) for e in events)
    static_semantic_errors = sum(bool(e and e.get('category') == 'STATIC_SEMANTIC_ERROR') for e in events)
    validator_refs = []
    business_errors = 0
    verification_attempts = 0
    for event in events:
        if event and event.get('validation'):
            validator_refs.append(event['validation']['report_ref'])
    for record in runner.data['records']:
        if 'after_ref' not in record:
            continue
        after = store.read(record['after_ref'])
        action = record.get('action') or {}
        if action.get('action') == 'VERIFY':
            check = after['nodes'].get(action['target'], {}).get('verification') or {}
            verification_attempts += bool(check.get('executed') and check.get('status') in {'PASS', 'FAIL'}
                                          and record['feedback']['gate'] in {'PASS', 'FAIL'})
        for node in after['nodes'].values():
            implementation = node.get('implementation') or {}
            validation = implementation.get('validation')
            if validation and validation['report_ref'] not in validator_refs:
                validator_refs.append(validation['report_ref'])
        business_errors += record.get('outcome') == 'business_counterexample'
    return dict(job=job['id'], arm=arm, status=result['status'], result=result,
                context_proposal_channel='raw:protocol-*', validator_refs=validator_refs,
                protocol_errors=protocol_errors, static_semantic_errors=static_semantic_errors, business_errors=business_errors,
                proposal_count=sum(bool(e and ('proposal_ref' in e or e.get('wire_receipt', {}).get('public_records'))) for e in events),
                verification_attempts=verification_attempts, configuration_blocked=False,
                executed=result['business_verified'], preparation=preparation,
                contract=digest(contracts), oracle=digest(job['oracle_cases']),
                mode='operator-replay' if arm in ('manual_bir', 'python_to_bir') else getattr(producer, 'mode', 'mock'),
                training_eligible=False)


def quality(rows, all_task_ids, executable_ids, *, global_executable_ids=None):
    """Per-arm denominators; no cross-arm pooling or unexplored negatives."""
    all_task_ids, executable_ids = set(all_task_ids), set(executable_ids)
    if not executable_ids <= all_task_ids:
        raise ValueError('executable denominator must be a subset')
    configured = executable_ids if global_executable_ids is None else set(global_executable_ids)
    if not executable_ids <= configured <= all_task_ids:
        raise ValueError('route/global executable denominators disagree')
    summary = {}
    for arm in ARMS:
        measured = [r for r in rows if r['arm'] == arm]
        if len({r['job'] for r in measured}) != len(measured) or any(r['job'] not in all_task_ids for r in measured):
            raise ValueError('duplicate/foreign task result')
        success = {r['job'] for r in measured if r.get('executed') and r['status'] == 'PASS'}
        proposals = sum(r.get('proposal_count', 0) for r in measured)
        business_attempts = sum(r.get('verification_attempts', 0) for r in measured)
        observed = any('result' in r for r in measured)
        summary[arm] = dict(all_task_success_rate=len(success) / len(all_task_ids) if all_task_ids and observed else None,
            executable_task_success_rate=len(success & executable_ids) / len(executable_ids) if executable_ids and observed else None,
            success_tasks=len(success), all_tasks=len(all_task_ids), executable_tasks=len(executable_ids),
            unmeasured_tasks=len(all_task_ids - {r['job'] for r in measured if 'result' in r}),
            protocol_error_rate=sum(r.get('protocol_errors', 0) for r in measured) / proposals if proposals else None,
            business_error_rate=sum(r.get('business_errors', 0) for r in measured) / business_attempts if business_attempts else None,
            configuration_block_rate=len(all_task_ids - configured) / len(all_task_ids) if all_task_ids else None,
            arm_route_block_rate=len(all_task_ids - executable_ids) / len(all_task_ids) if all_task_ids else None,
            proposal_denominator=proposals, verification_attempt_denominator=business_attempts,
            note='coverage-adjusted success; unmeasured is not a negative training label')
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description='Prepare protocol matrix; no teacher/network or training route')
    parser.add_argument('--catalog', type=Path)
    parser.add_argument('--run-local', action='store_true', help='future authorized local replay only')
    parser.add_argument('--allow-execution', action='store_true')
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/protocol_direction_v012.json')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--run-id', default='protocol')
    args = parser.parse_args(argv)
    catalog = load_catalog(args.catalog)
    if not args.run_local:
        print(canonical(matrix(catalog)))
        return 0
    config = parse(args.config.read_text())
    if (not args.root or config.get('network_enabled') is not False or
            config.get('formal_export_enabled') is not False or config.get('local_replay_enabled') is not True):
        parser.error('local replay requires root and explicit offline config; export must remain disabled')
    store = Store(args.root)
    jobs, blocked = build_jobs(catalog)
    rows = [run_arm(store, job, arm, config, allow_execution=args.allow_execution, run_id=args.run_id)
            for job in jobs if 'bir' in job['fixture']['routes'] for arm in ARMS]
    result = dict(rows=rows, blocked=blocked, quality=quality(rows,
                  [entry['source_unit'] for entry in catalog['tasks']],
                  [job['id'] for job in jobs if 'bir' in job['fixture']['routes']],
                  global_executable_ids=[job['id'] for job in jobs]),
                  tested_during_development=False, training_eligible=False)
    ref = store.artifact(result)
    print(canonical(dict(report_ref=ref, training_rows=0)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
