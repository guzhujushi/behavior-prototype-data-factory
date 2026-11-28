"""Translate selected AST units and retain a pre-translation inventory."""
import ast
import symtable

from .profile import OPS, UNKNOWN, identifier
from .shape import VERSION

OP_NAMES = {cls: name for name, (cls, _) in OPS.items()}


def span(node, filename):
    return dict(file=filename, line=node.lineno, column=node.col_offset,
                end_line=node.end_lineno, end_column=node.end_col_offset)


def annotation(node):
    if isinstance(node, ast.Name) and node.id in {"int", "bool", "str"}:
        return {"builtin": node.id}
    if isinstance(node, ast.Constant) and node.value is None:
        return {"builtin": "none"}
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "list":
        return {"list": annotation(node.slice)}
    return UNKNOWN


def contains_yield(node):
    def visit(item):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return False
        return isinstance(item, (ast.Yield, ast.YieldFrom)) or any(map(visit, ast.iter_child_nodes(item)))

    return any(map(visit, node.body))


class Translate:
    def __init__(self, node, table, filename):
        self.node = node
        self.table = table
        self.filename = filename
        self.fid = f"fn:{node.name}"
        self.spans = {self.fid: span(node, filename)}
        self.units = [item for stmt in node.body for item in ast.walk(stmt)
                      if isinstance(item, (ast.stmt, ast.expr))
                      and not (isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store))]
        self.mapped = set()
        self.symbol_ids = {s.get_name(): f"{self.fid}/sym:{s.get_name()}"
                           for s in table.get_symbols() if s.is_local()}
        self.params = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        if node.args.vararg:
            self.params.append(node.args.vararg)
        if node.args.kwarg:
            self.params.append(node.args.kwarg)

    def expr(self, node):
        self.mapped.add(node)
        match node:
            case ast.Constant(value=value) if type(value) in (int, bool, str, type(None)):
                return {"const": value}
            case ast.Name(id=name) if name in self.symbol_ids:
                return {"ref": self.symbol_ids[name]}
            case ast.Name(id=name):
                sym = self.table.lookup(name)
                scope = "nonlocal" if sym.is_free() else "global/builtin"
                reason = f"{scope} reference {name}"
            case ast.List(elts=items):
                return {"expr": "list", "args": [self.expr(v) for v in items]}
            case ast.Tuple(elts=items):
                return {"expr": "tuple", "args": [self.expr(v) for v in items]}
            case ast.BinOp(left=a, op=op, right=b) if type(op) in OP_NAMES:
                return {"expr": OP_NAMES[type(op)], "args": [self.expr(a), self.expr(b)]}
            case ast.BoolOp(op=op, values=[a, b]):
                return {"expr": OP_NAMES[type(op)], "args": [self.expr(a), self.expr(b)]}
            case ast.UnaryOp(op=op, operand=a) if type(op) in OP_NAMES:
                return {"expr": OP_NAMES[type(op)], "args": [self.expr(a)]}
            case ast.Compare(left=a, ops=[op], comparators=[b]) if type(op) in OP_NAMES:
                return {"expr": OP_NAMES[type(op)], "args": [self.expr(a), self.expr(b)]}
            case ast.Attribute():
                reason = "attribute access: __getattribute__/descriptor/__getattr__"
            case ast.Subscript():
                reason = "subscription: dynamic __getitem__"
            case ast.Call():
                reason = "callable: dynamic __call__ or unresolved function"
            case _:
                reason = type(node).__name__
        self.mapped.discard(node)
        return {"unsupported": reason}

    def stmt(self, node):
        iid = f"{self.fid}/op:{node.lineno}:{node.col_offset}"
        self.spans[iid] = span(node, self.filename)
        entry = {"id": iid}
        self.mapped.add(node)
        match node:
            case ast.Assign(targets=[ast.Name(id=name)], value=value) if name in self.symbol_ids:
                return dict(entry, op="assign", target=self.symbol_ids[name], value=self.expr(value))
            case ast.Return(value=value):
                return dict(entry, op="return", value=self.expr(value) if value else {"const": None})
            case ast.If(test=cond, body=body, orelse=other):
                return dict(entry, op="branch", cond=self.expr(cond),
                            then=[self.stmt(x) for x in body], **{"else": [self.stmt(x) for x in other]})
            case ast.For(target=ast.Name(id=name), iter=items, body=body, orelse=[]) if name in self.symbol_ids:
                return dict(entry, op="foreach", target=self.symbol_ids[name], iter=self.expr(items),
                            body=[self.stmt(x) for x in body])
            case ast.Expr(value=ast.Call(func=ast.Attribute(value=ast.Name(id=name) as obj,
                                                            attr="append") as member,
                                        args=[value], keywords=[]) as call) if name in self.symbol_ids:
                self.mapped.update((obj, member, call))
                return dict(entry, op="append", target=self.symbol_ids[name], value=self.expr(value))
            case ast.Expr(value=ast.Call()):
                self.mapped.discard(node)
                return dict(entry, op="unsupported", reason="callable: potentially external call")
            case _:
                self.mapped.discard(node)
                return dict(entry, op="unsupported", reason=type(node).__name__)

    def translate(self):
        node = self.node
        has_yield = contains_yield(node)
        asynchronous = isinstance(node, ast.AsyncFunctionDef)
        kind = ("async_generator" if asynchronous else "generator") if has_yield else (
            "async" if asynchronous else "sync")
        symbols = {sid: {"name": name, "type": UNKNOWN} for name, sid in self.symbol_ids.items()}
        for arg in self.params:
            sid = self.symbol_ids[arg.arg]
            symbols[sid]["type"] = annotation(arg.annotation)
            self.spans[sid] = span(arg, self.filename)
        spec = {"name": node.name, "kind": kind, "symbols": symbols,
                "params": [self.symbol_ids[arg.arg] for arg in self.params],
                "returns": annotation(node.returns)}
        if (node.decorator_list or node.args.defaults or node.args.posonlyargs or
                node.args.kwonlyargs or node.args.vararg or node.args.kwarg or node.type_params):
            body = [{"id": f"{self.fid}/unsupported-signature", "op": "unsupported",
                     "reason": "decorators, parameter modes/defaults or type params"}]
        else:
            body = [self.stmt(stmt) for stmt in node.body]
        for item in ast.walk(node):
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store) and item.id in self.symbol_ids:
                self.spans.setdefault(self.symbol_ids[item.id], span(item, self.filename))
        return spec, body


