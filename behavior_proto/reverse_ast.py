"""Analysis-only Python AST dialect; never implies executable kernel support.

The frozen kernel consumes a conservative projection. Registered calls describe
Python operations, not Primitive admissions or evidence of successful execution.
"""
import ast
from copy import deepcopy

from .inventory import Translate, annotation, span, translate_source
from .profile import UNKNOWN

# Prioritized using all 361 source functions (not just the three pilot cases).
BUILTIN_CALLS = set('len tuple range isinstance map list iter next zip type enumerate set getattr int callable sorted str reversed print max min all float filter hasattr id abs any sum bool dict frozenset divmod round repr object bytes slice'.split())
BUILTIN_CALLS.update('ValueError TypeError StopIteration RuntimeError IndexError KeyError NotImplementedError AssertionError'.split())
MODULE_CALLS = {
    'itertools': set('islice repeat chain tee count compress groupby starmap zip_longest takewhile dropwhile accumulate cycle product permutations combinations combinations_with_replacement pairwise filterfalse batched'.split()) | {'chain.from_iterable'},
    'functools': {'partial', 'reduce'},
    'operator': {'itemgetter', 'attrgetter', 'methodcaller', 'index', 'add', 'mul'},
    'collections': {'deque', 'Counter', 'defaultdict'},
    'math': {'log', 'comb', 'ceil', 'floor', 'sqrt', 'factorial', 'exp', 'isfinite'},
    'contextlib': {'suppress'},
    'os.path': {'join', 'basename', 'dirname', 'splitext', 'abspath'},
    'random': {'random', 'randrange', 'shuffle', 'choice', 'sample'},
    'datetime': {'timedelta', 'datetime', 'date'},
}
CALL_REGISTRY = {name: 'builtins.' + name for name in BUILTIN_CALLS}
for module, names in MODULE_CALLS.items():
    CALL_REGISTRY.update({module + '.' + name: module + '.' + name for name in names})
SHORT_CALLS = {name: module + '.' + name for module, names in MODULE_CALLS.items() for name in names}


