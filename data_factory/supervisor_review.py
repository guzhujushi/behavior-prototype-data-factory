"""M4 — AI primitive review: deterministic per-candidate checks plus an
optional Supervisor analysis over the Gate-1 review packet.

Part of the lightweight AI Supervisor pipeline (long-running restricted
trial production). Principles: deterministic programs first; ordinary
models do routine production; the high-level model handles complex
anomalies; humans own research and permission decisions.

What this module does:

- ``deterministic_checks`` is a pure check over one review-packet entry:
  evidence digest form and completeness, test evidence presence, version
  / parent ID, contamination state (clean / bounded-evidence / other) and
  license state (REVIEW_REQUIRED / hard block / cleared). Missing fields
  are reported UNVERIFIED or BLOCKED as found — never guessed or filled
  in. It never reads a Store and never calls a model.
- ``review_candidate`` runs the deterministic checks first. A hard block
  (a BLOCKED check) short-circuits to RECOMMEND_REJECT or
  NEEDS_USER_DECISION by block type without calling ``diagnose_fn``.
  Otherwise the optional injected ``diagnose_fn`` analyzes contract
  consistency, independent reuse value, evidence sufficiency and residual
  risk; its input passes through
  ``common/feedback.public_feedback`` plus the M2 credential and
  private-Oracle projections (reused, not re-implemented), and any
  evidence reference it cites must exactly match one of the entry's
  collected evidence references (no invented references).
- The recommendation is always capped by the deterministic checks:
  RECOMMEND_PROMOTE is impossible while any check is UNVERIFIED or
  BLOCKED, and it is downgraded to REQUEST_EVIDENCE when the analysis
  cites no actual evidence. Every result is advisory:
  ``requires_human_signoff`` is always True.
- This module never calls ``primitive_ingest.promote`` (it does not
  import it), never constructs ``HumanReviewer`` / ``TrustedProgram``,
  never writes Store promotion records, never issues network or teacher
  calls, and never reads ``configs/.env``. ``training_eligible`` is
  always False; formal training admission/export stays closed.

Entrusted (delegated) automatic promotion is a separate design and is
deliberately out of scope for this milestone: this module only produces
structured review recommendations for human sign-off.
"""
import re

from .common.feedback import failure, public_feedback
from .supervisor_diagnosis import _strip_credentials, _strip_oracle_private

RECOMMENDATIONS = (
    'RECOMMEND_PROMOTE',
    'RESTRICTED_DOMAIN_NEW_VERSION',
    'REQUEST_EVIDENCE',
    'RECOMMEND_REJECT',
    'NEEDS_USER_DECISION',
)

__all__ = (
    'RECOMMENDATIONS',
    'DEFAULT_REVIEW_SCOPE',
    'deterministic_checks',
    'review_candidate',
    'review_packet',
)

# Default applicable scope when the entry carries none (D2 scope for the
# Gate-1 candidates: local research and research reuse).
DEFAULT_REVIEW_SCOPE = '本地研究与研究复用'

# Same digest shape as ``common.schema.digest`` output and M3's
# ``_DIGEST_PATTERN``.
_DIGEST_RE = re.compile(r'[0-9a-f]{64}')

# The contamination gate recognizes only clean and bounded-evidence
# branches; any other state is unaccepted.
_CLEAN_CONTAMINATION = frozenset({'CLEAN', 'CLEARED'})
_BOUNDED_CONTAMINATION = frozenset({'SATISFIED_BOUNDED_STANDARD'})

# Accepted license states. REVIEW_REQUIRED is a pending human judgment:
# neither cleared nor a hard block.
_CLEAN_LICENSE = frozenset({'CLEARED', 'CLEAN', 'APPROVED'})
_HARD_BLOCK_LICENSE = frozenset({'HARD_BLOCK', 'HARD_BLOCKED', 'BLOCKED', 'REJECTED'})

# Analysis status vocabularies (fail-closed: unknown values are invalid).
_CONTRACT_STATUSES = ('consistent', 'inconsistent', 'unknown')
_REUSE_STATUSES = ('independent', 'doubtful', 'unknown')
_SUFFICIENCY_STATUSES = ('sufficient', 'insufficient', 'unknown')

# BLOCKED checks that map to RECOMMEND_REJECT (broken evidence, failed
# tests, unaccepted contamination branch); the remaining BLOCKED checks
# (license hard block, version lineage) map to NEEDS_USER_DECISION
# because those judgments belong to humans.
_REJECT_CHECK_IDS = frozenset({'digest_evidence', 'test_evidence', 'contamination'})


