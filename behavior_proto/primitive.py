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


def link_primitives(ref, args, env=None, dependencies=(), *, catalog=None, providers=None):
    env = environment() if env is None else env
    catalog = CATALOG if catalog is None else catalog
    providers = PROVIDERS if providers is None else providers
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
