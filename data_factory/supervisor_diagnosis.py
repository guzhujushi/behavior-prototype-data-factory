"""M2 — supervisor diagnosis interface (free high-level model route check,
independent limits, structured diagnosis, trajectory source labeling).

Part of the lightweight AI Supervisor pipeline (long-running restricted
trial production). Principles: deterministic programs first; ordinary
models do routine production; the high-level model handles complex
anomalies; humans own research and permission decisions.

What this module does:

- ``check_supervisor_route`` read-only checks the diagnosis route against
  the ``configs/data_factory.json`` semantics: the routed provider must
  exist and be free, no paid provider may be routed, and the paid switch
  must stay off. It only inspects which ``*_env`` variable names exist in
  the config structure; it never reads the env file or any env value, and
  it never issues a real call.
- ``SupervisorLimits`` keeps the supervisor's own call / token / seconds /
  cooldown / failure caps as a pure state. The real call budget stays the
  shared ``teacher_budget.ModelBudget`` (same ``max_total_calls`` / HTTP
  ledger as the ordinary teacher); no parallel budget is created.
- ``should_escalate`` is a deterministic pure function over M1
  ``detect_anomalies`` results; a model never decides whether to call
  itself.
- ``diagnose`` runs a caller-injected diagnosis callable behind a
  ``common/feedback.public_feedback`` projection and a
  ``ModelBudget.reserve`` reservation, and returns a structured
  diagnosis. On callable error or an invalid result there is no hidden
  retry; a failure diagnosis with a handoff-to-human recommendation is
  returned instead.
- ``label_trajectory`` labels each trajectory segment with its source,
  preserving original failure and handoff-boundary fields.

In this milestone the real channel is not wired in: ``diagnose_fn`` is
injected by the caller (tests inject a simulated model declaring
``simulated: True``); a real channel is injected only after user
approval. ``training_eligible`` is always ``False``: nothing produced
here is a formal training input, and formal training export stays
closed.
"""
from .common.feedback import failure, public_feedback
from .common.schema import digest

DIAGNOSIS_VERSION = 'supervisor-diagnosis-v1'

# Canonical per-segment trajectory sources.
TRAJECTORY_SOURCES = (
    'teacher',
    'supervisor_diagnosis',
    'supervisor_takeover',
    'deterministic_tool',
    'human',
)

# Defaults for the independent supervisor caps. Config-first: explicit
# constructor argument > config dict entry (flat keys or under a
# ``supervisor`` section) > these defaults. A missing or non-positive
# entry silently falls back to the default; the flow is never blocked on
# an optional value.
DEFAULT_LIMITS = {
    'max_calls': 3,
    'max_tokens': 32000,
    'max_seconds': 1800,
    'cooldown_seconds': 600,
    'max_failures': 2,
}

# Credential-looking field names (lowercase). Stripped recursively
# (case-insensitive, nested dicts, lists and tuples included) before a
# diagnosis context reaches an injected callable.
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


# Private Oracle field names — the same key set as
# ``common/feedback.public_feedback``. ``public_feedback`` recurses into
# dicts and lists but passes tuples through untouched, so the diagnosis
# context projection also recurses tuples to close that gap (without
# changing ``common/feedback.py``).
_ORACLE_PRIVATE_KEYS = frozenset({
    'oracle_ref', 'oracle_cases', 'hidden_tests',
    'reference_implementation', 'expected_results',
})


def _strip_oracle_private(value):
    if isinstance(value, dict):
        return {
            key: _strip_oracle_private(child)
            for key, child in value.items()
            if not (isinstance(key, str) and key in _ORACLE_PRIVATE_KEYS)
        }
    if isinstance(value, list):
        return [_strip_oracle_private(child) for child in value]
    if isinstance(value, tuple):
        return tuple(_strip_oracle_private(child) for child in value)
    return value


