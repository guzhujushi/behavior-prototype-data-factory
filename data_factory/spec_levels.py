"""Explicit public specification variants, independent of evaluator cases/plans."""
import copy
from .runner import _contains_evaluator_fields

FIELDS = {'description', 'unknowns', 'permissions', 'public_requirements'}


def specification(task, level=0):
    if type(level) is not int or level not in (0, 1, 2):
        raise ValueError('SpecLevel must be 0, 1 or 2')
    result = copy.deepcopy(task)
    variants = result.pop('spec_levels', {})
    if level:
        variant = variants.get(str(level))
        if variant is None or not isinstance(variant, dict) or set(variant) - FIELDS:
            raise ValueError('explicit public SpecLevel variant required; never synthesize from oracle')
        result.update(copy.deepcopy(variant))
    if _contains_evaluator_fields(result):
        raise ValueError('evaluator data in public specification')
    result['spec_level'] = level
    return result
