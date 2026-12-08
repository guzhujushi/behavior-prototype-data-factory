"""Version-pinned semantic expansions of existing seed primitives.

No provider is executed while certifying a call. Each expansion is ordinary
BIR, checked by the same kernel under the catalog's exact precondition. These
are lowering implementations, not Primitive admissions or provider evidence.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from .inventory import translate_source
from .profile import DATA, load_bundle


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                      allow_nan=False).encode()).hexdigest()


SOURCES = {
    'int.absolute': 'def primitive(value: int) -> int:\n if value < 0: return -value\n return value\n',
    'int.increment': 'def primitive(value: int) -> int: return value + 1\n',
    'int.clamp_nonnegative': 'def primitive(value: int) -> int:\n if value < 0: return 0\n return value\n',
    'str.length': 'def primitive(value: str) -> int:\n count=0\n for item in value: count=count+1\n return count\n',
    'list.int_count': 'def primitive(value: list[int]) -> int:\n count=0\n for item in value: count=count+1\n return count\n',
    'list.int_sum': 'def primitive(value: list[int]) -> int:\n total=0\n for item in value: total=total+item\n return total\n',
    'int.checked_divide': 'def primitive(left: int, right: int) -> int: return left // right\n',
}
PINS = load_bundle(DATA / 'semantic-lowering-pins.json')
NATIVE_TARGETS={'str.strip':str.strip,'str.upper':str.upper,'int.to_text':str}
_fixture_file=Path(__file__).resolve().parents[1]/'tests/test_prototype.py'
FIXTURE_DIGEST=hashlib.sha256(_fixture_file.read_bytes()).hexdigest() if _fixture_file.is_file() else None


def expansion(ref):
    """Return an isolated canonical expansion, never an executable source fallback."""
    source = SOURCES.get(ref)
    if source is None:
        return None
    return translate_source(source, '<semantic-expansion:' + ref + '>')[0]


def certify(ref, *, catalog=None, providers=None, observed=None, registry=None, call=None,
            node=None, bundle_digest=None, source_digest=None, protocol_context=None,
            domain_approvals=(), environment_approvals=()):
    from .primitive import CATALOG, PROVIDERS, link_primitives
    from .validator import validate
    catalog = CATALOG if catalog is None else catalog
    providers = PROVIDERS if providers is None else providers
    if registry is not None:
        from .installation import InstallationRegistry, check_call
        if not isinstance(registry, InstallationRegistry):
            return 'UNKNOWN', {'reason': 'invalid installation registry'}
        if registry.contains(ref):
            status, proof = check_call(registry, ref, call, node=node,
                bundle_digest=bundle_digest, source_digest=source_digest, observed=observed)
            if status != 'PASS':
                return status, proof
            installation, deps = proof['installation'], proof['dependencies']
            details = {'primitive': ref, 'installation_digest': proof['installation_digest'],
                       'scope': installation['scope'], 'levels': deps['evidence']['levels'],
                       'assumptions': [], 'obligations': deps['contract'].get('obligations', []),
                       'formal': False, 'execution': 'no provider execution', 'contract': deepcopy(deps['contract'])}
            if registry.isolated and installation['certification_strategy'] != 'stateful':
                return 'UNKNOWN', dict(details, reason='isolated installation is not formal certification')
            strategy = installation['certification_strategy']
            if strategy == 'stateful':
                from .protocol_installation import certify_protocol
                return certify_protocol(ref, proof, protocol_context, node=node, bundle_digest=bundle_digest,
                    source_hash=source_digest, registry=registry, domain_approvals=domain_approvals,
                    environment_approvals=environment_approvals)
            if deps['contract'] != catalog.get(ref) or deps['provider'] != providers.get(ref):
                return 'UNKNOWN', dict(details, reason='installed contract/provider differ from current catalog')
            expected = 'native' if ref in NATIVE_TARGETS else 'semantic_expansion'
            if strategy != expected:
                return 'UNKNOWN', dict(details, reason='installation strategy differs from reviewed seed route')
            verdict, certified = certify(ref, catalog=catalog, providers=providers, observed=observed)
            return verdict, dict(certified, **dict(details, formal=verdict == 'PASS'))
    semantic, provider, pin = catalog.get(ref), providers.get(ref), PINS.get(ref)
    if ref in NATIVE_TARGETS:
        return certify_native(ref,catalog=catalog,providers=providers,observed=observed)
    if pin is None or ref not in SOURCES:
        return 'UNKNOWN', {'reason': 'no reviewed semantic expansion', 'primitive': ref}
    if semantic is None or provider is None:
        return 'UNKNOWN', {'reason': 'catalog/provider missing', 'primitive': ref}
    if (fingerprint(semantic) != pin['semantic_digest'] or fingerprint(provider) != pin['provider_digest']
            or fingerprint(SOURCES[ref]) != pin['expansion_source_digest']):
        return 'UNKNOWN', {'reason': 'semantic/provider/expansion revision requires review', 'primitive': ref}
    status, reason, _ = link_primitives(ref, semantic['inputs'], observed,
                                        catalog=catalog, providers=providers)
    if status != 'PASS':
        return status, {'reason': reason, 'primitive': ref}
    bundle = expansion(ref)
    spec = bundle['bcs']['functions']['fn:primitive']
    actual_inputs = [spec['symbols'][sid]['type'] for sid in spec['params']]
    if actual_inputs != semantic['inputs'] or spec['returns'] != semantic['output']:
        return 'FAIL', {'reason': 'expansion interface contradicts catalog', 'primitive': ref}
    # This domain belongs to the catalog's reviewed precondition, not the input
    # source's annotations. Expansion has no calls, so validation cannot recurse.
    checked = validate(bundle, assume_annotations=True, semantic_kernel=True)
    analysis = checked['effective_view'].get('fn:primitive', {})
    actual_effects = set(analysis.get('effects', ()))
    allowed_effects = set(semantic['effects']) | {'raises:' + x for x in semantic['errors']}
    if not actual_effects <= allowed_effects:
        return 'FAIL', {'reason': 'expansion exceeds declared effects/errors', 'primitive': ref,
                        'observed_effects': sorted(actual_effects)}
    contract_checks = {'exact_input_domain':'PASS'}
    for requirement in semantic['contracts'].get('requires',[]):
        if requirement != 'exact_input_domain':contract_checks[requirement]='UNKNOWN'
    for postcondition in semantic['contracts'].get('ensures',[]):
        contract_checks[postcondition]='PASS' if postcondition == 'result_nonnegative' and prove_nonnegative(bundle) else 'UNKNOWN'
    status = checked['gates']['enter_behavior']
    if status == 'PASS' and ('UNKNOWN' in contract_checks.values() or semantic['obligations']):status='UNKNOWN'
    return status, {'primitive': ref, 'reason': 'same-kernel semantic expansion verification',
                    'semantic_revision': semantic['revision'], 'provider_revision': provider['revision'],
                    'expansion_digest': fingerprint(bundle), 'pins': deepcopy(pin),
                    'verification': checked, 'contract_checks':contract_checks, 'execution': 'canonical expansion; provider not executed',
                    'independent_acceptance': 'NOT_INGESTED; finite differential tests are separate'}


def prove_nonnegative(bundle):
    """Symbolic integer-interval proof for supported structured return paths."""
    spec=bundle['bcs']['functions']['fn:primitive']
    intervals={sid:(None,None) for sid in spec['params']}
    results=[]
    def value(expr,state):
        if type(expr.get('const')) is int:return (expr['const'],expr['const'])
        if 'ref' in expr:return state.get(expr['ref'],(None,None))
        return (None,None)
    def walk(rows,states):
        for row in rows:
            remaining=[]
            for state in states:
                if row['op']=='return':results.append(value(row['value'],state));continue
                if row['op']=='branch':
                    cond=row['cond'];args=cond.get('args',[])
                    if cond.get('expr')!='lt' or len(args)!=2 or 'ref' not in args[0] or type(args[1].get('const')) is not int:
                        return None
                    ref=args[0]['ref'];cut=args[1]['const'];lo,hi=state.get(ref,(None,None))
                    left,right=dict(state),dict(state)
                    left[ref]=(lo,cut-1 if hi is None else min(hi,cut-1))
                    right[ref]=(cut if lo is None else max(lo,cut),hi)
                    lefts=walk(row['then'],[left]);rights=walk(row['else'],[right])
                    if lefts is None or rights is None:return None
                    remaining.extend(lefts+rights)
                else:return None
            states=remaining
        return states
    falls=walk(bundle['bir']['fn:primitive'],[intervals])
    return falls == [] and bool(results) and all(lo is not None and lo>=0 for lo,hi in results)


def certify_native(ref, *, catalog, providers, observed=None):
    """Bind an admitted CPython contract by identity, never by a trial call."""
    from .primitive import link_primitives
    from .providers import IMPLEMENTATIONS
    semantic,provider,pin=catalog.get(ref),providers.get(ref),PINS.get(ref)
    if semantic is None or provider is None or pin is None:
        return 'UNKNOWN',{'reason':'native seed contract unavailable'}
    if (fingerprint(semantic)!=pin['semantic_digest'] or fingerprint(provider)!=pin['provider_digest'] or
        FIXTURE_DIGEST is None or FIXTURE_DIGEST != pin['independent_fixture_digest'] or
        IMPLEMENTATIONS.get(ref) is not NATIVE_TARGETS[ref]):
        return 'UNKNOWN',{'reason':'native contract/provider identity or unchanged fixture evidence missing'}
    if (semantic['effects'] or semantic['obligations'] or semantic['contracts'] !=
        {'requires':['exact_input_domain'],'ensures':[]}):
        return 'UNKNOWN',{'reason':'native contract outside reviewed binding boundary'}
    status,reason,_=link_primitives(ref,semantic['inputs'],observed,catalog=catalog,providers=providers)
    return status,{'reason':'admitted seed contract, exact builtin target and unchanged independent fixture evidence' if status=='PASS' else reason,
        'primitive':ref,'semantic_revision':semantic['revision'],'provider_revision':provider['revision'],
        'pins':deepcopy(pin),'execution':'pinned CPython builtin contract; no arbitrary Provider invocation',
        'contract_checks':{'exact_input_domain':status},'errors':semantic['errors'],
        'effects':semantic['effects'],'independent_acceptance':'finite fixture evidence; no universal equivalence verdict'}


def invoke_native(ref,*args):
    """Runtime guard for the three reviewed existing native seed bindings."""
    from .primitive import CATALOG,PROVIDERS
    from .input_domain import matches
    if ref not in NATIVE_TARGETS:
        raise ValueError('unknown native seed target')
    status,proof=certify_native(ref,catalog=CATALOG,providers=PROVIDERS)
    if status!='PASS':raise RuntimeError('native seed binding is stale or unresolved')
    semantic=CATALOG[ref]
    if len(args)!=len(semantic['inputs']) or not all(matches(a,t) for a,t in zip(args,semantic['inputs'])):
        raise TypeError('native call outside reviewed exact domain')
    result=NATIVE_TARGETS[ref](*args)
    if not matches(result,semantic['output']):raise TypeError('native output violates reviewed contract')
    return result
