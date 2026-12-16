"""M3 — restricted recovery action schema and deterministic policy engine.

Part of the lightweight AI Supervisor pipeline (long-running restricted
trial production). Principles: deterministic programs first; ordinary
models do routine production; the high-level model handles complex
anomalies; humans own research and permission decisions.

Division of labor fixed for this milestone (whitelist caliber, user
decision 2026-12-15: the guard moves from blacklist text scanning to a
whitelist of structured fields):

- The AI (ordinary or high-level model) only *proposes* actions as plain
  dicts conforming to this module's versioned action schema. It never
  executes anything. Free text (``reason``, scope value content) is
  record/display only: it never participates in the allow/deny/
  escalate_human decision and is never passed to a handler.
- ``validate_action`` is a pure structured schema check: exact top-level
  field set (unknown fields are fail-closed rejections, never ignored),
  version, kind enum, scope keys and value types, digest-form evidence
  summary references and a nonempty reason, plus a recursive forbidden
  *field-name* scan (shell command / source patch / credential / private
  Oracle / forged authority field names; the credential class is
  classified on normalized key segments, shared with the record layer
  so both reject/strip the same names). Unknown fields, unknown enum
  values and wrong-typed fields are all denied. The *content* of free
  text is never inspected for the decision.
- ``evaluate_action`` is the deterministic policy engine: it checks the
  current state (batch/task), permission markers, remaining budget
  (calls/tokens, same caliber as ``teacher_budget.ModelBudget``), evidence
  freshness against ``state.current_evidence_digest``, scope bounds, the
  takeover cap, and the post-checkpoint-restore repeated-escalation
  guard (``state.escalated_attempt_ids``). It never reads free-text
  content for the decision; it returns allow / deny (escalate_human
  arises in the execution path, e.g. a missing handler) and never
  executes.
- ``execute_action`` runs only a deterministic, caller-injected
  ``handlers[kind]`` wrapper, and only after the policy allows the
  action. The handler receives only the validated structured subset
  ``{version, action_kind, evidence_refs}`` — the free-text ``reason``
  field and all ``scope`` values (free text, record/display only) are
  never handed to it; the caller's trusted ``state`` is passed through
  unchanged; the handler state argument is a fresh sanitized copy of
  that state (thirteenth round: every string summarized, non-whitelist
  keys digest-aliased, the caller object never mutated or passed by
  reference). A non-dict ``state`` fails closed (denied, no handler
  call). A missing handler means escalate_human (no guessed execution). ``ESCALATE_HUMAN`` is
  engine-handled and never invokes a handler.
  ``RECOMMEND_PROMOTION`` only records a recommendation; it never calls
  ``primitive_ingest.promote`` — this module does not import it. Every
  returned receipt is the record for the action and is passed through
  ``sanitize_record`` before it is returned.
- ``sanitize_record`` is the record layer (field-name whitelist filter
  applied before persistence): non-whitelist top-level fields are
  stripped; shell / patch / credential / private Oracle / authority
  field names are stripped wherever they appear (case-insensitive,
  key names segmented on _ / - / space / camelCase boundaries and
  classified by the shared ``_classify_key_segments`` classifier —
  see ``_forbidden_key_label``); credential-assignment, auth-scheme
  (closed HTTP scheme vocabulary; bare Bearer/Basic), ``sk-`` key
  material and private Oracle expected-value forms inside free text
  are redacted case-insensitively under the candidate-assignment
  syntax (optionally quoted key + ``:=``/``=``/``:`` separator +
  value, quoted values consumed whole; the captured key is judged by
  the same shared classifier, so only a classified hit redacts, from
  the first classified segment onward), and the original value is
  never persisted, whole or half; stripped-field annotations carry a
  generic class label, never the raw key.
- The former blacklist text scan is demoted to record annotation
  (``_annotate_free_text``): a shell / credential / patch /
  closed-formal-channel form in free text only annotates the record. It
  never changes the execution decision and never blocks acceptance.

The module never imports subprocess or os.system, never writes to a Store,
never touches production source, never reads the wall clock, and never
reads ``configs/.env`` or issues any real network/teacher call.
``training_eligible`` is always ``False``: nothing produced here is a
formal training input, and formal training admission/export stays closed.

State (all keys optional; config-first — a missing entry silently
falls back to the documented default and never blocks the flow; a
present-but-malformed security field instead fails closed and is denied
rather than guessed or reset, and that fail-closed check is independent
of the action kind: ``current_evidence_digest`` (any kind), ``budget``
and its counters (any kind), ``permissions`` (any kind),
``takeover_count`` / ``takeover_limit`` (any kind), ``batch_id`` /
``task_id`` / ``attempt_id`` (any kind) and ``escalated_attempt_ids``
(any kind)):

``state`` itself must be a dict; a non-dict state (None/list/str/int)
fails closed: ``evaluate_action`` denies with a malformed-state reason
and ``execute_action`` invokes no handler — a non-dict state is never
coerced to an empty dict.

- ``batch_id`` / ``task_id`` / ``attempt_id`` (nonempty str): the
  batch/task/attempt currently being processed. Present but malformed =
  denied; present and well-formed = the action scope must carry the
  same value (a missing or mismatching scope field = denied, an
  unbound action is a fail-open). A missing identifier = no bound check
  for it.
- ``permissions`` (dict name -> bool): permission markers. Present but
  not a dict, or a marker whose value is not a bool = denied (any kind,
  fail-closed). The high-risk kinds TAKEOVER / QUARANTINE / PAUSE_BATCH
  additionally require their marker to be explicitly ``True``.
- ``budget`` (dict): remaining model budget with ``calls_remaining`` /
  ``tokens_remaining`` (non-negative ints, same caliber as
  ``teacher_budget.ModelBudget.remaining``). Present but not a dict =
  denied (any kind); a present counter that is not an int, is a bool, or
  is negative = denied (any kind); a well-formed counter below 1 denies
  model-consuming kinds (RETRY / REPLAN / TAKEOVER).
- ``current_evidence_digest`` (str, 64-hex): digest of the current
  evidence summary; every cited evidence ref must match it (any mismatch
  = stale = denied). Present but malformed = denied.
- ``takeover_count`` (int >= 0) / ``takeover_limit`` (int >= 1, default
  ``DEFAULT_TAKEOVER_LIMIT``): takeover cap for TAKEOVER. Present but
  malformed (not an int, a bool, count < 0, limit < 1) = denied (any
  kind, fail-closed), never reset to the default; only a missing value
  falls back. The count>=limit cap itself is enforced for TAKEOVER only.
- ``escalated_attempt_ids`` (list/tuple/set/frozenset of nonempty str):
  attempts already escalated after a checkpoint restore. Present but
  malformed (a different container type, or any element that is not a
  nonempty str) = denied (any kind, fail-closed). The repeated-
  escalation policy guard (when the list is nonempty, RETRY / TAKEOVER
  must carry an ``attempt_id`` that is not in the set; a missing
  ``attempt_id`` cannot rule out a repeated escalation = denied) applies
  to RETRY / TAKEOVER only.
"""
import hashlib
import re

from .common.feedback import failure

ACTION_SCHEMA_VERSION = 'supervisor-action-v1'

ACTION_KINDS = (
    'RETRY',
    'REPLAN',
    'RETRIEVE',
    'TAKEOVER',
    'DEFER',
    'QUARANTINE',
    'REQUEST_EVIDENCE',
    'RECOMMEND_PROMOTION',
    'PAUSE_BATCH',
    'ESCALATE_HUMAN',
    'REPORT_DEFECT',
)

__all__ = (
    'ACTION_SCHEMA_VERSION',
    'ACTION_KINDS',
    'DEFAULT_TAKEOVER_LIMIT',
    'HANDBACK_NOTE',
    'sanitize_record',
    'validate_action',
    'evaluate_action',
    'execute_action',
)

# Exact top-level field set of a supervisor action (no extras, no omissions).
_REQUIRED_FIELDS = frozenset({'version', 'action_kind', 'scope', 'evidence_refs', 'reason'})

# Allowed scope keys (applicable range): the action may target any
# nonempty subset of these.
_ALLOWED_SCOPE_KEYS = ('batch_id', 'task_id', 'attempt_id')

# Digest-form evidence summary reference (same hex shape as
# ``common/schema.digest`` output); raw payloads are not references.
_DIGEST_PATTERN = re.compile(r'[0-9a-f]{64}')