def imports(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                result[alias.asname or alias.name.split('.')[0]] = alias.name if alias.asname else alias.name.split('.')[0]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            for alias in node.names:
                result[alias.asname or alias.name] = (node.module or '') + '.' + alias.name
    return result


class ReverseTranslate(Translate):
    def __init__(self, node, table, filename, bindings, module_names):
        super().__init__(node, table, filename)
        self.bindings = bindings
        self.module_names = module_names
        self.exact_receivers = {}
        for statement in node.body:
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
                name = statement.targets[0].id
                stores = [x for x in ast.walk(node) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store) and x.id == name]
                if len(stores) == 1 and isinstance(statement.value, (ast.List, ast.Dict, ast.Set)):
                    self.exact_receivers[name] = (type(statement.value).__name__.lower(), statement.end_lineno, statement.end_col_offset)

    def operation(self, operation_name, **fields):
        return dict(python=operation_name, semantics='UNKNOWN', **fields)

    def expr(self, node):
        if node is None:
            return {'const': None}
        # A literal docstring is metadata, whereas other string expressions remain expressions.
        match node:
            case ast.Call(func=func, args=args, keywords=keywords):
                spelling = ast.unparse(func)
                root = spelling.split('.')[0]
                symbol = self.table.lookup(root) if root.isidentifier() and root in self.table.get_identifiers() else None
                shadowed = symbol is not None and (symbol.is_local() or symbol.is_free() or symbol.is_assigned() or symbol.is_imported())
                resolved = spelling
                if root in self.bindings and not shadowed:
                    resolved = self.bindings[root] + spelling[len(root):]
                canonical = CALL_REGISTRY.get(resolved) if not shadowed else None
                resolution = ('import' if root in self.bindings and canonical else
                              'builtin' if spelling in BUILTIN_CALLS and '*' not in self.bindings else
                              'UNKNOWN: module/builtin binding not established')
                if root in self.module_names and root not in self.bindings:
                    canonical = None
                if not canonical and not shadowed and root not in self.module_names and root not in self.bindings and spelling in SHORT_CALLS:
                    canonical = SHORT_CALLS[spelling]
                    resolution = 'UNKNOWN: missing import; candidate based on spelling only'
                self.mapped.add(node)
                values = [self.expr(x) for x in args]
                kws = [{'name': x.arg, 'value': self.expr(x.value)} for x in keywords]
                if canonical:
                    self.mapped.add(func)
                    return self.operation('call', target=canonical, resolution=resolution, args=values, keywords=kws,
                                          result_type=call_type(canonical) if not resolution.startswith('UNKNOWN') else UNKNOWN,
                                          candidate_result_type=call_type(canonical))
                if isinstance(func, ast.Attribute):
                    receiver = func.value
                    kind = type(receiver.value).__name__ if isinstance(receiver, ast.Constant) else None
                    if isinstance(receiver, ast.Name) and receiver.id in self.exact_receivers:
                        candidate, line, column = self.exact_receivers[receiver.id]
                        if (node.lineno, node.col_offset) > (line, column):
                            kind = candidate
                    methods = {'str': {'join', 'startswith', 'endswith', 'split', 'strip', 'format', 'replace', 'isdigit', 'isidentifier'},
                               'list': {'append', 'extend', 'pop', 'reverse', 'sort', 'insert'},
                               'dict': {'get', 'pop', 'items', 'keys', 'values', 'setdefault', 'update'},
                               'set': {'add', 'discard', 'remove', 'update'}}
                    if func.attr in methods.get(kind, set()):
                        self.mapped.add(func)
                        return self.operation('method_call', receiver=self.expr(receiver), receiver_type=kind, method=func.attr, args=values, keywords=kws)
                self.mapped.discard(node)
                return {'unsupported': 'callable: dynamic __call__ or unresolved function: ' + spelling,
                        'details': self.operation('call', callee=ast.unparse(func), args=values, keywords=kws)}
            case ast.Subscript(value=value, slice=index):
                self.mapped.add(node)
                return self.operation('subscription', value=self.expr(value), index=self.expr(index))
            case ast.Slice(lower=lo, upper=hi, step=step):
                self.mapped.add(node)
                return self.operation('slice', lower=self.expr(lo), upper=self.expr(hi), step=self.expr(step))
            case ast.Compare(left=left, ops=ops, comparators=rest) if any(type(x).__name__ in {'Is', 'IsNot', 'In', 'NotIn'} for x in ops) or len(ops) > 1:
                self.mapped.add(node)
                return self.operation('compare', operands=[self.expr(left), *map(self.expr, rest)], operators=[type(x).__name__ for x in ops],
                                      result_type={'builtin': 'bool'} if all(isinstance(x, (ast.Is, ast.IsNot, ast.In, ast.NotIn)) for x in ops) else UNKNOWN)
            case ast.IfExp(test=test, body=body, orelse=other):
                self.mapped.add(node)
                return self.operation('conditional', cond=self.expr(test), then=self.expr(body), otherwise=self.expr(other))
            case ast.Starred(value=value):
                self.mapped.add(node)
                return self.operation('starred', value=self.expr(value))
            case ast.Yield(value=value) | ast.YieldFrom(value=value):
                self.mapped.add(node)
                return self.operation(type(node).__name__, value=self.expr(value))
            case ast.Dict(keys=keys, values=values):
                self.mapped.add(node)
                return self.operation('dict', items=[{'key': self.expr(k), 'value': self.expr(v), 'unpack': k is None} for k, v in zip(keys, values)])
            case ast.BoolOp(op=op, values=values) if len(values) > 2:
                self.mapped.add(node)
                return self.operation(type(op).__name__, values=list(map(self.expr, values)))
            case ast.Name(id=name) if name not in self.symbol_ids:
                self.mapped.add(node)
                return self.operation('global', name=name, reason='binding/value not established; identity may matter')
        return super().expr(node)

    def stmt(self, node):
        iid = f'{self.fid}/op:{node.lineno}:{node.col_offset}'
        def extended(name, **fields):
            self.spans[iid] = span(node, self.filename)
            self.mapped.add(node)
            return dict(id=iid, op='python', **self.operation(name, **fields))
        match node:
            case ast.Expr(value=ast.Constant(value=str() as value)) if node is self.node.body[0]:
                self.mapped.update((node, node.value))
                return extended('docstring', text=value)
            case ast.Expr(value=value):
                return extended('expression', value=self.expr(value))
            case ast.Assign(targets=targets, value=value) if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                return extended('assign', targets=[self.target(t) for t in targets], value=self.expr(value))
            case ast.AnnAssign(target=target, value=value):
                return extended('annotated_assign', target=self.target(target), value=self.expr(value), annotation=ast.unparse(node.annotation))
            case ast.AugAssign(target=target, op=op, value=value):
                return extended('augmented_assign', target=self.target(target), operator=type(op).__name__, value=self.expr(value))
            case ast.Try(body=body, handlers=handlers, orelse=other, finalbody=final):
                return extended('try', body=list(map(self.stmt, body)), handlers=[{'type': self.expr(h.type), 'name': h.name, 'body': list(map(self.stmt, h.body))} for h in handlers], otherwise=list(map(self.stmt, other)), final=list(map(self.stmt, final)))
            case ast.Raise(exc=exc, cause=cause):
                return extended('raise', exception=self.expr(exc), cause=self.expr(cause))
            case ast.For(target=target, iter=items, body=body, orelse=other) if not isinstance(target, ast.Name) or other:
                return extended('for', target=self.target(target), iterable=self.expr(items), body=list(map(self.stmt, body)), otherwise=list(map(self.stmt, other)))
            case ast.Pass() | ast.Break() | ast.Continue():
                return extended(type(node).__name__.lower())
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                self.spans[iid] = span(node, self.filename)
                return dict(id=iid, op='unsupported', reason='FunctionDef: nested function requires closure/cell and definition-time binding model', source=ast.unparse(node))
        return super().stmt(node)

    def target(self, node):
        if isinstance(node, ast.Name):
            return {'ref': self.symbol_ids[node.id]} if node.id in self.symbol_ids else {'unsupported': 'nonlocal/global assignment: ' + node.id}
        if isinstance(node, (ast.Tuple, ast.List)):
            return self.operation('unpack', targets=list(map(self.target, node.elts)))
        if isinstance(node, ast.Starred):
            return self.operation('starred_target', target=self.target(node.value))
        if isinstance(node, ast.Subscript):
            return self.expr(node)
        return {'unsupported': 'assignment target: ' + type(node).__name__, 'source': ast.unparse(node)}

    def translate(self):
        # Reuse the legacy symbol and kind construction, without suppressing a body
        # just because Python's signature has defaults or parameter modes.
        spec, _ = super().translate()
        node = self.node
        defaults = [None] * (len(node.args.posonlyargs + node.args.args) - len(node.args.defaults)) + list(node.args.defaults)
        rows = []
        positional = node.args.posonlyargs + node.args.args
        for arg, default in zip(positional, defaults):
            rows.append(self.parameter(arg, 'posonly' if arg in node.args.posonlyargs else 'positional', default))
        for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults):
            rows.append(self.parameter(arg, 'kwonly', default))
        for mode, arg in [('vararg', node.args.vararg), ('kwarg', node.args.kwarg)]:
            if arg:
                rows.append(self.parameter(arg, mode, None))
        if node.args.defaults or node.args.posonlyargs or node.args.kwonlyargs or node.args.vararg or node.args.kwarg:
            spec['signature'] = rows
        if node.decorator_list or getattr(node, 'type_params', []):
            return spec, [{'id': self.fid + '/unsupported-signature', 'op': 'unsupported', 'reason': 'decorators or type params require definition-time evaluation'}]
        self.mapped.clear()
        body = list(map(self.stmt, node.body))
        # Infer return facts only from direct, unconditional expression evidence.
        # Defaults do not constrain the types callers may supply.
        facts = {}
        for stmt in node.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                name = stmt.targets[0].id
                stores = [x for x in ast.walk(node) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store) and x.id == name]
                if len(stores) == 1 and name in self.symbol_ids and name not in {p.arg for p in self.params}:
                    fact = expression_type(self.expr(stmt.value), facts)
                    # Mutable contents can change later through aliases/calls.
                    facts[self.symbol_ids[name]] = {'list': UNKNOWN} if 'list' in fact else fact
        for sid, fact in facts.items():
            if symbols_type := spec['symbols'].get(sid):
                if symbols_type['type'] == UNKNOWN:
                    symbols_type['type'] = fact
        returns = [expression_type(self.expr(x.value), facts) if x.value is not None else {'builtin': 'none'} for x in node.body if isinstance(x, ast.Return)]
        if spec['returns'] == UNKNOWN and returns and all(t == returns[0] for t in returns) and isinstance(node.body[-1], ast.Return):
            spec['returns'] = returns[0]
        return spec, body

    def parameter(self, arg, mode, default):
        row = {'parameter': self.symbol_ids[arg.arg], 'mode': mode}
        if default is not None:
            # Defaults execute in the enclosing scope, never the function scope.
            if isinstance(default, ast.Constant) and type(default.value) in (bool, int, str, type(None)):
                row['default'] = {'const': default.value}
                row['default_type'] = infer(default)
            else:
                row['default'] = {'unknown': True, 'source': ast.unparse(default), 'reason': 'definition-time value/identity not established'}
        return row


