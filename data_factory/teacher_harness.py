"""Bounded teacher exploration as an AssemblyPolicy producer, outside Runtime.

Nothing here advances Workspace, executes business candidates or grants evidence.
Model/HTTP access exists only through an explicitly injected producer.
"""
import copy
import fcntl
import time
import traceback
from pathlib import Path

from .common.schema import ROOT, canonical, digest, parse, schema, validate
from .common.feedback import failure, ProposalError
from .common.storage import safe
from .teacher_tools import TeacherTools, TOOL_POLICY, public
from .teacher_deadline import deadline, DeadlineUnavailable
from .teacher_suggestions import stage_suggestion
from .teacher_budget import ModelBudget
from .teacher_actions import PrimitiveActionSequence

DEFAULT_LIMITS = dict(max_model_calls=8, max_tool_calls=16, max_tokens=32768,
    token_reservation=4096, max_seconds=120, model_timeout_seconds=30,
    max_candidates=6, max_suggestions=3, max_tool_cost=32, max_transcript_bytes=524288, max_global_model_calls=12)


class TeacherHarness:
    """Implements producer.propose; wrap in AssemblyPolicy before SearchRunner."""
    name = 'bounded-exploring-teacher-v012'

    def __init__(self, store, producer, contracts, *, queries=None, limits=None,
                 tool_permissions=None, exact_fixture_domain=False, allow_suggestions=True):
        # Legacy Workspace/Protocol adapters validate a different input envelope
        # and return bare actions. They were already explicitly authorized by
        # their constructors; reuse their Client configuration/transport through
        # the exploration adapter without enabling its network configuration.
        from .runner_v012 import WorkspacePolicy
        from .protocol_teacher import ProtocolTeacher
        self.adapted_from = None
        if type(producer) in {WorkspacePolicy, ProtocolTeacher}:
            from .teacher_client import ExplorationClient
            self.adapted_from = type(producer).__name__
            producer = ExplorationClient(producer.client, allow_network=True)
        self.store, self.producer = store, producer
        self.contracts = copy.deepcopy(contracts)
        self.queries = queries
        self.allow_suggestions = bool(allow_suggestions)
        self.tool_permissions = tuple(tool_permissions) if tool_permissions is not None else None
        self.exact_fixture_domain = exact_fixture_domain
        self.limits = dict(DEFAULT_LIMITS, **(limits or {}))
        if set(self.limits) != set(DEFAULT_LIMITS):
            raise ValueError('unknown exploration budget')
        for key, value in self.limits.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError('positive exploration budget required: ' + key)
            if key not in {'max_seconds', 'model_timeout_seconds'} and type(value) is not int:
                raise ValueError('integer exploration budget required: ' + key)
        client = getattr(producer, 'client', None)
        if client is not None and client.store.root != store.root:
            raise ValueError('exploration producer and search must share the budget/evidence Store')
        self.mode = getattr(producer, 'mode', 'mock')
        self.fingerprint = digest(dict(producer=getattr(producer, 'fingerprint', None),
            adapted_from=self.adapted_from, contracts=contracts, limits=self.limits, allow_suggestions=self.allow_suggestions, permissions=sorted(self.tool_permissions) if self.tool_permissions is not None else None,
            fixture_domain=exact_fixture_domain, queries=queries.fingerprint if queries else None,
            sources={name: (ROOT / 'data_factory' / name).read_text() for name in
                     ('teacher_harness.py', 'teacher_tools.py', 'teacher_schema.py', 'teacher_suggestions.py', 'teacher_deadline.py', 'teacher_budget.py', 'teacher_actions.py')},
            schema=schema('teacher_exploration_v012'), prompt=(ROOT / 'prompts/teacher_exploration_v012.md').read_text()))
        self.receipts = {}
        self.model_budget = ModelBudget(store, self.limits['max_global_model_calls'], client)
        self.actions = PrimitiveActionSequence(store, self.fingerprint)

    def receipt(self, sample_id):
        return copy.deepcopy(self.receipts.get(sample_id, {}))

    def propose(self, visible, *, sample_id, candidate_index, call_index):
        public(visible)
        identity = digest([sample_id, self.fingerprint, visible])
        head = 'teacher-exploration:' + digest(sample_id)
        tools = TeacherTools(self.store, visible, self.contracts, scope=identity, queries=self.queries,
                             permissions=self.tool_permissions, exact_fixture_domain=self.exact_fixture_domain)
        lock = self.store.root / ('teacher-exploration-' + digest(sample_id) + '.lock')
        with lock.open('a+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            with self.store.connect() as db:
                saved = db.execute('SELECT revision FROM heads WHERE name=?', (head,)).fetchone()
            pointer = saved[0] if saved else None
            state = self.store.read(pointer) if pointer else dict(identity=identity, status='OPEN',
                model_calls=0, tool_calls=0, tokens=0, known_tokens=0, missing_usage=0,
                seconds=0.0, tool_cost=0, candidate_keys=[], suggestions=0, history=[], pending=None,
                failure_ids=[], training_eligible=False)
            if state['identity'] != identity:
                raise ValueError('exploration resume context/producer/config changed; use a new sample ID')
            if state.get('producer_state') is not None and hasattr(self.producer, 'restore_runtime_state'):
                self.producer.restore_runtime_state(state['producer_state'])
            def save():
                nonlocal pointer
                if hasattr(self.producer, 'runtime_state'):
                    state['producer_state'] = self.producer.runtime_state()
                pointer = self.store.commit(head, pointer, state)
                self.receipts[sample_id] = dict(scope=identity, checkpoint_ref=pointer,
                    exploration_counts=dict({key: state[key] for key in ('model_calls', 'tool_calls', 'tokens', 'known_tokens', 'missing_usage', 'seconds', 'tool_cost', 'suggestions')}, candidates=len(state['candidate_keys'])),
                    candidates=len(state['candidate_keys']))
            if state['pending'] is not None:
                # Never repeat a possibly consumed model call. Raw turn evidence is
                # retained even if interruption preceded the checkpoint update.
                pending = state['pending']
                recovered = self.store.get('raw', tools._key('tool', pending['call_id'])) if pending['kind'] == 'tool' else None
                if recovered is not None:
                    state['history'].append(dict(attempt_id=pending['attempt_id'], output=recovered['call'], observation=recovered['result']))
                    if recovered['result']['status'] != 'OK':
                        state['failure_ids'].append(pending['call_id'])
                else:
                    interrupted = dict(kind='interrupted', attempt_id=pending['attempt_id'],
                                       reason='reserved exploration operation interrupted; budget retained')
                    state['history'].append(interrupted)
                    state['failure_ids'].append(pending['attempt_id'])
                state['missing_usage'] += 1
                state['pending'] = None
                save()
            def local_response(action, reason=None):
                counts = {key: state[key] for key in ('model_calls', 'tool_calls', 'tokens', 'known_tokens', 'missing_usage', 'seconds', 'tool_cost')}
                state['final_response'] = dict(data=action, transport='harness-local', sample_id=sample_id,
                    generated_by='harness', usage={'total_tokens': state['known_tokens'] if not state['missing_usage'] else None},
                    exploration_counts=dict(counts, candidates=len(state['candidate_keys'])))
                if reason is not None:
                    state['final_response']['budget_stop'] = reason
                state['status'] = 'FINAL'
                save()
                return state['final_response']
            def defer(reason):
                target = visible.get('active_target') or visible['root']
                return local_response(dict(version='workspace-0.1.2', action='DEFER', target=target,
                    base_revision=visible['base_revision'], obligations=visible['nodes'][target]['obligations'],
                    params={}, rationale=reason['reason']), reason)
            if state['status'] == 'FINAL':
                save()
                return dict(state['final_response'], replay=True)
            if state['status'] == 'BUDGET':
                save()
                raise ProposalError(dict(stage='teacher.exploration', category='CONFIGURATION_BLOCKED',
                    reason=state['reason'], context_ref=self.store.artifact(visible),
                    exploration_counts=self.receipts[sample_id]['exploration_counts']))
            save()
            continuation = self.actions.continuation(visible)
            if continuation is not None:
                return local_response(continuation)
            while state['status'] == 'OPEN':
                remaining = self.limits['max_seconds'] - state['seconds']
                if (state['model_calls'] >= self.limits['max_model_calls'] or
                        state['tokens'] + self.limits['token_reservation'] > self.limits['max_tokens'] or remaining <= 0):
                    state.update(status='BUDGET', reason='teacher exploration model/token/time budget exhausted')
                    break
                if len(canonical(state['history']).encode()) > self.limits['max_transcript_bytes']:
                    state.update(status='BUDGET', reason='teacher exploration transcript budget exhausted')
                    break
                turn = state['model_calls']
                attempt_id = 'teacher-model:' + digest([identity, turn])
                reservation = self.model_budget.reserve(attempt_id)
                if not reservation['allowed']:
                    return defer(reservation)
                turn_seconds = min(remaining, self.limits['model_timeout_seconds'])
                state['model_calls'] += 1
                state['tokens'] += self.limits['token_reservation']
                state['seconds'] += turn_seconds
                state['pending'] = dict(attempt_id=attempt_id, kind='model')
                save()  # reserve before an injected producer could use a model
                started = time.monotonic()
                prompt_view = copy.deepcopy(visible)
                from .teacher_schema import exploration_schema
                response_schema = exploration_schema([row['function']['name'] for row in tools.definitions()],
                    allow_suggestions=self.allow_suggestions)
                if self.actions.feedback is not None:
                    prompt_view['workflow_feedback'] = copy.deepcopy(self.actions.feedback)
                prompt_view['exploration'] = dict(version='teacher-exploration-0.1.2',
                    tools=tools.definitions(), response_schema=response_schema,
                    history=copy.deepcopy(state['history']), limits=copy.deepcopy(self.limits),
                    consumed={key: state[key] for key in ('model_calls', 'tool_calls', 'tokens', 'seconds', 'tool_cost')})
                response, output, raw_ref = None, None, None
                tool_reservation = 0
                try:
                    public(prompt_view)
                    self.store.append('raw', attempt_id + ':input', dict(kind='teacher-visible-input',
                        scope=identity, visible_ref=self.store.artifact(prompt_view),
                        mode=self.mode, producer_fingerprint=getattr(self.producer, 'fingerprint', None),
                        training_eligible=False))
                    with deadline(turn_seconds):
                        response = self.producer.propose(prompt_view, sample_id=attempt_id,
                            candidate_index=candidate_index, call_index=turn)
                    # Preserve the public proposal before parsing or schema checks.
                    output = response['data']
                    safe(output)
                    raw_ref = self.store.artifact(output)
                    self.store.append('raw', attempt_id, dict(scope=identity, turn=turn,
                        proposal_ref=raw_ref,
                        response_ref=self.store.artifact({key: response[key] for key in
                            ('data', 'request_hash', 'sample_id', 'provider', 'model', 'usage', 'attempts', 'transport', 'visible_ref', 'prompt_sha256') if key in response}),
                        wire_receipt=self.producer.receipt(attempt_id) if hasattr(self.producer, 'receipt') else {},
                        training_eligible=False))
                    output = parse(output) if isinstance(output, str) else output
                    public(output)
                    from .teacher_schema import validate_exploration
                    validate_exploration(output, response_schema, name='teacher_exploration_v012:enabled-tools')
                    self.store.append('raw', attempt_id + ':protocol-pass', dict(kind='teacher-protocol-pass',
                        scope=identity, attempt_id=attempt_id, mode=self.mode, training_eligible=False))
                    entry = dict(attempt_id=attempt_id, output=copy.deepcopy(output))
                    kind = output['kind']
                    if kind == 'workspace_action':
                        if output['action'].get('action') == 'IMPLEMENT':
                            candidate_key = digest(output['action'].get('params', {}))
                            if candidate_key not in state['candidate_keys']:
                                if len(state['candidate_keys']) >= self.limits['max_candidates']:
                                    raise ValueError('candidate budget exhausted before formal IMPLEMENT')
                                state['candidate_keys'].append(candidate_key)
                        state['final_response'] = dict(data=self.actions.submit(output['action'], visible, sample_id=sample_id), transport=response.get('transport', 'mock'),
                            usage=response.get('usage'), sample_id=sample_id, exploration_ref=pointer)
                        if state['final_response']['data'] != output['action']:
                            state['final_response'].update(generated_by='harness-prerequisite',
                                teacher_intent_ref=self.store.artifact(output['action']))
                        state['status'] = 'FINAL'
                    elif kind == 'bir_body':
                        key = digest(['body', output['target'], output['candidate_id']])
                        if key not in state['candidate_keys']:
                            if len(state['candidate_keys']) >= self.limits['max_candidates']:
                                raise ValueError('candidate budget exhausted')
                            state['candidate_keys'].append(key)
                        entry['candidate_ref'] = tools.register_candidate(output)
                        entry['observation'] = dict(status='STAGED', submitted=False, independent_evidence=False)
                    elif kind == 'primitive_suggestion':
                        if state['suggestions'] >= self.limits['max_suggestions']:
                            raise ValueError('Primitive suggestion budget exhausted')
                        state['suggestions'] += 1
                        entry['observation'] = stage_suggestion(self.store, output, scope=identity,
                            occurrence_id=attempt_id, visible=visible, failure_ids=state['failure_ids'])
                    elif kind == 'tool_call':
                        if state['tool_calls'] >= self.limits['max_tool_calls']:
                            raise ValueError('tool call budget exhausted')
                        units = TOOL_POLICY[output['tool']]['cost_units']
                        if state['tool_cost'] + units > self.limits['max_tool_cost']:
                            raise ValueError('tool cost budget exhausted')
                        args = output['arguments']
                        candidate_key = None
                        if output['tool'] in {'validate_body', 'validate_primitive_plan', 'translate_python_candidate'}:
                            candidate = args.get('candidate') or (tools.candidate(args['candidate_id'])
                                if output['tool'] == 'validate_body' else args)
                            candidate_key = digest(['plan' if output['tool'] == 'validate_primitive_plan' else 'body',
                                                    candidate['target'], candidate['candidate_id']])
                            if candidate_key not in state['candidate_keys']:
                                if len(state['candidate_keys']) >= self.limits['max_candidates']:
                                    raise ValueError('candidate budget exhausted')
                                state['candidate_keys'].append(candidate_key)
                        state['tool_calls'] += 1
                        state['tool_cost'] += units
                        available = self.limits['max_seconds'] - state['seconds'] + turn_seconds - (time.monotonic() - started)
                        tool_reservation = max(0, min(TOOL_POLICY[output['tool']]['timeout_seconds'], available))
                        state['seconds'] += tool_reservation
                        state['pending'] = dict(attempt_id=attempt_id, kind='tool', call_id=output['call_id'])
                        save()
                        entry['observation'] = tools.call(output, seconds_remaining=tool_reservation)
                        if entry['observation']['status'] != 'OK':
                            state['failure_ids'].append(output['call_id'])
                    state['history'].append(entry)
                except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as error:
                    # ValidationError.instance can point at prompt_view. Never
                    # put a live input/exception object back into its own history.
                    if response is None and isinstance(getattr(error, 'usage', None), dict):
                        response = {'usage': copy.deepcopy(error.usage)}
                    category = ('INFRASTRUCTURE_ERROR' if isinstance(error, (OSError, RecursionError)) else
                        'CONFIGURATION_BLOCKED' if isinstance(error, DeadlineUnavailable) else 'PROTOCOL_ERROR')
                    try:
                        detail = parse(canonical(public(failure(error, 'teacher.exploration', category))))
                    except (ValueError, RecursionError):
                        detail = dict(stage='teacher.exploration', category='INFRASTRUCTURE_ERROR',
                            error_type=type(error).__name__, reason='cyclic, over-deep or private error diagnostics withheld')
                    # Forensic traceback: all frames, no locals, source lines,
                    # exception repr or credentials. Kept outside teacher input.
                    frames = []
                    for frame, lineno in traceback.walk_tb(error.__traceback__):
                        path = Path(frame.f_code.co_filename)
                        try:
                            filename = str(path.resolve().relative_to(ROOT))
                        except ValueError:
                            filename = path.name
                        frames.append(dict(file=filename, line=lineno, function=frame.f_code.co_name))
                    self.store.append('raw', attempt_id + ':error', dict(kind='teacher-model-error',
                        scope=identity, error=detail, traceback_ref=self.store.artifact(dict(
                            error_type=type(error).__name__, frames=frames)), training_eligible=False))
                    try:
                        failed_output = parse(canonical(public(output)))
                    except (ValueError, RecursionError):
                        failed_output = None
                    state['history'].append(dict(attempt_id=attempt_id, output=failed_output, proposal_ref=raw_ref, error=detail))
                    state['failure_ids'].append(attempt_id)
                    if isinstance(error, DeadlineUnavailable) or detail.get('category') == 'CONFIGURATION_BLOCKED':
                        state.update(status='BUDGET', reason=detail['reason'])
                elapsed = time.monotonic() - started
                # Reserve conservatively across crashes; settle time only after a durable result.
                state['seconds'] += elapsed - turn_seconds - tool_reservation
                usage = response.get('usage') if isinstance(response, dict) else None
                tokens = usage.get('total_tokens') if isinstance(usage, dict) else None
                if type(tokens) is int and tokens >= 0:
                    state['known_tokens'] += tokens
                    state['tokens'] += max(0, tokens - self.limits['token_reservation'])
                else:
                    state['missing_usage'] += 1
                state['pending'] = None
                if state['tokens'] > self.limits['max_tokens'] or state['seconds'] > self.limits['max_seconds']:
                    state.update(status='BUDGET', reason='actual exploration usage exceeded its remaining budget')
                if state['status'] == 'FINAL':
                    counts = {key: state[key] for key in ('model_calls', 'tool_calls', 'tokens', 'known_tokens', 'missing_usage', 'seconds', 'tool_cost')}
                    state['final_response']['exploration_counts'] = dict(counts, candidates=len(state['candidate_keys']))
                    state['final_response']['usage'] = {'total_tokens': state['known_tokens'] if not state['missing_usage'] else None}
                save()
            save()
            if state['status'] == 'FINAL':
                return state['final_response']
            raise ProposalError(dict(stage='teacher.exploration', category='CONFIGURATION_BLOCKED',
                reason=state['reason'], checkpoint_ref=pointer, exploration_counts=self.receipts[sample_id]['exploration_counts']))
