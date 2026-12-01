"""Closed teacher envelopes and BIR grammar derived from the reference kernel.

No generated file or secondary operator table is authoritative. JSON Schema
checks wire shape; Assembly/Shape/Resolver/Validator still own semantic gates.
"""
import copy
from behavior_proto.shape import STATEMENTS
from behavior_proto.profile import OPS, SPECIAL_ARITIES, BUILTINS
from behavior_proto.kernel_control import EXCEPTIONS
from behavior_proto.validator import EXPRESSION_OPS
from .common.schema import ROOT, parse, schema

VERSION = 'teacher-exploration-0.1.2'
TEXT = {'type': 'string', 'minLength': 1, 'maxLength': 4000}
ID = {'type': 'string', 'minLength': 1, 'maxLength': 256}
TARGET = {'type': 'string', 'minLength': 1, 'maxLength': 1024}


def obj(properties, required=None):
    return dict(type='object', additionalProperties=False, properties=properties,
                required=list(properties) if required is None else list(required))


def array(item, limit=128):
    return dict(type='array', items=item, maxItems=limit)


def core_defs(symbols=None):
    if set(EXPRESSION_OPS) - set(OPS) != set(SPECIAL_ARITIES):
        raise RuntimeError('core special expression grammar changed; update the schema field adapter')
    symbol = ({'enum': list(symbols)} if symbols else {'not': {}}) if symbols is not None else {'type': 'string', 'minLength': 1}
    expression = {'$ref': '#/$defs/expression'}
    body = array({'$ref': '#/$defs/statement'}, 256)
    variants = [obj({'const': {'type': ['integer', 'boolean', 'string', 'null']}}),
                obj({'ref': symbol}), obj({'unsupported': TEXT})]
    for name, (_, arity) in sorted(OPS.items()):
        variants.append(obj({'expr': {'const': name}, 'args': dict(type='array', items=expression,
                            minItems=arity, maxItems=arity)}))
    for name in ('list', 'tuple'):
        variants.append(obj({'expr': {'const': name}, 'args': array(expression)}))
    variants.append(obj({'expr': {'const': 'call'}, 'args': array(expression),
                         'primitive': {'type': 'string', 'minLength': 1}}))
    for name,arity in SPECIAL_ARITIES.items():
        if arity is not None:
            variants.append(obj({'expr':{'const':name},'args':dict(type='array',items=expression,minItems=arity,maxItems=arity)}))
    # Shape accepts unknown expression names for diagnostic preservation. They
    # are not advertised as executable capabilities; Validator must reject them.
    variants.append(obj({'expr': {'type': 'string', 'minLength': 1,
                                  'not': {'enum': sorted(set(OPS) | set(SPECIAL_ARITIES))}},
                         'args': array(expression)}))
    roles = dict(target=symbol, value=expression, cond=expression, iter=expression,
                 then=body, **{'else': body,'finally':body}, body=body, reason=TEXT,
                 exception={'enum':[None,*sorted(EXCEPTIONS)]},args=array(expression),
                 handlers=array(obj({'exception':{'enum':[None,*sorted(EXCEPTIONS)]},'body':body,'target':symbol},['exception','body'])))
    statements = []
    for name, fields in sorted(STATEMENTS.items()):
        properties = dict(op={'const': name}, id={'type': 'string', 'minLength': 1})
        properties.update({field: roles[field] for field in fields})
        if name == 'raise':properties['cause']=expression
        rule=obj(properties,['op',*fields])
        if name == 'raise':
            rule['allOf']=[{'if':{'properties':{'exception':{'type':'null'}}},'then':{'properties':{'args':{'maxItems':0}},'not':{'required':['cause']}}}]
        statements.append(rule)
    type_ref = {'$ref': '#/$defs/profile_type'}
    return dict(value=parse((ROOT / 'schemas/workspace_action_v012.schema.json').read_text())['$defs']['value'],
        expression={'oneOf': variants}, statement={'oneOf': statements}, body=body,
        profile_type={'oneOf': [obj({'builtin': {'enum': sorted(BUILTINS)}}),
            obj({'unknown': {'const': True}}), obj({'type_ref': {'type': 'string', 'minLength': 1}}),
            obj({'list': type_ref}), obj({'optional': type_ref}),
            obj({'named': obj({'id': {'type': 'string', 'minLength': 1}, 'base': type_ref})})]})