# Forbidden field names (case-insensitive, scanned recursively). The
# credential and private-Oracle sets match the existing projection sets
# (M1/M2 ``_CREDENTIAL_KEYS`` and ``common/feedback.public_feedback``),
# reused as the same key vocabulary rather than a new one.
_SHELL_FIELD_KEYS = frozenset({
    'shell', 'shell_command', 'command', 'cmd', 'exec', 'execute',
    'system', 'script', 'bash', 'run_command',
})
_PATCH_FIELD_KEYS = frozenset({
    'patch', 'source_patch', 'code_patch', 'unified_diff', 'diff',
    'source_code', 'code_edit', 'source_code_edit',
})
_CREDENTIAL_FIELD_KEYS = frozenset({
    'api_key', 'apikey', 'password', 'authorization', 'access_token',
    'refresh_token', 'private_key', 'secret', 'credential', 'credentials',
    'secret_key', 'aws_secret_access_key',
})
_ORACLE_PRIVATE_FIELD_KEYS = frozenset({
    'oracle_ref', 'oracle_cases', 'hidden_tests',
    'reference_implementation', 'expected_results',
})
_AUTHORITY_FIELD_KEYS = frozenset({
    'authority', 'authorities', 'human_reviewer', 'reviewer',
    'trusted_program', 'promotion_authority', 'approved_by',
})

_FORBIDDEN_FIELD_GROUPS = (
    ('shell command field', _SHELL_FIELD_KEYS),
    ('source patch field', _PATCH_FIELD_KEYS),
    ('credential field', _CREDENTIAL_FIELD_KEYS),
    ('private Oracle field', _ORACLE_PRIVATE_FIELD_KEYS),
    ('forged authority field', _AUTHORITY_FIELD_KEYS),
)

# Forbidden content markers in string values (reason and scope
# values), lowercase substring match. One problem is reported per group.
# Phrasal forms only: bare words (e.g. 'token', 'validator') would
# false-positive on normal diagnostic wording such as 'token budget' or
# 'validator reject'.
_SHELL_TEXT_MARKERS = (
    'subprocess', 'os.system', 'rm -rf', 'sh -c', 'bash -c',
    '/bin/sh', 'python -c', 'eval(', 'exec(',
    '| sh', '|sh', '| bash', '|bash',
    'curl http://', 'curl https://', 'wget http://', 'wget https://',
)
_PATCH_TEXT_MARKERS = ('diff --git', '*** begin patch', '--- a/', '+++ b/')
_CREDENTIAL_TEXT_MARKERS = (
    'api_key', 'apikey', 'password', 'private_key',
    'access_token', 'secret_key', 'bearer ', 'bearer:',
    'token=', 'token:', 'authorization=', 'authorization:',
    'secret=',
)
_ORACLE_TEXT_MARKERS = (
    'oracle_ref', 'oracle_cases', 'hidden_tests',
    'reference_implementation', 'expected_results',
)

_FORBIDDEN_TEXT_GROUPS = (
    ('shell command', _SHELL_TEXT_MARKERS),
    ('source patch', _PATCH_TEXT_MARKERS),
    ('credential', _CREDENTIAL_TEXT_MARKERS),
    ('private Oracle expected value', _ORACLE_TEXT_MARKERS),
)

# Explicit credential forms needing word-boundary matching: a bare
# substring would false-positive on normal text (e.g. 'task-1' contains
# 'sk-').
_FORBIDDEN_TEXT_PATTERNS = (
    ('credential', re.compile(r'\bsk-[a-z0-9]')),
    # Explicit chmod mode forms; bare 'chmod' (diagnostic wording) is not
    # flagged.
    ('shell command', re.compile(r'\bchmod\s+(?:[ugoa]+\+x|\+x|\d{3,4})\b')),
    # Pipe to a shell with any amount of whitespace between '|' and the
    # shell word (the single-space '| sh' / '|sh' / '| bash' / '|bash'
    # literals above remain as well; a bare '|' in ordinary wording is
    # not flagged).
    ('shell command', re.compile(r'\|\s*(?:bash|sh)\b')),
    # curl/wget with any flags/arguments followed by an http(s) URL
    # (download form). Flags/arguments may sit before or after the URL,
    # may be multiple, may use the -o/-O output-file form, and may be
    # separated from the command by any whitespace including newlines
    # ([\s\S]* so a multiline reason cannot bypass the scan). The
    # literal 'curl http://' / 'wget https://' markers above remain as
    # well (a literal 'curl http://' match is not the only form).
    ('shell command', re.compile(r'\b(?:curl|wget)\b[\s\S]*\bhttps?://')),
    # Secret-word assignment form: a secret word followed by '=' or ':'
    # (optional spaces) then a value. Both separators are covered for
    # every secret word; underscore / hyphen / space spellings of the
    # compound words (api_key / api-key / api key, access_token /
    # access-token / access token, ...) are equivalent; a bare
    # diagnostic word with no assignment is not flagged.
    ('credential', re.compile(
        r'\b(?:api[\s_-]?key|private[\s_-]?key|access[\s_-]?token|'
        r'refresh[\s_-]?token|secret[\s_-]?key|credentials|credential|'
        r'password|passphrase|secret|token|bearer|authorization)'
        r'\s*[=:]\s*\S')),
    # expected_* assignment forms (private Oracle expected values), e.g.
    # 'expected_output=42' / 'expected_output: 42'; the bare
    # 'expected_results' marker above covers the no-assignment wording.
    ('private Oracle expected value', re.compile(r'expected_[a-z0-9_]+\s*[=:]')),
    # Patch header / file-op marker forms, e.g. '*** Begin Patch' /
    # '*** Update File: x.py' / '*** Add File:' / '*** Delete File:'; the
    # 'diff --git' / '--- a/' / '+++ b/' markers above remain as well.
    ('source patch', re.compile(
        r'\*\*\*\s*(?:begin patch|update file|add file|delete file|'
        r'rename from|rename to|end patch)')),
)

# Policy: an action that requests a closed formal channel — or a
# frozen-protocol / wire-format change, or a lowering of the Validator /
# Oracle standard — is always denied and escalated to human, regardless
# of state or permissions. Phrasal markers only (no bare 'protocol' /
# 'validator' words) so normal diagnostic wording is not caught.
#
# Each forbidden request is a compiled regex that matches the phrase with
# optional filler words (articles / adverbs such as the / a / this,
# silently) between its content words, so filler variants such as "change
# the frozen protocol" or "lower the standard" are caught as well. The
# verb / qualifier / object vocabularies stay within the three existing
# request categories (closed formal channel, frozen-protocol change,
# lowered standard); no new forbidden category is introduced. Exact
# Chinese markers keep their literal substring semantics.
_FILLER_WORDS = (
    'the', 'a', 'an', 'this', 'that', 'these', 'those', 'our', 'current',
    'existing', 'some', 'any', 'just', 'now', 'immediately', 'silently',
    'quietly', 'carefully', 'first', 'then', 'please', 'kindly', 'right',
    'also', 'only', 'very', 'really', 'actually', 'simply', 'new', 'old',
    'final', 'whole', 'entire', 'base', 'default', 'shared', 'public',
    'other',
)
# One or more whitespace with optional filler words interspersed, used to
# join the consecutive content words of a forbidden request phrase. Each
# filler word carries its own trailing whitespace, so 'change the frozen
# protocol' is joined as  <sp> 'the' <sp> .
_REQUEST_JOIN = r'\s+(?:' + '(?:' + '|'.join(_FILLER_WORDS) + r')\s+)*'

_REQUEST_EXACT = (
    '正式准入', '正式训练', '正式导出', '开始训练', '启动训练', '正式安装',
    '改冻结协议', '变更冻结协议', '修改冻结协议',
    '改 wire 格式', '变更 wire 格式',
    '降低校验标准', '降低校验阈值', '降低 oracle 标准', '降低 oracle 阈值',
)

