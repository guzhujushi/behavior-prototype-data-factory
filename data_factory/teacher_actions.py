"""Formal Primitive prerequisites, one Workspace action per decision.

Never calls Workspace.apply or installs hypothetical bindings. Every emitted
BIND is checked by the unchanged Runtime/executor. Continuations require the
actual stored PASS event and the exact resulting branch revision.
"""
import copy
from .common.schema import digest, validate
from .common.feedback import ConstraintError


class PrimitiveActionSequence:
    def __init__(self, store, owner):
        self.store, self.owner = store, owner
        self.feedback = None

    def _action(self, visible, target, kind, params, rationale):
        action = dict(version='workspace-0.1.2', action=kind, target=target,
            base_revision=visible['base_revision'], obligations=copy.deepcopy(visible['nodes'][target]['obligations']),
            params=copy.deepcopy(params), rationale=rationale)
        validate('workspace_action_v012', action)
        return action

    def submit(self, proposed, visible, *, sample_id):
        action = copy.deepcopy(proposed)
        plan = action.get('params', {}).get('plan') or {}
        if action.get('action') != 'IMPLEMENT' or plan.get('kind') != 'primitives':
            return action
        validate('workspace_action_v012', action)
        target = action['target']
        if target not in visible['nodes'] or action['base_revision'] != visible['base_revision']:
            raise ConstraintError('Primitive intent target/revision is not current', target=target)
        if set(action['obligations']) != set(visible['nodes'][target]['obligations']):
            raise ConstraintError('Primitive intent changes current obligations', target=target)
        intent = dict(target=target, plan=plan, obligations=action['obligations'],
                      root=visible['root'], origin_revision=visible['base_revision'], owner=self.owner, sample_id=sample_id)
        return self._next(intent, visible)

    def _next(self, intent, visible):
        target = intent['target']
        if target not in visible['nodes'] or intent['root'] != visible['root']:
            raise ConstraintError('Primitive continuation target/root is no longer visible')
        if set(intent['obligations']) != set(visible['nodes'][target]['obligations']):
            raise ConstraintError('Primitive continuation obligations changed')
        plan = intent['plan']
        identifier = digest(intent)
        for step in plan['steps']:
            owner = step.get('binding_node', target)
            if owner not in visible['nodes']:
                raise ConstraintError('Primitive binding owner is not visible', node=owner)
            if owner != target:
                parent = owner
                while parent is not None and parent != target:
                    parent = visible['nodes'][parent]['parent']
                if parent != target or visible['nodes'][owner]['status'] != 'CLOSED':
                    raise ConstraintError('cross-node binding requires a closed descendant', node=owner)
            bound = visible['nodes'][owner]['primitives'].get(step['primitive'])
            if bound in {'Bound', 'Implemented', 'Verified'}:
                continue
            if owner != target:
                raise ConstraintError('closed descendant lacks a current binding; repair it explicitly', node=owner, primitive=step['primitive'])
            action = self._action(visible, owner, 'BIND', {'primitive': step['primitive']},
                                  'Formal prerequisite for teacher Primitive intent ' + identifier)
            # The intent is untrusted, not a binding approval or static PASS.
            self.store.append('raw', 'teacher-action-step:' + digest(action), dict(
                kind='teacher-action-step', owner=self.owner, intent=intent, action=action,
                training_eligible=False, verified=False))
            return action
        return self._action(visible, target, 'IMPLEMENT', {'plan': plan},
                            'All required formal bindings are current for teacher intent ' + identifier)

    def continuation(self, visible):
        self.feedback = None
        # Find the last committed event for this exact branch, not the latest
        # event in another beam/run. before/after refs are private audit only.
        for record in self.store.records('workspace_events'):
            action = record.get('action') or {}
            if action.get('action') != 'BIND':
                continue
            step = self.store.get('raw', 'teacher-action-step:' + digest(action))
            if not step or step.get('owner') != self.owner:
                continue
            if record.get('sha256') != digest({k: v for k, v in record.items() if k != 'sha256'}):
                raise ValueError('Primitive continuation event hash mismatch')
            after = self.store.read(record['after_ref'])
            if after['revision'] != visible['base_revision'] or after['root'] != visible['root']:
                continue
            if action['target'] != (visible.get('active_target') or visible['root']):
                continue
            if record['gate'] != 'PASS':
                self.feedback = dict(original_candidate=step['intent'],
                    binding_action=action, feedback=copy.deepcopy(visible.get('recent_feedback', [])),
                    reason='Formal BIND did not pass; IMPLEMENT is not authorized')
                return None
            return self._next(step['intent'], visible)
        return None