def _is_digest(value):
    return isinstance(value, str) and _DIGEST_RE.fullmatch(value) is not None


def _is_nonneg_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _check_digest_evidence(entry):
    missing, malformed, mismatched = [], [], []
    for name in ('candidate_sha256', 'execution_row_digest', 'provider_digest'):
        value = entry.get(name)
        if value is None:
            missing.append(name)
        elif not _is_digest(value):
            malformed.append(name)
    candidate_id = entry.get('candidate_id')
    if candidate_id is None:
        missing.append('candidate_id')
    elif not isinstance(candidate_id, str) or not candidate_id:
        malformed.append('candidate_id')
    for name in ('symbol', 'restricted_domain'):
        value = entry.get(name)
        if value is None:
            missing.append(name)
        elif not isinstance(value, str) or not value:
            malformed.append(name)
    decision = entry.get('review_decision')
    if decision is None:
        missing.append('review_decision')
    elif not isinstance(decision, dict):
        malformed.append('review_decision')
    top_sha = entry.get('candidate_sha256')
    for block_name in ('license_evidence', 'reuse_evidence'):
        block = entry.get(block_name)
        if not isinstance(block, dict):
            missing.append(block_name)
            if block_name == 'license_evidence':
                missing.append('license_evidence.license_sha256')
            missing.append(f'{block_name}.candidate_id')
            missing.append(f'{block_name}.candidate_record_sha256')
            continue
        block_id = block.get('candidate_id')
        if block_id is None:
            missing.append(f'{block_name}.candidate_id')
        elif not isinstance(block_id, str) or not block_id:
            malformed.append(f'{block_name}.candidate_id')
        elif isinstance(candidate_id, str) and block_id != candidate_id:
            mismatched.append(f'{block_name}.candidate_id != candidate_id')
        record = block.get('candidate_record_sha256')
        if record is None:
            missing.append(f'{block_name}.candidate_record_sha256')
        elif not _is_digest(record):
            malformed.append(f'{block_name}.candidate_record_sha256')
        elif _is_digest(top_sha) and record != top_sha:
            mismatched.append(f'{block_name}.candidate_record_sha256 != candidate_sha256')
    license_block = entry.get('license_evidence')
    if isinstance(license_block, dict):
        value = license_block.get('license_sha256')
        if value is None:
            missing.append('license_evidence.license_sha256')
        elif not _is_digest(value):
            malformed.append('license_evidence.license_sha256')
    reuse = entry.get('reuse_evidence')
    reuse_source_sha = None
    if isinstance(reuse, dict):
        value = reuse.get('source_sha256')
        if value is None:
            missing.append('reuse_evidence.source_sha256')
        elif not _is_digest(value):
            malformed.append('reuse_evidence.source_sha256')
        else:
            reuse_source_sha = value
    source = entry.get('source')
    first_source_sha = None
    if source is None:
        missing.append('source')
    elif not isinstance(source, (list, tuple)) or not source:
        malformed.append('source')
    else:
        for index, row in enumerate(source):
            if not isinstance(row, dict) or not _is_digest(row.get('sha256')):
                malformed.append(f'source[{index}].sha256')
        first_row = source[0]
        if isinstance(first_row, dict) and _is_digest(first_row.get('sha256')):
            first_source_sha = first_row.get('sha256')
    if reuse_source_sha is not None and first_source_sha is not None \
            and first_source_sha != reuse_source_sha:
        mismatched.append('source[0].sha256 != reuse_evidence.source_sha256')
    bounded = entry.get('bounded_objects')
    if isinstance(bounded, dict):
        for key in bounded:
            if not _is_digest(key):
                malformed.append(f'bounded_objects key {key!r}')
    if malformed:
        return {'id': 'digest_evidence', 'status': 'BLOCKED',
                'detail': 'malformed digest field(s): ' + ', '.join(malformed)}
    if mismatched:
        return {'id': 'digest_evidence', 'status': 'BLOCKED',
                'detail': 'evidence summary does not match candidate: ' + '; '.join(mismatched)}
    if missing:
        return {'id': 'digest_evidence', 'status': 'UNVERIFIED',
                'detail': 'missing evidence digest field(s): ' + ', '.join(missing)}
    return {'id': 'digest_evidence', 'status': 'PASS',
            'detail': 'candidate_id/symbol/restricted_domain/review_decision '
                      'and candidate/execution_row/provider digests present, '
                      'well-formed and consistent; license/reuse evidence '
                      'bindings hold; source rows well-formed, source[0] '
                      'bound to reuse_evidence.source_sha256'}


