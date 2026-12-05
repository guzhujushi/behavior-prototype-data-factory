"""Deterministic dependency slicing and guarded reverse translation."""
import ast
import builtins
import hashlib
import symtable
from copy import deepcopy

from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.inventory import coverage
from behavior_proto.profile import identifier

from .adapters.validator import ValidatorAdapter, inventory
from .common.schema import digest

FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


def _span(node, filename, *, decorators=False):
    start = node
    if decorators and getattr(node, "decorator_list", None):
        start = min(node.decorator_list, key=lambda item: (item.lineno, item.col_offset))
    return {"file": filename, "line": start.lineno, "column": start.col_offset,
            "end_line": node.end_lineno, "end_column": node.end_col_offset}


def _translation_status(node, *, boundary):
    if boundary != "top-level-function":
        return {"status": "unsupported", "reason": "current translator only lowers top-level functions"}
    if not identifier(node.name):
        return {"status": "unsupported", "reason": "function name is not a supported identifier"}
    if node.decorator_list or getattr(node, "type_params", []):
        return {"status": "unsupported",
                "reason": "decorators or type params are not supported"}
    return {"status": "supported", "reason": None}


def _scope_units(tree, filename):
    units = []

    def visit(parent, path):
        for child in ast.iter_child_nodes(parent):
            if isinstance(child, FUNCTION_NODES):
                boundary = "top-level-function" if not path else "L0-only"
                kind = "function" if not path else "nested-function"
                name = ".".join([*path, child.name])
                units.append({"name": name, "qualified_name": name, "kind": kind,
                              "boundary": boundary, "signature": ast.unparse(child.args),
                              "decorators": [ast.unparse(item) for item in child.decorator_list],
                              "range": _span(child, filename, decorators=True),
                              "translation": _translation_status(child, boundary=boundary)})
                visit(child, [*path, child.name])
            elif isinstance(child, ast.ClassDef):
                name = ".".join([*path, child.name])
                units.append({"name": name, "qualified_name": name, "kind": "class",
                              "boundary": "top-level-class" if not path else "L0-only",
                              "signature": None,
                              "decorators": [ast.unparse(item) for item in child.decorator_list],
                              "range": _span(child, filename, decorators=True),
                              "translation": {"status": "unsupported",
                                              "reason": "current translator only lowers top-level functions"}})
                visit(child, [*path, child.name])
            else:
                visit(child, path)

    visit(tree, [])
    return units


def _table_index(source, filename):
    root = symtable.symtable(source, filename, "exec")
    index = {}

    def walk(table):
        for child in table.get_children():
            index[(child.get_name(), child.get_lineno())] = child
            walk(child)

    walk(root)
    return index


def _symbol_summary(table):
    result = {"parameters": [], "locals": [], "free": [], "globals": [], "imports": [], "other": []}
    for symbol in sorted(table.get_symbols(), key=lambda item: item.get_name()):
        if symbol.is_parameter():
            role = "parameters"
        elif symbol.is_free():
            role = "free"
        elif symbol.is_imported():
            role = "imports"
        elif symbol.is_global():
            role = "globals"
        elif symbol.is_local():
            role = "locals"
        else:
            role = "other"
        result[role].append({"name": symbol.get_name(), "referenced": symbol.is_referenced(),
                             "assigned": symbol.is_assigned(),
                             "declared_global": symbol.is_declared_global()})
    return result


def _target_names(target):
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        return [name for item in target.elts for name in _target_names(item)]
    return []


def _passive_value(value):
    return not any(isinstance(item, (ast.Call, ast.Await, ast.Yield, ast.YieldFrom))
                   for item in ast.walk(value))


def _module_bindings(tree, filename):
    bindings = {}
    futures = []
    unsafe = []

    def add(name, kind, node, **extra):
        bindings[name] = dict(extra, name=name, kind=kind, range=_span(node, filename))

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "*":
                    unsafe.append(f"line {node.lineno}: star import cannot be dependency sliced")
                    continue
                name = alias.asname or alias.name.split(".")[0]
                add(name, "import", node, module=alias.name)
        elif isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                unsafe.append(f"line {node.lineno}: star import cannot be dependency sliced")
                continue
            for alias in node.names:
                add(alias.asname or alias.name, "import", node, module=node.module,
                    imported=alias.name, level=node.level)
            if node.module == "__future__":
                futures.append(node)
        elif isinstance(node, FUNCTION_NODES):
            add(node.name, "function", node, target=f"fn:{node.name}")
        elif isinstance(node, ast.ClassDef):
            add(node.name, "class", node, target=f"class:{node.name}")
        elif isinstance(node, ast.Assign):
            if not _passive_value(node.value):
                unsafe.append(f"line {node.lineno}: assignment value executes code at module scope")
            for target in node.targets:
                for name in _target_names(target):
                    add(name, "assignment", node)
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None and not _passive_value(node.value):
                unsafe.append(f"line {node.lineno}: assignment value executes code at module scope")
            for name in _target_names(node.target):
                add(name, "assignment", node)
        elif isinstance(node, getattr(ast, "TypeAlias", ())):
            add(node.name.id, "assignment", node, assignment="type_alias")
        elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
              and isinstance(node.value.value, str)):
            continue
        else:
            unsafe.append(f"line {node.lineno}: {type(node).__name__} is not a passive module declaration")
    return bindings, futures, unsafe


