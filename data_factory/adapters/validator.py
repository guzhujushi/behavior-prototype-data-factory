"""Thin integration with the unmodified v0.2 reference kernel."""
import copy
import time

from behavior_proto import normalize, scope_inventory, translate_source, validate
from behavior_proto.inventory import coverage

from ..common.schema import digest


class ValidatorAdapter:
    def __init__(self, store, *, exact_fixture_domain=False, allowed_writes=(), semantic_kernel=False, input_domain=None, domain_approvals=(), source_context=None, definition_environment=None, environment_approvals=(), stateful_dossiers=None, installation_registry=None, installation_calls=None, protocol_context=None, oracle_receipt=None, oracle_approvals=(), oracle_scope=None):
        self.store = store
        self.exact_fixture_domain = exact_fixture_domain
        self.allowed_writes = tuple(allowed_writes)
        self.semantic_kernel = semantic_kernel
        self.source_context = source_context
        self.definition_environment=copy.deepcopy(definition_environment)
        self.environment_approvals=tuple(environment_approvals)
        self.input_domain = copy.deepcopy(input_domain)
        self.domain_approvals = tuple(domain_approvals)
        self.stateful_dossiers = stateful_dossiers
        self.installation_registry = installation_registry
        self.installation_calls = installation_calls
        self.protocol_context = protocol_context
        self.oracle_receipt = copy.deepcopy(oracle_receipt)
        self.oracle_approvals = oracle_approvals
        self.oracle_scope = copy.deepcopy(oracle_scope)

    def check(self, bundle):
        start = time.perf_counter()
        report = validate(bundle, assume_annotations=self.exact_fixture_domain, allowed_writes=self.allowed_writes,
                          semantic_kernel=self.semantic_kernel, input_domain=self.input_domain,
                          domain_approvals=self.domain_approvals, source_context=self.source_context, definition_environment=self.definition_environment, environment_approvals=self.environment_approvals,
                          stateful_dossiers=self.stateful_dossiers, installation_registry=self.installation_registry,
                          installation_calls=self.installation_calls, protocol_context=self.protocol_context,
                          oracle_receipt=self.oracle_receipt, oracle_approvals=self.oracle_approvals, oracle_scope=self.oracle_scope)
        return {"report_ref": self.store.artifact(report), "gates": report["gates"],
                "versions": report["versions"], "diagnostics": copy.deepcopy(report["diagnostics"]),
                "seconds": time.perf_counter() - start, "domain": report['input_domain'] if self.input_domain is not None else
                "trusted-fixture" if self.exact_fixture_domain else "UNKNOWN"}

    def apply_patch(self, base, proposal, authorized_ids):
        from ..common.schema import validate as validate_envelope
        validate_envelope("reverse_patch", proposal)
        if digest(base) != proposal["base_revision"]:
            raise ValueError("stale patch")
        targets = set(proposal["target_ids"])
        if not targets or not targets <= set(authorized_ids):
            raise ValueError("unauthorized target IDs")
        if set(proposal["bir_patch"]) != targets or set(proposal["bcs_patch"]) != targets:
            raise ValueError("patch must update exactly the authorized function targets")
        spans = base.get("source_map", {})
        for fid in sorted(targets):
            span = spans.get(fid)
            mapping = next((item for item in proposal["source_mapping"]
                            if span and item["path"] == span["file"] and item["line"] == span["line"]
                            and item["end_line"] == span["end_line"]), None)
            if mapping is None:
                raise ValueError("patch requires original target source span and hash")
            source_artifact = self.store.read(mapping["sha256"])
            if "translator_revision" in source_artifact:
                from ..reverse_translate import semantic_revision
                from behavior_proto.reverse_ast import translate_reverse
                if source_artifact["translator_revision"] != semantic_revision():
                    raise ValueError("source translator revision is stale")
                original, _ = translate_reverse(source_artifact["source"], mapping["path"],
                                                parameter_types=source_artifact.get('parameter_types'),
                                                definition_environment=source_artifact.get('definition_environment'),environment_approvals=self.environment_approvals, semantic_kernel=source_artifact.get('semantic_kernel', False))
            else:
                # Unversioned historical fixtures retain their original compiler.
                original, _ = translate_source(source_artifact["source"], mapping["path"])
            if 'translator_revision' in source_artifact:
                for field in ('signature','closure'):
                    if original['bcs']['functions'][fid].get(field)!=base['bcs']['functions'][fid].get(field):
                        raise ValueError('source artifact does not match frozen baseline '+field)
            if (original["bir"].get(fid) != base["bir"].get(fid)
                    or original["source_map"].get(fid) != span):
                raise ValueError("source artifact does not match frozen baseline")
        candidate = copy.deepcopy(base)
        for fid in sorted(targets):
            old = base["bcs"]["functions"].get(fid)
            new = proposal["bcs_patch"][fid]
            if old is None:
                raise ValueError("new function requires separately reviewed interface")
            # Existing interface, contracts, effects and resource obligations are immutable here.
            for field in ("name", "kind", "params", "symbols", "returns", "contracts", "contract_refs", "effects", "writes", "signature", "closure"):
                if new.get(field) != old.get(field):
                    raise ValueError(f"protected interface or obligation changed: {field}")
            candidate["bcs"]["functions"][fid] = copy.deepcopy(new)
            candidate["bir"][fid] = copy.deepcopy(proposal["bir_patch"][fid])
        result = self.check(candidate)
        envelope = {"proposal": proposal, "candidate_ref": self.store.artifact(candidate),
                    "validation": result,
                    "state": "local_validated" if result["gates"]["enter_behavior"] == "PASS" else "staging"}
        identity = digest([proposal, self.exact_fixture_domain, self.allowed_writes, result['versions']])
        previous = self.store.get('reverse', identity)
        if previous is not None:
            if previous['candidate_ref'] != envelope['candidate_ref'] or previous['proposal'] != proposal:
                raise ValueError('reverse validation identity differs from immutable evidence')
            return candidate, previous['validation']
        self.store.append("reverse", identity, envelope)
        return candidate, result


def inventory(source):
    import ast
    tree = ast.parse(source)
    entries = []

    def visit(node, path):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = ".".join([*path, child.name])
                entries.append({"name": name, "line": child.lineno, "end_line": child.end_lineno,
                                "column": child.col_offset, "end_column": child.end_col_offset,
                                "decorators": [ast.unparse(d) for d in child.decorator_list],
                                "signature": ast.unparse(child.args) if hasattr(child, "args") else None,
                                "boundary": "top-level-function" if not path and not isinstance(child, ast.ClassDef)
                                else "L0-only", "selected": False, "selection_status": "not_selected"})
                visit(child, [*path, child.name])
            else:
                visit(child, path)
    visit(tree, [])
    return {"units": entries, "scopes": scope_inventory(source)}