def call_type(target):
    if target in {'builtins.len', 'builtins.int', 'builtins.id', 'operator.index', 'math.comb', 'math.factorial'}:
        return {'builtin': 'int'}
    if target in {'builtins.isinstance', 'builtins.callable', 'builtins.all', 'builtins.any', 'builtins.hasattr', 'builtins.bool', 'math.isfinite'}:
        return {'builtin': 'bool'}
    if target in {'builtins.str', 'builtins.repr'}:
        return {'builtin': 'str'}
    if target in {'builtins.list', 'builtins.sorted'}:
        return {'list': UNKNOWN}
    if target in {'builtins.iter', 'builtins.map', 'builtins.zip', 'builtins.enumerate', 'builtins.reversed', 'builtins.filter'} or target.startswith('itertools.') and target != 'itertools.tee':
        return {'named': {'id': 'python.iterator', 'base': UNKNOWN}}
    return UNKNOWN


def expression_type(value, facts):
    if 'const' in value:
        return infer(ast.Constant(value=value['const']))
    if 'ref' in value:
        return facts.get(value['ref'], UNKNOWN)
    if value.get('python') == 'call':
        return value['result_type']
    if value.get('python') == 'compare':
        if all(op in {'Is', 'IsNot', 'In', 'NotIn'} for op in value['operators']):
            return {'builtin': 'bool'}
        return UNKNOWN
    if value.get('expr') == 'list':
        elements = [expression_type(x, facts) for x in value['args']]
        return {'list': elements[0] if elements and all(t == elements[0] for t in elements) else UNKNOWN}
    if value.get('python') == 'subscription':
        base = expression_type(value['value'], facts)
        if 'list' in base:
            if value['index'].get('python') == 'slice':
                return base
            if expression_type(value['index'], facts) == {'builtin': 'int'}:
                return base['list']
    if value.get('expr') == 'not':
        return {'builtin': 'bool'}
    if value.get('expr') in {'eq', 'ne', 'lt', 'le', 'gt', 'ge'}:
        types = [expression_type(x, facts) for x in value['args']]
        return {'builtin': 'bool'} if all(t in ({'builtin': 'int'}, {'builtin': 'str'}, {'builtin': 'bool'}, {'builtin': 'none'}) for t in types) else UNKNOWN
    if value.get('expr') in {'add', 'sub', 'mul', 'floor_div', 'mod', 'neg'}:
        types = [expression_type(x, facts) for x in value['args']]
        if all(t == {'builtin': 'int'} for t in types):
            return {'builtin': 'int'}
        if value['expr'] == 'add' and all(t == {'builtin': 'str'} for t in types):
            return {'builtin': 'str'}
    return UNKNOWN


