"""Out-of-band reviewed task domains; source annotations never grant trust.

The trust root is an explicit caller-supplied allowlist of document digests.
A source/IR document cannot authorize its own domain by setting review=approved.
No new BCS fields or type constructors are introduced.
"""
from copy import deepcopy
import hashlib
import json

from .profile import environment, valid_type


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                      allow_nan=False).encode()).hexdigest()


def exact_domain_type(value):
    if not valid_type(value):
        return False
    key = next(iter(value))
    return key == 'builtin' or key in {'list', 'optional'} and exact_domain_type(value[key])


def describe(document):
    required = {'version','functions','source','environment','review','bundle_digest','source_hash','boundary'}
    if not isinstance(document, dict) or document.keys() != required or type(document['version']) is not int or document['version'] != 1:
        raise ValueError('invalid input-domain document')
    for key in ('bundle_digest','source_hash'):
        value = document[key]
        if not isinstance(value,str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
            raise ValueError('domain requires content hashes')
    source = document['source']
    if not isinstance(source,dict) or source.keys() != {'kind','reference'} or source['kind'] not in {'task','fixture'} or not isinstance(source['reference'],str) or not source['reference']:
        raise ValueError('domain requires task/fixture provenance')
    review = document['review']
    if (not isinstance(review,dict) or review.keys() != {'state','reviewer','evidence_ref'} or
            review['state'] not in {'approved','pending','rejected'} or
            any(not isinstance(review[x],str) or not review[x] for x in ('reviewer','evidence_ref'))):
        raise ValueError('invalid domain review record')
    if document['boundary'] != 'exact-builtin-task-domain':
        raise ValueError('unsupported validation boundary')
    if not isinstance(document['functions'],dict) or not document['functions']:
        raise ValueError('empty domain')
    for fid, parameters in document['functions'].items():
        if not isinstance(fid,str) or not isinstance(parameters,dict):
            raise ValueError('invalid function/parameter domain')
        for sid, domain in parameters.items():
            if not isinstance(sid,str) or not isinstance(domain,dict) or domain.keys() != {'type','constraints'} or not exact_domain_type(domain['type']):
                raise ValueError('domain is not a supported exact type')
            constraints = domain['constraints']
            if not isinstance(constraints,dict) or constraints.keys() - {'min','max','min_length','max_length'}:
                raise ValueError('unsupported domain constraint')
            for key, value in constraints.items():
                if type(value) is not int or key.endswith('length') and value < 0:
                    raise ValueError('constraint requires an exact integer bound')
                if key in {'min','max'} and domain['type'] != {'builtin':'int'}:
                    raise ValueError('numeric constraint outside exact int')
                if key.endswith('length') and not ('list' in domain['type'] or domain['type'] == {'builtin':'str'}):
                    raise ValueError('length constraint outside exact sequence')
            for lo,hi in [('min','max'),('min_length','max_length')]:
                if lo in constraints and hi in constraints and constraints[lo] > constraints[hi]:
                    raise ValueError('empty domain constraints')
    return deepcopy(document)


def authorize(document, approvals=(), *, bundle=None, source=None, observed=None):
    """Return approved exact types, or a non-PASS with no trusted facts."""
    if document is None:
        return 'UNKNOWN', {}, {'reason':'no trusted input domain supplied'}
    try:
        document = describe(document)
    except (ValueError,TypeError,RecursionError) as error:
        return 'FAIL', {}, {'reason':str(error)}
    if isinstance(approvals,(str,bytes)):
        return 'FAIL', {}, {'reason':'approval allowlist must be an iterable of digests'}
    identity = digest(document)
    facts = {'domain_digest':identity, 'source':document['source'], 'review':document['review'],
             'boundary':document['boundary'], 'environment':document['environment']}
    if identity not in frozenset(approvals) or document['review']['state'] != 'approved':
        return 'UNKNOWN', {}, dict(facts,reason='domain not authorized by the external trust root')
    if document['environment'] != (environment() if observed is None else observed):
        return 'FAIL', {}, dict(facts,reason='domain environment mismatch')
    if source is not None and hashlib.sha256(source.encode()).hexdigest() != document['source_hash']:
        return 'FAIL', {}, dict(facts,reason='domain source hash mismatch')
    if bundle is not None:
        if digest(bundle) != document['bundle_digest']:
            return 'FAIL', {}, dict(facts,reason='domain bundle revision mismatch')
        functions = bundle['bcs']['functions']
        for fid, parameters in document['functions'].items():
            if fid not in functions or not set(parameters) <= set(functions[fid]['params']):
                return 'FAIL', {}, dict(facts,reason='domain function/parameter binding mismatch')
    return 'PASS', deepcopy(document['functions']), dict(facts,reason='explicitly approved task domain; restricted guarantee')


def matches(value, kind):
    if 'optional' in kind:
        return value is None or matches(value,kind['optional'])
    if 'list' in kind:
        return type(value) is list and all(matches(item,kind['list']) for item in value)
    expected = {'int':int,'bool':bool,'str':str,'none':type(None)}[kind['builtin']]
    return type(value) is expected


def enforce_arguments(document, fid, values):
    """Runtime admission guard, before executing task-domain lowered behavior."""
    if document['environment'] != environment():
        raise RuntimeError('execution environment outside verified task domain')
    for sid, domain in document['functions'].get(fid,{}).items():
        if sid not in values or not matches(values[sid],domain['type']):
            raise TypeError('input outside verified exact task domain: '+sid)
        value, bounds = values[sid], domain['constraints']
        if ('min' in bounds and value < bounds['min'] or 'max' in bounds and value > bounds['max'] or
                'min_length' in bounds and len(value) < bounds['min_length'] or
                'max_length' in bounds and len(value) > bounds['max_length']):
            raise ValueError('input outside verified task constraints: '+sid)