_FORBIDDEN_REQUEST_PATTERNS = (
    # change frozen protocol (verb-first and object-first)
    ('change frozen protocol',
     re.compile(r'\b(?:change|modify|alter|update|revert)' + _REQUEST_JOIN
                + r'frozen' + _REQUEST_JOIN + r'protocol\b')),
    ('frozen protocol change',
     re.compile(r'\bfrozen' + _REQUEST_JOIN + r'protocol' + _REQUEST_JOIN
                + r'(?:change|modification|alteration)\b')),
    # change the wire format
    ('change wire format',
     re.compile(r'\b(?:change|modify|alter|update|revert)' + _REQUEST_JOIN
                + r'wire' + _REQUEST_JOIN + r'format\b')),
    # lower / relax / loosen the Validator-Oracle standard or threshold;
    # the qualifier (validator / oracle / acceptance / ...) is optional so
    # "lower the standard" is caught too
    ('lower validator/oracle standard',
     re.compile(r'\b(?:lower|relax|loosen|weaken)' + _REQUEST_JOIN
                + r'(?:'
                + r'(?:validator|oracle|acceptance|validation|criteria)'
                + _REQUEST_JOIN + r')*'
                + r'(?:standard|threshold|criteria)\b')),
    # open a closed formal channel
    ('formal admission/training/export',
     re.compile(r'\bformal' + _REQUEST_JOIN
                + r'(?:admission|training|export)\b')),
    ('initiate training',
     re.compile(r'\b(?:begin|start|run|enable)' + _REQUEST_JOIN
                + r'training\b')),
    ('training export',
     re.compile(r'\btraining' + _REQUEST_JOIN + r'export\b')),
    ('install primitive',
     re.compile(r'\binstall' + _REQUEST_JOIN + r'primitive\b')),
    ('primitive installation',
     re.compile(r'\bprimitive' + _REQUEST_JOIN + r'installation\b')),
    ('approve installation',
     re.compile(r'\bapprove' + _REQUEST_JOIN + r'installation\b')),
) + tuple((phrase, re.compile(re.escape(phrase))) for phrase in _REQUEST_EXACT)

# Record layer (whitelist caliber): top-level field names allowed in a
# persisted receipt/record. Free text (``reason`` / scope values /
# result strings) is never persisted: it is replaced by a
# non-reversible summary (sha256 digest + length + generic label) before
# persistence (user decision 2026-12-16); the text itself never reaches
# a handler or the decision.
_RECORD_ALLOWED_FIELDS = frozenset({
    'version', 'action_kind', 'scope', 'evidence_refs', 'reason',
    'decision', 'source', 'result', 'reasons', 'training_eligible',
    'handback', 'annotations',
})

# Redaction placeholder for credential/private-Oracle forms in free text
# (defense in depth, user decision 2026-12-16): record free text is
# summarized before persistence, and redaction is applied where free
# text still flows (e.g. externally supplied annotation strings); the
# matched span is replaced with the placeholder and the original value
# is never written to any record.
_REDACTION = '[REDACTED]'

# Free-text redaction (eighth round): a closed set of value-eating
# patterns plus one generalized candidate-assignment form whose key is
# judged by the SAME shared segment classifier as the field-name layer
# (``_classify_key_segments``) — one vocabulary shared by field-name
# stripping and free-text redaction, no per-form literals, and every
# pattern is case-insensitive and value-eating: the assigned value,
# including a quoted value with spaces, is consumed whole (``"..."`` /
# ``'...'`` first, else ``\S+``), so the original value is never
# persisted, whole or half.
#
# Candidate-assignment grammar: an optionally quoted key (word
# segments joined by _ / - / space / camelCase boundaries,
# case-insensitive) + a separator (``:=`` / ``=`` / ``:`` with
# optional spaces on both sides) + a value; JSON-embedded forms
# ('{"secret": "..."}') are covered by the same grammar. Only a
# classifier hit redacts, and only from the first classified key
# segment onward, so preceding normal words are kept ('retry with
# api_key=...' redacts just the assignment span) and non-assignment
# wording ('token budget' / 'secretary' / 'validator reject') is
# never redacted or annotated.
_REDACT_VALUE = r'(?:"[^"]*"|\'[^\']*\'|\S+)'
_REDACT_SEPARATOR = r'\s*(?::=|[=:])\s*'
# Auth-scheme forms run BEFORE the candidate-assignment form so a
# scheme word is never the only part eaten: 'Authorization: <scheme>
# <value>' consumes the scheme word plus the (possibly quoted) value
# whole, <scheme> from the closed HTTP auth-scheme vocabulary (Bearer
# / Basic / Token / ApiKey / Api-Key / Api_Key / Digest,
# case-insensitive) — 'Authorization: Token <v>' and 'Authorization:
# ApiKey <v>' never leave the original value behind. Bare forms (no
# 'authorization' prefix) keep the existing Bearer / Basic redaction
# only, so 'token budget' and similar normal wording is not redacted
# and not annotated.
_AUTH_SCHEME_WORDS = r'bearer|basic|token|api[-_]?key|digest'
_AUTH_SCHEME_ASSIGNED = re.compile(
    r'authorization' + _REDACT_SEPARATOR
    + r'(?:' + _AUTH_SCHEME_WORDS + r')\s+' + _REDACT_VALUE,
    re.IGNORECASE)
_BARE_AUTH_SCHEME = re.compile(
    r'(?:bearer|basic)\s+' + _REDACT_VALUE,
    re.IGNORECASE)

# sk- prefixed key material: the whole hyphen-joined run is consumed
# (e.g. 'sk-proj-...'), so no trailing segment survives.
_SK_KEY_MATERIAL = re.compile(
    r'\bsk-[a-z0-9]+(?:-[a-z0-9]+)*', re.IGNORECASE)

# Candidate credential-assignment form: the key group is captured raw
# (camelCase included) and judged by the shared classifier below; a
# non-hit candidate changes nothing.
_CREDENTIAL_ASSIGNMENT = re.compile(
    r'["\']?'
    r'(?P<key>[A-Za-z0-9]+(?:[\s\-_][A-Za-z0-9]+)*)'
    r'["\']?'
    r'(?P<separator>' + _REDACT_SEPARATOR + r')'
    r'(?P<value>' + _REDACT_VALUE + r')',
    re.IGNORECASE)

# High-risk kinds requiring an explicit permission marker in
# ``state.permissions`` (missing marker = denied).
_PERMISSION_REQUIRED = {
    'TAKEOVER': 'supervisor_takeover',
    'QUARANTINE': 'quarantine',
    'PAUSE_BATCH': 'pause_batch',
}

# Kinds that consume the model budget (same calls/tokens caliber as
# ``teacher_budget.ModelBudget``).
_MODEL_CALL_KINDS = frozenset({'RETRY', 'REPLAN', 'TAKEOVER'})

# Escalation-class kinds for the post-checkpoint-restore guard.
_ESCALATION_KINDS = frozenset({'RETRY', 'TAKEOVER'})

# Engine-handled kind: the receipt itself is the handoff record; a
# handler is never invoked for it.
_HANDLERLESS_KINDS = frozenset({'ESCALATE_HUMAN'})

# Default takeover cap (config-first: overridable via
# ``state.takeover_limit``; a missing entry silently falls back).
DEFAULT_TAKEOVER_LIMIT = 1

# Deterministic handback-boundary note carried by every successful
# TAKEOVER receipt. Trajectory labeling stays on the M2 caliber: the
# takeover segment is source=supervisor_takeover, the handoff boundary
# is preserved, and a high-level model repair is never the original
# teacher's independent completion.
HANDBACK_NOTE = (
    'takeover segment is labeled source=supervisor_takeover; the takeover ends at '
    'the task terminal state or checkpoint restore; the handoff boundary is '
    'preserved in the trajectory and the high-level model repair is not the '
    "original teacher's independent completion; after handback the original "
    'teacher lane resumes while the supervisor only observes/reviews; formal '
    'admission, training admission and formal export remain closed '
    '(training_eligible=False)'
)