def _check_test_evidence(entry):
    blocked, unverified = [], []
    behavior = entry.get('behavior')
    if not isinstance(behavior, dict):
        unverified.append('behavior missing')
    else:
        total, failed = behavior.get('total'), behavior.get('failed')
        if not _is_nonneg_int(total) or not _is_nonneg_int(failed):
            unverified.append('behavior.total/behavior.failed missing or malformed')
        elif failed > 0:
            blocked.append(f'{failed} bounded check(s) failed')
        elif total == 0:
            unverified.append('no bounded test cases recorded')
    mutation = entry.get('mutation')
    if not isinstance(mutation, dict):
        unverified.append('mutation result missing (no negative control)')
    elif not isinstance(mutation.get('detected'), bool):
        unverified.append('mutation.detected missing or malformed')
    elif mutation['detected'] is False:
        blocked.append('negative control not detected (mutation left the test suite unchanged)')
    if blocked:
        return {'id': 'test_evidence', 'status': 'BLOCKED', 'detail': '; '.join(blocked)}
    if unverified:
        return {'id': 'test_evidence', 'status': 'UNVERIFIED', 'detail': '; '.join(unverified)}
    return {'id': 'test_evidence', 'status': 'PASS',
            'detail': f"{behavior['total']} bounded check(s) passed and negative control detected"}


def _check_version_parent(entry):
    contract = entry.get('original_contract')
    if not isinstance(contract, dict):
        return {'id': 'version_parent', 'status': 'UNVERIFIED',
                'detail': 'original_contract missing'}
    revision = contract.get('revision')
    if revision is None:
        return {'id': 'version_parent', 'status': 'UNVERIFIED',
                'detail': 'original_contract.revision missing'}
    if not _is_nonneg_int(revision):
        return {'id': 'version_parent', 'status': 'BLOCKED',
                'detail': f'revision {revision!r} is not a nonnegative integer'}
    parent = entry.get('parent_id')
    if parent is None:
        parent = entry.get('parent_candidate_id')
    candidate_id = entry.get('candidate_id')
    if revision == 0:
        if parent is None:
            return {'id': 'version_parent', 'status': 'PASS',
                    'detail': 'initial version (revision 0); no parent ID required'}
        if not _is_digest(parent) or (isinstance(candidate_id, str) and parent == candidate_id):
            return {'id': 'version_parent', 'status': 'BLOCKED',
                    'detail': f'parent ID {parent!r} malformed or equals candidate_id'}
        return {'id': 'version_parent', 'status': 'PASS',
                'detail': 'initial version with registered parent ID'}
    if parent is None:
        return {'id': 'version_parent', 'status': 'BLOCKED',
                'detail': f'revision {revision} requires a registered parent ID (D2) but none is present'}
    if not _is_digest(parent) or (isinstance(candidate_id, str) and parent == candidate_id):
        return {'id': 'version_parent', 'status': 'BLOCKED',
                'detail': f'parent ID {parent!r} malformed or equals candidate_id'}
    return {'id': 'version_parent', 'status': 'PASS',
            'detail': f'revision {revision} with valid parent ID'}


def _check_contamination(entry):
    bounded = entry.get('bounded_objects')
    decisions = []
    if isinstance(bounded, dict):
        for obj in bounded.values():
            if isinstance(obj, dict) and obj.get('kind') == 'contamination':
                decisions.append(obj)
    if not decisions:
        return {'id': 'contamination', 'status': 'UNVERIFIED',
                'detail': 'no contamination decision evidence in bounded_objects'}
    statuses = [obj.get('status') for obj in decisions]
    accepted = _CLEAN_CONTAMINATION | _BOUNDED_CONTAMINATION
    if all(status in accepted for status in statuses):
        if any(status in _CLEAN_CONTAMINATION for status in statuses):
            return {'id': 'contamination', 'status': 'PASS',
                    'detail': 'contamination evidence clean'}
        return {'id': 'contamination', 'status': 'PASS',
                'detail': 'contamination evidence satisfies the bounded standard '
                          '(SATISFIED_BOUNDED_STANDARD); disclosed gaps remain, full-history '
                          'cleanliness is not claimed'}
    if any(status is None for status in statuses):
        return {'id': 'contamination', 'status': 'UNVERIFIED',
                'detail': 'contamination decision present but status missing'}
    return {'id': 'contamination', 'status': 'BLOCKED',
            'detail': 'contamination gate accepts only clean or bounded-evidence branches; '
                      'found status(es): ' + ', '.join(str(status) for status in statuses)}


