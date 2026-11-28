"""Normalize sparse BIR/BCS and keep provenance outside the semantic view."""
from copy import deepcopy
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter

from .profile import PROFILE, UNKNOWN, environment
from .shape import shape

ASSURANCES = ("pure", "thread_safe", "atomic", "idempotent", "no_alias")


@dataclass(frozen=True)
class Normalization:
    sparse: dict
    semantic: dict
    provenance: dict
    diagnostics: tuple


def layers(index, parents, report, kind):
    """Resolve named acyclic inheritance in a deterministic order."""
    graph = TopologicalSorter()
    for ref, value in sorted(index.items()):
        targets = parents(value)
        for target in sorted(set(targets) - index.keys()):
            report("REF." + kind, "FAIL", f"{ref} refers to missing {target}")
        graph.add(ref, *sorted(set(targets) & index.keys()))
    try:
        return list(graph.static_order())
    except CycleError as exc:
        report("REF.CYCLE", "FAIL", f"{kind}: {' -> '.join(exc.args[1])}")
        return []


def normalize(bundle, *, observed=None):
    """Accept sparse or canonical snapshots. Validation always starts from sparse input."""
    if isinstance(bundle, Normalization):
        if observed is not None:
            return normalize(bundle.sparse, observed=observed)
        return deepcopy(bundle)
    shape(bundle)
    sparse = deepcopy(bundle)
    bcs = sparse["bcs"]
    checks, provenance = [], {}

    def report(rule, status, message, function=None, node=None):
        checks.append((rule, status, message, function, node))

    def attrs(mapping, source, kind, fid=None):
        values = {}
        for key, value in sorted(mapping.items()):
            if key in PROFILE["intrinsic"]:
                if value != PROFILE["intrinsic"][key]:
                    report("DEFAULT.INTRINSIC", "FAIL", f"{source} conflicts with {key}", fid)
                continue
            if key in ASSURANCES:
                if kind != "explicit" or not (value == "UNKNOWN" or type(value) is bool):
                    report("DEFAULT.UNSUPPORTED", "FAIL", f"{source}: {key}", fid)
                    continue
                if value is True:
                    report("DEFAULT.ASSURANCE", "UNKNOWN", f"{key} claim needs evidence", fid)
            elif not ((key == "description" and isinstance(value, str)) or
                      (key == "evaluation" and value in ("ordered", "UNKNOWN"))):
                report("DEFAULT.UNSUPPORTED", "FAIL", f"{source}: {key}", fid)
                continue
            values[key] = (value, {"kind": kind, "source": source,
                                  "rule_id": "DEFAULT." + kind.upper(),
                                  "profile_revision": PROFILE["revision"]})
        return values

    def merge_equal(mappings, context, fid=None):
        merged = {}
        for key in sorted(set().union(*(mapping.keys() for mapping in mappings))):
            options = [mapping[key] for mapping in mappings if key in mapping]
            if any(value != options[0][0] for value, _ in options[1:]):
                report("DEFAULT.CONFLICT", "FAIL", f"{context}: conflicting values for {key}", fid)
                merged[key] = ("UNKNOWN", {"kind": "unknown", "source": context,
                                          "rule_id": "DEFAULT.CONFLICT",
                                          "profile_revision": PROFILE["revision"]})
            else:
                merged[key] = options[0]
        return merged

    classes = bcs.get("classes", {})
    traits = bcs.get("traits", {})
    definitions = classes | traits
    inherited = {}
    for ref in layers(definitions, lambda row: row.get("extends", []), report, "CLASS"):
        row = definitions[ref]
        base = merge_equal([inherited[parent] for parent in sorted(row.get("extends", []))
                            if parent in inherited], ref)
        own = attrs({k: v for k, v in row.items() if k != "extends"}, ref, "inherited")
        inherited[ref] = base | own

    modules = bcs.get("modules", {})
    module_defaults = {}
    for ref in layers(modules, lambda row: [row["parent"]] if "parent" in row else [], report, "MODULE"):
        row = modules[ref]
        module_defaults[ref] = module_defaults.get(row.get("parent"), {}) | attrs(
            row.get("defaults", {}), ref, "inherited")

    types = bcs.get("types", {})
    resolved = {}

    def type_refs(value):
        if "type_ref" in value:
            return [value["type_ref"]]
        if "named" in value:
            return type_refs(value["named"]["base"])
        for container in ("list", "optional"):
            if container in value:
                return type_refs(value[container])
        return []

    def resolve_type(value, fid=None, node=None):
        if "type_ref" in value:
            ref = value["type_ref"]
            if ref not in types:
                report("REF.TYPE", "FAIL", f"undefined type {ref}", fid, node)
            return resolved.get(ref, UNKNOWN)
        if "named" in value:
            entry = value["named"]
            return {"named": {"id": entry["id"], "base": resolve_type(entry["base"], fid, node)}}
        for container in ("list", "optional"):
            if container in value:
                return {container: resolve_type(value[container], fid, node)}
        return value

    for ref in layers(types, type_refs, report, "TYPE"):
        resolved[ref] = resolve_type(types[ref], node=ref)

    facts = {key: (value, {"kind": kind, "source": "profile", "rule_id": rule,
                           "profile_revision": PROFILE["revision"]})
             for kind, rule, mapping in (
                 ("profile_default", "DEFAULT.PROFILE", PROFILE["defaults"]),
                 ("profile_rule", "DEFAULT.INTRINSIC", PROFILE["intrinsic"]),
                 ("unknown", "DEFAULT.UNKNOWN", dict.fromkeys(ASSURANCES, "UNKNOWN")))
             for key, value in mapping.items()}
    task = attrs(bcs.get("defaults", {}), "task", "inherited")
    functions, contract_defs, resources = {}, bcs.get("contracts", {}), bcs.get("resources", {})
    named_parameters = set()
    for rid, resource in sorted(resources.items()):
        if resource["kind"] == "parameter":
            parameter = resource["parameter"]
            if parameter in named_parameters:
                report("REF.RESOURCE", "FAIL", f"{rid}: duplicate resource for parameter {parameter}", node=rid)
            named_parameters.add(parameter)
            owners = [f for f in bcs["functions"].values() if parameter in f["params"]]
            if not owners:
                report("REF.RESOURCE", "FAIL", f"{rid}: parameter does not exist", node=rid)
    for cid, contract in sorted(contract_defs.items()):
        if contract["scope"] not in bcs["functions"]:
            report("REF.CONTRACT", "FAIL", f"{cid}: scope does not exist", node=cid)

    for fid, fn in sorted(bcs["functions"].items()):
        selected = []
        for field, index in (("classes", classes), ("traits", traits)):
            for ref in sorted(fn.get(field, [])):
                if ref not in index:
                    report("DEFAULT.REF", "FAIL", f"unknown {field} reference {ref}", fid)
                elif ref in inherited:
                    selected.append(inherited[ref])
        module = fn.get("module")
        if module is not None and module not in modules:
            report("REF.MODULE", "FAIL", f"unknown module {module}", fid)
        props = (facts | task | module_defaults.get(module, {}) | merge_equal(selected, fid, fid)
                 | attrs(fn.get("properties", {}), "local", "explicit", fid))
        if props["evaluation"][0] == "UNKNOWN":
            report("DEFAULT.UNKNOWN_ORDER", "UNKNOWN", "effective evaluation order unresolved", fid)
        props["kind"] = (fn["kind"], {"kind": "explicit", "source": "bcs", "rule_id": "PY.KIND",
                                       "profile_revision": PROFILE["revision"]})
        contracts = [dict(c, deferred=c.get("deferred", False)) for c in fn.get("contracts", [])]
        for cid in sorted(fn.get("contract_refs", [])):
            if cid not in contract_defs or contract_defs[cid]["scope"] != fid:
                report("REF.CONTRACT", "FAIL", f"undefined or out-of-scope contract {cid}", fid)
            else:
                entry = {k: v for k, v in contract_defs[cid].items() if k != "scope"}
                contracts.append(dict(entry, id=cid, deferred=entry.get("deferred", False)))
        for cid, contract in sorted(contract_defs.items()):
            if contract["scope"] == fid and cid not in fn.get("contract_refs", []):
                report("REF.CONTRACT", "FAIL", f"required scoped contract {cid} is not referenced", fid)
        for ref in sorted(fn.get("writes", [])):
            resource = resources.get(ref)
            if resource is None or (resource["kind"] == "parameter" and resource["parameter"] not in fn["params"]):
                report("REF.RESOURCE", "FAIL", f"undefined or out-of-scope resource {ref}", fid)
        symbols = {sid: dict(s, type=resolve_type(s["type"], fid, sid))
                   for sid, s in sorted(fn["symbols"].items())}
        functions[fid] = dict(name=fn["name"], kind=fn["kind"], params=fn["params"], symbols=symbols,
                              returns=resolve_type(fn["returns"], fid), contracts=sorted(contracts, key=lambda c: c["id"]),
                              writes=sorted(fn.get("writes", [])), effects=sorted(fn.get("effects", [])),
                              properties={key: value for key, (value, _) in sorted(props.items())})
        provenance[fid] = {key: trace for key, (_, trace) in sorted(props.items())}
        provenance[fid]["type_paths"] = {
            "return": {"kind": "derived" if type_refs(fn["returns"]) else "explicit",
                       "references": type_refs(fn["returns"])},
            **{sid: {"kind": "derived" if type_refs(s["type"]) else "explicit",
                     "references": type_refs(s["type"])} for sid, s in sorted(fn["symbols"].items())},
        }
    env = environment() if observed is None else deepcopy(observed)
    provenance = {"functions": provenance,
                  "environment": {"kind": "observed", "source": "interpreter", "rule_id": "PY.ENV",
                                  "profile_revision": PROFILE["revision"]}}
    view = dict(profile=bundle["profile"], functions=functions, bir=sparse["bir"],
                resources=resources, environment=env)
    # The effective view must be editable by a caller without altering the sparse archive.
    return Normalization(sparse, deepcopy(view), provenance, tuple(checks))