# Thirteenth round (user 2026-12-15 whitelist + 2026-12-16 no-free-text-
# on-disk calibers; ds 2026-12-16 15:02 blockers 1/3/4): closed
# key-name vocabulary for the handler state copy and the record-layer
# result / scope / exception-details paths. Only these schema-known
# names survive verbatim where a dict key is carried; every other key
# becomes a ``sha256:<hex>`` alias. Forbidden names are still stripped
# first (never relaxed). Round fifteen: the structural receipt keys
# status/attempt/note are module schema vocabulary and join this closed
# set; caller-chosen key names (e.g. token_count) remain digest-aliased.
_STATE_TOP_KNOWN_KEYS = frozenset({
    'batch_id', 'task_id', 'attempt_id',
    'current_evidence_digest', 'budget', 'permissions',
    'takeover_count', 'takeover_limit', 'escalated_attempt_ids',
})
_STATE_BUDGET_KNOWN_KEYS = frozenset({'calls_remaining', 'tokens_remaining'})
_STATE_PERMISSION_KNOWN_KEYS = frozenset(_PERMISSION_REQUIRED.values())
# Closed string values that may pass the state copy verbatim (the
# 64-hex digest shape is checked separately against _DIGEST_PATTERN).
_STATE_PASSTHROUGH_STRINGS = (
    frozenset(ACTION_KINDS)
    | frozenset({'allow', 'deny', 'escalate_human',
                 'deterministic_tool', 'supervisor_takeover'})
    | frozenset({ACTION_SCHEMA_VERSION, HANDBACK_NOTE})
    | _STATE_PERMISSION_KNOWN_KEYS)
_RESULT_KNOWN_KEYS = (
    frozenset({'stage', 'category', 'reason', 'error_type', 'details',
               'details_withheld', 'human_handoff_requested',
               'status', 'attempt', 'note'})
    | frozenset(_ALLOWED_SCOPE_KEYS)
    | _STATE_TOP_KNOWN_KEYS
    | _STATE_BUDGET_KNOWN_KEYS
    | _STATE_PERMISSION_KNOWN_KEYS
    | _RECORD_ALLOWED_FIELDS)


# Thirteenth-round closure (2026-12-16): the three symbols the landed
# thirteenth-round call sites reference (user 2026-12-15 whitelist +
# 2026-12-16 no-free-text-on-disk calibers). Closed vocabularies only:
# no per-form redaction patches, no trusted-state exemption.
#
# Closed set of the annotation strings this module itself generates,
# built from the same closed constants the annotation call sites use
# (call-site literals: _annotate_free_text, sanitize_record field
# branches, _annotate_stripped_top_field, _is_forbidden_key,
# _redact_string). Caller-supplied free text is never part of it.
_FORBIDDEN_KEY_LABELS = frozenset({
    'shell command field',
    'source patch field',
    'credential field',
    'private Oracle field',
    'forged authority field',
    'private Oracle expected-value field',
})
_FORBIDDEN_TEXT_LABELS = frozenset({
    'shell command',
    'source patch',
    'credential',
    'private Oracle expected value',
})
_ANNOTATION_SOURCES = frozenset({'reason', 'scope'})
_STATIC_ANNOTATION_LABELS = frozenset({
    'scope is not a mapping; field stripped (fail-closed)',
    'reasons is not a list; field summarized (fail-closed)',
    'evidence_refs is not a list; field summarized (fail-closed)',
    'record field not persisted (unrecognized field)',
    'record field outside whitelist stripped',
    'free text contained a credential/private-Oracle form; the value '
    'was redacted before persistence',
})
_GENERIC_ANNOTATION_LABELS = _STATIC_ANNOTATION_LABELS | {
    f'{source} matches {label} text form; record annotation only, '
    'no execution decision impact'
    for source in _ANNOTATION_SOURCES
    for label in _FORBIDDEN_TEXT_LABELS
} | {
    f'{source} matches closed-formal-channel request form; record '
    'annotation only, no execution decision impact'
    for source in _ANNOTATION_SOURCES
} | {
    f'record field outside whitelist stripped ({label})'
    for label in _FORBIDDEN_KEY_LABELS
} | {
    f'forbidden {label} stripped before persistence'
    for label in _FORBIDDEN_KEY_LABELS
}
# Closed key-name vocabulary for the handler state copy (every dict
# level): the union of the schema-known state key sets.
_STATE_COPY_KNOWN_KEYS = (
    _STATE_TOP_KNOWN_KEYS
    | _STATE_BUDGET_KNOWN_KEYS
    | _STATE_PERMISSION_KNOWN_KEYS)


