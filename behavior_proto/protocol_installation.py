"""B3.4 source-bound protocol consumers over the single B2 registry.

All roots and authority allowlists are explicit. Projection changes only existing
call expressions; it never approves a domain, admits a Primitive, or installs it.
"""
import builtins
from copy import deepcopy
from dataclasses import dataclass, fields
import json

from .installation import bind_call, fingerprint
from .iteration_profile import INPUT, OUTPUT, VERSION
from .protocol_analysis import ProtocolContext, digest, source_digest

_BIND_TOKEN = object()


def _rows(bundle):
    def walk(rows):
        for row in rows:
            yield row
            for key in ('body', 'then', 'else', 'finally'):
                yield from walk(row.get(key, []))
            for handler in row.get('handlers', []):
                yield from walk(handler['body'])
    return {row['id']: row for rows in bundle['bir'].values() for row in walk(rows)}


def _verified(context, bundle, *, input_domain=None, domain_approvals=(),
              definition_environment=None, environment_approvals=()):
    if (not isinstance(context, ProtocolContext) or
            not context.check(bundle, context.source, input_domain, domain_approvals,
                definition_environment=definition_environment, environment_approvals=environment_approvals) or
            context.result.get('status') != 'PASS'):
        raise ValueError('closed protocol context is missing, unauthorized or stale')
    from .stateful_certification import bind_calls
    from .reverse_profile import PINNED_BUILTINS
    calls = context.result['calls']
    if any(c['kind'] == 'advance' for c in calls.values()) and builtins.next is not PINNED_BUILTINS['next']:
        raise ValueError('builtin advancement identity changed')
    bindings = bind_calls(context.source, bundle, input_domain=input_domain,
        domain_approvals=domain_approvals, definition_environment=definition_environment,
        environment_approvals=environment_approvals)
    constructors = {site for site,c in calls.items() if c['kind'] == 'construct'}
    if not constructors or not constructors <= bindings.keys():
        raise ValueError('source constructor identity/projection unavailable')
    if any(bindings[site].ref != context.primitive for site in constructors):
        raise ValueError('constructor does not match selected installation')
    return {site: bindings[site] for site in constructors}


def project_protocol_calls(context, bundle, registry, **authority):
    """Return exact normal-call projection; caller must review any new domain hash."""
    bindings = _verified(context, bundle, **authority)
    status, proof = registry.resolve(context.primitive)
    if status != 'PASS' or proof['dependencies']['input_domain'].get('protocol_version') != VERSION:
        raise ValueError('current installation/profile unavailable')
    projected = deepcopy(bundle)
    rows = _rows(projected)
    for site, binding in bindings.items():
        if not site.endswith('/value') or site[:-6] not in rows:
            raise ValueError('unsupported normal-call projection site')
        rows[site[:-6]]['value'] = {'expr':'call', 'primitive':binding.ref, 'args':list(binding.args)}
    # The existing source binder independently rechecks the complete projection.
    from .stateful_certification import bind_calls
    check = bind_calls(context.source, projected, **authority)
    if not bindings.keys() <= check.keys():
        raise ValueError('projection changed source correspondence')
    return projected