def _check_license(entry):
    block = entry.get('license_evidence')
    if not isinstance(block, dict):
        return {'id': 'license', 'status': 'UNVERIFIED', 'detail': 'license_evidence missing'}
    status = block.get('status')
    if status is None:
        return {'id': 'license', 'status': 'UNVERIFIED',
                'detail': 'license_evidence.status missing'}
    if status in _HARD_BLOCK_LICENSE:
        return {'id': 'license', 'status': 'BLOCKED',
                'detail': f'license hard block (status={status}); promotion blocked pending '
                          'a human license decision'}
    if status in _CLEAN_LICENSE:
        return {'id': 'license', 'status': 'PASS', 'detail': f'license cleared (status={status})'}
    if status == 'REVIEW_REQUIRED':
        obligations = block.get('obligations')
        text = ''
        if isinstance(obligations, (list, tuple)) and obligations:
            text = ' obligations: ' + '; '.join(str(item) for item in obligations)
        return {'id': 'license', 'status': 'UNVERIFIED',
                'detail': 'license review required (status=REVIEW_REQUIRED); human license '
                          'judgment pending' + text}
    return {'id': 'license', 'status': 'UNVERIFIED',
            'detail': f'unrecognized license status {status!r}; reported as found'}


def deterministic_checks(packet_entry: dict) -> dict:
    """Pure deterministic check of one Gate-1 review-packet entry.

    Checks evidence digest form/completeness, test evidence presence,
    version / parent ID, contamination state and license state. Returns
    ``{"candidate_id": ..., "checks": [{"id", "status", "detail"}],
    "hard_blocked": bool}`` where status is PASS, BLOCKED or UNVERIFIED.
    Missing fields are reported honestly; nothing is guessed or filled
    in. No Store access, no model call.
    """
    if not isinstance(packet_entry, dict):
        raise ValueError('packet_entry must be a dict')
    checks = (
        _check_digest_evidence(packet_entry),
        _check_test_evidence(packet_entry),
        _check_version_parent(packet_entry),
        _check_contamination(packet_entry),
        _check_license(packet_entry),
    )
    hard_blocked = any(check['status'] == 'BLOCKED' for check in checks)
    return {'candidate_id': packet_entry.get('candidate_id'),
            'checks': list(checks),
            'hard_blocked': hard_blocked}


def _entry_scope(entry):
    decision = entry.get('review_decision')
    if isinstance(decision, dict):
        scope = decision.get('scope')
        if isinstance(scope, str) and scope.strip():
            return scope
    license_block = entry.get('license_evidence')
    if isinstance(license_block, dict):
        for key in ('distribution_scope', 'intended_use'):
            value = license_block.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return DEFAULT_REVIEW_SCOPE


def _collect_available_refs(entry):
    """Evidence references that literally exist in the entry (digests and
    evidence file paths); nothing is invented."""
    refs = []

    def add(value):
        if isinstance(value, str) and _DIGEST_RE.fullmatch(value) and value not in refs:
            refs.append(value)

    for key in ('candidate_sha256', 'execution_row_digest', 'provider_digest'):
        add(entry.get(key))
    for section in ('license_evidence', 'reuse_evidence'):
        block = entry.get(section)
        if isinstance(block, dict):
            for key in ('candidate_record_sha256', 'license_sha256', 'source_sha256'):
                add(block.get(key))
    source = entry.get('source')
    if isinstance(source, (list, tuple)):
        for row in source:
            if isinstance(row, dict):
                add(row.get('sha256'))
    bounded = entry.get('bounded_objects')
    if isinstance(bounded, dict):
        for key in bounded:
            add(key)
    for section in ('license_evidence', 'reuse_evidence'):
        block = entry.get(section)
        if isinstance(block, dict):
            for key in ('license_file', 'source_file'):
                value = block.get(key)
                if isinstance(value, str) and value and value not in refs:
                    refs.append(value)
    return refs


