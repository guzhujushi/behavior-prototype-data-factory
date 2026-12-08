"""B3.3 source-bound closed protocol analysis over the B3.1/B3.2 ledger.

No input source or provider is executed. The supported abstract interpreter keeps
whole path environments with their ledgers; finite read-only for loops use a
worklist, not a fixed number of iterations asserted to be a proof.
"""
import ast
from dataclasses import dataclass, field
import hashlib
import json
import operator
import symtable

from .input_domain import authorize
from .iteration_profile import IterationProfile, INPUT, OUTPUT, VERSION
from .profile import UNKNOWN, compatible, environment, join_type
from .protocol_state import Fact

_TOKEN = object()
_UNSET = object()
INT, BOOL, NONE = {'builtin': 'int'}, {'builtin': 'bool'}, {'builtin': 'none'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def source_digest(source):
    return hashlib.sha256(source.encode()).hexdigest()


@dataclass(frozen=True)
class Value:
    type: dict
    origin: str
    literal: object = _UNSET
    reference: object = None
    provenance: frozenset = frozenset()
    function: object = None


@dataclass
class Path:
    profile: IterationProfile
    values: dict = field(default_factory=dict)
    active_exception: str | None = None

    def copy(self):
        return Path(self.profile.clone(), dict(self.values), self.active_exception)


@dataclass
class Completion:
    kind: str
    path: Path
    value: Value | None = None
    exception: str | None = None


@dataclass(frozen=True)
class ProtocolContext:
    source: str
    bundle_digest: str
    domain_digest: str | None
    target: str
    primitive: str
    environment: dict
    _result: str
    _token: object = None
    _result_digest: str = ''

    @property
    def result(self):
        return json.loads(self._result)

    @property
    def identity(self):
        return digest([source_digest(self.source), self.bundle_digest, self.domain_digest,
                       self.target, self.primitive, self.environment, self._result, self._result_digest])

    def check(self, bundle, source, domain=None, approvals=(), *, definition_environment=None, environment_approvals=()):
        if (self._token is not _TOKEN or not isinstance(self._result, str) or source_digest(self._result) != self._result_digest or source != self.source or digest(bundle) != self.bundle_digest or
                environment() != self.environment or isinstance(approvals, (str, bytes))):
            return False
        if self.domain_digest is not None and (domain is None or digest(domain) != self.domain_digest or
                                               self.domain_digest not in approvals):
            return False
        expected = self.result.get('definition_digest')
        if expected is not None and (definition_environment is None or digest(definition_environment) != expected or
                                     expected not in environment_approvals):
            return False
        return True


class Unsupported(Exception):
    pass


class Analyzer:
    def __init__(self, source, bundle, *, target, primitive, input_domain=None, domain_approvals=(),
                 definition_environment=None, environment_approvals=(), max_steps=2000,
                 max_paths=32, max_call_depth=4, max_loop_states=64, max_literal_bits=4096,
                 max_source_bytes=200000, profile_options=None):
        self.source, self.bundle, self.target, self.primitive = source, bundle, target, primitive
        self.domain = input_domain
        self.approvals = tuple(domain_approvals)
        limits = (max_steps, max_paths, max_call_depth, max_loop_states, max_literal_bits, max_source_bytes)
        if any(type(n) is not int or n < 1 for n in limits):
            raise ValueError('analysis budgets must be positive exact integers')
        self.max_steps, self.max_paths, self.max_call_depth = max_steps, max_paths, max_call_depth
        self.max_loop_states, self.max_literal_bits = max_loop_states, max_literal_bits
        self.steps, self.serial = 0, 0
        self.calls, self.loops, self.failures = {}, {}, []
        self.status, self.reason = 'PASS', ''
        self.initial = Path(IterationProfile(max_worlds=max_paths, **(profile_options or {})))
        self.last_path = self.initial
        self.function_ids, self.functions, self.rows = {}, {}, {}
        self.seen_calls = {}
        if not isinstance(source, str) or len(source.encode()) > max_source_bytes:
            raise Unsupported('source budget exhausted')
        self.tree = ast.parse(source)
        from .reverse_ast import elaborate_reverse
        from .stateful_certification import bind_calls
        filename = next(iter(bundle.get('source_map', {}).values()), {}).get('file', '<source>')
        status, types, proof = authorize(input_domain, domain_approvals, bundle=bundle,
                                         source=source, observed=environment())
        self.domain_types = types if status == 'PASS' else {}
        self.domain_status = status
        original, _, diagnostic = elaborate_reverse(source, filename, semantic_kernel=True,
            parameter_types=self.domain_types, definition_environment=definition_environment,
            environment_approvals=environment_approvals)
        self.seen_calls = {tuple(c['span']): c for c in diagnostic['calls']}
        # Existing identity checker admits only the exact original/projection.
        approved_projection = bind_calls(source, bundle, input_domain=input_domain,
            domain_approvals=domain_approvals, definition_environment=definition_environment,
            environment_approvals=environment_approvals)
        if digest(original) != digest(bundle) and not approved_projection:
            raise Unsupported('source/bundle correspondence missing')
        from .reverse_profile import TRUSTED_MODULES
        self.import_names = set()
        self.import_targets = {}
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef):
                if node.name in self.functions:
                    raise Unsupported('duplicate function identity')
                self.functions[node.name] = node
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                modules = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module]
                if any(name not in TRUSTED_MODULES for name in modules):
                    raise Unsupported('module outside reviewed definition environment')
                self.import_names.update(n.asname or n.name.split('.')[0] for n in node.names)
                if isinstance(node, ast.ImportFrom):
                    self.import_targets.update({n.asname or n.name: (node.module, n.name) for n in node.names})
            elif not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and type(node.value.value) is str):
                raise Unsupported('module execution outside closed scope')
        if self.import_names & self.functions.keys():
            raise Unsupported('module import/function rebinding outside first scope')
        for function in self.functions.values():
            self.safe_signature(function)
        tables = {}
        def collect(table):
            if table.get_type() == 'function':
                tables[(table.get_name(), table.get_lineno())] = {s.get_name() for s in table.get_symbols() if s.is_local()}
            for child in table.get_children():
                collect(child)
        collect(symtable.symtable(source, filename, 'exec'))
        self.locals = {}
        nodes = {(n.lineno, n.col_offset): n for n in ast.walk(self.tree) if isinstance(n, ast.FunctionDef)}
        for fid, spec in bundle['bcs']['functions'].items():
            loc = bundle.get('source_map', {}).get(fid, {})
            node = nodes.get((loc.get('line'), loc.get('column')))
            if node is not None:
                self.function_ids[node] = fid
                self.locals[fid] = tables.get((node.name, node.lineno), set())
        for identity, loc in bundle.get('source_map', {}).items():
            if '/op:' in identity:
                self.rows[(identity.split('/op:')[0], loc['line'], loc['column'])] = identity
        self.entry = next((n for n,fid in self.function_ids.items() if fid == target), None)
        if self.entry is None:
            raise Unsupported('target function identity missing')

    def safe_signature(self, function):
        def safe(node):
            if node is None:
                return True
            if isinstance(node, ast.Constant):
                return node.value is None or type(node.value) is str
            if isinstance(node, ast.Name):
                return node.id in {'int','bool','str','list'} and node.id not in self.functions and node.id not in self.import_names
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
                base = node.value.id
                return (base == 'list' and base not in self.functions and base not in self.import_names or
                        self.import_targets.get(base) == ('typing', 'Iterator')) and safe(node.slice)
            return False
        if (function.decorator_list or function.args.defaults or function.args.kw_defaults or function.type_params or
                not all(safe(a.annotation) for a in [*function.args.args, *function.args.posonlyargs, *function.args.kwonlyargs]) or
                not safe(function.returns)):
            raise Unsupported('evaluated definition/default/annotation outside reviewed scope')

    def tick(self):
        self.steps += 1
        self.serial += 1
        if self.steps > self.max_steps:
            raise Unsupported('analysis step budget exhausted')
        return str(self.serial)

    def unknown(self, path, reason):
        self.status, self.reason = 'UNKNOWN', reason
        path.profile.ledger.invalidate_all(reason)
        return [Completion('unknown', path)]

    def cap(self, results):
        if len(results) <= self.max_paths:
            return results
        # Do not discard inconvenient paths or obligations to satisfy a budget.
        combined = results[0].path.profile
        for result in results[1:]:
            combined = combined.join(result.path.profile)
        path = Path(combined)
        return self.unknown(path, 'path budget exhausted')

    def row(self, node, fid):
        return self.rows.get((fid, node.lineno, node.col_offset), fid + '/source:' + str(node.lineno))

    @staticmethod
    def truth(value):
        if value.literal is not _UNSET:
            return bool(value.literal)
        if value.type == NONE:
            return False
        if value.type not in (INT, BOOL, {'builtin':'str'}) and 'list' not in value.type:
            raise Unsupported('truth protocol outside exact builtin scope')
        return None

    def branches(self, result):
        truth = self.truth(result.value)
        if truth is not None:
            return [(truth, result.path)]
        key = 'predicate:' + digest([result.value.type, result.value.origin])
        branches = []
        for outcome in (True, False):
            path = result.path.copy()
            path.profile = result.path.profile.fork(key, outcome)
            if path.profile.ledger.worlds:
                branches.append((outcome, path))
        return branches

    def scalar(self, value, origin):
        kinds = {int: 'int', bool: 'bool', str: 'str', type(None): 'none'}
        if type(value) not in kinds or type(value) is int and value.bit_length() > self.max_literal_bits:
            raise Unsupported('literal outside bounded builtin scalar scope')
        return Value({'builtin': kinds[type(value)]}, origin, value)

    def record(self, site, node, kind, results, before=None):
        certificate = self.calls.setdefault(site, {'kind': kind, 'span': [node.lineno, node.col_offset, node.end_lineno, node.end_col_offset],
            'normal_possible': False, 'return_type': None, 'exceptions': [], 'returned_references': [], 'states': []})
        if certificate['kind'] != kind:
            raise Unsupported('call strategy differs across paths')
        for result in results:
            if result.kind == 'normal':
                certificate['normal_possible'] = True
                certificate['return_type'] = result.value.type if certificate['return_type'] is None else join_type(certificate['return_type'], result.value.type)
                if result.value.reference is not None:
                    certificate['returned_references'].append(result.value.reference.ordinal)
            elif result.kind == 'exception':
                certificate['exceptions'].append(result.exception)
            else:
                raise Unsupported('call has unresolved completion')
            snapshot = result.path.profile.summary()
            certificate['states'].append(snapshot)
            if snapshot['status'] != 'PASS':
                raise Unsupported('call dependency or state invalid')
        certificate['exceptions'] = sorted(set(certificate['exceptions']))
        certificate['returned_references'] = sorted(set(certificate['returned_references']))

    def expression(self, node, path, fid, site, repeated, stack):
        self.last_path = path
        self.tick()
        if isinstance(node, ast.Constant):
            return [Completion('normal', path, self.scalar(node.value, 'literal:' + digest([type(node.value).__name__, node.value])))]
        if isinstance(node, ast.Name):
            if node.id in path.values:
                return [Completion('normal', path, path.values[node.id])]
            if node.id in self.locals.get(fid, set()):
                return self.unknown(path, 'lexical local is uninitialized')
            if node.id in self.functions:
                return [Completion('normal', path, Value(UNKNOWN, 'function:' + node.id, function=self.functions[node.id]))]
            return self.unknown(path, 'name outside closed local environment')
        if isinstance(node, ast.List):
            pending = [(path, [])]
            abrupt = []
            for index, element in enumerate(node.elts):
                next_pending = []
                for current, values in pending:
                    for result in self.expression(element, current, fid, site + '/' + str(index), repeated, stack):
                        if result.kind != 'normal':
                            abrupt.append(result)
                        elif result.value.reference is not None or result.value.function is not None:
                            abrupt.extend(self.unknown(result.path, 'object stored outside supported direct bindings'))
                        else:
                            next_pending.append((result.path, values + [result.value]))
                pending = next_pending
            for current, values in pending:
                kind = values[0].type if values and all(v.type == values[0].type for v in values) else UNKNOWN
                literal = tuple(v.literal for v in values) if all(v.literal is not _UNSET for v in values) else _UNSET
                locations = frozenset({'local:' + self.tick()}).union(*(v.provenance for v in values))
                abrupt.append(Completion('normal', current, Value({'list': kind}, 'data:' + self.tick(), literal, provenance=locations)))
            return self.cap(abrupt)
        if isinstance(node, ast.Call):
            return self.call(node, path, fid, site, repeated, stack)
        if isinstance(node, ast.UnaryOp):
            results = self.expression(node.operand, path, fid, site + '/0', repeated, stack)
            output = []
            for result in results:
                if result.kind != 'normal':
                    output.append(result)
                    continue
                value = result.value
                if isinstance(node.op, ast.Not):
                    truth = self.truth(value)
                    literal = _UNSET if truth is None else not truth
                    output.append(Completion('normal', result.path, Value(BOOL, 'not:' + value.origin, literal)))
                elif isinstance(node.op, (ast.USub, ast.UAdd)) and value.type == INT:
                    literal = _UNSET if value.literal is _UNSET else -value.literal if isinstance(node.op, ast.USub) else value.literal
                    output.append(Completion('normal', result.path, Value(INT, type(node.op).__name__ + value.origin, literal)))
                else:
                    output.extend(self.unknown(result.path, 'unary protocol outside exact scalar scope'))
            return output
        if isinstance(node, (ast.BinOp, ast.Compare)):
            if isinstance(node, ast.Compare) and (len(node.ops) != 1 or len(node.comparators) != 1):
                return self.unknown(path, 'multi-operand comparison outside first scope')
            left = node.left
            right = node.right if isinstance(node, ast.BinOp) else node.comparators[0]
            op = node.op if isinstance(node, ast.BinOp) else node.ops[0]
            operators = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Eq: operator.eq,
                ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
                ast.Gt: operator.gt, ast.GtE: operator.ge}
            output = []
            for first in self.expression(left, path, fid, site + '/0', repeated, stack):
                if first.kind != 'normal':
                    output.append(first)
                    continue
                for second in self.expression(right, first.path, fid, site + '/1', repeated, stack):
                    if second.kind != 'normal':
                        output.append(second)
                        continue
                    a,b = first.value, second.value
                    if isinstance(op, (ast.Is, ast.IsNot)) and a.reference is not None and b.reference is not None:
                        same = a.reference == b.reference
                        output.append(Completion('normal', second.path, Value(BOOL, 'identity:' + site,
                            same if isinstance(op, ast.Is) else not same)))
                        continue
                    if type(op) not in operators or a.type != INT or b.type != INT:
                        output.extend(self.unknown(second.path, 'operation outside exact integer subset'))
                        continue
                    kind = BOOL if isinstance(node, ast.Compare) else INT
                    literal = _UNSET
                    if isinstance(op, (ast.FloorDiv, ast.Mod)) and (b.literal is _UNSET or b.literal == 0):
                        output.append(Completion('exception', second.path.copy(), exception='ZeroDivisionError'))
                        if b.literal == 0:
                            continue
                    if a.literal is not _UNSET and b.literal is not _UNSET:
                        literal = operators[type(op)](a.literal, b.literal)
                        if type(literal) is int and literal.bit_length() > self.max_literal_bits:
                            literal = _UNSET
                    output.append(Completion('normal', second.path, Value(kind,
                        digest([type(op).__name__, a.origin, b.origin]), literal)))
            return self.cap(output)
        return self.unknown(path, 'expression outside closed supported scope: ' + type(node).__name__)

    def call(self, node, path, fid, site, repeated, stack):
        if node.keywords or any(isinstance(a, (ast.Starred, ast.Call)) for a in node.args):
            return self.unknown(path, 'keyword/starred/nested-call argument outside first scope')
        pending, abrupt = [(path, [])], []
        for index, argument in enumerate(node.args):
            next_pending = []
            for current, values in pending:
                for result in self.expression(argument, current, fid, site + '/arg:' + str(index), repeated, stack):
                    if result.kind == 'normal':
                        next_pending.append((result.path, values + [result.value]))
                    else:
                        abrupt.append(result)
            pending = next_pending
        info = self.seen_calls.get((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset), {})
        for current, values in pending:
            if info.get('pending_primitive') == self.primitive:
                if len(values) != 1:
                    abrupt.extend(self.unknown(current, 'constructor arity differs'))
                    continue
                value = values[0]
                literal = value.literal
                groups = literal if type(literal) is tuple and all(type(g) is tuple and all(type(v) is int for v in g) for g in literal) else None
                kind = INPUT if groups is not None else value.type
                status, ref = current.profile.construct('@' + site, kind, node=site,
                    provenance=value.provenance, literal_groups=groups, repeated=repeated)
                if status != 'PASS':
                    abrupt.extend(self.unknown(current, current.profile.ledger.reason))
                    continue
                current.profile.ledger.obligation('cursor:' + str(ref.ordinal), ref, node=site,
                    phase='construct', detail='continuation owner=' + fid)
                result = Completion('normal', current, Value(OUTPUT, 'cursor:' + self.tick(), reference=ref))
                self.record(site, node, 'construct', [result])
                bounds = None if groups is None else {'outer_length': len(groups),
                    'inner_max_length': max((len(g) for g in groups), default=0),
                    'integer_min': min((v for g in groups for v in g), default=None),
                    'integer_max': max((v for g in groups for v in g), default=None)}
                self.calls[site].setdefault('domains', []).append({'type': INPUT, 'profile': VERSION, 'literal_bounds': bounds})
                abrupt.append(result)
            elif info.get('target') == 'builtins.next':
                if len(values) != 1 or values[0].reference is None:
                    abrupt.extend(self.unknown(current, 'next target is not an established cursor'))
                    continue
                status = current.profile.bind('@' + site, [values[0].reference])
                branches = current.profile.advance('@' + site, node=site)
                if status != 'PASS' or branches.status != 'PASS':
                    abrupt.extend(self.unknown(current, branches.reason))
                    continue
                results = []
                if branches.normal is not None:
                    literal = next(iter(branches.values)) if branches.values is not None and len(branches.values) == 1 else _UNSET
                    results.append(Completion('normal', Path(branches.normal, dict(current.values), current.active_exception),
                        Value(INT, 'advance:' + self.tick(), literal)))
                if branches.exception is not None:
                    results.append(Completion('exception', Path(branches.exception, dict(current.values), current.active_exception), exception='StopIteration'))
                self.record(site, node, 'advance', results)
                abrupt.extend(results)
            else:
                callee = current.values.get(node.func.id) if isinstance(node.func, ast.Name) else None
                function = callee.function if callee is not None else self.functions.get(node.func.id) if isinstance(node.func, ast.Name) and node.func.id not in self.locals.get(fid, set()) else None
                if function is None:
                    abrupt.extend(self.unknown(current, 'call identity outside closed reviewed functions'))
                    continue
                results = self.invoke(function, values, current, repeated, stack)
                for result in results:
                    if result.kind == 'return':
                        result.kind = 'normal'
                    if result.kind == 'normal' and result.value.reference is not None:
                        identity = 'cursor:' + str(result.value.reference.ordinal)
                        for world in result.path.profile.ledger.worlds:
                            old = world.obligations[identity]
                            world.obligations[identity] = Fact(old.node, old.phase, old.owner, 'continuation owner=' + fid)
                if all(r.kind in {'normal','exception'} for r in results):
                    self.record(site, node, 'function', results)
                abrupt.extend(results)
        return self.cap(abrupt)

    def invoke(self, function, arguments, caller, repeated, stack):
        if function in stack or len(stack) >= self.max_call_depth:
            return self.unknown(caller, 'recursive/deep call outside supported scope')
        fid = self.function_ids.get(function)
        if fid is None:
            return self.unknown(caller, 'function source identity missing')
        spec = self.bundle['bcs']['functions'][fid]
        self.safe_signature(function)
        if (function.decorator_list or function.args.defaults or function.args.kw_defaults or
                function.args.vararg or function.args.kwarg or function.args.posonlyargs or function.args.kwonlyargs or
                spec.get('closure', {}).get('captures') or len(arguments) != len(function.args.args)):
            return self.unknown(caller, 'signature/default/closure outside supported scope')
        if any(isinstance(n, (ast.Global, ast.Nonlocal, ast.Yield, ast.YieldFrom, ast.Await)) for n in ast.walk(function)):
            return self.unknown(caller, 'escape/generator/async protocol outside supported scope')
        child = Path(caller.profile.clone(), {}, caller.active_exception)
        owners = {identity: fact.detail for w in caller.profile.ledger.worlds for identity,fact in w.obligations.items()}
        parameter_refs = set()
        for argument,value in zip(function.args.args, arguments):
            expected = spec['symbols'][next(s for s in spec['params'] if spec['symbols'][s]['name'] == argument.arg)]['type']
            if expected != UNKNOWN and compatible(value.type, expected) == 'FAIL':
                self.status = 'FAIL'
                self.failures.append('argument contradicts declared interface: ' + fid)
            child.values[argument.arg] = value
            if value.function is not None:
                return self.unknown(caller, 'callable parameters outside first scope')
            if value.reference is not None:
                parameter_refs.add(value.reference)
                child.profile.bind(fid + ':' + argument.arg, [value.reference])
                for world in child.profile.ledger.worlds:
                    identity = 'cursor:' + str(value.reference.ordinal)
                    if identity in world.obligations:
                        old = world.obligations[identity]
                        world.obligations[identity] = Fact(old.node, old.phase, old.owner, 'continuation owner=' + fid)
        results = self.block(function.body, [child], fid, repeated, stack + (function,))
        for result in results:
            if result.kind == 'normal':
                result.value = self.scalar(None, 'implicit-return')
            if result.kind in {'return','normal'} and spec['returns'] != UNKNOWN and compatible(result.value.type, spec['returns']) == 'FAIL':
                self.status = 'FAIL'
                self.failures.append('return contradicts declared interface: ' + fid)
            for world in result.path.profile.ledger.worlds:
                for ref in parameter_refs:
                    identity = 'cursor:' + str(ref.ordinal)
                    if identity in world.obligations and identity in owners:
                        old = world.obligations[identity]
                        world.obligations[identity] = Fact(old.node, old.phase, old.owner, owners[identity])
            result.path.values = dict(caller.values)
        return results

    def block(self, rows, paths, fid, repeated, stack):
        abrupt = []
        for row in rows:
            self.tick()
            normal = []
            for path in paths:
                results = self.statement(row, path, fid, repeated, stack)
                for result in results:
                    if result.kind == 'normal':
                        normal.append(result.path)
                    else:
                        abrupt.append(result)
            combined = self.cap(abrupt + [Completion('normal', p) for p in normal])
            abrupt = [r for r in combined if r.kind != 'normal']
            paths = [r.path for r in combined if r.kind == 'normal']
            if not paths:
                break
        return abrupt + [Completion('normal', p) for p in paths]

    def statement(self, node, path, fid, repeated, stack):
        self.last_path = path
        site = self.row(node, fid)
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name) or node.value is None:
                return self.unknown(path, 'mutation/destructuring outside closed scope')
            results = self.expression(node.value, path, fid, site + '/value', repeated, stack)
            for result in results:
                if result.kind == 'normal':
                    name = targets[0].id
                    result.path.values[name] = result.value
                    if result.value.reference is not None:
                        result.path.profile.bind(fid + ':' + name, [result.value.reference])
                    result.value = None
            return results
        if isinstance(node, ast.Return):
            results = self.expression(node.value, path, fid, site + '/value', repeated, stack) if node.value else [Completion('normal', path, self.scalar(None, site))]
            for result in results:
                if result.kind == 'normal':
                    result.kind = 'return'
            return results
        if isinstance(node, ast.If):
            output = []
            for result in self.expression(node.test, path, fid, site + '/cond', repeated, stack):
                if result.kind != 'normal':
                    output.append(result)
                else:
                    for choice, branch in self.branches(result):
                        output.extend(self.block(node.body if choice else node.orelse, [branch], fid, repeated, stack))
            return self.cap(output)
        if isinstance(node, ast.For):
            return self.for_loop(node, path, fid, site, stack)
        if isinstance(node, ast.Break):
            return [Completion('break', path)]
        if isinstance(node, ast.Continue):
            return [Completion('continue', path)]
        if isinstance(node, ast.Try):
            if node.finalbody or any(handler.name for handler in node.handlers):
                return self.unknown(path, 'finally/exception-object binding outside first scope')
            from .kernel_control import EXCEPTIONS
            results = self.block(node.body, [path], fid, repeated, stack)
            output = []
            for result in results:
                if result.kind == 'normal':
                    output.extend(self.block(node.orelse, [result.path], fid, repeated, stack))
                elif result.kind == 'exception':
                    handled = False
                    for handler in node.handlers:
                        names = [handler.type] if not isinstance(handler.type, ast.Tuple) else handler.type.elts
                        if handler.type is None:
                            names = []
                        if any(not isinstance(n, ast.Name) or n.id not in EXCEPTIONS or n.id in result.path.values or
                               n.id in self.functions or n.id in self.import_names or n.id in self.locals.get(fid, set()) for n in names):
                            return self.unknown(result.path, 'handler identity not established')
                        matches = not names or any(issubclass(EXCEPTIONS[result.exception], EXCEPTIONS[n.id]) for n in names)
                        if matches:
                            previous = result.path.active_exception
                            result.path.active_exception = result.exception
                            branch = self.block(handler.body, [result.path], fid, repeated, stack)
                            for outcome in branch:
                                outcome.path.active_exception = previous
                            output.extend(branch)
                            handled = True
                            break
                    if not handled:
                        output.append(result)
                else:
                    output.append(result)
            return self.cap(output)
        if isinstance(node, ast.Raise):
            if node.cause is not None:
                return self.unknown(path, 'exception cause outside first scope')
            if node.exc is None:
                return [Completion('exception', path, exception=path.active_exception)] if path.active_exception else self.unknown(path, 'ambient exception missing')
            from .kernel_control import EXCEPTIONS
            expression = node.exc
            name = expression.func.id if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) else expression.id if isinstance(expression, ast.Name) else None
            if (name not in EXCEPTIONS or name in path.values or name in self.functions or name in self.import_names or name in self.locals.get(fid, set()) or
                    isinstance(expression, ast.Call) and (expression.keywords or any(not isinstance(a, ast.Constant) for a in expression.args))):
                return self.unknown(path, 'exception identity outside reviewed builtin scope')
            return [Completion('exception', path, exception=name)]
        if isinstance(node, ast.FunctionDef):
            self.safe_signature(node)
            nested_fid = self.function_ids.get(node)
            if nested_fid is None or self.bundle['bcs']['functions'][nested_fid].get('closure', {}).get('captures'):
                return self.unknown(path, 'capturing closure outside first scope')
            path.values[node.name] = Value(UNKNOWN, 'function:' + self.tick(), function=node)
            return [Completion('normal', path)]
        if isinstance(node, ast.Pass) or isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and type(node.value.value) is str:
            return [Completion('normal', path)]
        return self.unknown(path, 'statement outside supported control flow: ' + type(node).__name__)

    def state_key(self, path):
        cells = [[r.ordinal, sorted(c.states), c.single, c.valid] for w in path.profile.ledger.worlds for r,c in w.cells.items()]
        values = {name: [v.type, v.origin, v.reference.ordinal if v.reference else None,
                         None if v.literal is _UNSET else v.literal] for name,v in path.values.items()}
        guards = [list(w.guards) for w in path.profile.ledger.worlds]
        facts = [[sorted((f.node, f.phase, f.owner.ordinal, f.detail) for f in set(w.effects)),
                  sorted((str(i),f.node,f.phase,f.owner.ordinal,f.detail) for i,f in w.obligations.items())]
                 for w in path.profile.ledger.worlds]
        return digest([cells, values, guards, facts, path.active_exception])

    def for_loop(self, node, path, fid, site, stack):
        if not isinstance(node.target, ast.Name) or node.orelse:
            return self.unknown(path, 'loop target/else outside first scope')
        results = []
        for collection in self.expression(node.iter, path, fid, site + '/iter', False, stack):
            if collection.kind != 'normal':
                results.append(collection)
                continue
            if collection.value.reference is None:
                results.extend(self.unknown(collection.path, 'loop requires a proven local profile cursor'))
                continue
            cursor = collection.value.reference
            symbol = '@loop:' + site
            collection.path.profile.bind(symbol, [cursor])
            original_guards = {key for w in collection.path.profile.ledger.worlds for key,value in w.guards}
            assigned = {node.target.id} | {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            pending, seen = [collection.path], set()
            exits = []
            while pending:
                current = pending.pop()
                key = self.state_key(current)
                if key in seen:
                    continue
                seen.add(key)
                if len(seen) > self.max_loop_states:
                    all_paths = [current, *pending, *(r.path for r in results)]
                    merged = all_paths[0].profile
                    for alternative in all_paths[1:]:
                        merged = merged.join(alternative.profile)
                    return self.unknown(Path(merged), 'loop state budget exhausted; no fixed point established')
                branches = current.profile.advance(symbol, node=site + '/iter')
                if branches.status != 'PASS':
                    return self.unknown(current, branches.reason)
                if branches.exception is not None:
                    exits.append({'kind': 'exhaustion', 'states': branches.exception.summary()})
                    results.append(Completion('normal', Path(branches.exception, dict(current.values), current.active_exception)))
                if branches.normal is not None:
                    body = Path(branches.normal, dict(current.values), current.active_exception)
                    literal = next(iter(branches.values)) if branches.values is not None and len(branches.values) == 1 else _UNSET
                    body.values[node.target.id] = Value(INT, 'loop-value:' + self.tick(), literal)
                    for outcome in self.block(node.body, [body], fid, True, stack):
                        if outcome.kind == 'break':
                            exits.append({'kind': 'break', 'states': outcome.path.profile.summary()})
                            outcome.kind = 'normal'
                            results.append(outcome)
                        elif outcome.kind in {'normal', 'continue'}:
                            for name in assigned:
                                value = outcome.path.values.get(name)
                                if value is not None and value.type in (INT, BOOL, {'builtin': 'str'}):
                                    outcome.path.values[name] = Value(value.type, 'loop:' + site + ':' + name)
                            for world in outcome.path.profile.ledger.worlds:
                                world.guards = tuple((k,v) for k,v in world.guards if k in original_guards)
                                world.effects = list(dict.fromkeys(world.effects))
                            pending.append(outcome.path)
                        else:
                            results.append(outcome)
                results = self.cap(results)
                if any(r.kind == 'unknown' for r in results):
                    return results
            loop = self.loops.setdefault(site, {'states_checked': 0, 'exit_states': []})
            loop['states_checked'] += len(seen)
            loop['exit_states'].extend(exits)
        return self.cap(results)

    def run(self):
        spec = self.bundle['bcs']['functions'][self.target]
        arguments = []
        for argument in self.entry.args.args:
            sid = next(s for s in spec['params'] if spec['symbols'][s]['name'] == argument.arg)
            domain = self.domain_types.get(self.target, {}).get(sid)
            kind = domain['type'] if domain else UNKNOWN
            if kind == UNKNOWN:
                return {'version': VERSION, 'status': 'UNKNOWN', 'reason': 'root parameter domain not externally authorized',
                        'target': self.target, 'primitive': self.primitive, 'calls': {}, 'loops': {}, 'terminals': [], 'formal': False}
            arguments.append(Value(kind, 'parameter:' + sid, provenance=frozenset({'param:' + sid})))
        results = self.invoke(self.entry, arguments, self.initial, False, ())
        for result in results:
            if result.kind in {'normal','return'} and (result.value.reference is not None or result.value.function is not None):
                self.status, self.reason = 'UNKNOWN', 'external object/callable escape has no consumer contract'
            elif result.kind not in {'normal','return','exception'}:
                self.status, self.reason = 'UNKNOWN', self.reason or 'unsupported completion'
        if self.failures:
            self.status = 'FAIL'
        terminals = []
        for result in results:
            summary = result.path.profile.summary()
            if summary['status'] != 'PASS':
                self.status, self.reason = 'UNKNOWN', summary['reason'] or self.reason
            terminals.append({'kind': result.kind, 'exception': result.exception,
                'return_type': result.value.type if result.value else None,
                'states': summary,
                'obligations': [[{'id': str(identity), 'owner': fact.owner.ordinal, 'node': fact.node,
                                  'phase': fact.phase, 'detail': fact.detail,
                                  'disposition': 'no external object escape' if result.value is None or result.value.reference is None else 'unresolved escape'}
                                 for identity,fact in w.obligations.items()] for w in result.path.profile.ledger.worlds]})
        return {'version': VERSION, 'status': self.status, 'reason': self.reason,
                'target': self.target, 'primitive': self.primitive,
                'scope': 'closed exact-builtin analysis; not admission, E3 or W5',
                'steps': self.steps, 'calls': self.calls, 'loops': self.loops,
                'terminals': terminals, 'failures': self.failures, 'formal': False}


def analyze_protocol(source, bundle, **options):
    target, primitive = options.get('target'), options.get('primitive')
    domain = options.get('input_domain')
    analyzer = None
    try:
        analyzer = Analyzer(source, bundle, **options)
        result = analyzer.run()
    except (Unsupported, ValueError, TypeError, KeyError, SyntaxError, RecursionError) as error:
        terminals = []
        if analyzer is not None:
            current = analyzer.last_path
            current.profile.ledger.invalidate_all(str(error))
            terminals = [{'kind': 'unknown', 'states': current.profile.summary(),
                'obligations': [[{'id': str(i), 'owner': f.owner.ordinal, 'node': f.node, 'detail': f.detail}
                                for i,f in w.obligations.items()] for w in current.profile.ledger.worlds]}]
        result = {'version': VERSION, 'status': 'UNKNOWN', 'reason': str(error),
                  'target': target, 'primitive': primitive, 'calls': {}, 'loops': {},
                  'terminals': terminals, 'obligation_inventory_complete': False, 'formal': False}
    result['definition_digest'] = digest(options['definition_environment']) if options.get('definition_environment') is not None else None
    return ProtocolContext(source, digest(bundle), digest(domain) if domain is not None else None,
        target, primitive, environment(), json.dumps(result, sort_keys=True, ensure_ascii=True, allow_nan=False), _TOKEN,
        source_digest(json.dumps(result, sort_keys=True, ensure_ascii=True, allow_nan=False)))