def check_supervisor_route(config):
    """Read-only check of the supervisor diagnosis route.

    Checks (all from the ``config`` dict, never from the environment):
      1. ``routing.high_level_decomposition`` targets a provider present in
         ``providers``;
      2. that provider has ``paid is False``;
      3. no routing entry targets a paid provider (precision etc.);
      4. ``paid_provider_enabled is False``;
      5. ``max_paid_budget == 0``.

    Returns ``{"status": "PASS"|"BLOCKED", "provider", "model_identity":
    "verified"|"unverified", "detail", "unverified_items"}``. Model
    identity is ``verified`` only when the provider config carries a
    literal ``model`` string; otherwise the env variable name
    (``model_env``) is merely reported as existing — its value is never
    read. Unverified items are listed explicitly; nothing is fabricated.
    """
    if not isinstance(config, dict):
        return {
            'status': 'BLOCKED', 'provider': None, 'model_identity': 'unverified',
            'detail': 'config must be a dict',
            'unverified_items': ['config structure invalid'],
        }
    providers = config.get('providers')
    routing = config.get('routing')
    target = routing.get('high_level_decomposition') if isinstance(routing, dict) else None
    if not isinstance(providers, dict) or not target or target not in providers:
        return {
            'status': 'BLOCKED', 'provider': target, 'model_identity': 'unverified',
            'detail': 'diagnosis route target provider missing or absent from providers',
            'unverified_items': ['diagnosis route target provider missing or absent from providers'],
        }
    provider = providers.get(target)
    if not isinstance(provider, dict):
        return {
            'status': 'BLOCKED', 'provider': target, 'model_identity': 'unverified',
            'detail': f'provider {target} entry is not a dict',
            'unverified_items': [f'provider {target} entry is not a dict'],
        }

    issues = []
    if provider.get('paid') is not False:
        issues.append(f'provider {target} paid is not False')
    if isinstance(routing, dict):
        for role in sorted(routing):
            provider_id = routing.get(role)
            routed = providers.get(provider_id)
            if isinstance(routed, dict) and routed.get('paid') is not False:
                issues.append(f'routing.{role} targets paid provider {provider_id}')
    if config.get('paid_provider_enabled') is not False:
        issues.append('paid_provider_enabled is not False')
    if config.get('max_paid_budget') != 0:
        issues.append('max_paid_budget is not 0')

    unverified = []
    model = provider.get('model')
    if isinstance(model, str) and model.strip():
        model_identity = 'verified'
    else:
        model_identity = 'unverified'
        unverified.append(f'provider {target}: no literal model field; model identity not evidenced from config or docs')
        model_env = provider.get('model_env')
        if isinstance(model_env, str) and model_env:
            unverified.append(f'model value comes from env variable {model_env} (only its name presence in config was checked; value never read)')
        else:
            unverified.append('no model or model_env field; model identifier missing')
        unverified.append('free channel interface compatibility (native tools / structured envelope behavior) not evidenced by a real call')

    if issues:
        return {
            'status': 'BLOCKED', 'provider': target, 'model_identity': model_identity,
            'detail': '; '.join(issues), 'unverified_items': unverified,
        }
    return {
        'status': 'PASS', 'provider': target, 'model_identity': model_identity,
        'detail': (f'route high_level_decomposition={target} is free (paid=false); '
                   'no paid provider routed; paid_provider_enabled=false; max_paid_budget=0'),
        'unverified_items': unverified,
    }


def _resolve_cap(key, explicit, config, minimum):
    if type(explicit) is int and explicit >= minimum:
        return explicit
    value = None
    if isinstance(config, dict):
        value = config.get(key)
        if value is None:
            section = config.get('supervisor')
            if isinstance(section, dict):
                value = section.get(key)
    if type(value) is int and value >= minimum:
        return value
    return DEFAULT_LIMITS[key]