@dataclass(frozen=True)
class InstalledProtocolContext(ProtocolContext):
    _bundle_json: str = ''
    _domain_json: str | None = None
    _definition_json: str | None = None
    _binding_token: object = None

    @property
    def identity(self):
        return digest([super().identity, self._bundle_json, self._domain_json, self._definition_json])

    def live(self, registry, *, domain_approvals=(), environment_approvals=()):
        if self._binding_token is not _BIND_TOKEN:
            raise ValueError('protocol installation context not minted by trusted bridge')
        bundle = json.loads(self._bundle_json)
        domain = json.loads(self._domain_json) if self._domain_json is not None else None
        definition = json.loads(self._definition_json) if self._definition_json is not None else None
        bindings = _verified(self, bundle, input_domain=domain, domain_approvals=domain_approvals,
            definition_environment=definition, environment_approvals=environment_approvals)
        rows = _rows(bundle)
        status, proof = registry.resolve(self.primitive)
        if status != 'PASS':
            raise ValueError(proof['reason'])
        if proof['installation']['certification_strategy'] != 'stateful':
            raise ValueError('protocol context requires stateful installation strategy')
        if proof['dependencies']['input_domain'].get('protocol_version') != VERSION:
            raise ValueError('installed protocol version differs')
        for site,binding in bindings.items():
            expected = {'expr':'call', 'primitive':binding.ref, 'args':list(binding.args)}
            if rows.get(site[:-6], {}).get('value') != expected:
                raise ValueError('unsupported expression is not a formal normal call')
        return bindings, proof

    def mint_calls(self, registry, *, domain_approvals=(), environment_approvals=()):
        bindings, proof = self.live(registry, domain_approvals=domain_approvals,
                                    environment_approvals=environment_approvals)
        result = {}
        for site in bindings:
            descriptor = dict(primitive=self.primitive, node=site, bundle_digest=self.bundle_digest,
                source_digest=source_digest(self.source), installation_digest=proof['installation_digest'])
            # Program authority is earned by _verified, not by model-supplied IDs.
            result[site] = bind_call(registry, descriptor, approvals=[fingerprint(descriptor)])
        return result


def bind_protocol_context(context, bundle, registry, *, input_domain=None, domain_approvals=(),
                          definition_environment=None, environment_approvals=()):
    _verified(context, bundle, input_domain=input_domain, domain_approvals=domain_approvals,
              definition_environment=definition_environment, environment_approvals=environment_approvals)
    bound = InstalledProtocolContext(**{field.name: getattr(context, field.name) for field in fields(ProtocolContext)},
        _bundle_json=json.dumps(bundle, sort_keys=True, ensure_ascii=True, allow_nan=False),
        _domain_json=None if input_domain is None else json.dumps(input_domain, sort_keys=True, ensure_ascii=True),
        _definition_json=None if definition_environment is None else json.dumps(definition_environment, sort_keys=True, ensure_ascii=True),
        _binding_token=_BIND_TOKEN)
    return bound, bound.mint_calls(registry, domain_approvals=domain_approvals,
                                   environment_approvals=environment_approvals)


