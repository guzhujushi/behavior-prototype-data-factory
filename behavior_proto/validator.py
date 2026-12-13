"""Static checks for the prototype. Validation never executes input code."""
import hashlib
import itertools
import json
import operator
from collections import Counter
from copy import deepcopy
from pathlib import Path

from .elaborate import normalize
from .primitive import CATALOG, PROVIDERS, link_primitives
from .profile import OPS, SPECIAL_ARITIES, PROFILE, UNKNOWN, compatible, environment, truth_domain, truth_refinement
from .identity_membership import IDENTITY_OPS, identity_relation
from .resolve import Value, alias, join, resolve_symbols
from .shape import IdentityError
from .definition_environment import analyze as analyze_definition_environment
from .input_domain import exact_domain_type
from .oracle_receipt import assess as assess_receipt, receipt_subject
from . import stateful_certification  # Preload code; report snapshots remain explicit.
from . import kernel_control  # Preload before independent fixture I/O audits.
from .protocol_installation import InstalledProtocolContext  # Preload before fixture audits.
from .protocol_analysis import ProtocolContext  # Explicit context; never reads a default registry.

INT = {"builtin": "int"}
BOOL = {"builtin": "bool"}
NONE = {"builtin": "none"}
SCALARS = [INT, BOOL, NONE, {"builtin": "str"}]
PREDICATES = {name: getattr(operator, name) for name in ("lt", "le", "eq", "gt", "ge", "ne")}
EXPRESSION_OPS = OPS.keys() | SPECIAL_ARITIES.keys()
VALIDATOR_REVISION = "0.2.0"


def check_level(rule):
    if rule == "SCHEMA":
        return "L0"
    if rule.startswith(("REF.", "DEFAULT.REF")) or rule == "PY.BIND":
        return "L1"
    if rule.startswith("EFFECT.") or rule == "PY.DYNAMIC":
        return "L3"
    if rule.startswith(("CONTRACT.", "EVIDENCE.")):
        return "L4"
    return "L2"


def literal_type(value):
    return {"builtin": {int: "int", bool: "bool", str: "str", type(None): "none"}[type(value)]}


def certified_iterator_type(types):
    """Apply the bounded nested-iterable contract to exact input shapes only.

    This is a type operation, not certification. Callers must first establish
    a PASS verdict and trusted input facts. State remains in the dossier proof.
    """
    if not stateful_certification.in_domain(types):
        return UNKNOWN

    def element(kind):
        return kind.get('list', kind.get('tuple', kind))

    return {'iterator': {'element': deepcopy(element(element(types[0])))}}


def digest(value):
    serialized = json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(serialized.encode()).hexdigest()


# Fingerprint the code loaded by this interpreter, before any fixture I/O audit
# is installed. Validation never re-opens files or executes input/provider code.
_IMPLEMENTATION_FILES=('validator.py','oracle_receipt.py','profile.py','resolve.py','shape.py','lowering.py',
                       'definition_environment.py','binding_state.py','identity_membership.py','primitive_semantics.py','stateful_certification.py','kernel_control.py','installation.py','protocol_state.py','iteration_profile.py','protocol_analysis.py','protocol_installation.py','input_domain.py','inventory.py','primitive.py','providers.py','elaborate.py')
SEMANTIC_IMPLEMENTATION=digest({name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                for name in _IMPLEMENTATION_FILES})


def gate_status(checks):
    statuses = {check["status"] for check in checks}
    if "FAIL" in statuses:
        return "FAIL"
    return "UNKNOWN" if statuses - {"PASS"} else "PASS"


def gates(checks):
    checks = tuple(checks)
    if not checks:
        return dict.fromkeys(("workspace_commit", "enter_behavior", "final_acceptance"), "UNCHECKED")
    actionable = [c for c in checks if c["stage"] != "final"]
    return {
        "workspace_commit": "FAIL" if any(c["status"] == "FAIL" for c in checks)
        else gate_status(c for c in actionable if c["stage"] == "commit"),
        "enter_behavior": gate_status(actionable),
        "final_acceptance": gate_status(checks),
    }


def refresh_evidence(checks, current_versions):
    """Retain historical results while exposing stale status to the gates."""
    result = []
    for check in checks:
        if any(current_versions.get(key) != version for key, version in check["dependencies"].items()):
            result.append(dict(check, status="STALE",
                               historical_status=check.get("historical_status", check["status"])))
        else:
            result.append(dict(check))
    return result


