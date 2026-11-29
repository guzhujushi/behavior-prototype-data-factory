"""Public failure envelopes. Never include evaluator cases or private responses."""
from .storage import safe

class ConstraintError(ValueError):
    def __init__(self, reason, **details):
        self.details = details
        super().__init__(reason)


class ProposalError(ValueError):
    def __init__(self, feedback):
        self.feedback = feedback
        super().__init__(feedback['reason'])

def failure(error, stage, category='PROTOCOL_ERROR'):
    if hasattr(error, 'feedback'):
        return dict(error.feedback)
    reason = str(error)
    try:
        safe(reason)
    except ValueError:
        reason = 'sensitive error text withheld'
    result = dict(stage=stage, category=category, reason=reason,
                  error_type=type(error).__name__)
    if hasattr(error, 'details'):
        result['details'] = error.details
    try:
        safe(result)
    except ValueError:
        result.pop('details', None)
        result['details_withheld'] = 'sensitive diagnostic fields'
    return result


def public_feedback(value):
    """Project execution summaries without granting access to private case rows.

    Raw Workspace events remain unchanged. Even candidate-returned values can
    reveal private case inputs, so no per-case observations or oracle artifact
    references are sent back to a teacher.
    """
    if isinstance(value, list):
        return [public_feedback(row) for row in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, child in value.items():
        if key == 'verification' and isinstance(child, dict):
            allowed = {'status', 'reason', 'executed', 'stage', 'category', 'error_type',
                       'obligations', 'strength', 'fact_dependencies'}
            result[key] = {field: public_feedback(item) for field, item in child.items() if field in allowed}
        elif key not in {'oracle_ref', 'oracle_cases', 'hidden_tests', 'reference_implementation', 'expected_results'}:
            result[key] = public_feedback(child)
    return result
