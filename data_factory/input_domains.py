"""Prepare a reviewable task-domain document; preparation never grants trust."""
from copy import deepcopy
import hashlib

from behavior_proto.input_domain import describe, digest
from behavior_proto.profile import environment
from behavior_proto.reverse_ast import elaborate_reverse


def prepare(source, functions, *, reference, kind='task'):
    """Return canonical preview and PENDING domain for an external reviewer.

    functions maps function IDs to parameter IDs and {'type','constraints'}.
    Reviewers supply their own approval file after reviewing the resulting
    document, its exact bundle hash, environment and independent evidence.
    """
    functions=deepcopy(functions)
    bundle,_,diagnostic=elaborate_reverse(source,'selected-source.py',parameter_types=functions)
    for fid,parameters in functions.items():
        if fid not in bundle['bcs']['functions'] or not set(parameters) <= set(bundle['bcs']['functions'][fid]['params']):
            raise ValueError('domain preview refers to unknown function/parameter')
    document={'version':1,'functions':functions,'source':{'kind':kind,'reference':reference},
              'environment':environment(),'review':{'state':'pending','reviewer':'UNREVIEWED','evidence_ref':'NOT_RUN'},
              'bundle_digest':digest(bundle),'source_hash':hashlib.sha256(source.encode()).hexdigest(),
              'boundary':'exact-builtin-task-domain'}
    describe(document)
    return {'bundle':bundle,'domain':document,'diagnostic':diagnostic,'trusted':False,
            'note':'Preview only; external digest authorization and kernel validation are still required'}
