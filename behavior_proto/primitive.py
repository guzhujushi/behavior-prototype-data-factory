"""Read-only L0 catalog with explicit, constrained provider selection."""
from copy import deepcopy

from .profile import DATA, compatible, environment, load_bundle

CATALOG = load_bundle(DATA / "primitives.json")
PROVIDERS = load_bundle(DATA / "providers.json")


def get_summary(query="", *, catalog=None):
    terms = query.casefold().split()
    catalog = CATALOG if catalog is None else catalog
    return [deepcopy(entry) for entry in catalog.values()
            if all(word in " ".join([entry["id"], entry["description"],
                                    *entry["tags"]]).casefold() for word in terms)]


def expand_body(ref):
    record = CATALOG[ref]
    if not record["expandable"]:
        return None
    return load_bundle(DATA / "body" / f"{ref}.json")


def link_primitives(ref, args, env=None, dependencies=(), *, catalog=None, providers=None, registry=None, call=None,
                    node=None, bundle_digest=None, source_digest=None, protocol_context=None,
                    domain_approvals=(), environment_approvals=()):
    env = environment() if env is None else env
    catalog = CATALOG if catalog is None else catalog
    providers = PROVIDERS if providers is None else providers
    if registry is not None:
        from .installation import InstallationRegistry, check_call
        if not isinstance(registry, InstallationRegistry):
            return 'UNKNOWN', 'invalid installation registry', None
        if registry.contains(ref):
            status, proof = check_call(registry, ref, call, node=node,
                bundle_digest=bundle_digest, source_digest=source_digest, observed=env)
            if status != 'PASS':
                return status, proof['reason'], None
            if proof['installation']['certification_strategy'] == 'stateful':
                from .primitive_semantics import certify
                status, certification = certify(ref, catalog=catalog, providers=providers, observed=env,
                    registry=registry, call=call, node=node, bundle_digest=bundle_digest,
                    source_digest=source_digest, protocol_context=protocol_context,
                    domain_approvals=domain_approvals, environment_approvals=environment_approvals)
                if status != 'PASS':
                    return status, certification['reason'], None
                expected_types = proof['dependencies']['contract']['inputs']
                if len(args) != len(expected_types):
                    return 'FAIL', 'arity mismatch', None
                verdicts = [compatible(a,b) for a,b in zip(args, expected_types)]
                if 'FAIL' in verdicts:
                    return 'FAIL', 'incompatible input types', None
                # Source-bound exact literal/domain facts may resolve UNKNOWN,
                # but never override a contradictory input type.
                if 'UNKNOWN' in verdicts and certification.get('input_types') != expected_types:
                    return 'UNKNOWN', 'input domain unresolved', None
                return 'PASS', certification['reason'], proof['dependencies']['provider']
            from .primitive_semantics import NATIVE_TARGETS
            expected = 'native' if ref in NATIVE_TARGETS else 'semantic_expansion'
            if (registry.isolated or proof['installation']['certification_strategy'] != expected):
                return 'UNKNOWN', 'formal protocol certification not established', None
            if (proof['dependencies']['contract'] != catalog.get(ref) or
                    proof['dependencies']['provider'] != providers.get(ref)):
                return 'UNKNOWN', 'installed contract/provider differ from current catalog', None
    semantic = catalog.get(ref)
    provider = providers.get(ref)
    if not semantic or not provider:
        return "UNKNOWN", "no registered provider", None
    if len(args) != len(semantic["inputs"]):
        return "FAIL", "arity mismatch", None
    verdicts = [compatible(arg, expected) for arg, expected in zip(args, semantic["inputs"])]
    if "FAIL" in verdicts:
        return "FAIL", "incompatible input types", None
    if env.get("implementation") != provider["implementation"] or env.get("python", "").split(".")[:2] != ["3", "12"]:
        return "FAIL", "provider requires CPython 3.12", None
    if "UNKNOWN" in verdicts or not set(provider["dependencies"]) <= set(dependencies):
        return "UNKNOWN", "input type or provider dependency unresolved", None
    if provider["semantic_revision"] != semantic["revision"]:
        return "FAIL", "provider semantic revision mismatch", None
    if provider["evidence"]["kind"] != "fixture_tests" or semantic["effects"]:
        return "UNKNOWN", "provider evidence/effects do not meet the prototype binding policy", None
    return "PASS", "catalog compatibility with fixture-tested provider", provider
