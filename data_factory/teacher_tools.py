"""Permission-scoped, observation-only teacher tools; no Workspace mutations."""
import copy
import time
from pathlib import Path
from jsonschema import Draft202012Validator

from behavior_proto.profile import OPS, SPECIAL_ARITIES, PROFILE, BUILTINS
from behavior_proto.shape import STATEMENTS
from .common.schema import ROOT, canonical, digest, schema, validate, SchemaError
from .common.storage import safe
from .common.feedback import failure, ConstraintError
from .protocol_assembly import assemble, projected_contracts
from .protocol_suite import translated_body
from .adapters.validator import ValidatorAdapter
from .adapters.execution_v012 import PureExecution
from .retriever import BM25Retriever
from .runner import _contains_evaluator_fields
from .teacher_schema import core_defs, bir_body, tool_arguments, native_definitions
from .teacher_deadline import deadline
from .teacher_candidates import candidate_key, normalized_candidate

# Operator policy, never configurable by a teacher envelope.
TOOL_POLICY = {name: dict(permission='explore:' + name,
                         timeout_seconds=5 if name in {'validate_body', 'validate_primitive_plan', 'translate_python_candidate'} else 2,
                         cost_units=3 if name.startswith(('validate_', 'translate_')) else 1)
               for name in tool_arguments()}


def public(value):
    """Reject accidental evaluator/secret projection before persistence or transport."""
    if _contains_evaluator_fields(value):
        raise ValueError('evaluator fields cannot enter teacher tools')
    forbidden = {'oracle_cases', 'hidden_tests', 'reference_implementation', 'expected_results', 'api_key', 'authorization', 'oracle_ref'}
    def inspect(item):
        if isinstance(item, dict):
            if forbidden.intersection(item):
                raise ValueError('private fields cannot enter teacher tools')
            if isinstance(item.get('verification'), dict) and 'cases' in item['verification']:
                raise ValueError('private execution observations cannot enter teacher tools')
            for child in item.values():
                inspect(child)
        elif isinstance(item, list):
            for child in item:
                inspect(child)
    inspect(value)
    safe(value)
    return value


def select(row, fields):
    return {key: copy.deepcopy(row[key]) for key in fields if key in row}