class FunctionCheck:
    def type_compatible(self, actual, expected):
        from .profile import extended_type
        if not self.semantic_kernel and (extended_type(actual) or extended_type(expected)):
            return 'UNKNOWN'
        return compatible(actual,expected)

    def __init__(self, fid, spec, report, env, assume_annotations, resources, allowed_writes, *, semantic_kernel=False, input_types=None):
        self.fid, self.spec, self.report, self.env = fid, spec, report, env
        self.symbols = spec["symbols"]
        self.assume_annotations = assume_annotations
        self.semantic_kernel = semantic_kernel
        self.input_types = input_types or {}
        self.installation_registry = None
        self.installation_calls = {}
        self.installation_bundle_digest = None
        self.installation_source_digest = None
        self.protocol_context = None
        self.protocol_domain_approvals = ()
        self.protocol_environment_approvals = ()
        self.protocol_active = False
        self.protocol_no_normal = False
        self.effects = set()
        self.scalar_types = SCALARS
        self.exception_regions = []
        self.function_index = {}
        self.function_bodies = {}
        self.call_depth = 0
        self.closure_locations = {}
        self.return_frames = []
        self.completion_scopes = []
        self.raise_events = []
        self.active_exceptions = []
        self.aliases = []
        self.bindings = {}
        self.resources = resources
        self.allowed_writes = allowed_writes
        self.reads = set()
        self.writes = set()
        self.param_locations = set()
        self.declared = set(spec["writes"])

    def installation_context(self, ref, site):
        return dict(registry=self.installation_registry, call=self.installation_calls.get(site),
                    node=site, bundle_digest=self.installation_bundle_digest,
                    source_digest=self.installation_source_digest, protocol_context=self.protocol_context if self.protocol_active else None,
                    domain_approvals=self.protocol_domain_approvals, environment_approvals=self.protocol_environment_approvals)

    def protocol_ready(self):
        if not self.protocol_active or not isinstance(self.protocol_context, InstalledProtocolContext):
            return False
        from .primitive_semantics import certify
        from .installation import InstallationRegistry
        if not isinstance(self.installation_registry, InstallationRegistry):
            return False
        context = self.protocol_context
        try:
            bindings, proof = context.live(self.installation_registry,
                domain_approvals=self.protocol_domain_approvals,
                environment_approvals=self.protocol_environment_approvals)
            for site in bindings:
                status, result = certify(context.primitive, observed=self.env,
                    **self.installation_context(context.primitive, site))
                if status != 'PASS':
                    return False
            return True
        except (ValueError, TypeError, KeyError):
            return False

    def protocol_expression(self, site, state, report):
        if not self.protocol_ready():
            return None
        certificate = self.protocol_context.result['calls'].get(site)
        if not certificate or certificate['kind'] not in {'advance','function'}:
            return None  # A pending constructor must use the formal normal-call path.
        for error in certificate['exceptions']:
            self.note_error(error, state)
        rule = 'P4.ADVANCE' if certificate['kind'] == 'advance' else 'P4.CALL'
        report(rule, 'PASS', 'source-bound scoped protocol consumer; formal=' + str(not self.installation_registry.isolated))
        self.bindings[site] = {'protocol_context':self.protocol_context.identity,
                              'execution_route':'installed-protocol-consumer',
                              'certificate':certificate}
        if not certificate['normal_possible']:
            self.protocol_no_normal = True
            return Value()
        return Value(certificate['return_type'])

    def note_error(self, name, state):
        self.effects.add('raises:'+name)
        self.raise_events.append({'exception':name,'state':state.copy(),'handled':False})

    def sync_errors(self):
        self.effects.difference_update({effect for effect in self.effects if effect.startswith('raises:')})
        self.effects.update('raises:'+event['exception'] for event in self.raise_events if not event['handled'])

    def resolve(self, ref, bindings, report, read=True):
        # The reference pass owns dangling-ID diagnostics, including unreachable code.
        if read and ref not in self.symbols:
            return Value()
        return resolve_symbols(ref, self.symbols, bindings, report, read=read)

    def unknown_protocol(self, report, op):
        self.effects.update(("possible_call", "possible_exception", "unknown_shared_effect"))
        report("PY.DYNAMIC", "UNKNOWN", f"{op}: dynamic protocol may call, raise or affect shared state")
        return Value()

    def truth(self, value, report):
        if self.protocol_no_normal:
            return
        if not (self.semantic_kernel and truth_domain(value.type)) and value.type not in SCALARS and not value.type.keys() & {"list", "tuple"}:
            self.unknown_protocol(report, "truth test")

    def expression(self, expr, state, report, site, repeated):
        if "const" in expr:
            return Value(literal_type(expr["const"]))
        if "ref" in expr:
            value = self.resolve(expr["ref"], state, report)
            self.reads.update(value.locations)
            return value
        if 'unsupported' in expr or expr.get('expr') == 'invoke':
            protocol_value = self.protocol_expression(site, state, report)
            if protocol_value is not None:
                return protocol_value
        if "unsupported" in expr:
            prefix = 'primitive_admission_pending: pending primitive: '
            if self.semantic_kernel and expr['unsupported'].startswith(prefix):
                from .primitive_semantics import certify
                ref = expr['unsupported'][len(prefix):]
                if self.installation_registry is not None and self.installation_registry.contains(ref):
                    verdict, proof = certify(ref, observed=self.env, **self.installation_context(ref, site))
                    report('PRIMITIVE.LOWER', 'UNKNOWN', proof['reason'])
                    return self.unknown_protocol(report, expr['unsupported'])
                binding = getattr(self, 'stateful_calls', {}).get(site)
                snapshots = getattr(self, 'stateful_dossiers', {})
                if binding is not None and ref in snapshots:
                    args = [self.expression(a, state, report, site+'/arg:'+str(i), repeated)
                            for i,a in enumerate(binding.args)]
                    verdict, proof = stateful_certification.certify_stateful(ref, semantic_kernel=True,
                        snapshot=snapshots[ref], types=[a.type for a in args], binding=binding,
                        bundle_digest=self.stateful_bundle_digest, observed=self.env)
                    if verdict == 'PASS':
                        report('PRIMITIVE.LOWER', verdict, proof['reason'])
                        self.bindings[site] = {'primitive':ref, 'semantic_expansion':proof,
                                              'execution_route':'stateful-evidence-demonstration'}
                        self.effects.update(proof['effects'])
                        # Evidence-only demonstrations without a trusted input
                        # domain keep the historical UNKNOWN return boundary.
                        return Value(certified_iterator_type([a.type for a in args])) if self.input_types else Value()
                verdict, proof = certify(ref, observed=self.env)
                report('PRIMITIVE.LOWER', 'UNKNOWN', ref + ': admission pending; ' + proof['reason'])
            return self.unknown_protocol(report, expr["unsupported"])
        if expr.get('expr')=='invoke':
            callee=self.expression(expr['callee'],state,report,site+'/callee',repeated)
            arguments=[self.expression(a,state,report,site+'/arg:'+str(i),repeated) for i,a in enumerate(expr['args'])]
            keywords={k['name']:self.expression(k['value'],state,report,site+'/kw:'+k['name'],repeated) for k in expr['keywords']}
            target=self.closure_locations.get(next(iter(callee.locations))) if len(callee.locations)==1 else None
            if not self.semantic_kernel or target not in self.function_index or self.call_depth>=4:
                report('PY.BIND','UNKNOWN','callable instance/signature or bounded call context is not established')
                return self.unknown_protocol(report,'composition effects and captured state need evidence')
            from .binding_state import bind, literal_kind
            spec=self.function_index[target]
            defaults={oid:Value(literal_kind(o['expression']),frozenset({'unknown:default:'+oid})) for oid,o in spec['signature']['objects'].items()}
            try:
                bindings,sources=bind(spec,arguments,keywords,defaults)
            except TypeError as error:
                report('PY.BIND','FAIL',str(error))
                self.note_error('TypeError',state)
                return Value()
            report('PY.BIND','PASS','lexical call arguments bind to declared parameters')
            self.bindings[site]={'function':target,'parameters':{k:{'type':v.type if isinstance(v,Value) else UNKNOWN,'source':sources[k]} for k,v in bindings.items()},'definition_state':'native-lexical-instance'}
            if spec['kind']!='sync':
                return self.unknown_protocol(report,'generator/async invocation lifecycle requires P1')
            child=FunctionCheck(target,spec,self.report,self.env,self.assume_annotations,self.resources,self.allowed_writes,
                semantic_kernel=True)
            child.function_index=self.function_index;child.function_bodies=self.function_bodies
            child.installation_registry=self.installation_registry
            child.installation_calls=self.installation_calls
            child.installation_bundle_digest=self.installation_bundle_digest
            child.installation_source_digest=self.installation_source_digest
            child.protocol_context=self.protocol_context
            child.protocol_active=self.protocol_active
            child.protocol_domain_approvals=self.protocol_domain_approvals
            child.protocol_environment_approvals=self.protocol_environment_approvals
            child.call_depth=self.call_depth+1
            child_state={k:v if isinstance(v,Value) else Value() for k,v in bindings.items()}
            for capture in spec.get('closure',{}).get('captures',[]):
                child_state[capture['local']]=state.get(capture['outer'],Value())
            for sid,value in child_state.items():
                if sid in spec['params'] and spec['symbols'][sid]['type']!=UNKNOWN:
                    report('TYPE.CALL',compatible(value.type,spec['symbols'][sid]['type']),'actual binding versus declared parameter domain')
            child.return_frames=[[]]
            # A source allocation site may run in several activations. Do not
            # turn that shared source ID into a MUST_ALIAS claim across calls.
            after=child.flow(self.function_bodies[target],child_state,repeated=True)
            completions=child.return_frames[0]
            values=[];exits=[]
            for event in completions:
                if event['kind']=='return':
                    report('TYPE.RETURN',compatible(event['value'].type,spec['returns']),'nested invocation terminal value')
                    values.append(event['value']);exits.append(event['state'])
                else:
                    child.unknown_protocol(report,'unmodeled nested completion')
            if after is not None:
                report('FLOW.FALLTHROUGH',compatible(NONE,spec['returns']),'nested implicit return None')
                values.append(Value(NONE));exits.append(after)
            for capture in spec.get('closure',{}).get('captures',[]):
                if capture['local'] in spec['closure']['nonlocals'] and exits:
                    alternatives=[{capture['outer']:e.get(capture['local'],Value())} for e in exits]
                    merged=alternatives[0]
                    for alternative in alternatives[1:]: merged=join(merged,alternative,semantic_kernel=True)
                    state.update(merged)
            for event in child.raise_events:
                if event['handled']: continue
                caller_state=state.copy()
                for capture in spec.get('closure',{}).get('captures',[]):
                    if capture['local'] in spec['closure']['nonlocals']:
                        caller_state[capture['outer']]=event['state'].get(capture['local'],Value())
                self.note_error(event['exception'],caller_state)
            child.contracts()
            self.effects.update(child.effects);self.reads.update(child.reads);self.writes.update(child.writes)
            self.bindings.update(child.bindings)
            if not values: return Value()
            merged={'result':values[0]}
            for value in values[1:]: merged=join(merged,{'result':value},semantic_kernel=True)
            return merged['result']
        op = expr["expr"]
        args = [self.expression(arg, state, report, f"{site}/{index}", repeated)
                for index, arg in enumerate(expr["args"])]
        if self.protocol_no_normal:
            return Value()
        types = [arg.type for arg in args]
        if op in IDENTITY_OPS:
            if not self.semantic_kernel:
                report('P3.IDENTITY', 'UNKNOWN', 'experimental identity requires semantic_kernel=True')
                return Value()
            relation, reason = identity_relation(expr['args'], args)
            report('P3.IDENTITY', 'UNKNOWN' if relation == 'UNKNOWN' else 'PASS', relation + ': ' + reason)
            return Value(BOOL)
        if op in ("list", "tuple"):
            item = types[0] if types and all(t == types[0] for t in types) else UNKNOWN
            prefix = "repeat:" if repeated else "alloc:"
            return Value({op: item}, frozenset({prefix + site}) if op == "list" else frozenset())
        if op == "call":
            ref = expr["primitive"]
            if self.installation_registry is not None and self.installation_registry.contains(ref):
                from .primitive_semantics import certify
                status, message, provider = link_primitives(ref, types, self.env,
                    **self.installation_context(ref, site))
                report('PRIMITIVE.LINK', status, message)
                verdict, proof = certify(ref, observed=self.env, **self.installation_context(ref, site))
                report('PRIMITIVE.LOWER', verdict, proof['reason'])
                if not self.semantic_kernel or status != 'PASS' or verdict != 'PASS':
                    return self.unknown_protocol(report, 'installed primitive unresolved')
                semantic = proof['contract']
                for item in semantic['errors']:
                    self.note_error(item, state)
                self.effects.update(proof.get('effects', semantic['effects']))
                if proof.get('formal') and 'context_digest' in proof:
                    terminals = proof.get('obligations', [])
                    closed = bool(terminals) and all(
                        end['kind'] in ('normal', 'return', 'exception')
                        and end['states']['status'] == 'PASS'
                        and all(fact.get('disposition') == 'no external object escape'
                                for world in end['obligations'] for fact in world)
                        for end in terminals)
                    report('P4.OBLIGATIONS', 'PASS' if closed else 'UNKNOWN',
                           'source-bound terminal effects and outstanding ownership obligations')
                    if not closed:
                        self.effects.add('unknown_shared_effect')
                self.bindings[site] = {'primitive': ref, 'provider': provider['id'],
                    'semantic_expansion': proof, 'execution_route': 'installed-reviewed-seed'}
                return Value(semantic['output'])
            binding = getattr(self, 'stateful_calls', {}).get(site)
            snapshots = getattr(self, 'stateful_dossiers', {})
            if self.semantic_kernel and binding is not None and ref in snapshots:
                verdict, proof = stateful_certification.certify_stateful(ref, semantic_kernel=True,
                    snapshot=snapshots[ref], types=types, binding=binding,
                    bundle_digest=self.stateful_bundle_digest, observed=self.env)
                report('PRIMITIVE.LOWER', verdict, proof['reason'])
                if verdict == 'PASS':
                    self.bindings[site] = {'primitive':ref, 'semantic_expansion':proof,
                                          'execution_route':'stateful-evidence-demonstration'}
                    self.effects.update(proof['effects'])
                    return Value(certified_iterator_type(types)) if self.input_types else Value()
            status, message, provider = link_primitives(ref, types, self.env)
            report("PRIMITIVE.LINK", status, f"{ref}: {message}")
            if provider is None:
                self.effects.update(("possible_call", "possible_exception", "unknown_shared_effect"))
                return Value()
            for item in CATALOG[ref]["errors"]:self.note_error(item,state)
            self.bindings[site] = {"primitive": ref, "provider": provider["id"],
                                   "provider_revision": provider["revision"]}
            if self.semantic_kernel:
                from .primitive_semantics import certify
                verdict, proof = certify(ref, observed=self.env)
                report("PRIMITIVE.LOWER", verdict, proof['reason'])
                self.bindings[site]['semantic_expansion'] = proof
                self.bindings[site]['execution_route'] = 'canonical-semantic-expansion'
            else:
                report("PRIMITIVE.LOWER", "UNKNOWN", "linked calls require explicit v0.3 semantic context")
            return Value(CATALOG[ref]["output"])
        if self.semantic_kernel and op == "get_item":
            collection, index = args
            if types[1] != INT:
                report("TYPE.INDEX", self.type_compatible(types[1], INT), "index requires exact int")
                return self.unknown_protocol(report, "index domain unknown")
            item = types[0].get('list', types[0].get('tuple',
                   {"builtin":"str"} if types[0] == {"builtin":"str"} else UNKNOWN))
            if not types[0].keys() & {'list','tuple'} and types[0] != {"builtin":"str"}:
                return self.unknown_protocol(report, "getitem outside exact builtin sequence")
            self.note_error('IndexError',state)
            report('TYPE.GET_ITEM', 'UNKNOWN' if item == UNKNOWN else 'PASS', 'exact sequence element propagation; IndexError retained')
            locations = collection.locations if 'list' in item else frozenset()
            return Value(item, locations)
        if self.semantic_kernel and all(t == {"builtin":"str"} for t in types) and (op == 'add' or op in PREDICATES):
            report('PY.STRING','PASS','exact builtin string operation')
            return Value({"builtin":"str"} if op == 'add' else BOOL)
        if op not in OPS:
            report("EXPR.OP", "FAIL", f"unknown operator: {op}")
            return Value()
        if op in ("and", "or", "not"):
            self.truth(args[0], report)
            if op == "not":
                return Value(BOOL)
            left, right = args
            if "const" in expr["args"][0]:
                take_right = bool(expr["args"][0]["const"]) == (op == "and")
                return right if take_right else left
            return join({"value": left}, {"value": right},semantic_kernel=self.semantic_kernel)["value"]
        if all(t == INT for t in types):
            if op in ("floor_div", "mod"):
                self.note_error("ZeroDivisionError",state)
            return Value(BOOL if op in PREDICATES else INT)
        return self.unknown_protocol(report, op)

    def primitive_reference(self, ref, report):
        if ref in CATALOG:
            return
        from .installation import InstallationRegistry
        if (not self.semantic_kernel or not isinstance(self.installation_registry, InstallationRegistry) or
                not self.installation_registry.contains(ref)):
            report('REF.PRIMITIVE', 'FAIL', 'undefined primitive ID: ' + ref)
            return
        status, proof = self.installation_registry.resolve(ref, observed=self.env)
        if status != 'PASS':
            report('REF.PRIMITIVE', 'UNKNOWN', 'installed reference authorization/dependencies unresolved: ' + proof['reason'])
        elif proof['dependencies']['contract'].get('id') != ref:
            report('REF.PRIMITIVE', 'FAIL', 'installed primitive identity differs')

    def scan_references(self, body):
        """Check references even when flow analysis cannot reach a statement."""
        valid = True

        def inspect(rule, status, message, node):
            nonlocal valid
            valid = False
            self.report(rule, status, message, node, "commit")

        def refs(expr, report):
            if "ref" in expr:
                self.resolve(expr["ref"], {}, report, read=False)
            if "expr" in expr and expr["expr"] not in EXPRESSION_OPS | IDENTITY_OPS.keys() and expr["expr"] != "invoke":
                report("EXPR.OP", "FAIL", f"unknown operator: {expr['expr']}")
            if expr.get("expr") == "call":
                self.primitive_reference(expr["primitive"], report)
            if expr.get('expr')=='invoke':
                refs(expr['callee'],report)
                for item in expr['keywords']: refs(item['value'],report)
            for child in expr.get("args", []):
                refs(child, report)

        for stmt in body:
            def report(rule, status, message):
                inspect(rule, status, message, stmt["id"])
            if "target" in stmt:
                self.resolve(stmt["target"], {}, report, read=False)
            for key in ("value", "cond", "iter", "cause"):
                if key in stmt:
                    refs(stmt[key], report)
            for arg in stmt.get('args',[]):
                refs(arg,report)
            for handler in stmt.get('handlers',[]):
                if 'target' in handler:self.resolve(handler['target'],{},report,read=False)
                if not self.scan_references(handler['body']):valid=False
            for key in ("body", "then", "else", "finally"):
                if key in stmt and not self.scan_references(stmt[key]):
                    valid = False
        return valid

    def assign(self, target, value, state, report):
        if self.protocol_no_normal:
            return
        expected = self.symbols.get(target, {}).get("type", UNKNOWN)
        # An annotation describes an interface, while bindings track values independently.
        if "unknown" not in expected:
            report("TYPE.ASSIGN", self.type_compatible(value.type, expected), f"binding {target}")
        state[target] = value

    def flow(self, body, state, repeated=False, *, loop_context=None):
        for stmt in body:
            if state is None:
                self.report("FLOW.UNREACHABLE", "UNKNOWN",
                            "unreachable operations require separate semantic checking", stmt["id"])
                break
            node, op = stmt["id"], stmt["op"]
            if self.exception_regions:
                self.exception_regions[-1].append(state.copy())

            def report(rule, status, message):
                self.report(rule, status, message, node)

            def expr(key):
                return self.expression(stmt[key], state, report, f"{node}/{key}", repeated)

            if self.semantic_kernel and op in {'while','break','continue','raise','try_catch'}:
                from .kernel_control import flow_statement
                state=flow_statement(self,stmt,state,report,repeated,loop_context)
            elif op == 'define_function':
                spec=self.function_index.get(stmt['function'])
                if not self.semantic_kernel:
                    self.unknown_protocol(report,'closure definition requires semantic kernel')
                    self.assign(stmt['target'],Value(),state,report)
                elif spec is None:
                    report('REF.SCOPE','FAIL','undefined nested function')
                else:
                    location='unknown:closure:'+stmt['id']
                    self.closure_locations[location]=stmt['function']
                    self.assign(stmt['target'],Value(UNKNOWN,frozenset({location})),state,report)
                    report('PY.BIND','PASS','function definition remains at its lexical execution site')
                    if any(o['status']=='UNKNOWN' for o in spec['signature']['objects'].values()):
                        self.unknown_protocol(report,'nested default definition environment is unknown')
            elif op == "assign":
                self.assign(stmt["target"], expr("value"), state, report)
                for left, right in itertools.combinations(sorted(state), 2):
                    relation = alias(state[left].locations, state[right].locations)
                    if relation != "UNKNOWN":
                        self.aliases.append({"node": node, "symbols": [left, right], "relation": relation})
            elif op == "return":
                value = expr("value")
                if self.protocol_no_normal:
                    state = None
                    self.protocol_no_normal = False
                    continue
                if self.semantic_kernel and self.return_frames:
                    self.return_frames[-1].append({'kind':'return','value':value,'state':state.copy(),'node':node})
                else:
                    report("TYPE.RETURN", self.type_compatible(value.type, self.spec["returns"]),
                           f"expected {self.spec['returns']}, observed {value.type}")
                state = None
            elif op == "branch":
                self.truth(expr("cond"), report)
                if self.protocol_no_normal:
                    state = None
                    self.protocol_no_normal = False
                    continue
                left_state,right_state=state.copy(),state.copy()
                if self.semantic_kernel and 'ref' in stmt['cond'] and stmt['cond']['ref'] in state:
                    ref=stmt['cond']['ref'];value=state[ref]
                    left_state[ref]=Value(truth_refinement(value.type,True),value.locations)
                left = self.flow(stmt["then"], left_state, repeated,loop_context=loop_context)
                right = self.flow(stmt["else"], right_state, repeated,loop_context=loop_context)
                state = right if left is None else left if right is None else join(left, right,semantic_kernel=self.semantic_kernel)
            elif op == "foreach":
                collection = expr("iter")
                if self.protocol_no_normal:
                    state = None
                    self.protocol_no_normal = False
                    continue
                element = collection.type.get("list", collection.type.get("tuple",
                          {"builtin":"str"} if self.semantic_kernel and collection.type == {"builtin":"str"} else UNKNOWN))
                protocol = any(k in collection.type for k in ('iterator','iterable','generator'))
                scoped_loop = self.protocol_ready() and node in self.protocol_context.result['loops']
                if self.semantic_kernel and protocol and not scoped_loop:
                    from .profile import element_type
                    element = element_type(collection.type)
                    self.unknown_protocol(report, 'iterator capability does not prove exact implementation, callbacks or state')
                if self.semantic_kernel and protocol and scoped_loop:
                    from .profile import element_type
                    element = element_type(collection.type)
                    report('P4.LOOP', 'PASS', 'source-bound exhaustion and early-exit alternatives retained')
                supported = (element == INT or self.semantic_kernel and
                             ('list' in collection.type or 'tuple' in collection.type or collection.type == {"builtin":"str"}))
                if not supported:
                    self.unknown_protocol(report, "iteration outside homogeneous exact-int sequence")
                if self.semantic_kernel and supported and not protocol and exact_domain_type(element):
                    report('TYPE.ITERATOR','PASS','exact builtin sequence iteration; element domain propagated')
                entry = state.copy()
                self.assign(stmt["target"], Value(element, collection.locations if "list" in element else frozenset()), entry, report)
                # Restrict loop carry to scalar values. Allocation-site alias tracking
                # inside loops is deliberately analysis-only.
                context={'break':[],'continue':[]}
                after = self.flow(stmt["body"], entry, repeated=True,loop_context=context)
                if self.semantic_kernel:
                    from .kernel_control import merge,carry
                    exits=[after,*context['break'],*context['continue']]
                    carry(self,state,exits,report)
                    after=merge(exits)
                if after is not None:
                    for ref, value in state.items():
                        if after[ref] != value and (after[ref].type != value.type or value.type not in SCALARS):
                            report("FLOW.CARRY", "UNKNOWN", f"unverified loop-carried binding: {ref}")
                    state = join(state, after,semantic_kernel=self.semantic_kernel)
            elif op == "append":
                base = self.resolve(stmt["target"], state, report)
                item = expr("value")
                self.reads.update(base.locations)
                if "list" in base.type:
                    self.record_write(base.locations, report, repeated)
                    expected = base.type["list"]
                    verdict = self.type_compatible(item.type, expected)
                    if verdict == "FAIL" and any(loc.startswith("param:") for loc in base.locations):
                        report("TYPE.MUTATION", "FAIL", "write violates an exact parameter element domain")
                    if verdict != "PASS":
                        for sid, value in state.items():
                            if "list" in value.type and alias(value.locations, base.locations) != "NO_ALIAS":
                                state[sid] = Value({"list": UNKNOWN}, value.locations)
                else:
                    self.unknown_protocol(report, "append")
                report("LOWER.MUTATION", "UNKNOWN", "mutation is analysis-only")
            else:
                if stmt.get("reason") == "Assert":
                    report("PY.ASSERT", "UNKNOWN", f"assert lowering unsupported (optimize={self.env['optimize']})")
                self.unknown_protocol(report, stmt.get("reason",op))
            if self.protocol_no_normal:
                state = None
                self.protocol_no_normal = False
        return state

    def record_write(self, locations, report, repeated):
        self.writes.update(locations)
        self.effects.update("write:" + loc for loc in locations)
        direct = {loc for loc in locations if loc.startswith("param:")}
        if direct or not locations or repeated or any(loc.startswith("unknown:") for loc in locations):
            self.effects.add("unknown_shared_effect")
        candidates = direct
        if direct or repeated or not locations or any(loc.startswith("unknown:") for loc in locations):
            candidates = candidates | self.param_locations
        possible = candidates - direct
        self.writes.update(possible)
        self.effects.update("may_write:" + loc for loc in possible)
        owned = {"param:" + record["parameter"]: rid for rid, record in self.resources.items()
                 if record["kind"] == "parameter"}
        for loc in sorted(candidates):
            rid = owned.get(loc)
            status = "FAIL" if loc in direct else "UNKNOWN"
            if rid not in self.declared:
                report("EFFECT.UNDECLARED", status, f"write lacks a declared resource for {loc}")
            elif rid not in self.allowed_writes:
                report("EFFECT.PERMISSION", status, f"missing trusted permission to write {rid}")

    def contracts(self):
        for contract in self.spec.get("contracts", []):
            pred = contract.get("predicate")
            phase = contract["phase"]
            result, message = "UNKNOWN", "requires independent review or evidence"
            if pred and pred.keys() == {"const"} and type(pred["const"]) is bool:
                result, message = ("PASS" if pred["const"] else "FAIL"), "constant Boolean predicate"
            if pred and pred.get("expr") in PREDICATES and all(
                    arg.keys() == {"const"} and type(arg["const"]) is int for arg in pred["args"]):
                holds = PREDICATES[pred["expr"]](*(arg["const"] for arg in pred["args"]))
                result, message = ("PASS" if holds else "FAIL"), "closed integer predicate"
            if contract.get("deferred") and result != "FAIL":
                result, message = "UNCHECKED", "external verification deferred"
            if pred:
                def inspect(item):
                    if "ref" in item:
                        self.resolve(item["ref"], {}, lambda r, s, m: self.report(
                            r, s, m, contract["id"], "commit"), read=False)
                    if item.get("expr") and item["expr"] not in EXPRESSION_OPS | IDENTITY_OPS.keys():
                        self.report("CONTRACT.OP", "FAIL", f"unknown predicate operator {item['expr']}",
                                    contract["id"], "commit")
                    if item.get("expr") == "call" and item["primitive"] not in CATALOG:
                        self.report("REF.PRIMITIVE", "FAIL", f"undefined primitive ID: {item['primitive']}",
                                    contract["id"], "commit")
                    for child in item.get("args", []):
                        inspect(child)
                inspect(pred)
            self.report("CONTRACT." + phase.upper(), result, message, contract["id"],
                        "final" if phase == "ensures" else "behavior")

    def run(self, body):
        if self.scan_references(body):
            self.report("REF.BODY", "PASS", "BIR symbol IDs and declared primitive IDs resolve", stage="commit")
        if self.spec["kind"] != "sync":
            self.report("PY.KIND", "UNKNOWN", f"{self.spec['kind']} lowering unsupported")
        state = {}
        if 'signature' in self.spec:
            if not self.semantic_kernel:
                self.report('PY.BIND','UNKNOWN','P2 signature/default instance semantics require semantic kernel')
            else:
                self.report('PY.BIND','PASS','validated parameter modes and omission/default references')
                environment_context=getattr(self,'definition_environment',None)
                definition=environment_context.definition_for_spec(self.spec) if environment_context else None
                for oid,row in self.spec['signature']['objects'].items():
                    if definition is not None and oid in definition.defaults:
                        self.report('BIND.DEFAULT','PASS','definition-stage reference independently derived from approved source: '+oid)
                        continue
                    self.report('BIND.DEFAULT','PASS' if row['status']=='literal' else 'UNKNOWN',
                        'definition-time literal structure; no narrowing of call inputs' if row['status']=='literal' else 'default binding/environment identity remains unresolved: '+oid)
        if self.semantic_kernel and 'signature' in self.spec:
            from .binding_state import literal_kind
            for parameter in self.spec['signature']['parameters']:
                if 'default' not in parameter: continue
                expected=self.symbols[parameter['parameter']]['type']
                descriptor=self.spec['signature']['objects'][parameter['default']]
                if expected!=UNKNOWN:
                    actual=environment_context.default_kind(definition,parameter['default']) if definition is not None else literal_kind(descriptor['expression'])
                    status=compatible(actual,expected)
                    if descriptor['expression']=={'list':[]} and 'list' in expected and exact_domain_type(expected):
                        status='PASS'  # Exact empty literal has no counterexample element.
                    self.report('TYPE.DEFAULT',status,'literal definition default versus declared input; no parameter narrowing')
        if 'closure' in self.spec:
            for capture in self.spec['closure']['captures']:
                state[capture['local']]=Value()
            self.report('PY.CELL','UNKNOWN','lexical captures declared; activation/cell contents and lifetime require instance evidence')
        for ref in self.spec["params"]:
            declared = self.symbols[ref]["type"]
            supplied = self.input_types.get(ref)
            value_type = supplied['type'] if supplied else declared if self.assume_annotations else UNKNOWN
            parameter=next((r for r in self.spec.get('signature',{}).get('parameters',[]) if r['parameter']==ref),None)
            if parameter and parameter['mode'] in {'vararg','kwarg'}:
                # Python binds a tuple/dict pack, not a scalar carrying the
                # element annotation. No exact pack domain is approved in P2.
                value_type=UNKNOWN
            if supplied and declared != UNKNOWN:
                self.report('TYPE.DOMAIN', self.type_compatible(value_type, declared), 'reviewed runtime domain versus source declaration')
            loc = frozenset({"param:" + ref}) if "list" in value_type or "unknown" in value_type else frozenset()
            state[ref] = Value(value_type, loc)
            self.param_locations.update(loc)
            if "unknown" in value_type or "named" in value_type:
                self.report("TYPE.INPUT", "UNKNOWN", f"no supported exact runtime domain for {ref}")
            elif value_type not in SCALARS and value_type != {"list": INT} and not (
                    self.semantic_kernel and exact_domain_type(value_type)):
                self.report("TYPE.INPUT", "UNKNOWN", f"unsupported parameter domain: {value_type}")
        for left, right in itertools.combinations(sorted(state), 2):
            relation = alias(state[left].locations, state[right].locations)
            if relation != "UNKNOWN":
                self.aliases.append({"node": self.fid, "symbols": [left, right], "relation": relation})
        fallthrough = self.flow(body, state)
        if fallthrough is not None:
            self.report("FLOW.FALLTHROUGH", self.type_compatible(NONE, self.spec["returns"]), "implicit return None")
        for effect in self.spec.get("effects", []):
            if effect.startswith(("io:", "file:", "network:", "db:")):
                self.report("EFFECT.POLICY", "FAIL", f"external effect denied: {effect}")
            else:
                self.report("EFFECT.DECLARED", "UNKNOWN", f"effect declaration needs review: {effect}")
        for ref in sorted(self.declared):
            resource = self.resources.get(ref)
            if resource and resource["kind"] != "parameter":
                self.report("EFFECT.POLICY", "FAIL", f"external resource access denied: {ref}")
        if "unknown_shared_effect" in self.effects:
            self.report("EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established")
        else:
            self.report("EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset")
        self.contracts()
        return {"effects": sorted(self.effects | set(self.spec.get("effects", []))),
                "read_locations": sorted(self.reads), "write_locations": sorted(self.writes),
                "aliases": self.aliases, "primitive_bindings": self.bindings}


