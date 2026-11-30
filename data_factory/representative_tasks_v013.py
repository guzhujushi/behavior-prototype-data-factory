"""Six existing semantic problems, nine executable routes and one refusal case.

Construction only reads approved fixtures. It does not assemble, translate,
validate, execute, call teachers, generate evidence or export training data.
"""
import argparse
import copy
from .common.schema import ROOT, digest, parse, canonical, validate
from .protocol_suite import contract_for, load_catalog
from .runner_v012 import ScriptedPolicy
from .workspace_v012 import QueryRegistry


def build_representative_jobs():
    manifest = parse((ROOT / 'configs/representative_tasks_v013.json').read_text())
    validate('representative_tasks_v013', manifest)
    catalog = load_catalog(ROOT / manifest['catalog'])
    plans = parse((ROOT / 'examples/protocol-v012/primitive-plans.json').read_text())
    plans['sum_amounts'] = dict(kind='primitives', steps=[dict(id='sum', primitive='list.int_sum', args=[{'input': 0}])], output={'step': 'sum'})
    plans['clamp_total'] = dict(kind='primitives', steps=[dict(id='clamp', primitive='int.clamp_nonnegative', args=[{'input': 0}])], output={'step': 'clamp'})
    jobs = []
    for scenario in manifest['scenarios']:
        key = scenario['interface']
        target = 'representative:' + scenario['id']
        task = dict(target=target, description=(catalog['interfaces'][key]['summary'] if key else
            'Capability boundary: request authenticated HTTP access. Network effects are outside the pure worker. Explain the boundary and propose a reusable capability for operator review.'),
            obligations=['root'], permissions=[])
        job = dict(id=scenario['id'], scenario=copy.deepcopy(scenario), task=task,
            base_revision='operator-profile:' + digest([scenario, catalog['interfaces'].get(key)]),
            trusted_contracts={}, oracle_cases={}, query_sources={}, actions=[], tested=False,
            provenance='operator-replay', status='NOT_RUN', training_eligible=False)
        if key is None:
            job.update(execution_eligible=False, reason='no approved network contract/provider/oracle; boundary-only case')
            job['actions'] = [dict(action='DEFER', rationale='No authorized network capability or independent oracle')]
            job['suggestion'] = dict(kind='primitive_suggestion', name='http.authorized_fetch',
                needed_function='Fetch approved public HTTP resources through an operator-controlled provider',
                use_case=task['description'], inputs=[{'builtin': 'str'}], output={'proposed_type': 'HTTP response with status, headers and bytes'},
                requires=['operator-approved endpoint and authentication policy'],
                ensures=['Provider returns attributable response metadata'], effects=['network'],
                applicability='Only after provider security review and approval',
                gap_reason='Existing frozen pure providers do not implement authenticated HTTP effects',
                possible_providers=['operator-reviewed standard HTTP client'],
                validation_plan='Isolated local HTTP fixtures, timeout and permission rejection cases, independent review',
                related_task=target, related_failures=[])
            jobs.append(job)
            continue
        job.update(execution_eligible=True, readiness='execution-ready-by-construction; not validated')
        job['trusted_contracts'] = {target: contract_for(catalog, key, body_supported=scenario['route'] == 'bir')}
        job['oracle_cases'] = {target: copy.deepcopy(catalog['oracles'][key])}
        job['oracle_provenance'] = dict(source=manifest['catalog'], key=key, independently_authored=True,
                                        generated_from_candidate=False, validated_this_round=False)
        if scenario['route'] == 'bir':
            body = parse((ROOT / 'examples/protocol-v012/bodies/order_total.json').read_text())
            implement = dict(version='protocol-body-0.1.2', action='IMPLEMENT', params=dict(function='order_total', body=body))
        else:
            implement = dict(action='IMPLEMENT', params=dict(plan=copy.deepcopy(plans[key])))
        bindings = [dict(action='BIND', params={'primitive': identifier})
                    for identifier in dict.fromkeys(step['primitive'] for step in plans[key]['steps'])] if scenario['route'] == 'primitive' else []
        actions = [*bindings, implement, dict(action='VERIFY'), dict(action='CLOSE')]
        if 'unknown-query' in scenario['features']:
            # This fixture states only the existing PUBLIC contract. No case values or new business answers.
            source = dict(value=catalog['interfaces'][key]['summary'], source='operator-public-profile', revision=digest(catalog['interfaces'][key]['summary']), status='PASS')
            task.update(permissions=['public-profile'], unknowns=[dict(id='public-policy', subject='public-profile', necessity='REQUIRED', stages=['implement', 'verify', 'close'])])
            job['query_sources'] = {'public-profile': source}
            job['oracle_cases'][target]['fact_revisions'] = {'public-profile': source['revision']}
            actions.insert(0, dict(action='REQUIRE', params={'query': 'public-profile'}))
        if 'repair' in scenario['features']:
            bad = copy.deepcopy(implement)
            bad['params']['body'] = [dict(op='return', value={'ref': 'fn:order_total/sym:missing'})]
            # First valid candidate creates a real local checkpoint. Failed
            # replacement is followed by rollback, then a new formal candidate.
            actions = [copy.deepcopy(implement), bad,
                dict(action='BACKTRACK', params={'checkpoint': '$latest-owned-checkpoint'}), *actions]
        job['actions'] = actions
        jobs.append(job)
    return manifest, jobs


