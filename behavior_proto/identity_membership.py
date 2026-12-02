"""P3 pure identity evidence and closed, per-occurrence membership proofs.

No P2 heap or object materialization. No source execution or dynamic protocols.
"""
import ast
from .resolve import alias

IDENTITY_OPS = {'identity': ast.Is, 'not_identity': ast.IsNot}


def identity_relation(expressions, values):
    """Return a relation only from existing local reference evidence."""
    left, right = expressions
    if left.keys() == right.keys() == {'ref'} and left['ref'] == right['ref']:
        return 'SAME', 'same resolved reference evaluated without intervening effects'
    if all(x.keys() == {'const'} and x['const'] is None for x in expressions):
        return 'SAME', 'Python None singleton'
    # Value locations also encode reachability (e.g. get_item), not always
    # exact referents. Only fresh list constructors establish that distinction.
    if not all(x.get('expr') == 'list' for x in expressions):
        return 'UNKNOWN', 'P2 exact referent provenance missing; reachability/alias locations alone are insufficient'
    relation = alias(values[0].locations, values[1].locations)
    if relation == 'MUST_ALIAS_WITHIN_SINGLE_EXECUTION':
        return 'SAME', 'existing single-execution allocation alias evidence'
    if relation == 'NO_ALIAS':
        return 'DISTINCT', 'existing disjoint single-execution allocation evidence'
    return 'UNKNOWN', 'P2 instance/reference/lifetime evidence missing; equality is not identity evidence'


def membership_expansion(node):
    """Prove THIS occurrence from syntax; reject names, callbacks and iterators."""
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1
            and isinstance(node.ops[0], (ast.In, ast.NotIn))):
        return None
    needle, container = node.left, node.comparators[0]
    if not (isinstance(needle, ast.Constant) and type(needle.value) in (int, str)
            and isinstance(container, (ast.List, ast.Tuple))
            and all(isinstance(x, ast.Constant) and type(x.value) is type(needle.value)
                    for x in container.elts)):
        return None
    comparisons = [{'expr': 'eq', 'args': [{'const': needle.value}, {'const': x.value}]}
                   for x in container.elts]
    result = {'const': False}
    for comparison in reversed(comparisons):
        result = comparison if result == {'const': False} else {'expr': 'or', 'args': [comparison, result]}
    if isinstance(node.ops[0], ast.NotIn):
        result = {'expr': 'not', 'args': [result]}
    proof = {'rule': 'PY.MEMBERSHIP.CLOSED_LITERAL',
             'domain': {'needle': type(needle.value).__name__, 'container': type(container).__name__,
                        'elements': [x.value for x in container.elts], 'needle_value': needle.value},
             'effects': [], 'shared_iteration_state': False,
             'reason': 'fresh exact builtin literal sequence; homogeneous exact int/str equality is pure and total; identity shortcut has the same boolean result; ordered or stops at first match; no callback or observable operand evaluation',
             'expansion': result}
    return result, proof