def translate_source(source, filename="<source>"):
    tree = ast.parse(source, filename, feature_version=(3, 12))
    # AST parsing alone accepts some constructs rejected by the compiler.
    compile(tree, filename, "exec", dont_inherit=True)
    table = symtable.symtable(source, filename, "exec")
    def functions_in_module(children):
        for child in children:
            if child.get_type() == "function":
                yield child
            elif child.get_type() == "type parameter":
                yield from functions_in_module(child.get_children())

    scopes = {(child.get_name(), child.get_lineno()): child
              for child in functions_in_module(table.get_children())}
    functions, bir, source_map, inventory = {}, {}, {}, []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        unit = Translate(node, scopes[node.name, node.lineno], filename)
        if unit.fid in functions or not identifier(node.name):
            raise ValueError(f"unsupported or duplicate top-level name: {node.name}")
        functions[unit.fid], bir[unit.fid] = unit.translate()
        source_map.update(unit.spans)
        for item in unit.units:
            inventory.append(dict(span(item, filename), function=unit.fid,
                                  node=type(item).__name__, category="E" if item in unit.mapped else "U0"))
    bundle = dict(version=VERSION, profile="python-3.12", bcs={"functions": functions},
                  bir=bir, source_map=source_map)
    return bundle, inventory


def coverage(inventory, validation):
    """Conservatively disqualify all syntax mappings in blocked functions."""
    counts = dict.fromkeys(("E", "P", "A", "H", "U0"), 0)
    blocked = {c["function"] for c in validation["checks"]
               if c["stage"] in ("behavior", "commit") and c["status"] != "PASS"}
    for item in inventory:
        category = item["category"] if item["function"] not in blocked and None not in blocked else "U0"
        counts[category] += 1
    total = len(inventory)
    return {"counts": counts, "total": total, "explicit": counts["E"] / total if total else None,
            "mapped": (counts["E"] + counts["P"] + counts["A"]) / total if total else None}