class SupervisorLimits:
    """Independent supervisor caps: calls / tokens / seconds / cooldown / failures.

    Config-first: explicit constructor arguments > config dict entries
    (flat keys or under ``supervisor``) > ``DEFAULT_LIMITS``; missing or
    non-positive entries silently fall back to the defaults. The resolved
    caps are embedded into the state from :meth:`initial_state` so the
    pure functions (``should_escalate`` / ``diagnose``) can gate on the
    state alone. No wall clock is read anywhere: ``now`` and all
    timestamps are injected by the caller. ``check`` and ``record`` are
    pure state transformations (inputs are never mutated). Every
    over-limit rejection carries a handoff-to-human recommendation.
    """

    def __init__(self, config=None, *, max_calls=None, max_tokens=None,
                 max_seconds=None, cooldown_seconds=None, max_failures=None):
        self.max_calls = _resolve_cap('max_calls', max_calls, config, 1)
        self.max_tokens = _resolve_cap('max_tokens', max_tokens, config, 1)
        self.max_seconds = _resolve_cap('max_seconds', max_seconds, config, 1)
        self.cooldown_seconds = _resolve_cap('cooldown_seconds', cooldown_seconds, config, 0)
        self.max_failures = _resolve_cap('max_failures', max_failures, config, 1)

    def initial_state(self):
        """Fresh limits state with the resolved caps embedded."""
        return {
            'max_calls': self.max_calls,
            'max_tokens': self.max_tokens,
            'max_seconds': self.max_seconds,
            'cooldown_seconds': self.cooldown_seconds,
            'max_failures': self.max_failures,
            'calls': 0,
            'tokens': 0,
            'failures': 0,
            'started_at': None,
            'last_end_at': None,
        }

    def check(self, state, *, now):
        """Whether a diagnosis call is allowed right now (pure read).

        ``now`` is an injected timestamp on the same numeric scale as the
        timestamps recorded via :meth:`record`. Over-limit / cooldown
        rejections carry a handoff-to-human recommendation in ``reason``.
        """
        allowed, code, reason = _gate(state, now)
        return {'allowed': allowed, 'reason_code': code, 'reason': reason}

    def record(self, state, outcome):
        """State after one diagnosis attempt (new dict; input untouched).

        ``outcome`` is a dict with optional keys: ``ok`` (bool),
        ``tokens`` (int), ``started_at`` / ``ended_at`` (numeric
        timestamps injected by the caller). Missing fields are handled
        honestly: unknown tokens leave the counter unchanged; missing
        timestamps leave the anchors as None.
        """
        return _record_state(state, outcome)


def _cap_of(state, key, default):
    value = state.get(key) if isinstance(state, dict) else None
    return value if type(value) is int else default


def _count_of(state, key):
    value = state.get(key) if isinstance(state, dict) else None
    return value if type(value) is int and value >= 0 else 0


def _gate(state, now):
    """Deterministic limit gate shared by SupervisorLimits.check,
    should_escalate and diagnose. Returns (allowed, reason_code, reason).

    Counter caps always apply; time-based caps apply only when ``now`` and
    the matching state anchors are available. Every rejection carries a
    handoff-to-human recommendation.
    """
    max_calls = _cap_of(state, 'max_calls', DEFAULT_LIMITS['max_calls'])
    max_tokens = _cap_of(state, 'max_tokens', DEFAULT_LIMITS['max_tokens'])
    max_seconds = _cap_of(state, 'max_seconds', DEFAULT_LIMITS['max_seconds'])
    cooldown_seconds = _cap_of(state, 'cooldown_seconds', DEFAULT_LIMITS['cooldown_seconds'])
    max_failures = _cap_of(state, 'max_failures', DEFAULT_LIMITS['max_failures'])
    calls = _count_of(state, 'calls')
    tokens = _count_of(state, 'tokens')
    failures = _count_of(state, 'failures')
    started_at = state.get('started_at') if isinstance(state, dict) else None
    last_end_at = state.get('last_end_at') if isinstance(state, dict) else None

    if calls >= max_calls:
        return (False, 'max_calls',
                'supervisor independent cap reached (max_calls); diagnosis refused; handoff to human recommended')
    if failures >= max_failures:
        return (False, 'max_failures',
                'supervisor independent cap reached (max_failures); diagnosis refused; handoff to human recommended')
    if tokens >= max_tokens:
        return (False, 'max_tokens',
                'supervisor independent cap reached (max_tokens); diagnosis refused; handoff to human recommended')
    if now is not None and last_end_at is not None and now - last_end_at < cooldown_seconds:
        remaining = last_end_at + cooldown_seconds - now
        return (False, 'cooldown',
                f'cooldown active (~{remaining} remaining); diagnosis refused; handoff to human or retry after cooldown recommended')
    if now is not None and started_at is not None and now - started_at >= max_seconds:
        return (False, 'max_seconds',
                'supervisor independent cap reached (max_seconds); diagnosis refused; handoff to human recommended')
    return (True, None, None)


