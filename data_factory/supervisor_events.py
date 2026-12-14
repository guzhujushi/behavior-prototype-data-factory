"""M1 — persisted production event view, failure classification, and deterministic anomaly detection.

This module is part of the lightweight AI Supervisor pipeline (long-running
restricted trial production). It is strictly deterministic: no model calls, no
network, no wall-clock reads. It reuses existing infrastructure and creates no
parallel storage:

- events are persisted through ``common/storage.Store`` on the shared ``events``
  channel, content-addressed via ``common/schema.digest`` (idempotent append);
- the event ``detail`` is projected through ``common/feedback.public_feedback``
  so no private Oracle / credential field ever reaches the public event face;
- budget / HTTP accounting (``teacher_budget.ModelBudget`` + the HTTP ledger),
  checkpoints (``workspace_v012.Workspace.checkpoint`` /
  ``runner_v012.audit_checkpoint``) and workspace revisions are read from the
  existing structures by callers and passed in here as plain values
  (``budget`` / ``workspace_revision``).

``training_eligible`` is always ``False``: nothing produced here is a formal
training input, and mock/simulated events carry that flag verbatim.
"""
import re

from .common.feedback import public_feedback
from .common.schema import digest

EVENT_VERSION = 'supervisor-event-v1'

# Canonical failure taxonomy. Compatible with the pre-existing ``category``
# vocabulary used by ``common/feedback.failure`` and the teacher/workspace/
# runner modules (see ``classify_failure`` / ``_CATEGORY_MAP``). Unknown
# categories are mapped to UNKNOWN by ``classify_failure`` — they are never
# dropped and never raise.
FAILURE_CATEGORIES = (
    'PROTOCOL_ERROR',
    'VALIDATOR_REJECT',
    'ORACLE_REJECT',
    'RETRIEVAL_MISS',
    'REPEATED_OUTPUT',
    'STAGNATION',
    'RATE_LIMIT',
    'NETWORK',
    'BUDGET_EXHAUSTED',
    'ENVIRONMENT',
    'CONFIGURATION_BLOCKED',
    'UNKNOWN',
)

# Categories that have dedicated detectors (kept out of the generic
# REPEATED_ERROR grouping to avoid double reporting).
_RETRIEVAL = 'RETRIEVAL_MISS'
_ORACLE = 'ORACLE_REJECT'

# (failure_category, anomaly kind) pairs for mechanical failures. These are
# handled by a deterministic program (backoff / retry / defer / reset) and never
# escalate to a higher model.
_MECHANICAL = (
    ('RATE_LIMIT', 'RATE_LIMIT'),
    ('NETWORK', 'NETWORK'),
    ('BUDGET_EXHAUSTED', 'BUDGET'),
    ('ENVIRONMENT', 'ENVIRONMENT'),
)

# Mechanical failure categories: excluded from REPEATED_ERROR and
# CROSS_TASK_SYSTEMIC grouping; they only produce their own kind, which
# always carries disposition 'deterministic'.
_MECHANICAL_CATEGORIES = tuple(category for category, _kind in _MECHANICAL)

# Legacy category vocabulary already present in the codebase, mapped onto the
# canonical FAILURE_CATEGORIES. Sources: common/feedback, teacher_harness,
# teacher_client, teacher_batch, workspace_v012.
_CATEGORY_MAP = {
    'HARNESS_BUDGET': 'BUDGET_EXHAUSTED',
    'INFRASTRUCTURE_ERROR': 'NETWORK',
    'PERMISSION': 'CONFIGURATION_BLOCKED',
    'BUSINESS_ERROR': 'VALIDATOR_REJECT',
    'REASONABLE_UNKNOWN': 'UNKNOWN',
}

# The default category of ``common/feedback.failure``. It carries no specific
# information by itself, so explicit text signals override it; any other
# explicitly passed canonical category is exact and is never overridden by
# text.
_DEFAULT_CATEGORY = 'PROTOCOL_ERROR'