def _reference_ranges(node, names, filename):
    ranges = []
    for item in ast.walk(node):
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load) and item.id in names:
            ranges.append(_span(item, filename))
    unique = {(item["line"], item["column"], item["end_line"], item["end_column"]): item
              for item in ranges}
    return [unique[key] for key in sorted(unique)]


def _dependency_records(function_node, table, bindings, filename):
    symbols = _symbol_summary(table)
    records = []
    for role in ("free", "globals", "imports"):
        for item in symbols[role]:
            name = item["name"]
            references = _reference_ranges(function_node, {name}, filename)
            binding = bindings.get(name)
            if binding is not None:
                record = {"name": name, "kind": binding["kind"], "target": binding.get("target"),
                          "definition_range": binding["range"], "reference_ranges": references}
                for key in ("module", "imported", "level", "assignment"):
                    if key in binding:
                        record[key] = binding[key]
            elif hasattr(builtins, name) or name in {"__name__", "__file__", "__package__"}:
                record = {"name": name, "kind": "builtin", "target": None,
                          "definition_range": None, "reference_ranges": references}
            else:
                record = {"name": name, "kind": "unknown-global", "target": None,
                          "definition_range": None, "reference_ranges": references}
            records.append(record)
    # Defaults execute in the enclosing module scope and do not appear in the
    # function symtable. Include them explicitly in the dependency-safe slice.
    defaults = list(function_node.args.defaults) + [value for value in function_node.args.kw_defaults if value is not None]
    default_names = {item.id for value in defaults for item in ast.walk(value)
                     if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)}
    present = {item["name"] for item in records}
    for name in sorted(default_names - present):
        binding = bindings.get(name)
        record = {"name": name, "kind": "builtin" if hasattr(builtins, name) else "unknown-global",
                  "target": None, "definition_range": None,
                  "reference_ranges": _reference_ranges(function_node, {name}, filename),
                  "evaluation_scope": "definition-time module"}
        if binding is not None:
            record.update(kind=binding["kind"], target=binding.get("target"), definition_range=binding["range"])
            for key in ("module", "imported", "level", "assignment"):
                if key in binding:
                    record[key] = binding[key]
        records.append(record)
    return symbols, records


def _source_range(source_lines, span):
    return "".join(source_lines[span["line"] - 1:span["end_line"]])


