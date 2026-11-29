"""Suggestions are untrusted candidates, reusing the existing ingest/review lane."""
import copy
from .common.schema import canonical, digest, validate
from .common.feedback import failure
from .primitive_ingest import ingest
from .teacher_tools import public


def stage_suggestion(store, suggestion, *, scope, occurrence_id, visible, failure_ids=()):
    validate('primitive_suggestion_v012', suggestion)
    public(suggestion)
    if suggestion['related_task'] not in visible['nodes']:
        raise PermissionError('suggestion task is outside this decision context')
    if not set(suggestion['related_failures']) <= set(failure_ids):
        raise PermissionError('suggestion may cite only observed failures in this session')
    # Canonical content, not a claim of general semantic equivalence. Task/failure
    # associations live in occurrences and do not split identical capabilities.
    capability = {key: copy.deepcopy(value) for key, value in suggestion.items()
                  if key not in {'kind', 'related_task', 'related_failures', 'use_case'}}
    capability_id = digest(capability)
    suggestion_ref = store.artifact(suggestion)
    candidate_key = 'teacher-suggestion:' + capability_id
    prior = store.get('raw', candidate_key)
    if prior is None:
        name = suggestion['name']
        proposal = dict(candidate_ref='teacher-suggestion:' + capability_id,
            operation='needs_review', target_ref=None,
            semantic_record=dict(id=name, revision=0, description=suggestion['needed_function'],
                inputs=suggestion['inputs'], output=suggestion['output'], tags=[], errors=[],
                effects=suggestion['effects'], contracts=dict(requires=suggestion['requires'], ensures=suggestion['ensures']),
                obligations=[], expandable=False,
                provenance=dict(source='teacher-suggestion:' + capability_id, license='UNKNOWN')),
            provider_proposal=None, optional_body_ref=None, source_refs=[],
            assumptions=['Provider names are suggestions, not installed or validated implementations.',
                         'Applicability: ' + suggestion['applicability'],
                         'Possible providers: ' + canonical(suggestion['possible_providers']),
                         'Validation plan: ' + suggestion['validation_plan']],
            obligations=['independent tests', 'human review', 'license review', 'contamination review'],
            unknowns=['No trusted provider or validation evidence is supplied.'], rationale=suggestion['gap_reason'])
        try:
            outcome = ingest(proposal, store)
        except (ValueError, KeyError, TypeError, OSError) as error:
            # Unsupported prospective signatures remain reviewable suggestions;
            # never replace them with a supported but semantically false type.
            outcome = dict(state='Suggestion', stored=False,
                           diagnostic=failure(error, 'suggestion.ingest', 'CONFIGURATION_BLOCKED'))
        prior = dict(kind='primitive-suggestion-candidate', capability=capability, capability_id=capability_id,
                     ingest=outcome, approval='pending', training_eligible=False, available_for_bind=False)
        store.append('raw', candidate_key, prior)
    occurrence = dict(scope=scope, suggestion_ref=suggestion_ref, capability_id=capability_id,
                      task=suggestion['related_task'], failure_ids=suggestion['related_failures'],
                      training_eligible=False)
    store.append('raw', 'teacher-suggestion-occurrence:' + digest([scope, occurrence_id]), occurrence)
    return dict(capability_id=capability_id, state=prior['ingest']['state'],
                candidate_id=prior['ingest'].get('candidate_id'), approval='pending', available_for_bind=False)