# Model-free triage per anomaly kind. A deterministic program handles the
# mechanical ones; complex patterns are flagged for a higher model; systemic
# issues need a human research/permission decision.
_DISPOSITION = {
    'REPEATED_ERROR': 'escalate_candidate',
    'STAGNATION': 'escalate_candidate',
    'RETRIEVAL_REPEATED_FAILURE': 'deterministic',
    'ORACLE_REPEATED_REJECT': 'escalate_candidate',
    'CROSS_TASK_SYSTEMIC': 'human',
    'RATE_LIMIT': 'deterministic',
    'NETWORK': 'deterministic',
    'BUDGET': 'deterministic',
    'ENVIRONMENT': 'deterministic',
}

# Fixed detector order so the returned anomaly list is deterministic.
_KIND_ORDER = (
    'REPEATED_ERROR',
    'STAGNATION',
    'RETRIEVAL_REPEATED_FAILURE',
    'ORACLE_REPEATED_REJECT',
    'CROSS_TASK_SYSTEMIC',
    'RATE_LIMIT',
    'NETWORK',
    'BUDGET',
    'ENVIRONMENT',
)

# Default deterministic thresholds. All are overridable via the ``rules``
# argument; any missing or non-positive-int entry silently falls back to the
# default here (config-first, never blocks on an optional value).
DEFAULT_RULES = {
    'repeat_threshold': 3,
    'stagnation_window': 3,
    'retrieval_threshold': 3,
    'oracle_reject_threshold': 3,
    'cross_task_threshold': 3,
}

# Content hints used by classify_failure to refine a non-canonical category.
_RATE_LIMIT_TEXT = ('rate limit', 'rate-limit', 'ratelimit', 'too many requests')
_BUDGET_HINTS = ('exhaust', 'limit', 'exceed', 'remain', 'stop', 'reached', 'max')
_RETRIEVAL_HINTS = ('miss', 'not found', 'no result', 'empty', 'zero', 'failed', 'unavailable')
_NETWORK_HINTS = ('timeout', 'timed out', 'connection', 'network', 'oserror', 'dns',
                  'unreachable', 'refused', 'temporarily unavailable')
_CONFIG_HINTS = ('permission', 'denied', 'config', 'blocked', 'not authorized',
                 'unauthorized', 'forbidden', 'not enabled')


def make_event(*, batch_id, task_id, attempt_id, stage, failure_category=None,
               workspace_revision=None, evidence_refs=(), model=None, provider=None,
               budget=None, timestamp=None, source='deterministic', detail=None):
    """Build a versioned, public-safe production event.

    Required IDs (batch_id/task_id/attempt_id) raise ValueError when empty.
    ``detail`` is projected through ``public_feedback`` (private Oracle fields
    stripped) and then through ``_strip_credentials`` so no credential-looking
    field (case-insensitive, nested dicts/lists included) can enter the event.
    When ``timestamp`` is missing it is recorded as None — this function never
    reads the wall clock; detection handles a missing timestamp honestly (see
    load_events / detect_anomalies).
    """
    if not batch_id:
        raise ValueError('batch_id is required')
    if not task_id:
        raise ValueError('task_id is required')
    if not attempt_id:
        raise ValueError('attempt_id is required')
    if failure_category is not None and failure_category not in FAILURE_CATEGORIES:
        raise ValueError('failure_category must be one of FAILURE_CATEGORIES or None')
    return {
        'version': EVENT_VERSION,
        'batch_id': batch_id,
        'task_id': task_id,
        'attempt_id': attempt_id,
        'workspace_revision': workspace_revision,
        'stage': stage,
        'failure_category': failure_category,
        'evidence_refs': list(evidence_refs),
        'model': model,
        'provider': provider,
        'budget': budget,
        'timestamp': timestamp,
        'source': source,
        'detail': _strip_credentials(public_feedback(detail)),
        'training_eligible': False,
    }


def record_event(store, event):
    """Append an event to the existing 'events' channel, idempotent.

    The record_id is derived deterministically from the event content
    (``digest(event)``). Re-recording the same event returns the same id with a
    duplicate (no error). Only the 'events' channel is touched; historical
    records are never rewritten.
    """
    record_id = digest(event)
    store.append('events', record_id, event)
    return record_id