def infer(node):
    if isinstance(node, ast.Constant):
        name = {bool: 'bool', int: 'int', str: 'str', type(None): 'none'}.get(type(node.value))
        return {'builtin': name} if name else UNKNOWN
    if isinstance(node, ast.List):
        values = list(map(infer, node.elts))
        return {'list': values[0] if values and all(t == values[0] for t in values) else UNKNOWN}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return {'builtin': 'bool'}
    if isinstance(node, ast.BinOp):
        left, right = infer(node.left), infer(node.right)
        if left == right == {'builtin': 'int'} and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)):
            return left
        if left == right == {'builtin': 'str'} and isinstance(node.op, ast.Add):
            return left
    return UNKNOWN


def translate_reverse(source, filename):
    # The legacy path and all frozen consumers remain byte-for-byte unchanged.
    bundle, legacy_units = translate_source(source, filename)
    tree = ast.parse(source, filename)
    import symtable
    tables = {(t.get_name(), t.get_lineno()): t for t in symtable.symtable(source, filename, 'exec').get_children()}
    bindings = imports(tree)
    module_names = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    module_names.update(t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign)) for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store))
    units = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        table = tables.get((node.name, node.lineno))
        if table is None:  # PEP 695 type-parameter scope: preserve legacy unsupported marker.
            units.extend(item for item in legacy_units if item['function'] == f'fn:{node.name}')
            continue
        unit = ReverseTranslate(node, table, filename, {k: v for k, v in bindings.items() if k not in module_names}, module_names)
        spec, body = unit.translate()
        bundle['bcs']['functions'][unit.fid] = spec
        bundle['bir'][unit.fid] = body
        bundle['source_map'].update(unit.spans)
        units.extend(dict(span(item, filename), function=unit.fid, node=type(item).__name__, category='E' if item in unit.mapped else 'U0') for item in unit.units)
    bundle['version'] = 'reverse-ast-1'
    return bundle, units