class TeacherTools:
    def __init__(self, store, visible, contracts, *, scope, queries=None, permissions=None,
                 exact_fixture_domain=False, max_result_bytes=131072):
        self.store, self.scope = store, scope
        self.visible = copy.deepcopy(public(visible))
        self.contracts = projected_contracts(visible, contracts)
        self.executor = PureExecution(store, self.contracts, {}, allow_execution=False,
                                      exact_fixture_domain=exact_fixture_domain)
        self.queries = queries
        self.permissions = set(permissions if permissions is not None else
                               (row['permission'] for row in TOOL_POLICY.values()))
        self.max_result_bytes = max_result_bytes
        self.versions = dict(protocol='teacher-exploration-0.1.2',
            tools=digest(Path(__file__).read_text()), grammar=digest(core_defs()),
            executor=digest(self.executor.snapshot), context=digest(visible))

    def definitions(self):
        return [dict(item, policy=TOOL_POLICY[item['function']['name']]) for item in native_definitions()
                if TOOL_POLICY[item['function']['name']]['permission'] in self.permissions]

    def _key(self, kind, identifier):
        return 'teacher-' + kind + ':' + digest([self.scope, identifier])

    def _node(self, target):
        if target not in self.visible['nodes']:
            raise PermissionError('target is outside this decision context')
        return self.visible['nodes'][target]

    def register_candidate(self, candidate):
        validate('bir_body_v012', candidate)
        self._node(candidate['target'])
        public(candidate)
        if candidate.get('repair_of'):
            previous = self.candidate(candidate['repair_of'])
            if previous['target'] != candidate['target']:
                raise PermissionError('repair parent belongs to a different target')
        ref = self.store.artifact(candidate)
        content_key = candidate_key(candidate)
        self.store.append('raw', self._key('candidate-content', content_key),
            dict(scope=self.scope, content_key=content_key, content=normalized_candidate(candidate), training_eligible=False))
        self.store.append('raw', self._key('candidate', candidate['candidate_id']),
                          dict(scope=self.scope, candidate_id=candidate['candidate_id'], candidate_ref=ref, content_key=content_key,
                               training_eligible=False))
        return ref

    def candidate_index(self):
        rows = self.store.records('raw')
        result = {}
        for row in rows:
            if row.get('scope') != self.scope or not row.get('candidate_ref'):
                continue
            key = row['content_key']
            item = result.setdefault(key, dict(candidate_id=row['candidate_id'], content_key=key,
                target=self.candidate(row['candidate_id'])['target'], status='STAGED', aliases=[]))
            item['aliases'].append(row['candidate_id'])
            for observation in rows:
                if observation.get('scope') == self.scope and observation.get('candidate_id') == row['candidate_id']:
                    data = (observation.get('result') or {}).get('data') or {}
                    check = data.get('validation') or data.get('preparation')
                    if check:
                        # Immutable observations can disagree; never pick a PASS.
                        status = check.get('gates', {}).get('enter_behavior', check.get('status', 'UNKNOWN'))
                        item['status'] = status if item['status'] in {'STAGED', status} else 'UNKNOWN'
        return list(result.values())

    def register_plan(self, args):
        validate('teacher_tool_call_v012', dict(kind='tool_call', call_id='stage', tool='validate_primitive_plan', arguments=args))
        self._node(args['target'])
        public(args)
        candidate = dict(kind='primitive_plan', **copy.deepcopy(args))
        key = candidate_key(candidate)
        ref = self.store.artifact(candidate)
        self.store.append('raw', self._key('candidate-content', key),
            dict(scope=self.scope, content_key=key, content=normalized_candidate(candidate), training_eligible=False))
        self.store.append('raw', self._key('candidate', args['candidate_id']),
            dict(scope=self.scope, candidate_id=args['candidate_id'], candidate_ref=ref, content_key=key, training_eligible=False))
        return ref

    def candidate(self, identifier):
        row = self.store.get('raw', self._key('candidate', identifier))
        if row is None:
            raise PermissionError('candidate is not in this exploration session')
        return self.store.read(row['candidate_ref'])

    def _interface(self, target):
        self._node(target)
        contract = self.contracts.get(target, {})
        return select(contract, ('bir_context', 'inputs', 'output', 'interface_summary', 'description',
                                  'body_supported')) | dict(interface_available=bool(contract),
            availability_reason='operator interface configured' if contract else 'no trusted interface configured for this visible node', subinterfaces=[dict(ref=ref, **select(
            self.contracts.get(ref, {}), ('bir_context', 'inputs', 'output', 'interface_summary', 'description', 'body_supported')))
            for ref in contract.get('subtasks', [])])

    def _candidate_body(self, args):
        candidate = copy.deepcopy(args.get('candidate')) if 'candidate' in args else self.candidate(args['candidate_id'])
        if candidate.get('kind') != 'bir_body':
            raise ValueError('validate_body requires a BIR candidate')
        self.register_candidate(candidate)
        contract = self.contracts.get(candidate['target'], {})
        if not contract.get('bir_context') or contract.get('body_supported') is False:
            raise RuntimeError('trusted BIR interface/executable body route is unavailable for this visible node')
        bcs = contract['bir_context']
        symbols = [key for fn in bcs.get('functions', {}).values() for key in fn['symbols']]
        errors = list(Draft202012Validator(bir_body(symbols)).iter_errors(candidate))
        if errors:
            raise SchemaError('bir_body_v012:trusted-symbols', errors[0])
        bundle = assemble(contract, candidate['function'], candidate['body'])
        validation = ValidatorAdapter(self.store, exact_fixture_domain=self.executor.exact_fixture_domain).check(bundle)
        return dict(candidate_id=candidate['candidate_id'], validation=validation, submitted=False, independent_evidence=False)

    def _plan(self, args):
        target, plan = args['target'], args['plan']
        self._node(target)
        # Hypothetical bindings only. Actual BIND must later repeat authorization.
        nodes = {key: dict(bindings={}) for key in self.visible['nodes']}
        checks = []
        for step in plan['steps']:
            owner = step.get('binding_node', target)
            self._node(owner)
            if owner != target:
                parent = owner
                while parent is not None and parent != target:
                    parent = self.visible['nodes'][parent]['parent']
                if parent != target or self.visible['nodes'][owner]['status'] != 'CLOSED':
                    raise PermissionError('cross-node binding requires a closed descendant')
            check = self.executor.bind(owner, step['primitive'])
            checks.append(dict(node=owner, primitive=step['primitive'], check=check))
            if check['status'] == 'PASS':
                nodes[owner]['bindings'][step['primitive']] = dict(check, status='Bound')
        prepared = self.executor.prepare(target, plan, nodes, facts=self.visible['facts'])
        # Lowered source/payloads need not be projected as a supposed verification.
        preparation = select(prepared, ('status', 'reason', 'validation', 'stage', 'category', 'details', 'error_type'))
        preparation['binding_checks'] = checks
        # Invalid wiring must reach prepare and retain actionable diagnostics.
        # Only a successful preflight is eligible for shorthand staging.
        if prepared.get('status') == 'PASS':
            self.register_plan(args)
        return dict(candidate_id=args['candidate_id'], preparation=preparation, submitted=False, independent_evidence=False)

    def _diagnostics(self, value, args):
        text = canonical(value)
        offset, limit = args.get('offset', 0), args.get('limit', 8192)
        if offset or len(text) > limit:
            end = min(offset + limit, len(text))
            value = dict(format='canonical-json', text=text[offset:end], total_chars=len(text),
                         next_offset=end if end < len(text) else None)
        return dict(diagnostics=value)

    def _dispatch(self, name, args):
        if name == 'list_bir_capabilities':
            return dict(capabilities=dict(statements={k: list(v) for k, v in STATEMENTS.items()},
                operators={k: dict(arity=v[1]) for k, v in OPS.items()},
                other_expressions=['const', 'ref', 'unsupported', *SPECIAL_ARITIES],
                builtin_types=sorted(BUILTINS), profile=PROFILE, grammar=core_defs(),
                execution_boundary='Static Schema/Shape acceptance is not execution support. Legacy task Runtime keeps its prior domain and execution limits. Reverse v0.3 uses explicit reviewed input domains and an explicit semantic context; schema acceptance does not authorize that context or task admission. Unsupported domains remain UNKNOWN. No raw Python execution.'))
        if name == 'get_bir_reference':
            topic = args['topic']
            defs = core_defs()
            if topic in STATEMENTS:
                examples = dict(assign=dict(op='assign', target='fn:syntax_example/sym:item', value={'const': 0}),
                    **{'return': dict(op='return', value={'const': 0})},
                    branch=dict(op='branch', cond={'const': True}, then=[], **{'else': []}),
                    foreach=dict(op='foreach', target='fn:syntax_example/sym:item', iter={'ref': 'fn:syntax_example/sym:items'}, body=[]),
                    append=dict(op='append', target='fn:syntax_example/sym:items', value={'const': 0}),
                    unsupported=dict(op='unsupported', reason='unavailable behavior'))
                examples.update({'while':dict(op='while',cond={'const':False},body=[],**{'else':[]}),
                    'break':{'op':'break'},'continue':{'op':'continue'},
                    'raise':{'op':'raise','exception':'ValueError','args':[{'const':'example'}]},
                    'try_catch':{'op':'try_catch','body':[],'handlers':[{'exception':'ValueError','body':[]}],'else':[],'finally':[]}})
                value = dict(topic=topic, fields=list(STATEMENTS[topic]), example=examples[topic],
                    example_symbols={'fn:syntax_example/sym:item': {'name': 'item', 'type': {'builtin': 'int'}},
                                     'fn:syntax_example/sym:items': {'name': 'items', 'type': {'list': {'builtin': 'int'}}}},
                    example_scope='Independent syntax example, not the task answer. Statement IDs are tool-assigned; symbol binding, effects and function return coverage still require Validator.',
                    grammar=defs['statement'])
            elif topic in OPS:
                value = dict(topic=topic, arity=OPS[topic][1], grammar=defs['expression'],
                             example=dict(expr=topic, args=[{'const': 1}] * OPS[topic][1]))
            elif topic in set(SPECIAL_ARITIES) | {'const','ref','unsupported'}:
                examples = dict(list={'expr': 'list', 'args': [{'const': 1}]},
                    tuple={'expr': 'tuple', 'args': [{'const': 1}, {'const': True}]},
                    get_item={'expr':'get_item','args':[{'expr':'list','args':[{'const':1}]},{'const':0}]},
                    call={'expr': 'call', 'primitive': 'int.absolute', 'args': [{'const': -1}]},
                    const={'const': 1}, ref={'ref': 'fn:syntax_example/sym:item'}, unsupported={'unsupported': 'unknown behavior'})
                value = dict(topic=topic, grammar=defs['expression'], example=examples[topic],
                    rules='Shape grammar only. Use declared symbols and registered Primitive IDs. Primitive arity/types/effects are checked by the Validator/linker; unsupported retains UNKNOWN.')
            elif topic in BUILTINS or topic in {'optional', 'named', 'type_ref', 'types'}:
                value = dict(topic=topic, grammar=defs['profile_type'], builtin_types=sorted(BUILTINS),
                             rules='Core Profile valid_type is authoritative; no implicit float/third-party BIR types. Exact runtime-domain support is a separate Validator gate.')
            elif '.' in topic and topic.split('.')[0] in STATEMENTS:
                statement, field = topic.split('.', 1)
                if field not in STATEMENTS[statement]:
                    raise KeyError('field is not part of this statement')
                grammar = next(row for row in defs['statement']['oneOf'] if row['properties']['op']['const'] == statement)
                value = dict(topic=topic, field=field, grammar=grammar['properties'][field])
            elif topic in {'expression', 'statement', 'body', 'profile_type', 'symbols', 'profile', 'params'}:
                value = dict(topic=topic, grammar=defs.get(topic, defs),
                    rules='Use exact trusted BCS symbol IDs for ref and targets. Branches require definite assignment; foreach may execute zero times. Tools assign statement IDs. Type/effect/primitive constraints require Validator diagnostics.')
            else:
                raise KeyError('unknown BIR reference topic: ' + topic)
            value['definitions'] = defs
            return dict(reference_entry=value)
        if name == 'inspect_interface':
            return dict(interface=self._interface(args['target']))
        if name == 'search_primitives':
            self._node(args['target'])
            ranked = BM25Retriever(self.executor.catalog).retrieve(args['query'], limit=None)
            matches = [dict(select(self.executor.catalog[row['id']], ('id', 'revision', 'description', 'inputs', 'output', 'contracts', 'effects')),
                            score=row['score'], compatibility=self.executor.bind(args['target'], row['id'])) for row in ranked]
            return dict(matches=matches[args['offset']:args['offset'] + args['limit']], total=len(matches),
                        offset=args['offset'], binding_authorized=False)
        if name == 'inspect_primitive':
            self._node(args['target'])
            row = self.executor.catalog.get(args['primitive'])
            if row is None:
                raise KeyError('Primitive is not in the visible library')
            provider = self.executor.providers.get(args['primitive'])
            # Evidence paths and internals are not a teacher source-reading grant.
            providers = [select(provider, ('id', 'revision', 'semantic_revision', 'implementation', 'python', 'dependencies', 'entry'))] if provider else []
            return dict(primitive=select(row, ('id', 'revision', 'description', 'inputs', 'output', 'contracts', 'effects', 'obligations', 'tags', 'errors')),
                        providers=providers, compatibility=self.executor.bind(args['target'], args['primitive']), binding_authorized=False)
        if name == 'validate_body':
            return self._candidate_body(args)
        if name == 'validate_primitive_plan':
            return self._plan(args)
        if name == 'get_diagnostics':
            if 'attempt_id' in args:
                row = self.store.get('raw', args['attempt_id'])
                if row is None or row.get('scope') != self.scope:
                    raise PermissionError('attempt is outside this exploration session')
                return self._diagnostics(dict(output=self.store.read(row['proposal_ref'])), args)
            if 'action_index' in args:
                rows = self.visible.get('recent_feedback', [])
                if args['action_index'] >= len(rows):
                    raise KeyError('formal action diagnostic is not present in this decision context')
                return self._diagnostics(copy.deepcopy(rows[args['action_index']]), args)
            if 'call_id' in args:
                record = self.store.get('raw', self._key('tool', args['call_id']))
                if record is None:
                    raise PermissionError('observation is not in this exploration session')
                result = copy.deepcopy(record['result'])
                ref = ((result.get('error') or {}).get('details') or {}).get('full_error_ref')
                value = {'observations': [result]}
                if ref:
                    value['full_error'] = self.store.read(ref)
                return self._diagnostics(value, args)
            identifier = args['candidate_id']
            rows = [row['result'] for row in self.store.records('raw')
                    if row.get('scope') == self.scope and row.get('kind') == 'teacher-tool-observation'
                    and ((row.get('result', {}).get('data') or {}).get('candidate_id') == identifier
                         or row.get('candidate_id') == identifier)]
            if not rows:
                raise KeyError('no diagnostics recorded for this candidate')
            return self._diagnostics({'observations': rows}, args)
        if name == 'get_task_context':
            self._node(args['target'])
            sections = dict(requirements=select(self.visible, ('public_requirements',)),
                source=dict(source_target=self.visible.get('active_target'),
                            **select(self.visible.get('context_slice', {}), ('source_context', 'inherited_source_context'))),
                facts=select(self.visible, ('facts', 'unknowns', 'permissions')),
                frontier=select(self.visible, ('frontier', 'next_actions', 'active_target', 'recent_feedback')))
            return dict(context=sections if args['section'] == 'all' else sections[args['section']])
        if name == 'get_task_fact':
            self._node(args['target'])
            if self.queries is None:
                return dict(observation=dict(status='UNKNOWN', reason='no registered information source'), merged=False, merge_action='REQUIRE_OR_CLARIFY')
            key = self.queries.identity(args['query'])
            if key not in self.visible['permissions']:
                raise PermissionError('business information source is not authorized')
            observation = public(self.queries.read(key))
            return dict(observation=observation, merged=False, merge_action='REQUIRE_OR_CLARIFY')
        if name == 'translate_python_candidate':
            self._node(args['target'])
            contract = self.contracts.get(args['target'], {})
            if not contract.get('bir_context'):
                raise RuntimeError('trusted BIR interface is unavailable for static translation')
            body, receipt = translated_body(args['source'], contract, self.store)
            candidate = dict(kind='bir_body', target=args['target'], candidate_id=args['candidate_id'],
                function=next(iter(contract['bir_context']['functions'].values()))['name'], body=body)
            self.register_candidate(candidate)
            checked = self._candidate_body({'candidate': candidate})
            return dict(candidate_id=args['candidate_id'], candidate=candidate, validation=checked['validation'], executed=False, submitted=False)
        raise KeyError('tool is not registered')

    def _cache_key(self, name, args):
        identity = args
        if name in {'validate_body', 'validate_primitive_plan'}:
            try:
                candidate = (args.get('candidate') or self.candidate(args['candidate_id'])) if name == 'validate_body' else args
                identity = dict(content_key=candidate_key(candidate))
            except (ValueError, KeyError, TypeError):
                # Invalid input must reach dispatch for its durable diagnostic.
                identity = args
        return self._key('query-cache', digest([name, identity, self.versions, sorted(self.permissions)]))

    def cached(self, call):
        if self.store.get('raw', self._key('tool', call['call_id'])) is not None:
            return True
        name, args = call['tool'], call['arguments']
        key = self._cache_key(name, args)
        return name not in {'get_task_fact', 'get_diagnostics'} and self.store.get('raw', key) is not None

    def call(self, call, *, seconds_remaining=None):
        validate('teacher_tool_call_v012', call)
        public(call)
        name, args = call['tool'], call['arguments']
        identity = self._key('tool', call['call_id'])
        previous = self.store.get('raw', identity)
        if previous is not None:
            if TOOL_POLICY[name]['permission'] not in self.permissions:
                raise PermissionError('exploration tool is not authorized')
            if previous['call'] != call:
                raise ConstraintError('call ID reused with different arguments', call_id=call['call_id'])
            return copy.deepcopy(previous['result'])
        self.store.append('raw', self._key('tool-request', call['call_id']), dict(scope=self.scope, call=call, training_eligible=False))
        # Scope includes the exact Workspace revision; versions and permissions
        # prevent replay across source/configuration changes. Facts may be live.
        cache_key = self._cache_key(name, args)
        cacheable = name not in {'get_task_fact', 'get_diagnostics'}
        cached = self.store.get('raw', cache_key) if cacheable and TOOL_POLICY[name]['permission'] in self.permissions else None
        if cached is not None:
            if name == 'validate_body':
                self.register_candidate(args.get('candidate') or self.candidate(args['candidate_id']))
            elif name == 'validate_primitive_plan' and (cached['result'].get('data') or {}).get('preparation', {}).get('status') == 'PASS':
                self.register_plan(args)
            result = copy.deepcopy(cached['result'])
            result['call_id'] = call['call_id']
            candidate_id = args.get('candidate_id') or args.get('candidate', {}).get('candidate_id')
            if candidate_id and result.get('data') and 'candidate_id' in result['data']:
                result['data']['candidate_id'] = candidate_id
            self.store.append('raw', identity, dict(kind='teacher-tool-observation', scope=self.scope,
                call=call, result=result, candidate_id=candidate_id, cache_hit=True, cache_source=cache_key, charged_cost=dict(calls=0, units=0, seconds=0.0), training_eligible=False))
            return result
        started = time.monotonic()
        policy = TOOL_POLICY[name]
        result = dict(kind='tool_result', tool=name, call_id=call['call_id'], status='OK', data=None, error=None,
            sources=[dict(source='teacher-tools:' + self.scope, revision=digest(self.versions))],
            versions=self.versions, evidence_refs=[], authority='observation-only',
            cost=dict(calls=1, units=policy['cost_units'], seconds=0.0))
        try:
            if policy['permission'] not in self.permissions:
                raise PermissionError('exploration tool is not authorized')
            limit = min(policy['timeout_seconds'], seconds_remaining) if seconds_remaining is not None else policy['timeout_seconds']
            with deadline(limit):
                result['data'] = public(self._dispatch(name, args))
            data = result['data']
            observation = data.get('observation', {})
            if isinstance(observation.get('source'), str) and isinstance(observation.get('revision'), str) and observation['source'] and observation['revision']:
                result['sources'].append(dict(source=observation['source'], revision=observation['revision']))
            check = data.get('validation') or data.get('preparation') or data.get('observation')
            if check:
                gate = check.get('gates', {}).get('enter_behavior', check.get('status', 'UNKNOWN'))
                result['status'] = 'OK' if gate == 'PASS' else 'FAIL' if gate == 'FAIL' else 'UNKNOWN'
            ref = self.store.artifact(data)
            result['evidence_refs'] = [ref]  # Trace artifacts, never independent acceptance evidence.
            if len(canonical(result).encode()) > self.max_result_bytes:
                raise ValueError('tool result exceeded the permitted response size')
        except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as error:
            category = ('PERMISSION_DENIED' if isinstance(error, PermissionError) else
                        'INFRASTRUCTURE_ERROR' if isinstance(error, (TimeoutError, OSError)) else
                        'CONFIGURATION_BLOCKED' if isinstance(error, RuntimeError) else
                        'STATIC_SEMANTIC_ERROR' if isinstance(error, SchemaError) and error.details.get('schema') == 'bir_body_v012:trusted-symbols' else 'PROTOCOL_ERROR')
            details = failure(error, 'teacher-tool.' + name, category)
            try:
                public(details)
            except ValueError:
                details.pop('details', None)
            details['reason'] = details['reason'] or type(error).__name__
            error_ref = self.store.artifact(details)
            result['evidence_refs'].append(error_ref)
            if len(details['reason']) > 4000 or len(canonical(details).encode()) > 32768:
                details['reason'] = details['reason'][:4000]
                details['details'] = dict(full_error_ref=error_ref)
            result.update(status='UNKNOWN' if category in {'INFRASTRUCTURE_ERROR', 'CONFIGURATION_BLOCKED'} else 'FAIL', data=None,
                          error={key: details[key] for key in ('stage', 'category', 'reason', 'error_type', 'details') if key in details})
        result['cost']['seconds'] = time.monotonic() - started
        validate('teacher_tool_result_v012', result)
        public(result)
        if cacheable and result['error'] is None:
            self.store.append('raw', cache_key, dict(result=result, training_eligible=False))
        candidate_id = args.get('candidate_id') or args.get('candidate', {}).get('candidate_id')
        self.store.append('raw', identity, dict(kind='teacher-tool-observation', scope=self.scope,
            call=call, result=result, candidate_id=candidate_id, cache_hit=False, charged_cost=copy.deepcopy(result['cost']), training_eligible=False))
        return result