def _record_state(state, outcome):
    if not isinstance(outcome, dict):
        raise ValueError('outcome must be a dict')
    updated = dict(state) if isinstance(state, dict) else {}
    updated['calls'] = _count_of(updated, 'calls') + 1
    if not outcome.get('ok', False):
        updated['failures'] = _count_of(updated, 'failures') + 1
    tokens = outcome.get('tokens')
    if type(tokens) is int and tokens >= 0:
        updated['tokens'] = _count_of(updated, 'tokens') + tokens
    started_at = outcome.get('started_at')
    if type(started_at) in (int, float):
        previous = updated.get('started_at')
        updated['started_at'] = started_at if previous is None else min(previous, started_at)
    ended_at = outcome.get('ended_at')
    if type(ended_at) in (int, float):
        previous = updated.get('last_end_at')
        updated['last_end_at'] = ended_at if previous is None else max(previous, ended_at)
    return updated


def _count_failed_attempts(history):
    count = 0
    for item in history or []:
        if isinstance(item, dict) and (
                item.get('failure_category') or item.get('failed') is True
                or item.get('status') in ('FAILED', 'BLOCKED')):
            count += 1
    return count


def should_escalate(anomalies, history, limits_state, *, now):
    """Deterministic escalation decision from M1 ``detect_anomalies`` results.

    Rules:
    - a single ordinary failure (below the mechanical detection
      thresholds) does not escalate; the original teacher keeps
      self-repairing;
    - anomalies with disposition ``deterministic`` (429 / network / budget
      / environment) never escalate: the deterministic program handles
      them without spending an AI call;
    - ``human`` disposition (CROSS_TASK_SYSTEMIC) never escalates to the
      AI: it goes straight to a human research/permission decision; this
      check runs before the SupervisorLimits gate, so a human handoff
      neither consults nor spends the AI call caps, even when
      ``escalate_candidate`` kinds are present at the same time;
    - ``escalate_candidate`` kinds (REPEATED_ERROR / STAGNATION /
      ORACLE_REPEATED_REJECT) escalate only while ``limits_state`` is
      within the SupervisorLimits caps; over-limit / in-cooldown does not
      escalate and is marked for handoff to human.

    Pure function; a model never decides whether to call itself. Returns
    ``{"escalate": bool, "reason": str, "anomaly_kinds": [...]}``.
    """
    candidates, deterministic, human = [], [], []
    for anomaly in anomalies or []:
        if not isinstance(anomaly, dict):
            continue
        kind = anomaly.get('kind')
        if not kind:
            continue
        disposition = anomaly.get('disposition')
        if disposition == 'escalate_candidate':
            candidates.append(kind)
        elif disposition == 'deterministic':
            deterministic.append(kind)
        elif disposition == 'human':
            human.append(kind)
    kinds = sorted(set(candidates) | set(deterministic) | set(human))
    candidate_kinds = sorted(set(candidates))

    # ``human`` disposition wins over everything, including
    # ``escalate_candidate``: checked before the SupervisorLimits gate,
    # so a human handoff neither consults nor spends the AI call caps.
    if human:
        return {
            'escalate': False,
            'reason': (f'systemic anomaly ({",".join(sorted(set(human)))}) needs a human '
                       'research/permission decision; not escalated to AI diagnosis; handoff to human recommended'),
            'anomaly_kinds': kinds,
        }
    if not candidate_kinds:
        if deterministic:
            return {
                'escalate': False,
                'reason': (f'mechanical anomaly ({",".join(sorted(set(deterministic)))}) handled by the '
                           'deterministic program (backoff / defer / reset); no AI diagnosis call spent'),
                'anomaly_kinds': kinds,
            }
        if _count_failed_attempts(history):
            return {
                'escalate': False,
                'reason': 'ordinary failure (below anomaly thresholds); no escalation candidate; original teacher continues self-repair',
                'anomaly_kinds': kinds,
            }
        return {'escalate': False, 'reason': 'no anomaly and no failure event', 'anomaly_kinds': []}

    allowed, _code, reason = _gate(limits_state, now)
    if not allowed:
        return {
            'escalate': False,
            'reason': f'escalation candidate present ({",".join(candidate_kinds)}) but {reason}',
            'anomaly_kinds': kinds,
        }
    return {
        'escalate': True,
        'reason': f'escalation candidate anomaly: {",".join(candidate_kinds)}; supervisor independent caps not exceeded',
        'anomaly_kinds': kinds,
    }