def certify_protocol(ref, installation_proof, context, *, node, bundle_digest, source_hash,
                     registry, domain_approvals=(), environment_approvals=()):
    """No provider execution; strict scope/evidence checks before consuming proof."""
    try:
        if not isinstance(context, InstalledProtocolContext):
            raise ValueError('stateful protocol consumer/source-bound context missing')
        if (context.primitive != ref or context.bundle_digest != bundle_digest or
                source_digest(context.source) != source_hash):
            raise ValueError('protocol context primitive/source/bundle differs')
        bindings, live = context.live(registry, domain_approvals=domain_approvals,
                                      environment_approvals=environment_approvals)
        if node not in bindings or live['installation_digest'] != installation_proof['installation_digest']:
            raise ValueError('protocol proof belongs to another node/installation')
        deps = live['dependencies']
        if deps['contract'].get('inputs') != [INPUT] or deps['contract'].get('output') != OUTPUT:
            raise ValueError('installed contract outside supported profile')
        provider = deps['provider']
        if (provider.get('implementation') != context.environment['implementation'] or provider.get('python') != '3.12.*' or
                provider.get('dependencies') != [] or provider.get('entry') != 'source-context:' + ref):
            raise ValueError('provider environment/dependencies outside supported profile')
        certificate = context.result['calls'][node]
        if certificate['kind'] != 'construct' or not certificate['normal_possible']:
            raise ValueError('normal constructor proof missing')
        if not registry.isolated:
            evidence = deps['evidence']
            if (any(evidence['levels'].get(level) != 'complete' for level in ('E1','E2','E3')) or
                    evidence.get('ir_equivalence') != 'PASS' or evidence.get('protocol_version') != VERSION or
                    evidence.get('method') != 'independent-finite-state-exhaustive'):
                raise ValueError('reviewed independent E3 protocol equivalence absent')
            # A level/status flag alone is not an E3 artifact. The reviewed
            # independent certificate and Oracle must exist and remain pinned.
            with registry._connect() as db:
                independent = registry._object(db, 'evidence', evidence.get('independent_e3_ref'))
                oracle = registry._object(db, 'evidence', independent.get('oracle_ref'))
            checks = independent.get('checks')
            coverage = independent.get('coverage', {})
            if (independent.get('kind') != 'independent-e3-proof' or independent.get('verdict') != 'PASS' or
                    independent.get('scope_digest') != live['installation']['references']['input_domain']['digest'] or
                    independent.get('provider_digest') != live['installation']['references']['provider']['digest'] or
                    independent.get('protocol_version') != VERSION or independent.get('environment') != context.environment or
                    type(coverage.get('expected')) is not int or coverage['expected'] < 1 or
                    type(coverage.get('observed')) is not int or coverage['observed'] != coverage['expected'] or
                    not isinstance(checks, list) or len(checks) != coverage['expected'] or
                    any(not isinstance(c, dict) or c.get('verdict') != 'PASS' or not isinstance(c.get('case_digest'),str) or
                        len(c['case_digest']) != 64 or any(ch not in '0123456789abcdef' for ch in c['case_digest']) for c in checks) or
                    len({c['case_digest'] for c in checks}) != len(checks) or
                    oracle.get('kind') != 'independent-oracle' or oracle.get('independent') is not True or
                    not isinstance(oracle.get('source'),str) or not oracle['source'].strip() or
                    source_digest(oracle['source']) != oracle.get('source_digest') or
                    oracle.get('source_digest') == source_digest(context.source)):
                raise ValueError('pinned independent E3 proof/Oracle incomplete')
            bounds = deps['input_domain'].get('finite_bounds')
            if not isinstance(bounds, dict) or set(bounds) != {'outer_max','inner_max','integer_min','integer_max'} or any(type(v) is not int for v in bounds.values()):
                raise ValueError('independent finite E3 input bounds absent')
            if bounds['outer_max'] < 0 or bounds['inner_max'] < 0 or bounds['integer_min'] > bounds['integer_max']:
                raise ValueError('invalid finite E3 input bounds')
            for domain in certificate.get('domains', []):
                actual = domain.get('literal_bounds')
                if (actual is None or actual['outer_length'] > bounds['outer_max'] or
                        actual['inner_max_length'] > bounds['inner_max'] or
                        actual['integer_min'] is not None and actual['integer_min'] < bounds['integer_min'] or
                        actual['integer_max'] is not None and actual['integer_max'] > bounds['integer_max']):
                    raise ValueError('call bounds not proven inside reviewed finite E3 scope')
            if not certificate.get('domains'):
                raise ValueError('call input-domain proof absent')
        return 'PASS', {'reason':'source-bound closed protocol proof with current installation authorization',
            'primitive':ref, 'formal':not registry.isolated, 'scope':live['installation']['scope'],
            'installation_digest':live['installation_digest'], 'context_digest':context.identity,
            'levels':deepcopy(deps['evidence']['levels']), 'assumptions':['exact builtins','closed read-only scope','single-thread'],
            'obligations':context.result['terminals'], 'effects':deepcopy(deps['contract']['effects']),
            'input_types':[INPUT], 'output_type':OUTPUT, 'contract':deepcopy(deps['contract']), 'node':node,
            'ir_equivalence':deps['evidence'].get('ir_equivalence','NOT_RUN'),
            'execution':'profile/ledger proof; source and provider not executed'}
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        return 'UNKNOWN', {'reason':str(error), 'formal':False}