def kernel_projection(bundle):
    """Erase analysis-only structures to explicit UNKNOWN, never to no-ops."""
    result = deepcopy(bundle)
    result['version'] = 'prototype-0.2'
    def expression(value):
        if 'python' in value:
            return {'unsupported': 'analysis-only Python operation: ' + value['python']}
        if 'unsupported' in value:
            return {'unsupported': value['unsupported']}
        return {k: [expression(x) for x in v] if k == 'args' else v for k, v in value.items()}
    def statements(rows):
        out = []
        for row in rows:
            if row['op'] == 'python':
                out.append({'id': row['id'], 'op': 'unsupported', 'reason': 'analysis-only Python statement: ' + row['python']})
                continue
            if row['op'] == 'unsupported':
                out.append({k: row[k] for k in ('id', 'op', 'reason')})
                continue
            out.append({k: statements(v) if k in {'then', 'else', 'body'} else expression(v) if k in {'value', 'cond', 'iter'} else v for k, v in row.items()})
        return out
    for fid, spec in result['bcs']['functions'].items():
        rows = statements(result['bir'][fid])
        if spec.pop('signature', None):
            rows.insert(0, {'id': fid + '/signature-analysis', 'op': 'unsupported', 'reason': 'definition-time defaults and parameter modes require semantic support'})
        result['bir'][fid] = rows
    # Extended nested statements have spans but no kernel identities.
    ids = set(result['bcs']['functions'])
    def collect(rows):
        for row in rows:
            ids.add(row['id'])
            for key in ('then', 'else', 'body'):
                collect(row.get(key, []))
    for fid, spec in result['bcs']['functions'].items():
        ids.update(spec['symbols'])
        collect(result['bir'][fid])
    result['source_map'] = {k: v for k, v in result['source_map'].items() if k in ids}
    return result
