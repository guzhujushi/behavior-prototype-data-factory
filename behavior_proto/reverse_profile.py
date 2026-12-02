"""Non-frozen Python reverse adapter over existing Profile/Resolver/catalog.

No protocol or Primitive admissions live here. Types are source-derived facts,
not validation evidence. Arbitrary source imports/defaults are never executed.
"""
import ast
import builtins
from dataclasses import dataclass, field
from copy import copy
import inspect
from types import ModuleType, SimpleNamespace

from .inventory import annotation, contains_yield
from .primitive import CATALOG, link_primitives
from .profile import UNKNOWN, environment, valid_type, annotation_type, truth_refinement, element_type, union_type
from .resolve import Value, join, scope_inventory
from .validator import FunctionCheck, literal_type

# These are trusted standard-library modules, not modules selected by input.
import collections
import contextlib
import datetime
import functools
import itertools
import math
import operator
import os.path
import random
import typing
import __future__

TRUSTED_MODULES = {m.__name__: m for m in (builtins, collections, contextlib, datetime,
                  functools, itertools, math, operator, os, random, typing, __future__)}
PINNED_BUILTINS={name:getattr(builtins,name) for name in dir(builtins)}
PINNED_PARTIAL=functools.partial
PINNED_CHAIN_DESCRIPTOR = inspect.getattr_static(itertools.chain, 'from_iterable')
ITERATOR_FACTORIES = tuple(getattr(itertools, name) for name in dir(itertools)
                           if not name.startswith('_') and name != 'tee' and callable(getattr(itertools, name))) + (itertools.chain.from_iterable,)



def nominal(name):
    return {'named': {'id': 'python.' + name, 'base': UNKNOWN}}


def category(value):
    return next((k.capitalize() for k in ('iterator','iterable','generator') if k in value), value.get('named', {}).get('id', '').removeprefix('python.'))


@dataclass
class Fact:
    type: dict = field(default_factory=lambda: UNKNOWN)
    exact: bool = False
    element: dict = field(default_factory=lambda: UNKNOWN)
    relation: dict | None = None
    callable_node: object = None

    def wire(self):
        return {'type': self.type, 'exact_normal_return_type': self.exact,
                'element_type': self.element, 'relation': self.relation}


def combine(facts):
    if not facts:
        return Fact()
    types = [f.type for f in facts]
    exact = all(f.exact for f in facts)
    if all(t == types[0] for t in types):
        elements = [f.element for f in facts]
        return Fact(types[0], exact, elements[0] if all(t == elements[0] for t in elements) else UNKNOWN)
    non_none = [f for f in facts if f.type != {'builtin': 'none'}]
    if non_none and len(non_none) < len(facts):
        merged = combine(non_none)
        if merged.type != UNKNOWN:
            return Fact({'optional': merged.type}, exact)
    if all(category(t) in {'Iterator', 'Generator'} for t in types):
        element = combine([Fact(f.element) for f in facts]).type
        return Fact({'iterator':{'element':element}}, exact, element)
    if all('list' in t for t in types):
        return Fact({'list': UNKNOWN}, exact)
    return Fact()


def query_operator(op, facts):
    """Reuse the frozen kernel's expression typing, without issuing evidence."""
    symbols = {str(i): {'name': 'arg' + str(i), 'type': f.type} for i, f in enumerate(facts)}
    spec = {'symbols': symbols, 'writes': []}
    checker = FunctionCheck('query', spec, lambda *a: None, environment(), False, {}, frozenset(), semantic_kernel=True)
    expression = {'expr': op, 'args': [{'ref': str(i)} for i in range(len(facts))]}
    state = {str(i): Value(f.type) for i, f in enumerate(facts)}
    result = checker.expression(expression, state, lambda *a: None, 'type-query', False).type
    return Fact(result if valid_type(result) else UNKNOWN,
                result != UNKNOWN and (op == 'not' or all(f.exact for f in facts)))