def _normalize_result(raw):
    """Validate a diagnose_fn result; return normalized fields or None (invalid).

    A non-empty plain string is accepted as a free-form diagnosis with
    root_cause_category UNKNOWN (nothing is invented). A dict must carry a
    non-empty string ``diagnosis``; unknown or wrong-typed optional fields
    are rejected (invalid structure) rather than guessed.
    """
    if isinstance(raw, str):
        if not raw.strip():
            return None
        return {'diagnosis': raw.strip(), 'root_cause_category': 'UNKNOWN',
                'recovery_suggestions': [], 'takeover_recommended': False,
                'simulated': False, 'model_identity': None, 'cost_tokens': None}
    if not isinstance(raw, dict):
        return None
    diagnosis = raw.get('diagnosis')
    if not isinstance(diagnosis, str) or not diagnosis.strip():
        return None
    category = raw.get('root_cause_category', 'UNKNOWN')
    if not isinstance(category, str) or not category.strip():
        return None
    suggestions = raw.get('recovery_suggestions')
    if suggestions is None:
        suggestions = []
    if not isinstance(suggestions, (list, tuple)) or \
            not all(isinstance(item, str) for item in suggestions):
        return None
    simulated = raw.get('simulated', False)
    if type(simulated) is not bool:
        return None
    takeover = raw.get('takeover_recommended', False)
    if type(takeover) is not bool:
        return None
    model_identity = raw.get('model_identity')
    if model_identity is not None and not isinstance(model_identity, str):
        return None
    cost_tokens = None
    cost = raw.get('cost')
    if isinstance(cost, dict):
        tokens = cost.get('tokens')
        if type(tokens) is int:
            cost_tokens = tokens
    return {'diagnosis': diagnosis.strip(), 'root_cause_category': category.strip(),
            'recovery_suggestions': list(suggestions), 'takeover_recommended': takeover,
            'simulated': simulated, 'model_identity': model_identity,
            'cost_tokens': cost_tokens}


def _finalize_blocked(result, status, reason, category, limits_state):
    result['status'] = status
    result['reason'] = reason
    result['diagnosis'] = f'diagnosis not executed: {reason}'
    result['root_cause_category'] = category
    result['recovery_suggestions'] = ['handoff to human (supervisor cannot proceed on its own)']
    if limits_state is not None:
        result['limits_state'] = limits_state
    return result


def _finalize_failed(result, status, reason, category, limits_state, now):
    result['status'] = status
    result['reason'] = reason
    result['diagnosis'] = f'diagnosis failed: {reason}'
    result['root_cause_category'] = category
    result['recovery_suggestions'] = ['handoff to human (supervisor cannot recover; no silent retry)']
    if limits_state is not None:
        result['limits_state'] = _record_state(
            limits_state, {'ok': False, 'tokens': None, 'started_at': now, 'ended_at': now})
    return result