def load_events(store, *, batch_id=None, task_id=None):
    """Read supervisor events back from the shared 'events' channel (read-only).

    The channel is shared with other runners, so only records carrying
    ``version == EVENT_VERSION`` are returned. Records are stably ordered with
    events that have a timestamp first (record order) and events with a missing
    timestamp last (record order), then filtered by batch/task.
    """
    events = [
        event for event in store.records('events')
        if event.get('version') == EVENT_VERSION
        and (batch_id is None or event.get('batch_id') == batch_id)
        and (task_id is None or event.get('task_id') == task_id)
    ]
    with_timestamp = [event for event in events if event.get('timestamp') is not None]
    without_timestamp = [event for event in events if event.get('timestamp') is None]
    return with_timestamp + without_timestamp


# Credential-looking field names (lowercase). Stripped recursively from
# ``make_event`` detail, case-insensitive, in nested dicts and lists.
_CREDENTIAL_KEYS = frozenset({
    'api_key', 'apikey', 'password', 'authorization', 'access_token',
    'refresh_token', 'private_key', 'secret', 'credential', 'credentials',
})


def _strip_credentials(value):
    if isinstance(value, dict):
        return {
            key: _strip_credentials(child)
            for key, child in value.items()
            if not (isinstance(key, str) and key.lower() in _CREDENTIAL_KEYS)
        }
    if isinstance(value, list):
        return [_strip_credentials(child) for child in value]
    if isinstance(value, tuple):
        return tuple(_strip_credentials(child) for child in value)
    return value


