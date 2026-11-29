"""Operator-controlled tool ablations; never a teacher permission grant."""
from .teacher_tools import TOOL_POLICY

GROUPS = dict(syntax=('list_bir_capabilities', 'get_bir_reference'),
    interface=('inspect_interface',), retrieval=('search_primitives', 'inspect_primitive'),
    precheck=('validate_body', 'validate_primitive_plan'), diagnostics=('get_diagnostics',),
    context=('get_task_context',), facts=('get_task_fact',), translation=('translate_python_candidate',))


def permissions(config=None):
    config = config or {}
    if set(config) - {'default_enabled', 'groups', 'tools', 'suggestions_enabled'}:
        raise ValueError('unknown ablation option')
    default = config.get('default_enabled', True)
    groups, tools = config.get('groups', {}), config.get('tools', {})
    if set(groups) - set(GROUPS) or set(tools) - set(TOOL_POLICY):
        raise ValueError('unknown ablation group/tool')
    if any(type(value) is not bool for value in [default, config.get('suggestions_enabled', True), *groups.values(), *tools.values()]):
        raise ValueError('ablation switches must be boolean')
    enabled = {name: default for name in TOOL_POLICY}
    for group, value in groups.items():
        enabled.update({name: value for name in GROUPS[group]})
    enabled.update(tools)
    return tuple('explore:' + name for name in sorted(enabled) if enabled[name])