def validate(bundle, *, assume_annotations=False, allowed_writes=(), semantic_kernel=False, input_domain=None, domain_approvals=(), source_context=None, definition_environment=None, environment_approvals=(), stateful_dossiers=None, installation_registry=None, installation_calls=None, protocol_context=None,
             oracle_receipt=None, oracle_approvals=(), oracle_scope=None):
    checks, effective, obligations, normalized = [], {}, {}, None
    env = environment()
    stateful_dossiers = {ref:deepcopy(snapshot) for ref,snapshot in stateful_dossiers.items()
                         if isinstance(ref,str) and isinstance(snapshot,dict)} if semantic_kernel and isinstance(stateful_dossiers,dict) else {}
    installation_calls = dict(installation_calls or {})
    stateful_calls = {}
    if stateful_dossiers and isinstance(source_context, str):
        try:
            stateful_calls = stateful_certification.bind_calls(source_context, bundle,
                input_domain=input_domain, domain_approvals=domain_approvals,
                definition_environment=definition_environment, environment_approvals=environment_approvals)
        except (ValueError, TypeError, KeyError, RecursionError, SyntaxError):
            pass  # Missing identity/source correspondence never grants a verdict.
    input_domain = deepcopy(input_domain)
    definition_environment=deepcopy(definition_environment)
    environment_approvals=tuple(environment_approvals)
    definition_analysis,definition_evidence=analyze_definition_environment(definition_environment,environment_approvals,source=source_context,observed=env)
    if not semantic_kernel:
        definition_analysis=None
        if definition_environment is not None:definition_evidence={'status':'UNKNOWN','reason':'definition environment requires semantic kernel'}
    if isinstance(domain_approvals,(str,bytes)):
        raise TypeError('domain approvals must be a digest allowlist')
    domain_approvals = tuple(domain_approvals)
    if any(not isinstance(value,str) or len(value)!=64 or any(c not in '0123456789abcdef' for c in value) for value in domain_approvals):
        raise ValueError('invalid domain approval digest')
    if type(semantic_kernel) is not bool:
        raise TypeError('semantic_kernel must be Boolean')
    from .input_domain import authorize
    domain_status, domain_types, domain_evidence = authorize(input_domain, domain_approvals, bundle=bundle, observed=env, source=source_context)
    if not semantic_kernel and input_domain is not None:
        domain_status, domain_types = 'UNKNOWN', {}
        domain_evidence = dict(domain_evidence, reason='input domains require v0.3 semantic context')
    if type(assume_annotations) is not bool or isinstance(allowed_writes, (str, bytes)):
        raise TypeError("expected a Boolean domain flag and an iterable of resource IDs")
    allowed_writes = frozenset(allowed_writes)
    if any(not isinstance(ref, str) or not ref for ref in allowed_writes):
        raise TypeError("allowed resource IDs must be nonempty strings")
    versions = {"profile": digest(PROFILE), "environment": digest(env),
                "primitive-catalog": digest(CATALOG), "providers": digest(PROVIDERS),
                "input-domain": digest(assume_annotations), "effect-policy": digest(sorted(allowed_writes)),
                "validator": VALIDATOR_REVISION}
    if semantic_kernel:
        from .primitive_semantics import SOURCES, PINS
        versions['semantic-kernel'] = 'python-v03'
        versions['semantic-expansions'] = digest([SOURCES, PINS])
        versions['semantic-implementation'] = SEMANTIC_IMPLEMENTATION
        if isinstance(protocol_context, ProtocolContext):
            versions['protocol-analysis'] = protocol_context.identity
        if installation_registry is not None:
            versions['installation-current'] = installation_registry.state_digest()
        if stateful_dossiers:
            versions['stateful-evidence'] = digest({ref: {key: stateful_certification.digest_bytes(value) for key,value in snapshot.items()}
                for ref,snapshot in stateful_dossiers.items()})
    if input_domain is not None:
        versions['input-domain'] = digest([assume_annotations, input_domain, sorted(domain_approvals)])
    if definition_environment is not None:
        versions['definition-environment']=digest([definition_environment,sorted(environment_approvals)])
    occurrences = Counter()

    def emit(rule, status, message, fid=None, node=None, stage="behavior"):
        deps = {key: version for key, version in versions.items()
                if not key.startswith("function:") or key == "function:" + str(fid)}
        location = source_map.get(node or fid)
        fingerprint = digest([rule, fid, node or fid, stage])[:24]
        occurrences[fingerprint] += 1
        cid = f"check:{fingerprint}:{occurrences[fingerprint]}"
        obligation_id = None
        if rule.startswith("CONTRACT.") and rule != "CONTRACT.OP":
            obligation_id = f"obligation:contract:{node}"
        elif status in ("UNKNOWN", "STALE", "UNCHECKED"):
            obligation_id = f"obligation:{cid}"
        evidence_id = f"evidence:{cid}" if status in ("PASS", "FAIL") else None
        level = check_level(rule)
        checks.append(dict(id=cid, rule_id=rule, status=status, level=level,
                           message=message, function=fid, node=node or fid, span=deepcopy(location),
                           stage=stage, necessary=True, dependencies=deps, validator=VALIDATOR_REVISION,
                           expected="PASS for this check's scope", observed=status,
                           obligation_id=obligation_id, evidence_id=evidence_id,
                           strength="static_subset", next_action=None if status == "PASS" else
                           "repair input" if status == "FAIL" else "supply facts or extend supported semantics"))
        if obligation_id:
            obligations[obligation_id] = {"id": obligation_id, "check_id": cid, "node": node or fid,
                                          "function": fid, "status": status, "phase": rule,
                                          "stage": stage, "necessary": True, "evidence_id": evidence_id}

    source_map = {}
    try:
        normalized = normalize(bundle, observed=env)
        versions["bundle"] = digest(normalized.sparse)
    except (ValueError, RecursionError, TypeError) as exc:
        emit("SCHEMA", "FAIL", str(exc), stage="commit")
        if hasattr(exc, "details"):
            checks[-1]["details"] = deepcopy(exc.details)
        if isinstance(exc, IdentityError):
            emit("REF.IDENTITY", "FAIL", str(exc), stage="commit")
        normalized = None
    else:
        source_map = normalized.sparse.get("source_map", {})
        view = normalized.semantic
        # The frozen generic normalizer retains extensions in sparse only.
        # Attach checked P2 context before any per-function hashing/validation.
        for fid,fn in view['functions'].items():
            for key in ('signature','closure'):
                if key in normalized.sparse['bcs']['functions'][fid]:
                    fn[key]=deepcopy(normalized.sparse['bcs']['functions'][fid][key])
        emit("SCHEMA", "PASS", "prototype wire shape and global IDs", stage="commit")
        if definition_environment is not None:
            emit('DEFENV.ANALYSIS',definition_evidence['status'],definition_evidence['reason'],stage='commit')
        if input_domain is not None:
            emit('DOMAIN.AUTHORIZATION', domain_status, domain_evidence['reason'], stage='commit')
        if env["implementation"] != "CPython" or env["python"].split(".")[:2] != ["3", "12"]:
            emit("PY.ENV", "UNKNOWN", "reference runtime is CPython 3.12")
        protocol_result = None
        if protocol_context is not None:
            if (semantic_kernel and isinstance(protocol_context, ProtocolContext) and
                    protocol_context.target in view['functions'] and
                    protocol_context.check(bundle, source_context, input_domain, domain_approvals,
                        definition_environment=definition_environment, environment_approvals=environment_approvals)):
                protocol_result = protocol_context.result
            else:
                emit('P4.CONTEXT', 'UNKNOWN', 'protocol context source/bundle/domain authority missing or stale')
        for fid, fn in view["functions"].items():
            versions["function:" + fid] = digest([fn, view["bir"][fid]])
        for rule, status, message, fid, node in normalized.diagnostics:
            emit(rule, status, message, fid, node, "commit" if rule.startswith("REF.") else "behavior")
        for fid, fn in view["functions"].items():
            def report(rule, status, message, node=None, stage="behavior"):
                emit(rule, status, message, fid, node, stage)

            checker = FunctionCheck(fid, fn, report, env, assume_annotations, view["resources"], allowed_writes,
                                    semantic_kernel=semantic_kernel, input_types=domain_types.get(fid,{}))
            checker.protocol_context=protocol_context
            checker.protocol_domain_approvals=domain_approvals
            checker.protocol_environment_approvals=environment_approvals
            checker.protocol_active=(semantic_kernel and protocol_result is not None and protocol_result['status'] == 'PASS'
                and isinstance(protocol_context, InstalledProtocolContext) and protocol_context.target == fid)
            checker.installation_registry=installation_registry
            checker.installation_calls=installation_calls
            checker.installation_bundle_digest=digest(bundle)
            checker.installation_source_digest=hashlib.sha256(source_context.encode()).hexdigest() if isinstance(source_context,str) else None
            checker.stateful_calls=stateful_calls
            checker.stateful_dossiers=stateful_dossiers
            checker.stateful_bundle_digest=digest(bundle)
            checker.definition_environment=definition_analysis
            checker.function_index=view['functions']
            checker.function_bodies=view['bir']
            if 'closure' in fn:
                checker.scan_references(view['bir'][fid])
                report('PY.BIND','PASS' if semantic_kernel else 'UNKNOWN','nested lexical declaration; body is checked in its invocation context')
                report('CLOSURE.INSTANCE','UNKNOWN','runtime cell/state evidence is per definition and activation',stage='final')
                analysis={'effects':[],'read_locations':[],'write_locations':[],'aliases':[],
                    'primitive_bindings':{},'execution_context':'DEFERRED_TO_INVOCATION'}
            else:
                analysis = checker.run(view['bir'][fid])
            if protocol_result is not None and protocol_context.target == fid:
                report('P4.CONTEXT', protocol_result['status'], protocol_result.get('reason') or protocol_result.get('scope', 'closed protocol analysis'))
                analysis['protocol_analysis'] = protocol_result
            status = gate_status(c for c in checks if c["function"] in (fid, None) and c["stage"] != "final")
            report("FUNCTION.LOCAL", status, "local binding, control, type, interface and effect checks")
            props = {key: dict(normalized.provenance["functions"][fid][key], value=value)
                     for key, value in fn["properties"].items()}
            effective[fid] = {"properties": props, **analysis}
        status, reason = 'UNKNOWN', 'external integration and acceptance evidence is not ingested'
        fixture_evidence = (assume_annotations or domain_evidence.get('source', {}).get('kind') == 'fixture' or
                            bool(stateful_dossiers) or
                            getattr(installation_registry, 'isolated', False))
        if oracle_receipt is not None and isinstance(source_context, str) and not fixture_evidence:
            receipt = deepcopy(oracle_receipt)
            subject = receipt_subject(bundle, source_context, versions, SEMANTIC_IMPLEMENTATION)
            status, reason = assess_receipt(receipt, oracle_approvals, subject=subject,
                                            functions=view['functions'], scope=oracle_scope)
            versions['independent-receipt'] = digest(receipt)
            versions['independent-scope'] = digest(oracle_scope)
            versions['independent-authority'] = digest(sorted(oracle_approvals)) if isinstance(
                oracle_approvals, (set, frozenset, list, tuple)) and all(isinstance(x, str) for x in oracle_approvals) else digest([])
        emit("EVIDENCE.INDEPENDENT", status, reason, stage="final")
        if oracle_receipt is not None and status in ('PASS', 'FAIL'):
            checks[-1]['strength'] = 'independent-business-execution'
    if semantic_kernel and installation_registry is not None and versions.get('installation-current') != installation_registry.state_digest():
        emit('P4.AUTHORIZATION', 'UNKNOWN', 'registry changed during validation; fresh proof required')
    levels = {level: {"count": len(rows), "status": gate_status(rows) if rows else "UNCHECKED"}
              for level in ("L0", "L1", "L2", "L3", "L4")
              for rows in [[c for c in checks if c["level"] == level]]}
    return {"effective_view": effective, "normalized": normalized.semantic if normalized else None,
            "provenance": normalized.provenance if normalized else {}, "levels": levels,
            "checks": checks, "diagnostics": [c for c in checks if c["status"] != "PASS"],
            "obligations": list(obligations.values()),
            "evidence": [c for c in checks if c["evidence_id"]],
            "edges": [[dep, c["id"]] for c in checks for dep in c["dependencies"]],
            "versions": versions, "environment": env, "definition_environment":definition_evidence, "input_domain": dict(domain_evidence,status=domain_status,source_bound=source_context is not None), "gates": gates(checks)}