def bir_body(symbols=None):
    properties = dict(kind={'const': 'bir_body'}, candidate_id=ID, target=TARGET,
                      function={'type': 'string', 'minLength': 1}, body={'$ref': '#/$defs/body'}, repair_of=ID)
    return dict(obj(properties, ['kind', 'candidate_id', 'target', 'function', 'body']),
                **{'$defs': core_defs(symbols)})


def primitive_suggestion():
    suggested_type = {'oneOf': [{'$ref': '#/$defs/profile_type'}, obj({'proposed_type': TEXT})]}
    return dict(obj(dict(kind={'const': 'primitive_suggestion'}, name=ID,
        needed_function=TEXT, use_case=TEXT, inputs=array(suggested_type, 32),
        output=suggested_type, requires=array(TEXT), ensures=array(TEXT),
        effects=array(TEXT), applicability=TEXT, gap_reason=TEXT,
        possible_providers=array(TEXT, 16), validation_plan=TEXT,
        related_task=TARGET, related_failures=array(ID, 32))), **{'$defs': core_defs()})


def workspace_action(*, candidate_ids=()):
    # Preserve existing actions (and body assembly route); no new Runtime verbs.
    workspace = parse((ROOT / 'schemas/workspace_action_v012.schema.json').read_text())
    body = schema('protocol_body_v012')
    branches = [workspace, body]
    if candidate_ids:
        # Teacher-only shorthand, resolved before the unchanged core protocol.
        branches.append(obj(dict(copy.deepcopy(workspace['properties']), action={'const': 'IMPLEMENT'},
            params=obj({'candidate_id': dict(ID, enum=sorted(set(candidate_ids)))}))))
    return obj(dict(kind={'const': 'workspace_action'}, action={'oneOf': branches}))


def tool_arguments():
    target = obj({'target': TARGET})
    body = bir_body()
    body.pop('$defs')
    # Extract the actual Primitive DAG branch, rather than copy its wiring grammar.
    workspace = parse((ROOT / 'schemas/workspace_action_v012.schema.json').read_text())
    implement = next(rule['then']['properties']['params'] for rule in workspace['allOf']
                     if rule['if']['properties']['action'].get('const') == 'IMPLEMENT')
    plan = next(branch for branch in implement['properties']['plan']['oneOf']
                if branch['properties']['kind'].get('const') == 'primitives')
    return dict(
        list_bir_capabilities=obj({}),
        get_bir_reference=obj({'topic': TEXT}),
        inspect_interface=target,
        search_primitives=obj(dict(target=TARGET, query=TEXT, offset={'type': 'integer', 'minimum': 0},
                                   limit={'type': 'integer', 'minimum': 1, 'maximum': 50})),
        inspect_primitive=obj(dict(target=TARGET, primitive=ID)),
        validate_body={'oneOf': [obj({'candidate': body}), obj({'candidate_id': ID})]},
        validate_primitive_plan=obj(dict(target=TARGET, candidate_id=ID, plan=plan)),
        get_diagnostics={'oneOf': [obj(dict({field: rule},
            offset={'type': 'integer', 'minimum': 0}, limit={'type': 'integer', 'minimum': 1, 'maximum': 8192}), [field])
            for field, rule in [('call_id', ID), ('candidate_id', ID), ('attempt_id', ID),
                                ('action_index', {'type': 'integer', 'minimum': 0, 'maximum': 2})]]},
        get_task_context=obj(dict(target=TARGET, section={'enum': ['all', 'requirements', 'source', 'facts', 'frontier']})),
        get_task_fact=obj(dict(target=TARGET, query=TEXT)),
        translate_python_candidate=obj(dict(target=TARGET, candidate_id=ID,
                                            source={'type': 'string', 'minLength': 1, 'maxLength': 32768})))