def _collect_text(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from _collect_text(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _collect_text(child)
    elif value is not None:
        yield str(value)


def _failure_text(feedback):
    parts = []
    if isinstance(feedback, dict):
        parts.append(feedback.get('reason'))
        parts.append(feedback.get('error_type'))
        details = feedback.get('details')
        if details is not None:
            parts.extend(_collect_text(details))
    elif feedback is not None:
        parts.append(feedback)
    return ' '.join(str(part) for part in parts if part is not None).lower()


def classify_failure(feedback):
    """Map a ``common/feedback.failure`` envelope (or a category string) onto
    FAILURE_CATEGORIES.

    Deterministic mapping, highest priority first:
      1. an HTTP 429 / rate-limit signal  -> RATE_LIMIT (overrides everything)
      2. an explicit non-default canonical category -> itself (text never
         overrides it)
      3. the default category (``PROTOCOL_ERROR``, the ``failure`` default)
         with an explicit text signal: budget -> BUDGET_EXHAUSTED,
         retrieval -> RETRIEVAL_MISS, network/timeout -> NETWORK; otherwise
         PROTOCOL_ERROR
      4. a budget signal                  -> BUDGET_EXHAUSTED
      5. a retrieval-miss signal          -> RETRIEVAL_MISS
      6. a known legacy category          -> its canonical form
      7. a network signal                 -> NETWORK
      8. a configuration/permission signal-> CONFIGURATION_BLOCKED
      9. anything else                    -> UNKNOWN
    Never raises; unknown input becomes UNKNOWN (the event is not dropped).
    """
    if isinstance(feedback, str):
        category = feedback
    elif isinstance(feedback, dict):
        category = feedback.get('category') or ''
    else:
        category = ''
    category = str(category).strip().upper()
    text = _failure_text(feedback)

    if re.search(r'\b429\b', text) or any(token in text for token in _RATE_LIMIT_TEXT):
        return 'RATE_LIMIT'
    if category in FAILURE_CATEGORIES:
        if category != _DEFAULT_CATEGORY:
            return category
        if 'budget' in text and any(hint in text for hint in _BUDGET_HINTS):
            return 'BUDGET_EXHAUSTED'
        if 'retriev' in text and any(hint in text for hint in _RETRIEVAL_HINTS):
            return 'RETRIEVAL_MISS'
        if any(hint in text for hint in _NETWORK_HINTS):
            return 'NETWORK'
        return category
    if 'budget' in text and any(hint in text for hint in _BUDGET_HINTS):
        return 'BUDGET_EXHAUSTED'
    if 'retriev' in text and any(hint in text for hint in _RETRIEVAL_HINTS):
        return 'RETRIEVAL_MISS'
    if category in _CATEGORY_MAP:
        return _CATEGORY_MAP[category]
    if any(hint in text for hint in _NETWORK_HINTS):
        return 'NETWORK'
    if any(hint in text for hint in _CONFIG_HINTS):
        return 'CONFIGURATION_BLOCKED'
    return 'UNKNOWN'


def _event_id(event):
    return digest(event)


def _resolve_threshold(rules, key):
    value = rules.get(key) if rules else None
    if type(value) is not int or value < 1:
        return DEFAULT_RULES[key]
    return value


def _scope(batch_id, task_id, attempt_id=None):
    return {'batch_id': batch_id, 'task_id': task_id, 'attempt_id': attempt_id}


def _common_batch(events):
    batches = {event.get('batch_id') for event in events if event.get('batch_id')}
    return batches.pop() if len(batches) == 1 else None


def _anomaly(kind, scope, evidence, detail, count=None):
    evidence = sorted(evidence, key=_event_id)
    return {
        'kind': kind,
        'scope': scope,
        'evidence_event_ids': [_event_id(event) for event in evidence],
        'count': len(evidence) if count is None else count,
        'disposition': _DISPOSITION[kind],
        'detail': detail,
    }


def _stagnation(anomalies, batch_id, task_id, run, window):
    # ``run`` holds (attempt_id, revision, events) for consecutive distinct
    # attempts; count is the number of distinct attempts.
    if len(run) >= window:
        evidence = [event for _attempt_id, _revision, events in run for event in events]
        anomalies.append(_anomaly(
            'STAGNATION', _scope(batch_id, task_id), evidence,
            f'task {task_id}: {len(run)} consecutive distinct attempts with no '
            f'workspace_revision progress (window {window})',
            count=len(run)))


def _per_task_category(anomalies, events, category, kind, threshold, label):
    groups = {}
    for event in events:
        if event.get('failure_category') == category:
            key = (event.get('batch_id'), event.get('task_id'))
            groups.setdefault(key, []).append(event)
    for (batch_id, task_id) in sorted(groups, key=lambda key: (str(key[0]), str(key[1]))):
        group = groups[(batch_id, task_id)]
        if len(group) >= threshold:
            anomalies.append(_anomaly(
                kind, _scope(batch_id, task_id), group,
                f'task {task_id}: {len(group)} {label} (threshold {threshold})'))


def detect_anomalies(events, rules=None):
    """Deterministic anomaly detection over a list of production events.

    Pure function: no model calls, no network, no mutation of ``events`` or
    ``rules``. The result is stable under input permutation: any ordering of
    the same event set yields the identical anomaly list (evidence ids and
    the anomaly list itself are fixed-sorted; STAGNATION orders its attempt
    sequence deterministically, independent of input order). Anomaly kinds:
    REPEATED_ERROR, STAGNATION, RETRIEVAL_REPEATED_FAILURE, ORACLE_REPEATED_
    REJECT, CROSS_TASK_SYSTEMIC, RATE_LIMIT, NETWORK, BUDGET, ENVIRONMENT.
    Mechanical categories (RATE_LIMIT/NETWORK/BUDGET_EXHAUSTED/ENVIRONMENT)
    are excluded from REPEATED_ERROR and CROSS_TASK_SYSTEMIC grouping: they
    only produce their own kind, which always carries disposition
    'deterministic' — handled without escalating to a higher model or a
    human. Thresholds come from ``rules`` (defaults from DEFAULT_RULES).
    """
    seen = set()
    ordered = []
    for event in events:
        if not isinstance(event, dict):
            continue
        event_id = _event_id(event)
        if event_id in seen:
            continue
        seen.add(event_id)
        ordered.append(event)

    failures = [event for event in ordered if event.get('failure_category')]

    repeat_threshold = _resolve_threshold(rules, 'repeat_threshold')
    stagnation_window = _resolve_threshold(rules, 'stagnation_window')
    retrieval_threshold = _resolve_threshold(rules, 'retrieval_threshold')
    oracle_reject_threshold = _resolve_threshold(rules, 'oracle_reject_threshold')
    cross_task_threshold = _resolve_threshold(rules, 'cross_task_threshold')

    anomalies = []

    # REPEATED_ERROR: same task + same category reaching the threshold. Retrieval
    # and oracle categories have dedicated detectors and are excluded here.
    repeated_groups = {}
    for event in failures:
        category = event.get('failure_category')
        if category in (_RETRIEVAL, _ORACLE) or category in _MECHANICAL_CATEGORIES:
            continue
        key = (event.get('batch_id'), event.get('task_id'), category)
        repeated_groups.setdefault(key, []).append(event)
    for (batch_id, task_id, category) in sorted(
            repeated_groups, key=lambda key: (str(key[0]), str(key[1]), str(key[2]))):
        group = repeated_groups[(batch_id, task_id, category)]
        if len(group) >= repeat_threshold:
            anomalies.append(_anomaly(
                'REPEATED_ERROR', _scope(batch_id, task_id), group,
                f'task {task_id}: {len(group)} events with category {category} '
                f'(threshold {repeat_threshold})'))

    # STAGNATION: consecutive distinct attempts (deduped by attempt_id, so
    # several stages of one attempt count once) whose non-None
    # workspace_revision does not advance, reaching the window. A missing
    # revision (None) is unknown: it neither counts nor triggers; it ends the
    # current run. The attempt sequence is sorted by attempt_id, so the result
    # does not depend on the input order.
    by_task = {}
    for event in ordered:
        by_task.setdefault((event.get('batch_id'), event.get('task_id')), []).append(event)
    for (batch_id, task_id) in sorted(by_task, key=lambda key: (str(key[0]), str(key[1]))):
        by_attempt = {}
        for event in by_task[(batch_id, task_id)]:
            by_attempt.setdefault(event.get('attempt_id'), []).append(event)
        attempts = []
        for attempt_id in sorted(by_attempt, key=str):
            revisions = [event.get('workspace_revision')
                         for event in by_attempt[attempt_id]
                         if event.get('workspace_revision') is not None]
            attempts.append((attempt_id, max(revisions) if revisions else None,
                             by_attempt[attempt_id]))
        run = []
        for attempt in attempts:
            revision = attempt[1]
            if revision is not None and (not run or run[0][1] == revision):
                run.append(attempt)
            else:
                _stagnation(anomalies, batch_id, task_id, run, stagnation_window)
                run = [attempt] if revision is not None else []
        _stagnation(anomalies, batch_id, task_id, run, stagnation_window)

    # Dedicated per-task detectors.
    _per_task_category(anomalies, ordered, _RETRIEVAL, 'RETRIEVAL_REPEATED_FAILURE',
                       retrieval_threshold, 'repeated retrieval failures')
    _per_task_category(anomalies, ordered, _ORACLE, 'ORACLE_REPEATED_REJECT',
                       oracle_reject_threshold, 'repeated oracle rejections')

    # CROSS_TASK_SYSTEMIC: the same category recurring across enough distinct tasks.
    by_category = {}
    for event in failures:
        if event.get('failure_category') in _MECHANICAL_CATEGORIES:
            continue
        by_category.setdefault(event.get('failure_category'), []).append(event)
    for category in sorted(by_category, key=str):
        group = by_category[category]
        distinct_tasks = {(event.get('batch_id'), event.get('task_id')) for event in group}
        if len(distinct_tasks) >= cross_task_threshold:
            anomalies.append(_anomaly(
                'CROSS_TASK_SYSTEMIC', _scope(_common_batch(group), None), group,
                f'category {category} across {len(distinct_tasks)} distinct tasks '
                f'(threshold {cross_task_threshold})'))

    # Mechanical category aggregates (always deterministic disposition).
    for category, kind in _MECHANICAL:
        group = [event for event in ordered if event.get('failure_category') == category]
        if group:
            anomalies.append(_anomaly(
                kind, _scope(_common_batch(group), None), group,
                f'{len(group)} {category} event(s)'))

    order = {kind: index for index, kind in enumerate(_KIND_ORDER)}
    anomalies.sort(key=lambda anomaly: (
        order[anomaly['kind']],
        str(anomaly['scope'].get('batch_id')),
        str(anomaly['scope'].get('task_id')),
        anomaly['evidence_event_ids'][0] if anomaly['evidence_event_ids'] else ''))
    return anomalies