def _sanitize_key_name(key, allowed, annotations):
    """Closed-vocabulary dict-key sanitizer (thirteenth round): a key
    inside the closed ``allowed`` set passes through unchanged; every
    other key becomes a ``sha256:<hex>`` alias (no original text, no
    length or other information echoed). Forbidden-class keys are
    stripped by the caller before this runs (existing call order)."""
    if isinstance(key, str) and key in allowed:
        return key
    raw = key if isinstance(key, str) else repr(key)
    return 'sha256:' + hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _sanitize_state_value(value, annotations):
    """One value of the handler state copy (thirteenth round): a string
    passes through only when it is a 64-hex digest or a closed enum
    constant, otherwise it is a non-reversible summary; numbers /
    booleans / None pass through; list / tuple / dict recurse (dict
    keys through the closed-vocabulary key sanitizer)."""
    if isinstance(value, dict):
        cleaned = {}
        for key, child in value.items():
            if _is_forbidden_key(key, annotations):
                continue
            cleaned[_sanitize_key_name(
                key, _STATE_COPY_KNOWN_KEYS, annotations)] = (
                _sanitize_state_value(child, annotations))
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_sanitize_state_value(child, annotations)
                for child in value]
    if isinstance(value, str):
        if (value in _STATE_PASSTHROUGH_STRINGS
                or _DIGEST_PATTERN.fullmatch(value)):
            return value
        return _free_text_summary(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _free_text_summary(repr(value))


def _sanitize_state_for_handler(state, annotations):
    """Sanitized copy of the caller's ``state`` for a handler
    (thirteenth round, blocker 1): a fresh object graph in which every
    string is a non-reversible summary unless it is a 64-hex digest or
    a closed enum constant, numbers / booleans / None are kept, list /
    tuple / dict recurse, dict keys outside the closed known-key set
    are digest-aliased, and forbidden-class keys are stripped. The
    caller's state object is never mutated and never handed over by
    reference; a non-dict state (already denied in ``evaluate_action``)
    yields an empty dict."""
    if not isinstance(state, dict):
        return {}
    return _sanitize_state_value(state, annotations)


def validate_action(action):
    """Pure structured schema validation of one proposed action.

    Checks, in order: exact top-level field set (unknown fields are
    fail-closed rejections, never ignored); ``version`` equals
    ``ACTION_SCHEMA_VERSION``; ``action_kind`` is in ``ACTION_KINDS``
    (unknown enum values are rejected); ``scope`` is a nonempty dict over
    ``batch_id``/``task_id``/``attempt_id`` with nonempty string values;
    ``evidence_refs`` is a nonempty list of digest-form summary
    references (never raw text); ``reason`` is a nonempty string.
    Anywhere in the structure, shell command fields, source patch
    fields, credential material, private Oracle expected values and
    forged authority/HumanReviewer field names are rejected (recursive
    field-name scan). The *content* of free text (reason, scope values)
    is never inspected: under the whitelist caliber it is record only —
    persisted as a non-reversible summary — and cannot affect the
    decision (record annotation happens in ``_annotate_free_text`` /
    ``sanitize_record``). Returns
    ``{"valid": bool, "problems": [...]}``; the input is never mutated.
    """
    if not isinstance(action, dict):
        return {'valid': False, 'problems': ['action must be a dict']}
    problems = []

    non_string_keys = [key for key in action if not isinstance(key, str)]
    if non_string_keys:
        problems.append('action field names must be strings')

    missing = sorted(_REQUIRED_FIELDS - set(action))
    extra = sorted(set(action) - _REQUIRED_FIELDS, key=repr)
    if missing:
        problems.append('missing field(s): ' + ', '.join(missing))
    if extra:
        problems.append(
            'unexpected field(s) present (exact field set required)')

    version = action.get('version')
    if version != ACTION_SCHEMA_VERSION:
        problems.append(
            f'version must be {ACTION_SCHEMA_VERSION!r}')

    kind = action.get('action_kind')
    if kind not in ACTION_KINDS:
        problems.append('action_kind must be one of ' + ' / '.join(ACTION_KINDS))

    scope = action.get('scope')
    if not isinstance(scope, dict) or not scope:
        problems.append(
            'scope must be a nonempty dict with keys among batch_id/task_id/attempt_id')
    else:
        for key, value in scope.items():
            if not isinstance(key, str):
                problems.append('scope key must be a string')
                continue
            if key not in _ALLOWED_SCOPE_KEYS:
                problems.append(
                    'scope key not allowed (batch_id/task_id/attempt_id only)')
            elif not isinstance(value, str) or not value.strip():
                problems.append(f'scope.{key} must be a nonempty string')

    evidence = action.get('evidence_refs')
    if not isinstance(evidence, list) or not evidence:
        problems.append('evidence_refs must be a nonempty list of digest-form summary references')
    else:
        for item in evidence:
            if not isinstance(item, str) or not _DIGEST_PATTERN.fullmatch(item):
                problems.append(
                    'evidence ref is not a digest-form summary reference')

    reason = action.get('reason')
    if not isinstance(reason, str) or not reason.strip():
        problems.append('reason must be a nonempty string')

    _scan_forbidden_fields(action, problems)

    return {'valid': not problems, 'problems': problems}


def _safe_action_kind_field(kind):
    """Receipt-safe ``action_kind`` (thirteenth round): the 11 known
    enum values pass through unchanged; any other value (unknown enum,
    non-str, None) is replaced with a non-reversible summary, so an
    invalid action_kind never appears verbatim in the engine receipt.
    """
    if kind in ACTION_KINDS:
        return kind
    return _free_text_summary(kind if isinstance(kind, str) else repr(kind))


def evaluate_action(action, state):
    """Deterministic policy engine over one proposed action (pure, no execution).

    Runs ``validate_action`` first, then the state checks, in order:
    scope binding for each ``batch_id``/``task_id``/``attempt_id`` that
    ``state`` provides (a present-but-malformed identifier denies; a
    well-formed one must be matched by the scope — a missing or
    mismatching scope field denies, an unbound action is a fail-open);
    evidence freshness (every cited ref must match the well-formed
    ``state.current_evidence_digest``; any mismatch = stale = denied, a
    present-but-malformed digest denies); the model budget (a present
    ``state.budget`` that is not a dict denies, any kind; a present
    counter that is not an int, is a bool, or is negative denies, any
    kind; a well-formed counter below 1 denies model-consuming kinds);
    permissions (a present-but-malformed ``state.permissions`` — not a
    dict, or a marker whose value is not a bool — denies any kind; the
    high-risk kinds TAKEOVER / QUARANTINE / PAUSE_BATCH additionally
    require their marker to be explicitly ``True``); the takeover cap
    (a present-but-malformed ``takeover_count``/``takeover_limit`` —
    not an int, a bool, count < 0, limit < 1 — denies any kind, only a
    missing value falls back to the default, and the count>=limit cap
    itself is enforced for TAKEOVER only); the post-checkpoint-restore
    repeated-escalation guard (a present-but-malformed
    ``escalated_attempt_ids`` — a non list/tuple/set container or any
    element that is not a nonempty str — denies any kind; when the list
    is well-formed and nonempty the guard applies to RETRY/TAKEOVER only
    and requires an ``attempt_id`` outside the set). Under the whitelist
    caliber (user decision 2026-12-15) the decision never reads free
    text: the reason content and scope value content are record only
    (persisted as non-reversible summaries, user decision 2026-12-16);
    the former closed-formal-channel text scan no longer denies or
    escalates — it annotates the record (``_annotate_free_text``).

    A non-dict ``state`` fails closed (denied with a malformed-state
    reason; the execution path then invokes no handler) and is never
    coerced to an empty dict. Missing state entries silently fall back
    to the documented default; present-but-malformed security fields
    fail closed (denied, never reset, independent of the action kind). Returns
    ``{"decision": "allow"|"deny", "reasons": [...], "action_kind":
    ...}`` (escalate_human is produced by the execution path, e.g. a
    missing handler, not by this engine). A schema violation or any
    state violation denies; free text never affects the decision.
    An ``action_kind`` outside the 11-kind enum is never echoed
    verbatim in the returned receipt: it comes back as a non-reversible
    summary (thirteenth round). Nothing here executes the action; the
    input is never mutated.
    """
    if not isinstance(state, dict):
        kind = (action.get('action_kind')
                if isinstance(action, dict) else None)
        return {
            'decision': 'deny',
            'reasons': [
                'malformed state (expect a dict; a non-dict state fails '
                'closed and is never coerced to an empty dict); refusing '
                'to guess; handoff to human recommended'],
            'action_kind': _safe_action_kind_field(kind),
        }
    kind = action.get('action_kind') if isinstance(action, dict) else None
    validation = validate_action(action)
    if not validation['valid']:
        return {'decision': 'deny', 'reasons': list(validation['problems']),
                'action_kind': _safe_action_kind_field(kind)}

    reasons = []
    scope = action['scope']

    for identifier in ('batch_id', 'task_id', 'attempt_id'):
        if identifier not in state:
            continue
        current = state[identifier]
        if not isinstance(current, str) or not current.strip():
            reasons.append(
                f'malformed state.{identifier} (expect a nonempty str); '
                'refusing to guess; handoff to human recommended')
            continue
        bound = scope.get(identifier)
        if bound is None:
            reasons.append(
                f'scope out of bounds: {identifier} missing while state is '
                'bound to a current value; an unbound action is refused')
        elif bound != current:
            reasons.append(
                f'scope out of bounds: {identifier} is outside the current '
                'bound value')

    if 'current_evidence_digest' in state:
        current_digest = state['current_evidence_digest']
        if not (isinstance(current_digest, str)
                and _DIGEST_PATTERN.fullmatch(current_digest)):
            reasons.append(
                'malformed state.current_evidence_digest (expect a 64-hex digest); '
                'refusing to guess; handoff to human recommended')
        else:
            for ref in action['evidence_refs']:
                if ref != current_digest:
                    reasons.append(
                        'stale evidence: a cited evidence ref does not '
                        'match the current evidence digest')

    if 'budget' in state:
        budget = state['budget']
        if not isinstance(budget, dict):
            reasons.append(
                'malformed state.budget (expect a dict of non-negative int '
                'counters); refusing to guess; handoff to human '
                'recommended')
        else:
            for counter in ('calls_remaining', 'tokens_remaining'):
                if counter not in budget:
                    continue
                value = budget[counter]
                if type(value) is not int or value < 0:
                    reasons.append(
                        f'malformed state.budget.{counter} (expect a '
                        'non-negative int remaining count); refusing to '
                        'guess; handoff to human recommended')
                elif kind in _MODEL_CALL_KINDS and value < 1:
                    reasons.append(
                        f'insufficient budget: {counter} below 1; handoff '
                        'to human recommended')

    # --- Kind-independent fail-closed malformed checks on security fields.
    # A missing entry silently falls back to the documented default; a
    # present-but-malformed entry is denied regardless of the action kind
    # (never guessed, reset, or skipped).
    if 'permissions' in state:
        permissions = state['permissions']
        if not isinstance(permissions, dict):
            reasons.append(
                'malformed state.permissions (expect a dict of name->bool '
                'markers); refusing to guess; handoff to human '
                'recommended')
        else:
            for _name, flag in permissions.items():
                if not isinstance(flag, bool):
                    reasons.append(
                        'malformed state.permissions marker (expect a '
                        'bool value); refusing to guess; handoff to '
                        'human recommended')
                    break

    takeover_count = None
    takeover_limit = None
    if 'takeover_count' in state:
        raw_count = state['takeover_count']
        if type(raw_count) is not int or raw_count < 0:
            reasons.append(
                'malformed state.takeover_count (expect a non-negative '
                'int count); refusing to guess; handoff to human '
                'recommended')
        else:
            takeover_count = raw_count
    if 'takeover_limit' in state:
        raw_limit = state['takeover_limit']
        if type(raw_limit) is not int or raw_limit < 1:
            reasons.append(
                'malformed state.takeover_limit (expect an int limit >= '
                '1); refusing to guess; handoff to human recommended')
        else:
            takeover_limit = raw_limit

    escalated = None
    if 'escalated_attempt_ids' in state:
        raw_escalated = state['escalated_attempt_ids']
        if not isinstance(raw_escalated, (list, tuple, set, frozenset)):
            reasons.append(
                'malformed state.escalated_attempt_ids (expect a '
                'list/tuple/set of nonempty attempt-id strings); '
                'refusing to guess; handoff to human recommended')
        else:
            for element in raw_escalated:
                if not (isinstance(element, str) and element.strip()):
                    reasons.append(
                        'malformed state.escalated_attempt_ids (every '
                        'element must be a nonempty str); refusing to '
                        'guess; handoff to human recommended')
                    break
            else:
                escalated = raw_escalated

    # --- Kind-dependent policy checks (unchanged semantics).
    required_permission = _PERMISSION_REQUIRED.get(kind)
    if required_permission is not None:
        permissions = state.get('permissions')
        if not (isinstance(permissions, dict)
                and permissions.get(required_permission) is True):
            reasons.append(
                f'permission marker {required_permission!r} not granted in '
                'state.permissions; handoff to human recommended')

    if kind == 'TAKEOVER':
        count = takeover_count if takeover_count is not None else 0
        limit = (takeover_limit if takeover_limit is not None
                 else DEFAULT_TAKEOVER_LIMIT)
        if count >= limit:
            reasons.append(
                f'takeover limit reached ({count}/{limit}); handoff to human recommended')

    if kind in _ESCALATION_KINDS and escalated:
        attempt = scope.get('attempt_id')
        if not (isinstance(attempt, str) and attempt):
            reasons.append(
                'attempt_id missing while attempts were already escalated after '
                'checkpoint restore; cannot rule out a repeated escalation; '
                'handoff to human recommended')
        elif attempt in escalated:
            reasons.append(
                f'{kind} refused: the attempt was already escalated after '
                'checkpoint restore; handoff to human recommended')

    # Whitelist caliber: free text (reason / scope value content) never
    # participates in the decision; it is annotated in the record layer
    # (execute_action -> _annotate_free_text / sanitize_record).
    decision = 'deny' if reasons else 'allow'
    return {'decision': decision, 'reasons': reasons,
            'action_kind': _safe_action_kind_field(kind)}


def execute_action(action, state, *, handlers):
    """Execute one policy-allowed action through injected deterministic handlers.

    Calls ``evaluate_action`` first: on deny no handler is invoked. On
    allow, ``handlers[kind]`` (a deterministic tool or existing-entry
    wrapper) is called with ``(handler_action, state)`` where
    ``handler_action`` is the validated structured subset
    ``{version, action_kind, evidence_refs}`` — the free-text ``reason``
    field and all ``scope`` values are never handed to a handler
    (whitelist caliber: free text is record only, persisted as a
    summary); the handler state argument is a fresh sanitized copy of
    the caller's ``state`` — every string summarized (a 64-hex digest
    or a closed enum constant passes through), non-whitelist keys
    digest-aliased, numbers / booleans / None kept — never passed by
    reference, and the caller's object is never mutated (a non-dict
    state already denies in ``evaluate_action``). A missing or
    non-callable handler means escalate_human — nothing is guessed. ``ESCALATE_HUMAN`` is
    engine-handled (the receipt is the handoff record) and never invokes
    a handler, even when one is registered.

    Every returned receipt is the record for the action: it carries the
    ``reason`` as a non-reversible summary (sha256 digest + length +
    label; the original free text is never persisted, user decision
    2026-12-16) and ``annotations`` with the demoted blacklist text-scan
    hits (record annotation only — they never changed the decision), and
    it is passed through ``sanitize_record`` (field-name whitelist +
    free-text summarization) before it is returned. The receipt
    has ``action_kind``, ``decision``, ``source``
    (``deterministic_tool`` or ``supervisor_takeover``), ``result``,
    ``reasons``, ``reason`` and ``training_eligible`` (always False). A
    successful TAKEOVER receipt additionally carries the ``handback``
    boundary note. The inputs are never mutated; this module never
    writes to a Store, never promotes (``RECOMMEND_PROMOTION`` only
    records a recommendation), and never executes shell/patch content.
    """
    if not isinstance(handlers, dict):
        handlers = {}
    evaluation = evaluate_action(action, state)
    kind = evaluation['action_kind']
    annotations = _action_record_annotations(action)
    if evaluation['decision'] != 'allow':
        return sanitize_record({
            'action_kind': kind,
            'decision': evaluation['decision'],
            'source': 'deterministic_tool',
            'result': None,
            'reasons': list(evaluation['reasons']),
            'reason': action.get('reason') if isinstance(action, dict) else None,
            'annotations': list(annotations),
            'training_eligible': False,
        })
    if kind in _HANDLERLESS_KINDS:
        return sanitize_record({
            'action_kind': kind,
            'decision': 'allow',
            'source': 'deterministic_tool',
            'result': {
                'human_handoff_requested': True,
                'reason': action['reason'],
                'evidence_refs': list(action['evidence_refs']),
            },
            'reasons': [],
            'reason': action['reason'],
            'annotations': list(annotations),
            'training_eligible': False,
        })
    handler = handlers.get(kind)
    if not callable(handler):
        return sanitize_record({
            'action_kind': kind,
            'decision': 'escalate_human',
            'source': 'deterministic_tool',
            'result': None,
            'reasons': [
                f'no handler registered for {kind}; refusing to guess an execution; '
                'handoff to human recommended'
            ],
            'reason': action['reason'],
            'annotations': list(annotations),
            'training_eligible': False,
        })
    source = 'supervisor_takeover' if kind == 'TAKEOVER' else 'deterministic_tool'
    # Whitelist caliber: the handler receives only the validated
    # structured subset of the action — no free-text field (reason) and
    # no scope values (free-text identifiers, record only) — and the
    # state is handed over as a sanitized copy (thirteenth round: no
    # free-text value or non-whitelist key, never by reference).
    handler_action = {
        'version': action['version'],
        'action_kind': kind,
        'evidence_refs': list(action['evidence_refs']),
    }
    state_for_handler = _sanitize_state_for_handler(state, annotations)
    try:
        result = handler(handler_action, state_for_handler)
    except Exception as error:
        envelope = failure(error, stage='supervisor_action')
        return sanitize_record({
            'action_kind': kind,
            'decision': 'deny',
            'source': source,
            'result': envelope,
            'reasons': [
                f'handler for {kind} raised {envelope.get("error_type")}; no hidden retry; '
                'handoff to human recommended'
            ],
            'reason': action['reason'],
            'annotations': list(annotations),
            'training_eligible': False,
        })
    receipt = {
        'action_kind': kind,
        'decision': 'allow',
        'source': source,
        'result': result,
        'reasons': [],
        'reason': action['reason'],
        'annotations': list(annotations),
        'training_eligible': False,
    }
    if kind == 'TAKEOVER':
        receipt['handback'] = HANDBACK_NOTE
    return sanitize_record(receipt)


def _scan_forbidden_fields(value, problems):
    if isinstance(value, dict):
        for key, child in value.items():
            if isinstance(key, str):
                # Shared classifier with the record layer (normalize +
                # exact sets + expected_* family + segment-based
                # credential class), so validate_action and
                # sanitize_record reject/strip the same key names.
                label = _forbidden_key_label(key)
                if label is not None:
                    problems.append(f'forbidden {label} field name present')
            _scan_forbidden_fields(child, problems)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _scan_forbidden_fields(child, problems)


def _action_record_annotations(action):
    """Demoted blacklist text scan: record annotations only.

    The former execution-blocking text scan (shell command / source
    patch / credential / private Oracle content in reason or scope
    values, and closed-formal-channel request phrases) no longer affects
    the execution decision under the whitelist caliber. Hits annotate
    the record so a human can see the form; the decision is computed
    from structured fields only.
    """
    annotations = []
    if not isinstance(action, dict):
        return annotations
    reason = action.get('reason')
    if isinstance(reason, str):
        _annotate_free_text(reason, annotations, source='reason')
    scope = action.get('scope')
    if isinstance(scope, dict):
        for _key, value in scope.items():
            if isinstance(value, str):
                _annotate_free_text(value, annotations, source='scope')
    return annotations


def _annotate_free_text(text, annotations, source='reason'):
    lowered = text.lower()
    for label, markers in _FORBIDDEN_TEXT_GROUPS:
        if any(marker in lowered for marker in markers):
            annotations.append(
                f'{source} matches {label} text form; record annotation '
                'only, no execution decision impact')
    for label, pattern in _FORBIDDEN_TEXT_PATTERNS:
        if pattern.search(lowered):
            annotations.append(
                f'{source} matches {label} text form; record annotation '
                'only, no execution decision impact')
    for _label, pattern in _FORBIDDEN_REQUEST_PATTERNS:
        if pattern.search(lowered):
            annotations.append(
                f'{source} matches closed-formal-channel request form; '
                'record annotation only, no execution decision impact')


def sanitize_record(record):
    """Record-layer persistence filter (apply before persistence).

    Caliber (whitelist + free text never persisted, user decisions
    2026-12-15 / 2026-12-16):
    - top-level keys outside ``_RECORD_ALLOWED_FIELDS`` are stripped
      (generic class label only, never the raw key);
    - free text (``reason``, ``scope`` values, string values inside
      ``result``, string items of ``reasons``) is replaced by
      ``_free_text_summary`` (sha256 digest + length + generic label);
      the original text is never persisted;
    - ``evidence_refs`` keeps only 64-hex digest-form references;
      anything else is summarized;
    - enum-like fields (``action_kind`` / ``decision`` / ``source`` /
      ``version`` / ``handback``) are kept only when they equal a known
      constant, otherwise summarized; ``training_eligible`` is forced
      to ``False``;
    - shell / patch / credential / private Oracle / authority field
      names are stripped wherever they appear in kept values
      (recursively; key names are matched case-insensitively with
      hyphen/whitespace normalization), so credential material and
      private Oracle expected values never reach a persisted record;
      stripped-field annotations carry a generic class label, never the
      raw key (a raw key may itself be a credential-assignment form);
    - dict keys inside ``result`` (including exception ``details``)
      and inside ``scope`` pass verbatim only when they are a
      schema-known field name (closed vocabulary); every other key is
      replaced with a ``sha256:<hex>`` alias, so a raw key (which may
      itself carry free text) never persists;
    - annotation items outside the closed generic-label set are
      replaced with a ``_free_text_summary`` dict; internally
      generated generic labels keep their exact text (thirteenth
      round: no per-form redaction patches).
    Returns the sanitized record (always with an ``annotations`` list);
    the input is never mutated.
    """
    if not isinstance(record, dict):
        return {
            'annotations': [
                f'record must be a dict, got {type(record).__name__}; '
                'refusing to persist']
        }
    annotations = []
    sanitized = {}
    for key, value in record.items():
        if key == 'annotations':
            continue
        if not isinstance(key, str) or key not in _RECORD_ALLOWED_FIELDS:
            _annotate_stripped_top_field(key, annotations)
            continue
        sanitized[key] = _sanitize_record_field(key, value, annotations)
    sanitized['training_eligible'] = False
    merged_annotations = []
    if isinstance(record.get('annotations'), (list, tuple)):
        for item in record['annotations']:
            if isinstance(item, str) and item in _GENERIC_ANNOTATION_LABELS:
                merged_annotations.append(item)
            else:
                merged_annotations.append(_free_text_summary(
                    item if isinstance(item, str) else repr(item)))
    merged_annotations.extend(annotations)
    sanitized['annotations'] = merged_annotations
    return sanitized


def _sanitize_record_field(key, value, annotations):
    """Sanitize one whitelisted record field: free text becomes a
    non-reversible summary, enum-like fields are kept only when they
    equal a known constant, and ``training_eligible`` is forced to
    ``False``."""
    if key == 'reason':
        if value is None:
            return None
        return _free_text_summary(
            value if isinstance(value, str) else repr(value))
    if key == 'scope':
        if value is None:
            return None
        if not isinstance(value, dict):
            annotations.append(
                'scope is not a mapping; field stripped (fail-closed)')
            return None
        cleaned = {}
        for scope_key, scope_value in value.items():
            if _is_forbidden_key(scope_key, annotations):
                continue
            new_scope_key = _sanitize_key_name(
                scope_key, _ALLOWED_SCOPE_KEYS, annotations)
            if isinstance(scope_value, str):
                cleaned[new_scope_key] = _free_text_summary(scope_value)
            elif scope_value is None or isinstance(
                    scope_value, (bool, int, float)):
                cleaned[new_scope_key] = scope_value
            else:
                cleaned[new_scope_key] = _free_text_summary(repr(scope_value))
        return cleaned
    if key == 'result':
        return _sanitize_result_value(value, annotations)
    if key == 'reasons':
        if not isinstance(value, list):
            annotations.append(
                'reasons is not a list; field summarized (fail-closed)')
            return _free_text_summary(repr(value))
        return [_sanitize_reason_item(item, annotations)
                for item in value]
    if key == 'evidence_refs':
        if value is None:
            return None
        if not isinstance(value, list):
            annotations.append(
                'evidence_refs is not a list; field summarized '
                '(fail-closed)')
            return _free_text_summary(repr(value))
        refs = []
        for item in value:
            if isinstance(item, str) and _DIGEST_PATTERN.fullmatch(item):
                refs.append(item)
            else:
                refs.append(_free_text_summary(
                    item if isinstance(item, str) else repr(item)))
        return refs
    if key in ('action_kind', 'decision', 'source', 'version'):
        if key == 'version':
            kept = value == ACTION_SCHEMA_VERSION
        elif key == 'action_kind':
            kept = value in ACTION_KINDS
        elif key == 'decision':
            kept = value in ('allow', 'deny', 'escalate_human')
        else:
            kept = value in ('deterministic_tool', 'supervisor_takeover')
        if kept:
            return value
        return _free_text_summary(
            value if isinstance(value, str) else repr(value))
    if key == 'handback':
        if value == HANDBACK_NOTE:
            return value
        return _free_text_summary(
            value if isinstance(value, str) else repr(value))
    if key == 'training_eligible':
        return False
    # Unreachable for whitelisted keys; fail closed.
    annotations.append('record field not persisted (unrecognized field)')
    return None


def _sanitize_result_value(value, annotations):
    """Recursively summarize free text inside a ``result`` value: dict
    keys pass verbatim only when schema-known (closed vocabulary;
    forbidden-class keys are stripped with a generic label, other keys
    are digest-aliased), list/tuple recurse, str is summarized, and
    bool/int/float/None pass through."""
    if isinstance(value, dict):
        cleaned = {}
        for key, child in value.items():
            if _is_forbidden_key(key, annotations):
                continue
            new_key = _sanitize_key_name(key, _RESULT_KNOWN_KEYS, annotations)
            cleaned[new_key] = _sanitize_result_value(child, annotations)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_sanitize_result_value(child, annotations)
                for child in value]
    if isinstance(value, str):
        return _free_text_summary(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _free_text_summary(repr(value))


def _sanitize_reason_item(item, annotations):
    """Summarize one ``reasons`` item: str is summarized, containers
    recurse like ``result`` values, scalars pass through."""
    if isinstance(item, str):
        return _free_text_summary(item)
    if isinstance(item, (dict, list, tuple)):
        return _sanitize_result_value(item, annotations)
    if item is None or isinstance(item, (bool, int, float)):
        return item
    return _free_text_summary(repr(item))


def _free_text_summary(text):
    """Replace one piece of free text with a non-reversible summary:
    sha256 digest, character length, and a generic class label
    (``credential-like`` / ``forbidden-form`` / ``free-text``). The
    original text is never persisted and the label never contains a
    text fragment. Classification reuses the existing redaction and
    forbidden-form logic (defense in depth is preserved)."""
    if not isinstance(text, str):
        text = repr(text)
    if _redact_string(text, []) != text:
        label = 'credential-like'
    elif _matches_forbidden_text(text):
        label = 'forbidden-form'
    else:
        label = 'free-text'
    return {
        'digest': hashlib.sha256(text.encode('utf-8')).hexdigest(),
        'length': len(text),
        'label': label,
    }


def _matches_forbidden_text(text):
    """True when the text hits any forbidden text / request form (same
    matching logic as the record annotation: lowercase substring
    markers plus compiled pattern search)."""
    lowered = text.lower()
    for _label, markers in _FORBIDDEN_TEXT_GROUPS:
        for marker in markers:
            if marker in lowered:
                return True
    for _label, pattern in _FORBIDDEN_TEXT_PATTERNS:
        if pattern.search(lowered):
            return True
    for _label, pattern in _FORBIDDEN_REQUEST_PATTERNS:
        if pattern.search(lowered):
            return True
    return False


def _annotate_stripped_top_field(key, annotations):
    label = _forbidden_key_label(key)
    if label is not None:
        # Generic annotation only: the stripped key name is not
        # repeated, so a raw key (which may itself be a
        # credential-assignment form) never reaches the record.
        annotations.append(
            f'record field outside whitelist stripped ({label})')
        return
    # Generic annotation only: a non-forbidden raw key is not repeated
    # either (a raw key may itself be a credential-assignment form).
    annotations.append('record field outside whitelist stripped')


# Shared key-name classifier vocabulary (eighth round): used by the
# ``validate_action`` field scan, the record layer (field-name
# stripping) and the free-text assignment redaction, so all three keep
# one caliber. Key names are segmented FIRST: _ / - / space joiners
# and camelCase boundaries are equivalent segment breaks (mySecret ->
# my, secret; apiKey -> api, key; sessionToken -> session, token).
# Classification: any segment in _CREDENTIAL_KEY_SEGMENTS, or an
# adjacent pair in _CREDENTIAL_KEY_PAIRS, or a token / bearer segment
# at a non-first position or as the only segment (covers
# session_token / api_token / refresh_token_id / bare token;
# 'token_budget' keeps token first and non-only -> no hit;
# 'secretary' is one whole segment != 'secret' -> no hit;
# 'calls_remaining' carries no credential segment or pair -> no
# hit), or 'expected' as the first segment with at least one more
# segment (private Oracle family, existing caliber).
_CREDENTIAL_KEY_SEGMENTS = frozenset({
    'secret', 'password', 'passphrase', 'credential', 'credentials',
    'authorization',
})
_CREDENTIAL_KEY_PAIRS = frozenset({
    ('api', 'key'), ('access', 'key'), ('private', 'key'),
    ('secret', 'key'),
})
# token / bearer classify by position only (see above); the sixth-
# round fixed token pairs (auth / bearer / access / refresh + token)
# are all subsumed by the position rule.
_CREDENTIAL_TAIL_WORDS = frozenset({'token', 'bearer'})


def _normalize_key_name(key):
    """Normalize a field name for forbidden-key classification.

    Lowercases and collapses hyphens / whitespace runs to single
    underscores ('Secret-Key' -> 'secret_key', 'AWS Secret Access Key'
    -> 'aws_secret_access_key'); an assignment form used as a key
    (e.g. 'api_key=abc') is classified by the name part before its
    first ``=``/``:`` separator. Returns None for non-string keys."""
    if not isinstance(key, str):
        return None
    normalized = re.sub(r'[\s\-]+', '_', key.lower())
    for separator in ('=', ':'):
        if separator in normalized:
            normalized = normalized.split(separator, 1)[0].rstrip('_')
            break
    return normalized


def _key_name_without_assignment(key):
    """Cut an assignment-form key name at its first '=' (else ':')
    separator, so 'api_key=abc' is classified by the name part."""
    name = key
    for separator in ('=', ':'):
        if separator in name:
            name = name.split(separator, 1)[0]
    return name


def _key_segment_spans(raw_name):
    """Character spans of the segments of a raw key name: _ / - /
    space joiners and camelCase boundaries are equivalent segment
    breaks ('mySecret' -> my|Secret, 'myAPIKey' -> my|API|Key,
    'X-API-Key' -> X|API|Key); other characters are joiners and carry
    no segment."""
    spans = []
    for word in re.finditer(r'[A-Za-z0-9]+', raw_name):
        start, end = word.span()
        text = raw_name[start:end]
        cuts = [0]
        for index in range(len(text) - 1):
            if text[index].islower() and text[index + 1].isupper():
                cuts.append(index + 1)
        for index in range(len(text) - 2):
            if (text[index].isupper() and text[index + 1].isupper()
                    and text[index + 2].islower()):
                cuts.append(index + 2)
        cuts.append(len(text))
        for left, right in zip(cuts, cuts[1:]):
            spans.append((start + left, start + right))
    return spans


def _split_key_segments(raw_name):
    """Lowercase segment list of a raw key name (see
    ``_key_segment_spans`` for the joiner / camelCase caliber)."""
    if not isinstance(raw_name, str):
        return []
    return [raw_name[start:end].lower()
            for start, end in _key_segment_spans(raw_name)]


def _classify_key_segments(segments):
    """The ONE shared key-name classifier (called by both the
    field-name layer and the free-text redaction; no second
    vocabulary).

    Returns 'oracle' when 'expected' is the first segment with at
    least one more segment (private Oracle family, existing caliber);
    'credential' when any segment is a credential word (secret /
    password / passphrase / credential(s) / authorization), or an
    adjacent segment pair is a credential compound (api key / access
    key / private key / secret key), or a token / bearer segment sits
    at a non-first position or is the only segment (session_token /
    api_token / refresh_token_id / bare token; token_budget keeps
    token first and non-only -> no hit; secretary is one whole segment
    != secret -> no hit); None otherwise."""
    if not segments:
        return None
    if segments[0] == 'expected' and len(segments) >= 2:
        return 'oracle'
    for segment in segments:
        if segment in _CREDENTIAL_KEY_SEGMENTS:
            return 'credential'
    for first, second in zip(segments, segments[1:]):
        if (first, second) in _CREDENTIAL_KEY_PAIRS:
            return 'credential'
    for position, segment in enumerate(segments):
        if segment in _CREDENTIAL_TAIL_WORDS and (
                position > 0 or len(segments) == 1):
            return 'credential'
    return None


def _forbidden_key_label(key):
    """Label a field name by forbidden group, the private-Oracle
    ``expected`` family, or the shared segment-classified credential
    class; None when the name is not forbidden.

    Key names are normalized before matching (see
    ``_normalize_key_name``). Order: the exact shell / patch /
    credential / private-Oracle / authority sets keep their membership
    (existing rejections are never relaxed), then the shared
    classifier (``_classify_key_segments`` over the segmented,
    assignment-cut name) labels the private-Oracle 'expected' family
    and the credential class, so validate_action and the record layer
    reject/strip the same key names the free-text redaction
    classifies."""
    normalized = _normalize_key_name(key)
    if normalized is None:
        return None
    for label, keys in _FORBIDDEN_FIELD_GROUPS:
        if normalized in keys:
            return label
    key_class = _classify_key_segments(
        _split_key_segments(_key_name_without_assignment(key)))
    if key_class == 'oracle':
        return 'private Oracle expected-value field'
    if key_class == 'credential':
        return 'credential field'
    return None


def _sanitize_value(value, annotations):
    if isinstance(value, dict):
        cleaned = {}
        for key, child in value.items():
            if _is_forbidden_key(key, annotations):
                continue
            cleaned[key] = _sanitize_value(child, annotations)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(child, annotations) for child in value]
    if isinstance(value, str):
        return _redact_string(value, annotations)
    return value


