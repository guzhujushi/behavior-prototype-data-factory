"""Validate the Runtime-provided inputs that may reach a live teacher."""
from .schema import validate

SLICE_FIELDS = ("target", "description", "obligations", "unknowns", "permissions", "catalog")
EVALUATOR_FIELDS = {"reference", "hidden_tests"}


class TeacherInputError(ValueError):
    """A live request did not provide a valid visible slice."""


def _contains_evaluator_fields(value):
    if isinstance(value, dict):
        return bool(EVALUATOR_FIELDS.intersection(value)) or any(
            _contains_evaluator_fields(item) for item in value.values()
        )
    if isinstance(value, list):
        return any(_contains_evaluator_fields(item) for item in value)
    return False


def validate_live_teacher_input(value):
    """Reject malformed envelopes and evaluator fields before transport or persistence."""
    if _contains_evaluator_fields(value):
        raise TeacherInputError("evaluator fields present in live teacher input")
    try:
        return validate("reasoning_slice", value)
    except (TypeError, ValueError):
        raise TeacherInputError("live teacher requires a visible slice and base_revision") from None