def _normalize_analysis(raw):
    if not isinstance(raw, dict):
        return None, 'analysis result must be a dict'
    analysis = {}
    for key, vocabulary in (('contract_consistency', _CONTRACT_STATUSES),
                            ('reuse_value', _REUSE_STATUSES),
                            ('evidence_sufficiency', _SUFFICIENCY_STATUSES)):
        value = raw.get(key)
        if isinstance(value, dict):
            status, notes = value.get('status'), value.get('notes')
        elif isinstance(value, str):
            status, notes = value, None
        else:
            status, notes = None, None
        if status not in vocabulary:
            return None, f'{key}.status must be one of {list(vocabulary)}'
        analysis[key] = {'status': status,
                         'notes': notes if isinstance(notes, str) else ''}
    risks = raw.get('residual_risks', [])
    if not isinstance(risks, (list, tuple)) \
            or not all(isinstance(risk, str) for risk in risks):
        return None, 'residual_risks must be a list of strings'
    fatal = raw.get('fatal_risk', False)
    if not isinstance(fatal, bool):
        return None, 'fatal_risk must be a bool'
    recommendation = raw.get('recommendation')
    if recommendation is not None and recommendation not in RECOMMENDATIONS:
        return None, f'recommendation must be one of {list(RECOMMENDATIONS)}'
    refs = raw.get('evidence_refs', [])
    if not isinstance(refs, (list, tuple)) \
            or not all(isinstance(ref, str) for ref in refs):
        return None, 'evidence_refs must be a list of strings'
    simulated = raw.get('simulated', False)
    if not isinstance(simulated, bool):
        return None, 'simulated must be a bool'
    return dict(analysis, residual_risks=list(risks), fatal_risk=fatal,
                recommendation=recommendation, evidence_refs=list(refs),
                simulated=simulated), None


def _blocked_recommendation(det):
    blocked = {check['id'] for check in det['checks'] if check['status'] == 'BLOCKED'}
    if blocked & _REJECT_CHECK_IDS:
        return 'RECOMMEND_REJECT'
    return 'NEEDS_USER_DECISION'


def _no_analysis_recommendation(det):
    unverified = {check['id'] for check in det['checks']
                  if check['status'] == 'UNVERIFIED'}
    if not unverified:
        # All deterministic checks pass but no AI analysis ran: the
        # review is incomplete, a human must decide.
        return 'NEEDS_USER_DECISION'
    if 'license' in unverified:
        # License judgment is a human permission decision.
        return 'NEEDS_USER_DECISION'
    return 'REQUEST_EVIDENCE'


def _analysis_recommendation(det, analysis, cited_refs):
    contract = analysis['contract_consistency']['status']
    reuse = analysis['reuse_value']['status']
    sufficiency = analysis['evidence_sufficiency']['status']
    if contract == 'inconsistent':
        label = 'RECOMMEND_REJECT'
    elif analysis['fatal_risk']:
        label = 'NEEDS_USER_DECISION'
    elif contract == 'unknown' or reuse == 'unknown' or sufficiency == 'unknown':
        label = 'NEEDS_USER_DECISION'
    elif reuse == 'doubtful' or sufficiency == 'insufficient':
        label = 'REQUEST_EVIDENCE'
    elif analysis['recommendation'] in ('RECOMMEND_REJECT',
                                        'NEEDS_USER_DECISION',
                                        'REQUEST_EVIDENCE'):
        label = analysis['recommendation']
    elif analysis['recommendation'] == 'RESTRICTED_DOMAIN_NEW_VERSION' \
            and cited_refs:
        label = 'RESTRICTED_DOMAIN_NEW_VERSION'
    elif cited_refs:
        label = 'RECOMMEND_PROMOTE'
    else:
        label = 'REQUEST_EVIDENCE'
    unverified = {check['id'] for check in det['checks']
                  if check['status'] == 'UNVERIFIED'}
    if unverified and label in ('RECOMMEND_PROMOTE', 'RESTRICTED_DOMAIN_NEW_VERSION'):
        label = 'NEEDS_USER_DECISION' if 'license' in unverified else 'REQUEST_EVIDENCE'
    return label