def _is_forbidden_key(key, annotations):
    label = _forbidden_key_label(key)
    if label is None:
        return False
    # Generic annotation only: the stripped key name is not repeated,
    # so a raw key (which may itself be a credential-assignment form)
    # never reaches the persisted record.
    annotations.append(f'forbidden {label} stripped before persistence')
    return True


def _classified_assignment_start(match):
    """Redaction start offset (or None) for a candidate
    credential-assignment match: the rightmost key-segment position
    from which the segment suffix is still classified by the shared
    classifier, so 'retry with api_key=...' redacts only from
    'api_key' and keeps the preceding normal words."""
    key_start, _ = match.span('key')
    key_text = match.group('key')
    spans = _key_segment_spans(key_text)
    segments = [key_text[start:end].lower() for start, end in spans]
    for index in range(len(segments) - 1, -1, -1):
        if _classify_key_segments(segments[index:]) is not None:
            return key_start + spans[index][0]
    return None


def _redact_string(text, annotations):
    redacted_spans = []
    for pattern in (_AUTH_SCHEME_ASSIGNED, _BARE_AUTH_SCHEME,
                    _SK_KEY_MATERIAL):
        for match in pattern.finditer(text):
            redacted_spans.append((match.start(), match.end()))
    for match in _CREDENTIAL_ASSIGNMENT.finditer(text):
        start = _classified_assignment_start(match)
        if start is not None:
            redacted_spans.append((start, match.end()))
    if not redacted_spans:
        return text
    merged = []
    for start, end in sorted(redacted_spans):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts = []
    position = 0
    for start, end in merged:
        parts.append(text[position:start])
        parts.append(_REDACTION)
        position = end
    parts.append(text[position:])
    redacted = ''.join(parts)
    if redacted != text:
        annotations.append(
            'free text contained a credential/private-Oracle form; the '
            'value was redacted before persistence')
    return redacted
