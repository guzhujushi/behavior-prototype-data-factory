"""Reference and binding helpers for a single Python function scope."""
from dataclasses import dataclass, field

from .profile import UNKNOWN, join_type


@dataclass(frozen=True)
class Value:
    type: dict = field(default_factory=lambda: UNKNOWN)
    locations: frozenset = frozenset()


def resolve_symbols(ref, symbols, bindings, report, *, read=True):
    if ref not in symbols:
        report("REF.SCOPE", "FAIL", f"out-of-scope or dangling ID: {ref}")
        return Value()
    if read and ref not in bindings:
        report("PY.BIND", "UNKNOWN", f"possibly uninitialized symbol: {ref}")
        return Value()
    return bindings.get(ref, Value())


def join(left, right, *, semantic_kernel=False):
    merged = {}
    for ref in sorted(left.keys() & right.keys()):
        a, b = left[ref], right[ref]
        locations = a.locations | b.locations
        if locations and (not a.locations or not b.locations):
            locations |= {"unknown:alternative"}
        merged[ref] = Value(join_type(a.type,b.type) if semantic_kernel else a.type if a.type == b.type else UNKNOWN, locations)
    return merged


def alias(left, right):
    if not left or not right:
        return "UNKNOWN"
    if left == right and len(left) == 1 and next(iter(left)).startswith("alloc:"):
        return "MUST_ALIAS_WITHIN_SINGLE_EXECUTION"
    if left & right or (all(x.startswith("param:") for x in left | right)):
        return "MAY_ALIAS"
    if all(x.startswith("alloc:") for x in left | right):
        return "NO_ALIAS"
    return "UNKNOWN"


def scope_inventory(source, filename="<source>"):
    """Expose compiler-classified lexical identities, without reading runtime values."""
    import symtable

    compile(source, filename, "exec", dont_inherit=True)
    root = symtable.symtable(source, filename, "exec")

    def global_writes(table):
        names = {sym.get_name() for sym in table.get_symbols()
                 if sym.is_declared_global() and sym.is_assigned()}
        for child in table.get_children():
            names.update(global_writes(child))
        return names

    writes = global_writes(root)
    module = "scope:module"
    scopes = {}

    def symbol_id(scope, name):
        return f"{scope}/sym:{name}"

    def walk(table, sid, ancestors):
        records = {}
        for symbol in sorted(table.get_symbols(), key=lambda item: item.get_name()):
            name = symbol.get_name()
            if table is root:
                role, target = "module", symbol_id(sid, name)
                if not (symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace() or name in writes):
                    target = None
            elif symbol.is_free() or symbol.is_nonlocal():
                role = "nonlocal" if symbol.is_nonlocal() else "free"
                target = None
                for parent, parent_id in reversed(ancestors):
                    if parent.get_type() == "class":
                        # __class__ cells and class scope semantics are outside this inventory.
                        if name == "__class__":
                            break
                        continue
                    if parent.get_type() == "function" and name in parent.get_identifiers():
                        if parent.lookup(name).is_local():
                            target = symbol_id(parent_id, name)
                            break
            elif symbol.is_local():
                role, target = ("parameter" if symbol.is_parameter() else "local"), symbol_id(sid, name)
            else:
                role = "global" if symbol.is_declared_global() else "global_or_builtin"
                target = None
                if name in root.get_identifiers():
                    entry = root.lookup(name)
                    if entry.is_assigned() or entry.is_imported() or entry.is_namespace() or name in writes:
                        target = symbol_id(module, name)
            records[name] = {"role": role, "target": target,
                             "identity_status": "PASS" if target else "UNKNOWN",
                             "value_status": "UNKNOWN", "reads": symbol.is_referenced(),
                             "assigns": symbol.is_assigned()}
        scopes[sid] = {"name": table.get_name(), "kind": table.get_type(), "line": table.get_lineno(),
                       "parent": ancestors[-1][1] if ancestors else None, "symbols": records}
        for index, child in enumerate(table.get_children()):
            child_id = f"{sid}/{child.get_name()}:{child.get_lineno()}:{index}"
            walk(child, child_id, [*ancestors, (table, sid)])

    walk(root, module, [])
    return scopes
