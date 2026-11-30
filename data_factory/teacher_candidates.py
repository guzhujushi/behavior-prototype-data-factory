"""Outer teacher candidate identity and explicit references; no core verbs."""
import copy
from .common.schema import digest, validate


def normalized_candidate(candidate):
    """Ignore transport IDs and BIR statement metadata, not executable values.

    DAG step names are alpha-renamed in order. No reordering, algebraic rewrite,
    constant folding or permission change is allowed.
    """
    if 'body' in candidate:
        def statements(rows):
            result = []
            for row in rows:
                value = copy.deepcopy(row)
                value.pop('id', None)
                for field in ('then', 'else', 'body'):
                    if field in value:
                        value[field] = statements(value[field])
                result.append(value)
            return result
        return dict(kind='bir_body', target=candidate['target'], function=candidate['function'],
                    body=statements(candidate['body']))
    if 'plan' in candidate:
        plan = copy.deepcopy(candidate['plan'])
        names = [step['id'] for step in plan['steps']]
        if len(set(names)) != len(names):
            raise ValueError('duplicate DAG step IDs')
        mapping = {name: 'step-' + str(index) for index, name in enumerate(names)}
        def argument(value):
            if isinstance(value, dict) and set(value) == {'step'}:
                if value['step'] not in mapping:
                    raise ValueError('unknown DAG step reference')
                return {'step': mapping[value['step']]}
            return copy.deepcopy(value)
        for step in plan['steps']:
            step['id'] = mapping[step['id']]
            step['args'] = [argument(value) for value in step['args']]
        plan['output'] = argument(plan['output'])
        return dict(kind='primitive_plan', target=candidate['target'], plan=plan)
    # Inline translation is not an executable BIR candidate until translated.
    return dict(kind='python-source', target=candidate['target'], source=candidate['source'])


def candidate_key(candidate):
    return digest(normalized_candidate(candidate))


def resolve_candidate(action, tools, visible):
    """Resolve only an explicitly selected candidate in this exact session.

    No best-candidate selection, cross-revision lookup, validation endorsement or
    binding shortcut. Core assembly and authorization still run afterwards.
    """
    if action.get('action') != 'IMPLEMENT' or 'candidate_id' not in action.get('params', {}):
        return copy.deepcopy(action)
    if set(action['params']) != {'candidate_id'}:
        raise ValueError('candidate reference cannot override staged content')
    target = action['target']
    if target not in visible['nodes'] or action['base_revision'] != visible['base_revision']:
        raise PermissionError('candidate reference target/revision is not current')
    if set(action['obligations']) != set(visible['nodes'][target]['obligations']):
        raise PermissionError('candidate reference changes obligations')
    candidate = tools.candidate(action['params']['candidate_id'])
    if candidate['target'] != target:
        raise PermissionError('candidate belongs to a different target')
    result = copy.deepcopy(action)
    if 'body' in candidate:
        result.update(version='protocol-body-0.1.2', params=dict(function=candidate['function'], body=candidate['body']))
        validate('protocol_body_v012', result)
    else:
        result.update(version='workspace-0.1.2', params=dict(plan=candidate['plan']))
        validate('workspace_action_v012', result)
    return result


def available_candidate_ids(candidates, target=None):
    """Advertise only exact-session staged IDs for the selected visible target."""
    return sorted({identifier for row in candidates
        if target is None or row.get('target') == target
        for identifier in [row['candidate_id'], *row.get('aliases', [])]})


CANDIDATE_REFERENCE_GUIDANCE = """A staged candidate is available for THIS decision.
Only if you explicitly choose one of exploration.candidates, you may submit
kind=workspace_action with action.version=workspace-0.1.2, action.action=IMPLEMENT,
the CURRENT target/base_revision/obligations, params={"candidate_id":"<listed ID>"}
and a rationale. Use only an ID allowed by the response schema. Full content is
always allowed. The adapter resolves the stored content before the unchanged
BIND, IMPLEMENT, VERIFY and CLOSE gates; no automatic selection or approval.
"""