class PythonReverseProfile:
    def __init__(self, source, tree, filename):
        self.scopes = scope_inventory(source, filename)
        self.tree = tree
        self.imports = {}
        self.module_names = {name for name, row in self.scopes['scope:module']['symbols'].items() if row['target'] is not None}
        self.global_writes = {n for scope in self.scopes.values() for n, row in scope['symbols'].items()
                              if row['role'] == 'global' and row['assigns']}
        self.functions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        stores = set()
        stars = False
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split('.')[0]
                    value = TRUSTED_MODULES.get(root)
                    if value is not None:
                        path = alias.name.split('.')[1:] if alias.asname else []
                        for member in path:
                            value = getattr(value, member, None)
                        self.imports[alias.asname or root] = (alias.name if alias.asname else root, value)
            elif isinstance(node, ast.ImportFrom):
                if node.level or node.module is None:
                    continue
                pieces = node.module.split('.')
                module = TRUSTED_MODULES.get(pieces[0])
                for part in pieces[1:]:
                    module = getattr(module, part, None) if module is not None else None
                for alias in node.names:
                    if alias.name == '*':
                        stars = True
                    elif module is not None:
                        self.imports[alias.asname or alias.name] = (node.module + '.' + alias.name, getattr(module, alias.name, None))
            else:
                # All module writes/redefinitions defeat a claimed static import.
                stores.update(n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)))
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    stores.add(node.name)
        stores = {name for name, entry in self.scopes['scope:module']['symbols'].items() if entry['assigns']}
        self.imports = {k: v for k, v in self.imports.items() if k not in stores | self.global_writes}
        self.star_import = stars

    def annotation_type(self,node):
        context=SimpleNamespace(table=self.module_table,node=self.tree,expr=lambda *args:Fact())
        def resolve(expr):
            candidate=copy(self)
            candidate.environment_obligations=[]
            _,value,_=candidate.resolve(context,self.module_table,expr,{})
            return value
        return annotation_type(node,resolve)

    def prelude_obligations(self):
        bound=set(PINNED_BUILTINS)
        reasons=[]
        future=any(isinstance(n,ast.ImportFrom) and n.module=='__future__' and any(a.name=='annotations' for a in n.names) for n in self.tree.body)
        def pure(expr):
            if expr is None or isinstance(expr,ast.Constant):return True
            if isinstance(expr,ast.Name):return expr.id in bound
            if isinstance(expr,(ast.List,ast.Tuple,ast.Set)):return all(pure(x) for x in expr.elts)
            if isinstance(expr,ast.Dict):return all(k is not None and pure(k) and pure(v) for k,v in zip(expr.keys,expr.values))
            if isinstance(expr,ast.Call) and isinstance(expr.func,ast.Name) and expr.func.id=='object' and not expr.args and not expr.keywords:
                return 'object' not in self.module_names and not self.star_import and 'object' not in self.global_writes
            if isinstance(expr,ast.Subscript):
                if isinstance(expr.value,ast.Name):
                    name=expr.value.id
                    target=self.imports.get(name,(None,None))[1]
                    return ((name=='list' and name not in self.module_names) or target is typing.Optional) and pure(expr.slice)
                if isinstance(expr.value,ast.Attribute) and isinstance(expr.value.value,ast.Name):
                    owner=self.imports.get(expr.value.value.id,(None,None))[1]
                    return owner is typing and expr.value.attr=='Optional' and pure(expr.slice)
            if isinstance(expr,ast.BinOp) and isinstance(expr.op,ast.BitOr):
                def builtin_type(n):return isinstance(n,ast.Name) and n.id in {'int','bool','str','list','tuple','object'} and n.id not in self.module_names
                return (builtin_type(expr.left) or isinstance(expr.left,ast.Constant) and expr.left.value is None) and (builtin_type(expr.right) or isinstance(expr.right,ast.Constant) and expr.right.value is None) and (builtin_type(expr.left) or builtin_type(expr.right))
            return False
        for node in self.tree.body:
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                names=[a.name for a in node.names] if isinstance(node,ast.Import) else [node.module]
                if any(name not in TRUSTED_MODULES for name in names) or any(a.name=='*' for a in node.names):reasons.append('unreviewed module initialization/import bindings')
                bound.update(a.asname or (a.name.split('.')[0] if isinstance(node,ast.Import) else a.name) for a in node.names)
            elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                parameters=node.args.posonlyargs+node.args.args+node.args.kwonlyargs
                expressions=[*node.args.defaults,*[v for v in node.args.kw_defaults if v is not None]]
                if not future:expressions.extend([p.annotation for p in parameters]+[node.returns])
                if node.decorator_list or not all(pure(e) for e in expressions):reasons.append('definition-time evaluation/environment is not established')
                bound.add(node.name)
            elif isinstance(node,(ast.Assign,ast.AnnAssign)):
                targets=node.targets if isinstance(node,ast.Assign) else [node.target]
                if not all(isinstance(t,ast.Name) for t in targets) or not pure(node.value) or isinstance(node,ast.AnnAssign) and not future and not pure(node.annotation):reasons.append('module assignment may execute unknown behavior')
                bound.update(t.id for t in targets if isinstance(t,ast.Name))
            elif not isinstance(node,ast.Pass) and not (isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant)):
                reasons.append('module prelude is not statically established')
        for node in ast.walk(self.tree):
            if isinstance(node,ast.Attribute) and isinstance(node.ctx,(ast.Store,ast.Del)):
                root=node.value
                while isinstance(root,ast.Attribute):root=root.value
                if isinstance(root,ast.Name) and root.id in self.imports:reasons.append('imported object may be reassigned by source')
        return sorted(set(reasons))

    def resolve(self, function, table, node, env):
        """Resolve actual trusted objects; never infer imports from suffixes."""
        if isinstance(node, ast.Name):
            name = node.id
            symbol = table.lookup(name) if name in table.get_identifiers() else None
            if table.get_type() != 'module' and symbol is not None and (symbol.is_local() or symbol.is_free()):
                value = env.get(name, Fact())
                if value.callable_node is not None:
                    return 'local:' + value.callable_node.name, value.callable_node, None
                return None, None, 'name_unresolved: local/free binding has no static callable value'
            if getattr(self,'environment_obligations',[]) and name not in getattr(self,'independent_builtins',set()):
                return None,None,'environment_missing: source prelude or imported-object writes unresolved'
            if name in self.imports:
                target, value = self.imports[name]
                return (target, value, None) if value is not None else (None, None, 'environment_missing: imported attribute absent')
            if name in self.functions and name not in self.global_writes:
                return 'fn:' + name, self.functions[name], None
            if name in self.module_names or self.star_import or name in self.global_writes:
                return None, None, 'name_unresolved: module binding, star import, or global write'
            if hasattr(builtins, name):
                return 'builtins.' + name, getattr(builtins, name), None
            return None, None, 'name_unresolved: no import/module/builtin binding'
        if isinstance(node, ast.Attribute):
            target, owner, reason = self.resolve(function, table, node.value, env)
            if owner is not None and not isinstance(owner, ast.AST) and (isinstance(owner, ModuleType) or isinstance(owner, type)):
                # Only objects originating in the fixed trusted modules reach here.
                value = getattr(owner, node.attr, None)
                if value is not None:
                    return target + '.' + node.attr, value, None
            fact = function.expr(node.value, env)
            if fact.exact and fact.type == {'builtin': 'str'}:
                value = inspect.getattr_static(str, node.attr, None)
                if value is not None:
                    return 'builtins.str.' + node.attr, value, None
            return None, None, reason or 'name_unresolved: dynamic attribute/descriptor'
        return None, None, 'name_unresolved: dynamic callee expression'

    def call(self, function, node, env):
        target, value, reason = self.resolve(function, function.table, node.func, env)
        root = node.func
        while isinstance(root, ast.Attribute):
            root = root.value
        binding_ref = None
        if isinstance(root, ast.Name):
            scope = next((row for row in self.scopes.values() if row['kind'] == function.table.get_type()
                          and row['name'] == function.table.get_name() and row['line'] == function.table.get_lineno()), None)
            if scope is not None:
                binding_ref = scope['symbols'].get(root.id, {}).get('target')
            if binding_ref is not None and target is None:
                reason = 'type_unknown: lexical slot resolved; callable runtime value is unknown'
        args = [function.expr(x, env) for x in node.args]
        keywords = [{'name': x.arg, 'value': ast.unparse(x.value)} for x in node.keywords]
        info = {'span': [node.lineno, node.col_offset, node.end_lineno, node.end_col_offset],
                'spelling': ast.unparse(node.func), 'target': target,
                'state': 'CALL_RESOLVED' if target else 'CALL_IDENTIFIED' if binding_ref else 'CALL_UNKNOWN',
                'binding_ref': binding_ref,
                'semantically_modeled': False, 'reason': reason or 'external_contract_missing',
                'argument_binding': 'UNKNOWN', 'keywords': keywords, 'source_scope': function.node.name}
        fact = Fact()
        receiver = function.expr(node.func.value, env) if isinstance(node.func, ast.Attribute) else None
        if value is not None and not isinstance(value, ast.AST):
            try:
                signature = inspect.signature(value)
                positional = ([object()] if receiver is not None and receiver.exact and receiver.type == {'builtin': 'str'} else []) + [object() for _ in node.args]
                signature.bind(*positional, **{x.arg: object() for x in node.keywords if x.arg is not None})
                info['argument_binding'] = 'BOUND' if all(x.arg is not None for x in node.keywords) and not any(isinstance(x, ast.Starred) for x in node.args) else 'UNKNOWN'
            except (ValueError, TypeError) as error:
                info['binding_reason'] = type(error).__name__ + ': ' + str(error)
        if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef)) and not value.decorator_list:
            if contains_yield(value):
                fact = Fact({'generator':{'yield':UNKNOWN,'send':UNKNOWN,'return':UNKNOWN}}, True)
            else:
                info['reason'] = 'semantic_unsupported: direct/closure calls have no frozen wire operation'
        elif target:
            # Conditional normal-return type facts; not behavioral contracts.
            # No bare 'chain' or unknown '.from_iterable' spelling is sufficient.
            if value in (PINNED_BUILTINS['iter'], PINNED_BUILTINS['map'], PINNED_BUILTINS['zip'], PINNED_BUILTINS['enumerate'], PINNED_BUILTINS['reversed'], PINNED_BUILTINS['filter']) or value in ITERATOR_FACTORIES:
                if value is not None and callable(value):
                    fact = Fact(nominal('Iterator'), True)
            elif value is PINNED_PARTIAL:
                fact = Fact(nominal('Callable'), True)
            elif value is PINNED_BUILTINS['range']:
                fact = Fact(nominal('range'), True, {'builtin': 'int'})
            elif value in (PINNED_BUILTINS['list'], PINNED_BUILTINS['sorted']):
                fact = Fact({'list': UNKNOWN}, True)
            elif value in (PINNED_BUILTINS['len'], PINNED_BUILTINS['int'], PINNED_BUILTINS['id']):
                fact = Fact({'builtin': 'int'}, True)
            elif value in (PINNED_BUILTINS['str'], PINNED_BUILTINS['repr']):
                # User __str__/__repr__ may return a str subclass with overridden
                # protocols. A normal string category does not prove an exact
                # builtin receiver eligible for a Primitive contract.
                fact = Fact({'builtin': 'str'}, value is PINNED_BUILTINS['str'] and not node.args and not node.keywords)
            elif value in (PINNED_BUILTINS['bool'], PINNED_BUILTINS['all'], PINNED_BUILTINS['any'], PINNED_BUILTINS['callable'], PINNED_BUILTINS['isinstance'], PINNED_BUILTINS['hasattr']):
                fact = Fact({'builtin': 'bool'}, True)
            elif receiver is not None and receiver.exact and receiver.type == {'builtin': 'str'}:
                if node.func.attr in {'join', 'strip', 'lstrip', 'rstrip', 'upper', 'lower', 'replace', 'format', 'casefold'}:
                    fact = Fact({'builtin': 'str'}, True)
            if not node.keywords and not any(isinstance(x, ast.Starred) for x in node.args):
                if value in (PINNED_BUILTINS['list'], PINNED_BUILTINS['tuple']) and not args:
                    info.update(native='list' if value is PINNED_BUILTINS['list'] else 'tuple', rule='PY.ALIAS', state='CALL_MODELED', semantically_modeled=True, reason='exact empty constructor expanded to existing allocation expression', argument_binding='BOUND')
                    fact = Fact({'list': UNKNOWN}, True) if value is PINNED_BUILTINS['list'] else Fact()
                elif value is PINNED_BUILTINS['bool'] and len(args) <= 1:
                    info.update(native='bool', rule='PY.SHORT', state='CALL_MODELED', semantically_modeled=True, reason='bool(x) expands to not(not(x)); one truth-protocol invocation', argument_binding='BOUND')
                    fact = Fact({'builtin': 'bool'}, True)
                else:
                    primitive, supplied = None, args
                    if value is PINNED_BUILTINS['abs'] and len(args) == 1 and args[0].exact and args[0].type == {'builtin': 'int'}:
                        primitive = 'int.absolute'
                    elif value is PINNED_BUILTINS['str'] and len(args) == 1 and args[0].exact and args[0].type == {'builtin': 'int'}:
                        primitive = 'int.to_text'
                    elif value is PINNED_BUILTINS['len'] and len(args) == 1 and args[0].exact:
                        primitive = 'str.length' if args[0].type == {'builtin': 'str'} else 'list.int_count' if args[0].type == {'list': {'builtin': 'int'}} else None
                    elif value is PINNED_BUILTINS['sum'] and len(args) == 1 and args[0].exact and args[0].type == {'list': {'builtin': 'int'}}:
                        primitive = 'list.int_sum'
                    elif receiver is not None and receiver.exact and receiver.type == {'builtin': 'str'} and not args:
                        primitive = {'builtins.str.strip': 'str.strip', 'builtins.str.upper': 'str.upper'}.get(target)
                        supplied = [receiver]
                    if primitive is not None:
                        status, message, provider = link_primitives(primitive, [x.type for x in supplied])
                        from .primitive_semantics import certify
                        lowering_status, proof = certify(primitive) if status == 'PASS' else ('UNKNOWN', {'reason':'input link unresolved'})
                        modeled = status == 'PASS' and lowering_status == 'PASS'
                        info.update(primitive=primitive, argument_binding='BOUND', link_status=status, link_reason=message,
                                    lowering_status=lowering_status, lowering_reason=proof['reason'],
                                    state='CALL_MODELED' if modeled else 'CALL_PARTIALLY_MODELED',
                                    semantically_modeled=modeled, reason='catalog link plus verified canonical expansion' if modeled else 'semantic lowering or input evidence unresolved')
                        fact = Fact(CATALOG[primitive]['output'], all(x.exact for x in supplied))
                        if receiver is not None and not args:
                            info['receiver_argument'] = True
            if not info.get('semantically_modeled') and fact.type != UNKNOWN:
                info['state'] = 'CALL_PARTIALLY_MODELED'
                info['reason'] = 'external_contract_missing or frozen_semantics_unsupported; normal-return category known'
        info['unknowns'] = ([] if info.get('semantically_modeled') else
                            [{'kind': ('type_unknown' if binding_ref else 'environment_missing' if str(reason).startswith('environment_missing') else 'name_unresolved') if target is None else 'external_contract_missing', 'detail': info['reason']}])
        if target is not None and not info.get('semantically_modeled'):
            info['unknowns'].append({'kind': 'frozen_wire_gap', 'detail': 'no applicable admitted call contract or executable canonical rule'})
        if info['argument_binding'] == 'UNKNOWN':
            info['unknowns'].append({'kind': 'binding_unknown', 'detail': info.get('binding_reason', 'starred/dynamic argument binding')})
        # Conditional normal-return facts do not admit a call contract or effects.
        if not node.keywords and not any(isinstance(x,ast.Starred) for x in node.args):
            if value in (PINNED_BUILTINS['iter'], PINNED_BUILTINS['reversed']) and len(args)==1:
                fact = Fact({'iterator':{'element':args[0].element}},
                    args[0].exact and ('list' in args[0].type or args[0].type == {'builtin':'str'}), args[0].element)
            elif value == itertools.chain.from_iterable and len(args)==1:
                element = element_type(args[0].element)
                fact = Fact({'iterator':{'element':element}}, True, element)
            elif value is PINNED_BUILTINS['next'] and len(args) in (1,2):
                element = element_type(args[0].type) if category(args[0].type) in {'Iterator','Generator'} else UNKNOWN
                result = element if len(args)==1 else union_type(element,args[1].type)
                fact = Fact(result, False, relation={'iterator_element':element,
                    'default_type':args[1].type if len(args)==2 else None})
        if category(fact.type)=='Iterator' and 'iterator' not in fact.type:
            fact = Fact({'iterator':{'element':fact.element}}, fact.exact, fact.element)
        # Identity is checked on a fixed stdlib descriptor, never by suffix.
        if (getattr(self, 'semantic_kernel', False) and target is not None
                and getattr(value, '__self__', None) is itertools.chain
                and inspect.isbuiltin(value)
                and inspect.getattr_static(itertools.chain, 'from_iterable') is PINNED_CHAIN_DESCRIPTOR
                and getattr(value, '__name__', None) == 'from_iterable'
                and len(node.args) == 1 and not node.keywords
                and not isinstance(node.args[0], ast.Starred)):
            info['unknowns'] = [row for row in info['unknowns'] if row['kind'] != 'binding_unknown']
            info['pending_primitive'] = 'itertools.chain.from_iterable'
            info['argument_binding'] = 'BOUND'
        info['return_fact'] = fact.wire()
        return info, fact