def review_candidate(packet_entry: dict, *, diagnose_fn=None) -> dict:
    """Review one Gate-1 review-packet entry.

    Deterministic checks run first; a hard block returns
    RECOMMEND_REJECT or NEEDS_USER_DECISION by block type without
    calling ``diagnose_fn``. Otherwise the optional injected
    ``diagnose_fn`` (simulated in tests; a real channel only after user
    approval) analyzes contract consistency, independent reuse value,
    evidence sufficiency and residual risk behind a
    ``common/feedback.public_feedback`` projection. Returns
    ``{"candidate_id", "recommendation" (one of RECOMMENDATIONS),
    "deterministic", "analysis" (four dimensions or None),
    "evidence_refs", "scope", "simulated", "requires_human_signoff":
    True, "training_eligible": False}``. RECOMMEND_PROMOTE and
    RESTRICTED_DOMAIN_NEW_VERSION require actual cited evidence,
    otherwise they are downgraded to REQUEST_EVIDENCE. This function
    never calls ``primitive_ingest.promote``, never constructs a
    HumanReviewer and never writes Store promotion records.
    """
    if not isinstance(packet_entry, dict):
        raise ValueError('packet_entry must be a dict')
    if diagnose_fn is not None and not callable(diagnose_fn):
        raise ValueError('diagnose_fn must be callable')
    det = deterministic_checks(packet_entry)
    result = {
        'candidate_id': det['candidate_id'],
        'recommendation': None,
        'deterministic': det,
        'analysis': None,
        'evidence_refs': [],
        'scope': _entry_scope(packet_entry),
        'simulated': False,
        'analysis_status': 'not_requested',
        'requires_human_signoff': True,
        'training_eligible': False,
    }
    available_refs = _collect_available_refs(packet_entry)
    if det['hard_blocked']:
        result['analysis_status'] = 'skipped_hard_block'
        result['evidence_refs'] = available_refs
        result['recommendation'] = _blocked_recommendation(det)
        return result
    if diagnose_fn is None:
        result['evidence_refs'] = available_refs
        result['recommendation'] = _no_analysis_recommendation(det)
        return result
    projected = _strip_credentials(_strip_oracle_private(public_feedback(packet_entry)))
    try:
        raw = diagnose_fn(projected)
    except Exception as error:
        envelope = failure(error, stage='supervisor_review')
        result['analysis_status'] = 'error'
        result['analysis_error'] = str(envelope.get('reason') or error)
        result['evidence_refs'] = available_refs
        result['recommendation'] = _no_analysis_recommendation(det)
        return result
    analysis, problem = _normalize_analysis(raw)
    if problem is not None:
        result['analysis_status'] = 'invalid_result'
        result['analysis_error'] = problem
        result['evidence_refs'] = available_refs
        result['recommendation'] = _no_analysis_recommendation(det)
        return result
    result['analysis'] = {
        'contract_consistency': analysis['contract_consistency'],
        'reuse_value': analysis['reuse_value'],
        'evidence_sufficiency': analysis['evidence_sufficiency'],
        'residual_risks': list(analysis['residual_risks']),
    }
    result['simulated'] = analysis['simulated']
    cited = []
    for ref in analysis['evidence_refs']:
        if ref in available_refs and ref not in cited:
            cited.append(ref)
    result['evidence_refs'] = cited
    result['analysis_status'] = 'ok'
    result['recommendation'] = _analysis_recommendation(det, analysis, cited)
    return result


def review_packet(packet, *, diagnose_fn=None) -> dict:
    """Review every candidate in a Gate-1 review packet.

    The packet must be a dict whose ``items`` is a list of dicts each
    carrying a nonempty string ``candidate_id``; any structural violation
    raises ValueError (no partial result is ever returned). Returns
    ``{"total": int, "by_recommendation": {label: count},
    "results": [...], "auto_promoted": 0,
    "requires_human_signoff": True}``; nothing is auto-promoted.
    """
    if not isinstance(packet, dict):
        raise ValueError('packet must be a dict')
    items = packet.get('items')
    if not isinstance(items, list):
        raise ValueError("packet 'items' must be a list")
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f'packet items[{index}] must be a dict')
        candidate_id = item.get('candidate_id')
        if not isinstance(candidate_id, str) or not candidate_id:
            raise ValueError(f'packet items[{index}].candidate_id must be a nonempty string')
    if diagnose_fn is not None and not callable(diagnose_fn):
        raise ValueError('diagnose_fn must be callable')
    results = [review_candidate(item, diagnose_fn=diagnose_fn) for item in items]
    counts = {label: 0 for label in RECOMMENDATIONS}
    for result in results:
        counts[result['recommendation']] += 1
    return {
        'total': len(results),
        'by_recommendation': counts,
        'results': results,
        'auto_promoted': 0,
        'requires_human_signoff': True,
    }