def tool_call():
    return dict(oneOf=[obj(dict(kind={'const': 'tool_call'}, call_id=ID, tool={'const': name}, arguments=args))
                        for name, args in tool_arguments().items()], **{'$defs': core_defs()})


RESULT_FIELDS = {
    'list_bir_capabilities': ('capabilities',), 'get_bir_reference': ('reference_entry',),
    'inspect_interface': ('interface',), 'search_primitives': ('matches', 'total', 'offset', 'binding_authorized'),
    'inspect_primitive': ('primitive', 'providers', 'compatibility', 'binding_authorized'),
    'validate_body': ('candidate_id', 'validation', 'submitted', 'independent_evidence'),
    'validate_primitive_plan': ('candidate_id', 'preparation', 'submitted', 'independent_evidence'),
    'get_diagnostics': ('diagnostics',), 'get_task_context': ('context',),
    'get_task_fact': ('observation', 'merged', 'merge_action'),
    'translate_python_candidate': ('candidate_id', 'candidate', 'validation', 'executed', 'submitted'),
}


def tool_result():
    error = obj(dict(stage=TEXT, category=TEXT, reason=TEXT, error_type=TEXT,
                     details={'type': 'object'}), ['stage', 'category', 'reason', 'error_type'])
    branches = []
    for name, fields in RESULT_FIELDS.items():
        types = {'total': {'type': 'integer', 'minimum': 0}, 'offset': {'type': 'integer', 'minimum': 0},
                 'matches': array({'type': 'object'}, 50), 'providers': array({'type': 'object'}),
                 'binding_authorized': {'const': False}, 'submitted': {'const': False},
                 'executed': {'const': False}, 'independent_evidence': {'const': False},
                 'merged': {'const': False}, 'candidate_id': ID, 'merge_action': {'const': 'REQUIRE_OR_CLARIFY'}}
        data = obj({key: types.get(key, {'type': 'object'}) for key in fields})
        properties = dict(kind={'const': 'tool_result'}, tool={'const': name}, call_id=ID,
            status={'enum': ['OK', 'FAIL', 'UNKNOWN']},
            data={'anyOf': [data, {'type': 'null'}]}, error={'anyOf': [error, {'type': 'null'}]},
            sources=array(obj(dict(source=TEXT, revision=TEXT))), versions={'type': 'object', 'additionalProperties': {'type': 'string'}},
            evidence_refs=array({'type': 'string', 'pattern': '^[a-f0-9]{64}$'}),
            authority={'const': 'observation-only'}, cost=obj(dict(calls={'const': 1},
                seconds={'type': 'number', 'minimum': 0}, units={'type': 'integer', 'minimum': 1})))
        branch = obj(properties)
        branch['oneOf'] = [
            {'properties': {'data': data, 'error': {'type': 'null'}}},
            {'properties': {'status': {'enum': ['FAIL', 'UNKNOWN']}, 'data': {'type': 'null'}, 'error': error}},
        ]
        branches.append(branch)
    return {'oneOf': branches}


def native_definitions():
    return [dict(type='function', function=dict(name=name,
        description='Read-only exploration tool; never submits Workspace actions or creates trusted evidence.',
        parameters=dict(copy.deepcopy(args), **{'$defs': core_defs()}))) for name, args in tool_arguments().items()]


def schema_for(name):
    builders = dict(teacher_tool_call_v012=tool_call, teacher_tool_result_v012=tool_result,
        primitive_suggestion_v012=primitive_suggestion, bir_body_v012=bir_body,
        teacher_workspace_action_v012=workspace_action)
    if name == 'teacher_exploration_v012':
        return exploration_schema()
    result = builders[name]()
    result.setdefault('$defs', core_defs())
    return result