class ReturnInference:
    """Bounded control-flow inference, using existing type joins/operator rules."""
    def __init__(self, node, table, profile):
        self.node, self.table, self.profile = node, table, profile
        self.facts, self.calls, self.return_rows, self.yield_rows = {}, {}, [], []
        self.nonlocal_writes = {name for part in ast.walk(node) if isinstance(part, ast.Nonlocal) for name in part.names}
        self.parameters = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        if node.args.vararg:
            self.parameters.append(node.args.vararg)
        if node.args.kwarg:
            self.parameters.append(node.args.kwarg)

    def expr(self, node, env):
        if node is None:
            return Fact({'builtin': 'none'}, True)
        fact = Fact()
        if isinstance(node, ast.Constant) and type(node.value) in (int, bool, str, type(None)):
            fact = Fact(literal_type(node.value), True)
        elif isinstance(node, ast.Name):
            fact = env.get(node.id, Fact(relation={'binding': node.id, 'scope': self.node.name}))
        elif isinstance(node, ast.List):
            elements = [self.expr(x, env) for x in node.elts]
            item = combine(elements).type
            fact = Fact({'list': item}, True, item)
        elif isinstance(node, ast.Tuple):
            fact = Fact(element=combine([self.expr(x, env) for x in node.elts]).type)
        elif isinstance(node, ast.Call):
            info, fact = self.profile.call(self, node, env)
            self.calls[node] = info
        elif isinstance(node, (ast.Yield, ast.YieldFrom)):
            value = self.expr(node.value, env)
            self.yield_rows.append(value if isinstance(node, ast.Yield) else Fact(value.element, value.exact))
            fact = Fact(relation={'send_value': 'UNKNOWN'})
        elif isinstance(node, ast.IfExp):
            self.expr(node.test, env)
            fact = combine([self.expr(node.body, env), self.expr(node.orelse, env)])
        elif isinstance(node, ast.Subscript):
            base = self.expr(node.value, env)
            selected = base.type if isinstance(node.slice, ast.Slice) else {'builtin':'str'} if base.type == {'builtin':'str'} else base.element
            # Category inference is conditional on successful native indexing.
            fact = Fact(selected, base.exact and selected != UNKNOWN)
        elif isinstance(node, ast.UnaryOp) or isinstance(node, ast.BinOp) or isinstance(node, ast.BoolOp) or isinstance(node, ast.Compare):
            from .inventory import OP_NAMES
            if isinstance(node, ast.UnaryOp):
                values, operators = [node.operand], [node.op]
            elif isinstance(node, ast.BinOp):
                values, operators = [node.left, node.right], [node.op]
            elif isinstance(node, ast.BoolOp):
                values, operators = node.values, [node.op]
            else:
                values, operators = [node.left, *node.comparators], node.ops
            values = [self.expr(x, env) for x in values]
            if isinstance(node, ast.Compare) and all(isinstance(x, (ast.Is, ast.IsNot, ast.In, ast.NotIn)) for x in operators):
                fact = Fact({'builtin': 'bool'}, True)
            elif isinstance(node, ast.Compare) and len(operators) > 1 and all(type(op) in OP_NAMES for op in operators):
                pieces = [query_operator(OP_NAMES[type(op)], values[i:i + 2]) for i, op in enumerate(operators)]
                fact = combine(pieces)
            elif len(operators) == 1 and type(operators[0]) in OP_NAMES:
                operation = OP_NAMES[type(operators[0])]
                if isinstance(node, ast.BoolOp) and len(values) > 2:
                    fact = combine(values)
                else:
                    fact = query_operator(operation, values)
        self.facts[node] = fact
        return fact

    def merge_env(self, left, right):
        # Binding intersection and type joins are authoritative Resolver behavior.
        merged = join({k: Value(v.type) for k, v in left.items()}, {k: Value(v.type) for k, v in right.items()}, semantic_kernel=True)
        return {k: Fact(v.type, left[k].exact and right[k].exact,
                        left[k].element if left[k].element == right[k].element else UNKNOWN,
                        callable_node=left[k].callable_node if left[k].callable_node is right[k].callable_node else None)
                for k, v in merged.items()}

    def suite(self, rows, env):
        env = dict(env)
        returns, falls = [], True
        for row in rows:
            if not falls:
                break
            if isinstance(row, ast.Return):
                fact = self.expr(row.value, env)
                self.return_rows.append({'line': row.lineno, 'column': row.col_offset, **fact.wire()})
                returns.append(fact)
                falls = False
            elif isinstance(row, ast.Raise):
                if row.exc:
                    self.expr(row.exc, env)
                falls = False
            elif isinstance(row, ast.Assign):
                value = self.expr(row.value, env)
                before = dict(env)
                for target in row.targets:
                    if isinstance(target, ast.Name):
                        env[target.id] = value
                    elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(row.value, (ast.Tuple, ast.List)) and len(target.elts) == len(row.value.elts):
                        values = [self.expr(x, before) for x in row.value.elts]
                        for name, entry in zip(target.elts, values):
                            if isinstance(name, ast.Name):
                                env[name.id] = entry
                    else:
                        for name in ast.walk(target):
                            if isinstance(name, ast.Name):
                                env[name.id] = Fact()
            elif isinstance(row, ast.AnnAssign) and row.value is not None and isinstance(row.target, ast.Name):
                env[row.target.id] = self.expr(row.value, env)
            elif isinstance(row, ast.AugAssign) and isinstance(row.target, ast.Name):
                from .inventory import OP_NAMES
                left = env.get(row.target.id, Fact())
                self.facts[row.target] = left
                right = self.expr(row.value, env)
                env[row.target.id] = query_operator(OP_NAMES[type(row.op)], [left, right]) if type(row.op) in OP_NAMES else Fact()
            elif isinstance(row, ast.If):
                self.expr(row.test, env)
                left_env,right_env=dict(env),dict(env)
                if isinstance(row.test,ast.Name) and row.test.id in env:
                    fact=env[row.test.id]
                    left_env[row.test.id]=Fact(truth_refinement(fact.type,True),fact.exact,fact.element,fact.relation)
                left, lr, lf = self.suite(row.body, left_env)
                right, rr, rf = self.suite(row.orelse, right_env)
                returns.extend(lr + rr)
                env = self.merge_env(left, right) if lf and rf else left if lf else right
                falls = lf or rf
            elif isinstance(row, ast.While):
                self.expr(row.test,env)
                after,values,body_falls=self.suite(row.body,env)
                returns.extend(values)
                env=self.merge_env(env,after)
                env,values,_=self.suite(row.orelse,env)
                returns.extend(values)
                if isinstance(row.test,ast.Constant) and bool(row.test.value) and not any(isinstance(n,ast.Break) for n in ast.walk(row)) and not body_falls:
                    falls=False
            elif isinstance(row, (ast.For, ast.AsyncFor)):
                iterable = self.expr(row.iter, env)
                inner = dict(env)
                if isinstance(row.target, ast.Name):
                    inner[row.target.id] = Fact(iterable.element, iterable.exact and iterable.element != UNKNOWN,
                                               relation={'element_of': ast.unparse(row.iter)})
                after, values, loop_falls = self.suite(row.body, inner)
                returns.extend(values)
                env = self.merge_env(env, after) if loop_falls else env
                if row.orelse:
                    env, values, _ = self.suite(row.orelse, env)
                    returns.extend(values)
            elif isinstance(row, (ast.FunctionDef, ast.AsyncFunctionDef)):
                env[row.name] = Fact(callable_node=row) if not row.decorator_list else Fact()
            elif isinstance(row, ast.Expr):
                self.expr(row.value, env)
            elif isinstance(row, ast.Try):
                after, values, body_falls = self.suite(row.body, env)
                returns.extend(values)
                states, fall_options = [after], [body_falls]
                for handler in row.handlers:
                    handler_env=dict(env)
                    if handler.name:
                        handler_env[handler.name]=Fact(nominal('Exception'),False)
                    state, values, handler_falls = self.suite(handler.body, handler_env)
                    if handler.name:state.pop(handler.name,None)
                    states.append(state)
                    returns.extend(values)
                    fall_options.append(handler_falls)
                if row.orelse:
                    state, values, else_falls = self.suite(row.orelse, after)
                    returns.extend(values)
                    states.append(state)
                    fall_options.append(else_falls)
                for state in states:
                    env = self.merge_env(env, state)
                falls = any(fall_options)
                if row.finalbody:
                    env, values, final_falls = self.suite(row.finalbody, env)
                    if not final_falls:
                        returns=values
                    else:
                        returns.extend(values)
                    falls = falls and final_falls
            else:
                for target in ast.walk(row):
                    if isinstance(target, ast.Name) and isinstance(target.ctx, (ast.Store, ast.Del)):
                        env[target.id] = Fact()
            # Calls may mutate list contents or closure-visible bindings.
            if any(isinstance(x, ast.Call) for x in ast.walk(row)):
                for name, value in list(env.items()):
                    if name in self.nonlocal_writes:
                        env[name] = Fact()
                    elif 'list' in value.type:
                        env[name] = Fact({'list': UNKNOWN}, value.exact)
        return env, returns, falls

    def run(self):
        supplied = getattr(self.profile, 'parameter_types', {}).get('fn:' + self.node.name,{})
        env = {}
        for p in self.parameters:
            domain = supplied.get('fn:' + self.node.name + '/sym:' + p.arg)
            kind = domain['type'] if domain else self.profile.annotation_type(p.annotation)
            env[p.arg] = Fact(kind, bool(domain), element_type(kind), relation={'parameter':p.arg, 'basis':'supplied_task_domain' if domain else 'declaration'})
        _, values, falls = self.suite(self.node.body, env)
        if falls:
            values.append(Fact({'builtin': 'none'}, True))
        inferred = combine(values)
        body_return_type = inferred.type
        internal_returns = [v.wire() for v in values]
        generator = contains_yield(self.node)
        if generator:
            inferred = Fact({'generator':{'yield':combine(self.yield_rows).type, 'send':UNKNOWN, 'return':body_return_type}}, True, combine(self.yield_rows).type)
            values = [inferred]
        declared = self.profile.annotation_type(self.node.returns)
        result = declared if declared != UNKNOWN else inferred.type
        # Preserve the public diagnostic category consumed by historical Oracles.
        # The capability wire is authoritative for new type consumers.
        diagnostic_type = nominal(category(result)) if category(result) in {'Iterator','Generator'} else result
        return {'type': diagnostic_type, 'capability_type': result, 'basis': 'explicit_declaration' if declared != UNKNOWN else 'static_inference',
                'verification': 'NOT_RUN',
                'input_fact_basis': 'supplied_task_domain' if supplied else 'source_only',
                'runtime_observation': 'NOT_RUN',
                'declaration': {'source': ast.unparse(self.node.returns) if self.node.returns is not None else None,
                                'type': declared, 'verified_runtime_contract': False},
                'normal_return_candidates': [v.wire() for v in values],
                'return_sites': self.return_rows, 'implicit_none': falls,
                'generator_final_return_candidates': internal_returns if generator else None,
                'body_return_type': body_return_type if generator else result,
                'yielded_candidates': [v.wire() for v in self.yield_rows],
                'no_normal_return': not values, 'inferred': inferred.wire(),
                'gap': 'execution/effect contract for protocol remains unresolved' if result == UNKNOWN or category(result) else None}