def diagnose(context, *, diagnose_fn, budget=None, limits_state=None, now=None):
    """Run one supervised diagnosis call behind the guards.

    Order: SupervisorLimits gate -> shared budget reservation
    (``ModelBudget.reserve`` semantics: one reservation per invocation,
    including failed ones, shared with the ordinary teacher through
    ``max_total_calls`` / the HTTP ledger) -> ``diagnose_fn`` on the
    ``public_feedback``-projected context (private Oracle and credential
    fields stripped recursively; dicts, lists and tuples covered) ->
    structured result. A refused reservation (limits
    or budget) skips the callable entirely. On callable error or an
    invalid result there is no hidden retry: a failure diagnosis with a
    handoff-to-human recommendation is returned instead.

    ``diagnose_fn`` is injected by the caller (this milestone: a simulated
    model; a real channel is injected only after user approval). The
    ``simulated`` flag reflects the declaration on the returned result —
    a simulated callable must declare ``simulated: True``. Unknown costs
    are recorded as None, never invented. ``training_eligible`` is always
    False; formal training admission and export stay closed.
    """
    if not isinstance(context, dict):
        raise ValueError('context must be a dict')
    if not callable(diagnose_fn):
        raise ValueError('diagnose_fn must be callable')
    projected = _strip_credentials(_strip_oracle_private(public_feedback(context)))
    result = {
        'version': DIAGNOSIS_VERSION,
        'source': 'supervisor_diagnosis',
        'status': 'ok',
        'reason': None,
        'simulated': False,
        'model_identity': None,
        'diagnosis': '',
        'root_cause_category': 'UNKNOWN',
        'recovery_suggestions': [],
        'takeover_recommended': False,
        'cost': {'calls': 0, 'tokens': None},
        'training_eligible': False,
    }
    if limits_state is not None:
        allowed, _code, reason = _gate(limits_state, now)
        if not allowed:
            return _finalize_blocked(result, 'limits_blocked', reason,
                                     'CONFIGURATION_BLOCKED', limits_state)
    if budget is not None:
        attempt_id = 'supervisor-diagnosis:' + digest(projected)
        reservation = budget.reserve(attempt_id)
        if not reservation.get('allowed'):
            result['reservation'] = reservation.get('reservation')
            return _finalize_blocked(
                result, 'budget_blocked',
                (reservation.get('reason') or 'model budget reservation refused')
                + '; handoff to human recommended',
                'BUDGET_EXHAUSTED', limits_state)
        result['reservation'] = reservation.get('reservation')
    try:
        raw = diagnose_fn(projected)
    except Exception as error:
        envelope = failure(error, stage='supervisor_diagnosis')
        result['cost'] = {'calls': 1, 'tokens': None}
        return _finalize_failed(
            result, 'diagnosis_error',
            f'diagnosis call raised: {envelope.get("reason")}; no hidden retry; handoff to human recommended',
            'UNKNOWN', limits_state, now)
    normalized = _normalize_result(raw)
    if normalized is None:
        result['cost'] = {'calls': 1, 'tokens': None}
        return _finalize_failed(
            result, 'invalid_result',
            'diagnosis result structure invalid (missing diagnosis or wrong field types); no hidden retry; handoff to human recommended',
            'UNKNOWN', limits_state, now)
    cost_tokens = normalized.pop('cost_tokens')
    result.update(normalized)
    result['status'] = 'ok'
    result['reason'] = None
    result['cost'] = {'calls': 1, 'tokens': cost_tokens}
    if limits_state is not None:
        result['limits_state'] = _record_state(
            limits_state, {'ok': True, 'tokens': cost_tokens,
                           'started_at': now, 'ended_at': now})
    return result


def label_trajectory(segments):
    """Label trajectory segments with their source, preserving originals.

    Every segment is a dict whose ``source`` must be one of
    ``TRAJECTORY_SOURCES``. A segment flagged as a supervisor takeover
    (``takeover: True`` or ``takeover_by: 'supervisor'``) must be labeled
    ``supervisor_takeover``: a takeover segment mislabeled as ``teacher``
    (or any other source) raises ValueError — a high-level model repair
    must never pass as the original teacher's independent completion.
    All original fields (raw failure, teacher actions, validator
    feedback, diagnosis, corrective action, handoff boundaries, model
    identity, actual cost) are preserved verbatim in the returned
    copies; inputs are never mutated.
    """
    if not isinstance(segments, (list, tuple)):
        raise ValueError('segments must be a list')
    labeled = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise ValueError(f'segment {index} must be a dict')
        source = segment.get('source')
        if source not in TRAJECTORY_SOURCES:
            raise ValueError(
                f'segment {index}: source {source!r} must be one of {list(TRAJECTORY_SOURCES)}')
        is_takeover = segment.get('takeover') is True or \
            segment.get('takeover_by') == 'supervisor'
        if is_takeover and source != 'supervisor_takeover':
            raise ValueError(
                f'segment {index}: supervisor takeover segment mislabeled as {source!r}; '
                'must be supervisor_takeover (high-level model repair is not independent teacher completion)')
        labeled.append(dict(segment))
    return labeled
