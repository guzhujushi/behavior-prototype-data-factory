"""Runtime reporting counts; no scoring or automatic training labels."""
from collections import Counter


def binding_counts(records):
    attempts, accepted = 0, 0
    unique = set()
    for row in records:
        action = row.get('action') or {}
        if action.get('action') != 'BIND':
            continue
        attempts += 1
        feedback = row.get('feedback', {})
        if feedback.get('gate') == 'PASS' and feedback.get('effective_bindings', 0):
            accepted += 1
            unique.add((action['target'], action['params']['primitive']))
    return dict(binding_attempt_steps=attempts, accepted_binding_events=accepted,
                unique_target_primitive_bindings=len(unique))


def legacy_binding_counts(rows):
    """Count old Oracle裁决 per record, never multiply by rationale/plan length."""
    verdicts, bindings = Counter(), set()
    for row in rows:
        for record in row['run']['records']:
            verdicts[record.get('evidence', {}).get('review', {}).get('binding_oracle', 'UNKNOWN')] += 1
        bindings.update((row['unit'], ref) for ref in row.get('verify', {}).get('bindings', []))
    return dict(oracle_verdict_steps=dict(verdicts), unique_accepted_binding_refs=len(bindings))


def selection_gap(groups):
    """Matched, fully evaluated groups only; retrieval rows are not candidates.

    Each group must have a distinct comparison identity, independently evaluated
    full-task candidate outcomes, and an actual selected index from that group.
    UNKNOWN/unexplored groups remain pending, never treated as negatives.
    """
    identities, available, chosen, pending = set(), 0, 0, 0
    for group in groups:
        identity = group['comparison']
        if identity in identities:
            raise ValueError('duplicate comparison group')
        identities.add(identity)
        outcomes, selected = group['candidate_outcomes'], group['selected_index']
        if not outcomes or type(selected) is not int or not 0 <= selected < len(outcomes):
            raise ValueError('selected candidate must belong to the same group')
        if any(status not in {'PASS', 'FAIL'} for status in outcomes):
            pending += 1
            continue
        available += int('PASS' in outcomes)
        chosen += int(outcomes[selected] == 'PASS')
    measured = len(groups) - pending
    return dict(comparable_groups=measured, pending_groups=pending,
                candidate_success_rate=available / measured if measured else None,
                selected_success_rate=chosen / measured if measured else None,
                selection_gap=(available - chosen) / measured if measured else None,
                scope='same-state-independent-full-task-candidates')