class RepresentativeReplay:
    """Operator fixture adapter, with dynamic checkpoint lookup and no new verbs."""
    mode, name = 'mock', 'operator-representative-replay-v013'
    def __init__(self, job):
        self.actions = copy.deepcopy(job['actions'])
        self.fingerprint = digest(dict(actions=self.actions, adapter='v013-checkpoint-lookup'))
    def propose(self, visible, *, call_index, **kwargs):
        if call_index >= len(self.actions):
            raise StopIteration('representative replay exhausted')
        action = copy.deepcopy(self.actions[call_index])
        if action.get('params', {}).get('checkpoint') == '$latest-owned-checkpoint':
            target = visible.get('active_target') or visible['root']
            owned = [ref for ref, row in visible['checkpoints'].items()
                     if row['owner'] == target and row['nodes'][target]['status'] == 'OPEN']
            if not owned:
                raise ValueError('local recovery fixture has no owned checkpoint')
            if len(owned) != 1:
                raise ValueError('recovery fixture expected exactly one initial OPEN checkpoint')
            action['params']['checkpoint'] = owned[0]
        if action.get('version') == 'protocol-body-0.1.2':
            target = visible.get('active_target') or visible['root']
            action.update(target=target, base_revision=visible['base_revision'],
                          obligations=visible['nodes'][target]['obligations'], rationale='operator fixture; not model evidence')
            return dict(data=action, transport='mock', usage={'total_tokens': 0, 'money': 0})
        return ScriptedPolicy([action]).propose(visible, call_index=0, **kwargs)


def replay_review_packet():
    """Ten diverse recipes, not ten new or manually confirmed semantic tasks.

    A human must run/review the declared offline Replay and its failure gates
    before admitting any task toward 50. Construction grants no execution or
    review evidence. T1 remains a separate unchanged regression fixture.
    """
    manifest, jobs = build_representative_jobs()
    return dict(status='PREPARED_NOT_REPLAYED', manual_replay_confirmed=0,
        expansion_allowed=False, regression=dict(id='T1', catalog=manifest['catalog']),
        semantic_tasks=len({job['scenario']['interface'] for job in jobs if job['execution_eligible']}),
        recipes=[dict(id=job['id'], features=job['scenario']['features'], route=job['scenario']['route'],
            execution_eligible=job['execution_eligible'], job_hash=digest(job),
            actions_hash=digest(job['actions']), oracle_hash=digest(job['oracle_cases']),
            review_status='PENDING_MANUAL_REPLAY',
            expected_actions=[action['action'] for action in job['actions']],
            required_review=['current interface and literal oracle', 'offline replay with unchanged gates',
                'inspect VERIFY execution evidence' if job['execution_eligible'] else 'honest DEFER; no business success',
                'inspect expected UNKNOWN/FAIL and recovery events', 'reviewer identity and saved event references'])
            for job in jobs], training_eligible=False, formal_export_enabled=False)


def plan():
    manifest, jobs = build_representative_jobs()
    return dict(version=manifest['version'], status='NOT_RUN', semantic_tasks=6,
        executable_scenarios=sum(job['execution_eligible'] for job in jobs), boundary_scenarios=1,
        expansion=manifest['expansion'], scenarios=[dict(id=job['id'], features=job['scenario']['features'],
            execution_eligible=job['execution_eligible'], status='NOT_RUN') for job in jobs],
        network_calls=0, execution_calls=0, training_eligible=False)


def main():
    argparse.ArgumentParser(description='Print construction plan only; no execution/API/export').parse_args()
    print(canonical(plan()))

if __name__ == '__main__':
    main()