def _slice_record(targets, units, dependencies, futures, source_lines, filename):
    ranges = [units[name]["range"] for name in targets]
    for record in dependencies:
        definition = record.get("definition_range")
        if definition and record["kind"] in {"import", "assignment", "class"}:
            ranges.append(definition)
    ranges.extend(_span(node, filename) for node in futures)
    unique = {(item["line"], item["column"], item["end_line"], item["end_column"]): item
              for item in ranges}
    ordered = [unique[key] for key in sorted(unique)]
    source_text = "\n\n".join(_source_range(source_lines, item).rstrip("\n") for item in ordered)
    return {"slice_id": "slice:" + digest([sorted(targets), ordered])[:16],
            "targets": [f"fn:{name}" for name in targets],
            "ranges": ordered,
            "symbols": {f"fn:{name}": units[name]["symbols"] for name in targets},
            "dependency_symbols": sorted({item["name"] for item in dependencies}),
            "dependencies": dependencies,
            "source_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest()}


def analyze_slices(source, filename="selected-source.py"):
    tree = ast.parse(source, filename, feature_version=(3, 12))
    compile(tree, filename, "exec", dont_inherit=True)
    units_list = _scope_units(tree, filename)
    units = {item["name"]: item for item in units_list if item["kind"] == "function"}
    bindings, futures, unsafe = _module_bindings(tree, filename)
    tables = _table_index(source, filename)
    source_lines = source.splitlines(keepends=True)

    unsupported = [{"name": item["name"], "kind": item["kind"], "boundary": item["boundary"],
                    "reason": item["translation"]["reason"], "range": item["range"]}
                   for item in units_list if item["translation"]["status"] != "supported"]
    if unsafe:
        reason = "module cannot be dependency sliced safely: " + "; ".join(unsafe)
        return {"status": "fallback-full", "filename": filename, "slices": [], "units": units_list,
                "unsupported": unsupported, "fallback": {"used": True, "reason": reason}}

    graph = {name: set() for name in units}
    dependency_map = {}
    for node in (item for item in tree.body if isinstance(item, FUNCTION_NODES)):
        table = tables.get((node.name, node.lineno))
        if table is None:
            unsupported.append({"name": node.name, "kind": "function", "boundary": "top-level-function",
                                "reason": "symtable scope was not found", "range": _span(node, filename)})
            dependency_map[node.name] = []
            units[node.name]["symbols"] = {"parameters": [], "locals": [], "free": [], "globals": [],
                                           "imports": [], "other": []}
            continue
        symbols, dependencies = _dependency_records(node, table, bindings, filename)
        units[node.name]["symbols"] = symbols
        dependency_map[node.name] = dependencies
        for dependency in dependencies:
            if dependency["kind"] == "function" and dependency["name"] in graph:
                graph[node.name].add(dependency["name"])
                graph[dependency["name"]].add(node.name)

    components = []
    seen = set()
    for name in sorted(graph):
        if name in seen:
            continue
        pending = [name]
        component = set()
        while pending:
            current = pending.pop()
            if current in component:
                continue
            component.add(current)
            pending.extend(sorted(graph[current] - component))
        seen.update(component)
        components.append(sorted(component))

    slices = []
    for component in components:
        blocked = [name for name in component if units[name]["translation"]["status"] != "supported"]
        class_dependencies = sorted({item["name"] for name in component for item in dependency_map[name]
                                     if item["kind"] == "class"})
        if blocked:
            unsupported.append({"name": ",".join(component), "kind": "dependency-component",
                                "boundary": "L0-only", "reason": "component contains unsupported functions: "
                                + ", ".join(blocked), "range": units[blocked[0]]["range"]})
            continue
        if class_dependencies:
            unsupported.append({"name": ",".join(component), "kind": "dependency-component",
                                "boundary": "L0-only", "reason": "class dependencies require L0 handling: "
                                + ", ".join(class_dependencies), "range": units[component[0]]["range"]})
            continue
        dependencies = []
        seen_dependencies = set()
        for name in component:
            for item in dependency_map[name]:
                key = (item["kind"], item["name"], item["target"], item.get("module"))
                if key not in seen_dependencies:
                    seen_dependencies.add(key)
                    dependencies.append(item)
        dependencies.sort(key=lambda item: (item["kind"], item["name"], item["target"] or ""))
        slices.append(_slice_record(component, units, dependencies, futures, source_lines, filename))

    if not slices:
        reason = "no top-level function has a supported dependency-safe slice"
        return {"status": "fallback-full", "filename": filename, "slices": [], "units": units_list,
                "unsupported": unsupported, "fallback": {"used": True, "reason": reason}}
    return {"status": "sliced", "filename": filename, "slices": slices, "units": units_list,
            "unsupported": unsupported, "fallback": {"used": False, "reason": None}}


def _restrict_bundle(bundle, target_ids):
    targets = set(target_ids)

    def belongs(key):
        return any(key == target or key.startswith(target + "/") for target in targets)

    return {"version": bundle["version"], "profile": bundle["profile"],
            "bcs": {"functions": {key: deepcopy(value) for key, value in bundle["bcs"]["functions"].items()
                                  if key in targets}},
            "bir": {key: deepcopy(value) for key, value in bundle["bir"].items() if key in targets},
            "source_map": {key: deepcopy(value) for key, value in bundle["source_map"].items() if belongs(key)}}


def reverse(source, store, *, context="full", trusted_fixture=False, input_domain=None, domain_approvals=(), definition_environment=None, environment_approvals=(), stateful_dossiers=None):
    if context not in {"full", "slice"}:
        raise ValueError("context must be full or slice")
    definition_environment=deepcopy(definition_environment)
    environment_approvals=tuple(environment_approvals)
    filename = "selected-source.py"
    from behavior_proto.input_domain import authorize
    input_domain = deepcopy(input_domain)
    domain_approvals = tuple(domain_approvals)
    domain_status, parameter_types, domain_evidence = authorize(input_domain, domain_approvals, source=source)
    full_bundle, full_units, translation = elaborate_reverse(source, filename,parameter_types=parameter_types, semantic_kernel=True, definition_environment=definition_environment, environment_approvals=environment_approvals)
    plan = analyze_slices(source, filename)
    target_ids = sorted({target for item in plan["slices"] for target in item["targets"]})
    # Lexical definitions belong to the selected outer function, never independent
    # hoisted module definitions. Keep their BCS/BIR contexts in every slice.
    selected=set(target_ids)
    changed=True
    while changed:
        before=len(selected)
        selected.update(fid for fid,fn in full_bundle['bcs']['functions'].items()
                        if fn.get('closure',{}).get('parent') in selected)
        changed=len(selected)!=before
    target_ids=sorted(selected)
    sliced = context == "slice" and plan["status"] == "sliced" and bool(target_ids)
    bundle = _restrict_bundle(full_bundle, target_ids) if sliced else full_bundle
    selected_units = ([item for item in full_units if item["function"] in set(target_ids)]
                      if sliced else full_units)

    if sliced:
        translation = deepcopy(translation)
        for section in ("returns", "signatures"):
            translation[section] = {fid: entry for fid, entry in translation[section].items() if fid in target_ids}
        translation["calls"] = [row for row in translation["calls"] if row["owner_function"] in target_ids]
        for section in ("unknowns", "elaboration_trace", "membership_proofs"):
            translation[section] = [row for row in translation[section] if row["function"] in target_ids]

    adapter = ValidatorAdapter(store, exact_fixture_domain=trusted_fixture, semantic_kernel=True,
                               input_domain=input_domain,domain_approvals=domain_approvals, source_context=source, definition_environment=definition_environment, environment_approvals=environment_approvals,
                               stateful_dossiers=stateful_dossiers)
    result = adapter.check(bundle)
    result["scope"] = "exact delivered canonical bundle"
    result["input_ref"] = store.artifact(bundle)
    frozen = inventory(source)
    selected_names = {target[3:] for target in target_ids} if sliced else None
    for unit in frozen["units"]:
        unit["selected"] = unit["boundary"] == "top-level-function" and (
            selected_names is None or unit["name"] in selected_names)
        unit["selection_status"] = "selected" if unit["selected"] else "not_selected"
    report = store.read(result["report_ref"])
    if context == "slice" and sliced:
        context_note = (f"dependency-safe slices selected: {len(plan['slices'])} component(s), "
                        f"{len(target_ids)} target(s)")
    elif context == "slice":
        context_note = f"dependency-safe slice unavailable: {plan['fallback']['reason']}; full task bundle used"
    else:
        context_note = None
    return {"mode": "synthetic-fixture" if trusted_fixture else "static",
            "bundle_ref": store.artifact(bundle), "validation": result, "inventory": frozen,
            "translation": translation, "analysis_ref": store.artifact(translation),
            "source_ref": store.artifact({"source": source, "filename": filename,
                                           "translator_revision": semantic_revision(), 'parameter_types':parameter_types, 'definition_environment':definition_environment, 'semantic_kernel': True}),
            'input_domain':dict(domain_evidence, preparation_status=domain_status),
            "coverage": coverage(selected_units, report),
            "syntax_coverage": dict(coverage(selected_units, {"checks": []}),
                                    scope="AST mapping only; not validated semantic coverage"),
            "context": context if sliced else "full", "requested_context": context,
            "context_note": context_note, "slicing": plan, "target_ids": target_ids,
            "semantic": "NOT_RUN", "revision": digest(bundle)}


def semantic_revision():
    """Invalidate static CLI replay when its actual semantic dependencies change."""
    from pathlib import Path
    from behavior_proto import reverse_ast, reverse_profile, elaborate, resolve, profile, shape, validator
    from behavior_proto import inventory as source_inventory
    from behavior_proto import primitive, providers, primitive_semantics, input_domain, kernel_control, binding_state, definition_environment, identity_membership
    modules = [reverse_ast, reverse_profile, elaborate, resolve, profile, shape,
               validator, source_inventory, primitive, providers, primitive_semantics, input_domain, kernel_control, binding_state, definition_environment, identity_membership]
    files = [Path(__file__), Path(__file__).parent / "adapters" / "validator.py",
             *[Path(module.__file__) for module in modules]]
    files += [profile.DATA / name for name in ('python-3.12.json', 'primitives.json', 'providers.json', 'semantic-lowering-pins.json')]
    return digest({'files': {'/'.join(path.parts[-2:]): hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
                   'environment': profile.environment()})


def main():
    from .cli import run
    run("reverse")


if __name__ == "__main__":
    main()