def exploration_schema(tool_names=None, *, allow_suggestions=True, commit=False, candidate_ids=()):
    """The response contract reflects the exact operator-approved tool menu."""
    available = set(tool_arguments())
    enabled = available if tool_names is None else set(tool_names)
    if not enabled <= available:
        raise ValueError('unknown exploration tool')
    if commit:
        return dict(oneOf=[workspace_action(candidate_ids=candidate_ids)], **{'$defs': core_defs()})
    branches = []
    if enabled:
        calls = tool_call()
        calls.pop('$defs', None)
        calls['oneOf'] = [row for row in calls['oneOf']
                          if row['properties']['tool']['const'] in enabled]
        branches.append(calls)
    for build in ([primitive_suggestion] if allow_suggestions else []) + [bir_body, workspace_action]:
        value = workspace_action(candidate_ids=candidate_ids) if build is workspace_action else build()
        value.pop('$defs', None)
        branches.append(value)
    return dict(oneOf=branches, **{'$defs': core_defs()})


def validate_exploration(value, spec, *, name='teacher_exploration_v012'):
    """Validate the full contract, then explain the selected envelope's error.

    The tool branch is not the whole response schema. Never relax body grammar
    or tool permissions to make a oneOf error disappear.
    """
    from jsonschema import Draft202012Validator
    from .common.schema import SchemaError, canonical
    from .common.feedback import ConstraintError
    canonical(value)
    errors = list(Draft202012Validator(spec).iter_errors(value))
    if not errors:
        return value
    kinds = [branch['properties']['kind']['const'] for branch in spec['oneOf']
             if 'kind' in branch.get('properties', {})]
    selected = None
    if isinstance(value, dict):
        action = value.get('action')
        if isinstance(action, dict) and isinstance(action.get('params'), dict) and 'candidate_id' in action['params']:
            allowed = sorted({identifier for root in spec['oneOf'] for branch in root.get('properties', {}).get('action', {}).get('oneOf', [])
                for identifier in branch.get('properties', {}).get('params', {}).get('properties', {}).get('candidate_id', {}).get('enum', [])})
            if action['params']['candidate_id'] not in allowed:
                raise ConstraintError('candidate reference is unavailable; submit full BIR body or Primitive plan, or stage a candidate in EXPLORE first',
                    field='$.action.params.candidate_id', actual=action['params']['candidate_id'], expected=allowed,
                    hint='An empty candidate index cannot be referenced. Never invent candidate IDs.')
        kind = value.get('kind')
        for branch in spec['oneOf']:
            if kind is not None and branch.get('properties', {}).get('kind', {}).get('const') == kind:
                selected = branch
            for tool in branch.get('oneOf', []):
                if tool.get('properties', {}).get('kind', {}).get('const') == 'tool_call':
                    if 'tool_call' not in kinds:
                        kinds.append('tool_call')
                    if kind == 'tool_call' and value.get('tool') == tool['properties']['tool']['const']:
                        selected = tool
        if kind == 'tool_call' and selected is None:
            raise ConstraintError('tool is disabled or unknown in the current menu; submit a permitted Workspace action instead',
                field='$.tool', actual=value.get('tool'), expected='a tool from exploration.enabled_tools in EXPLORE mode')
        if 'tool_call' in value and kind is None:
            raise ConstraintError('do not wrap tool_call in another object; emit kind, call_id, tool, arguments at the root',
                field='$', actual=value, expected=kinds)
    if selected is not None:
        diagnostic_schema = dict(selected, **{'$defs': spec['$defs']})
        specific = list(Draft202012Validator(diagnostic_schema).iter_errors(value))
        if specific:
            error = SchemaError(name, specific[0])
            error.details['hint'] = ('BIR uses {"ref":"<trusted symbol ID>"}; {"input":0}/{"step":"id"} belong only to a Primitive plan. '
                'Use kind=workspace_action with IMPLEMENT params.plan.kind=primitives for a DAG, or correct the BIR body. '
                'The output schema travels in response_format, the system message or the native tool menu; check exploration.enabled_tools and mode.')
            raise error
    raise SchemaError(name, errors[0])
