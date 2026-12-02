"""Closed wire grammar. Cross-reference and semantic checks live elsewhere."""
from .identity_membership import IDENTITY_OPS
from .profile import OPS, SPECIAL_ARITIES, identifier, valid_type

VERSION = "prototype-0.2"
LEGACY_VERSION = "prototype-0.1"


class ShapeError(ValueError):
    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details


def located(function):
    def check(value, *args, **kwargs):
        try:
            return function(value, *args, **kwargs)
        except ShapeError as error:
            error.details.setdefault('actual', value)
            raise
    return check


class IdentityError(ShapeError):
    """Identity ambiguity found while walking the wire structure."""


@located
def record(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(required) | set(optional):
        raise ShapeError(f"expected keys {required!r}, optional {optional!r}", expected=dict(required=list(required), optional=list(optional)))
    return value


def sequence(value):
    if not isinstance(value, list):
        raise ShapeError("expected list")
    return value


def string(value):
    if not isinstance(value, str) or not value:
        raise ShapeError("expected nonempty string")


@located
def expression(value):
    if not isinstance(value, dict):
        raise ShapeError("expected structured expression")
    if value.keys() == {"const"} and type(value["const"]) in (int, bool, str, type(None)):
        return
    if value.keys() in ({"ref"}, {"unsupported"}):
        string(next(iter(value.values())))
        return
    if value.get('expr')=='invoke':
        record(value,('expr','callee','args','keywords'))
        expression(value['callee'])
        for arg in sequence(value['args']): expression(arg)
        names=set()
        for item in sequence(value['keywords']):
            record(item,('name','value'))
            if not identifier(item['name']) or item['name'] in names: raise ShapeError('invalid/duplicate call keyword')
            names.add(item['name']);expression(item['value'])
        return
    record(value, ("expr", "args"), ("primitive",))
    string(value["expr"])
    args = sequence(value["args"])
    op = value["expr"]
    if op in IDENTITY_OPS and len(args) != 2:
        raise ShapeError('identity requires exactly two operands')
    if op in OPS and len(args) != OPS[op][1]:
        raise ShapeError(f"invalid arity for {op}", operator=op, expected=OPS[op][1], actual=len(args))
    if op in SPECIAL_ARITIES and SPECIAL_ARITIES[op] is not None and len(args) != SPECIAL_ARITIES[op]:
        raise ShapeError('invalid arity for '+op)
    if op == "call":
        string(value.get("primitive"))
    elif "primitive" in value:
        raise ShapeError("unexpected primitive field")
    for arg in args:
        expression(arg)


STATEMENTS = {
    "assign": ("target", "value"), "return": ("value",),
    "branch": ("cond", "then", "else"), "foreach": ("target", "iter", "body"),
    "append": ("target", "value"), "unsupported": ("reason",),
    'while':('cond','body','else'), 'break':(), 'continue':(),
    'raise':('exception','args'), 'try_catch':('body','handlers','else','finally'),
}


# Experimental composition stays outside the default teacher capability table.
BINDING_STATEMENTS={'define_function':('target','function')}


@located
def statements(body, used):
    for row in sequence(body):
        try:
            statement(row, used)
        except ShapeError as error:
            error.details.setdefault('node', row.get('id') if isinstance(row, dict) else None)
            error.details.setdefault('operator', row.get('op') if isinstance(row, dict) else None)
            raise


def statement(row, used):
    record(row, ("id", "op"), ("target", "value", "cond", "then", "else", "iter", "body", "reason", "exception", "args", "handlers", "finally", "cause", "function"))
    string(row["id"])
    string(row["op"])
    unique(row["id"], used)
    if row["op"] not in STATEMENTS | BINDING_STATEMENTS:
        raise ShapeError(f"unknown statement {row['op']}")
    record(row, ("id", "op", *(STATEMENTS | BINDING_STATEMENTS)[row["op"]]),("cause",) if row["op"] == "raise" else ())
    if row['op']=='define_function': string(row['function'])
    if row['op'] == 'raise':
        from .kernel_control import EXCEPTIONS
        if row['exception'] is not None and row['exception'] not in EXCEPTIONS:
            raise ShapeError('unsupported exception constructor')
        for arg in sequence(row['args']):expression(arg)
        if row['exception'] is None and (row['args'] or 'cause' in row):raise ShapeError('bare re-raise has no arguments/cause')
        if 'cause' in row:expression(row['cause'])
    if row['op'] == 'try_catch':
        from .kernel_control import EXCEPTIONS
        if not row['handlers'] and row['else']:
            raise ShapeError('try requires handlers or finally; else requires handlers')
        if any(h.get('exception') is None for h in sequence(row['handlers'])[:-1]):
            raise ShapeError('bare exception handler must be last')
        for handler in sequence(row['handlers']):
            record(handler,('exception','body'),('target',))
            if 'target' in handler:string(handler['target'])
            if handler['exception'] is not None and handler['exception'] not in EXCEPTIONS:
                raise ShapeError('unsupported exception handler')
            statements(handler['body'],used)
    for key in sorted(row.keys() & {"target", "reason"}):
        string(row[key])
    for key in sorted(row.keys() & {"value", "cond", "iter"}):
        try:
            expression(row[key])
        except ShapeError as error:
            error.details.setdefault('field', key)
            raise
    for key in sorted(row.keys() & {"then", "else", "body", "finally"}):
        statements(row[key], used)


def unique(key, used):
    if key in used:
        raise IdentityError(f"duplicate identity: {key}")
    used.add(key)


def shape(bundle):
    record(bundle, ("version", "profile", "bcs", "bir"), ("source_map",))
    if bundle["version"] not in (VERSION, LEGACY_VERSION) or bundle["profile"] != "python-3.12":
        raise ShapeError("unsupported bundle version/profile")
    bcs = record(bundle["bcs"], ("functions",),
                 ("defaults", "classes", "traits", "modules", "types", "contracts", "resources"))
    used = set()
    for key in ("classes", "traits", "modules", "types", "contracts", "resources", "defaults"):
        if not isinstance(bcs.get(key, {}), dict):
            raise ShapeError(f"expected object: {key}")
    for section in ("classes", "traits", "modules", "types", "contracts", "resources"):
        for ref in bcs.get(section, {}):
            string(ref)
            unique(ref, used)
    for section in ("classes", "traits"):
        for entry in bcs.get(section, {}).values():
            record(entry, (), ("evaluation", "description", "scope_model", "short_circuit",
                               "pure", "thread_safe", "atomic", "idempotent", "no_alias", "extends"))
            refs(entry.get("extends", []))
    for entry in bcs.get("modules", {}).values():
        record(entry, (), ("defaults", "parent"))
        record(entry.get("defaults", {}), (), ("evaluation", "description", "scope_model",
               "short_circuit", "pure", "thread_safe", "atomic", "idempotent", "no_alias"))
        if "parent" in entry:
            string(entry["parent"])
    for wanted in bcs.get("types", {}).values():
        if not valid_type(wanted, references=True):
            raise ShapeError("invalid registered type")
    for entry in bcs.get("contracts", {}).values():
        contract_shape(entry)
        string(entry.get("scope"))
    for entry in bcs.get("resources", {}).values():
        record(entry, ("kind",), ("parameter",))
        if entry["kind"] == "parameter":
            string(entry.get("parameter"))
        elif entry["kind"] not in ("file", "network", "database") or "parameter" in entry:
            raise ShapeError("invalid resource kind/ref")
    functions = bcs["functions"]
    if not isinstance(functions, dict) or not functions:
        raise ShapeError("expected nonempty function index")
    if not isinstance(bundle["bir"], dict) or bundle["bir"].keys() != functions.keys():
        raise ShapeError("BIR/BCS function IDs must match")
    names = set()
    for fid, f in functions.items():
        string(fid)
        unique(fid, used)
        record(f, ("name", "kind", "params", "symbols", "returns"),
               ("properties", "classes", "traits", "module", "contracts", "contract_refs", "effects", "writes", "signature", "closure"))
        if not identifier(f["name"]):
            raise ShapeError("invalid function name")
        unique((f.get("closure",{}).get("parent"),f["name"],fid if "closure" in f else None), names)
        if f["kind"] not in ("sync", "async", "generator", "async_generator"):
            raise ShapeError("invalid function kind")
        if not valid_type(f["returns"], references=True):
            raise ShapeError("invalid return type")
        for field in ("symbols", "properties"):
            if not isinstance(f.get(field, {}), dict):
                raise ShapeError(f"invalid {field}")
        local_names = set()
        for sid, symbol in f["symbols"].items():
            string(sid)
            unique(sid, used)
            record(symbol, ("name", "type"))
            if not identifier(symbol["name"]) or not valid_type(symbol["type"], references=True):
                raise ShapeError("invalid symbol")
            unique(symbol["name"], local_names)
        params = sequence(f["params"])
        for param in params:
            string(param)
        if len(set(params)) != len(params) or not set(params) <= f["symbols"].keys():
            raise IdentityError("duplicate or undefined parameter IDs")
        if 'signature' in f:
            from .binding_state import signature_shape
            signature_shape(f['signature'],f['symbols'],params)
            for oid in f['signature']['objects']: unique(oid,used)
        if 'closure' in f:
            from .binding_state import closure_shape
            closure_shape(f['closure'],f['symbols'])
            if set(params) & {r['local'] for r in f['closure']['captures']}: raise ShapeError('free symbol cannot be parameter')
        for key in ("classes", "traits", "contract_refs", "effects", "writes"):
            refs(f.get(key, []))
        if "module" in f:
            string(f["module"])
        for contract in sequence(f.get("contracts", [])):
            contract_shape(contract, inline=True)
            unique(contract["id"], used)
        statements(bundle["bir"][fid], used)
    for fid,f in functions.items():
        if 'closure' in f:
            parent=f['closure']['parent']
            if parent not in functions or parent==fid: raise ShapeError('invalid closure parent')
            if any(r['outer'] not in functions[parent]['symbols'] for r in f['closure']['captures']): raise ShapeError('undefined outer capture')
            if 'signature' not in f or f['signature']['definition']['scope']!=parent: raise ShapeError('closure signature scope mismatch')
            if any(f['symbols'][r['local']]['name']!=functions[parent]['symbols'][r['outer']]['name'] for r in f['closure']['captures']): raise ShapeError('capture name does not match lexical binding')
            seen={fid};cursor=parent
            while cursor in functions and 'closure' in functions[cursor]:
                if cursor in seen: raise ShapeError('closure parent cycle')
                seen.add(cursor);cursor=functions[cursor]['closure']['parent']
        def definitions(rows):
            for row in rows:
                if row['op']=='define_function':
                    child=functions.get(row['function'])
                    if child is None or child.get('closure',{}).get('parent')!=fid: raise ShapeError('definition outside lexical parent')
                    if row['target'] not in f['symbols'] or f['symbols'][row['target']]['name']!=child['name']: raise ShapeError('definition target mismatch')
                for key in ('then','else','body','finally'): definitions(row.get(key,[]))
                for handler in row.get('handlers',[]): definitions(handler['body'])
        definitions(bundle['bir'][fid])
    source_map = bundle.get("source_map", {})
    if not isinstance(source_map, dict) or not source_map.keys() <= used:
        raise ShapeError("invalid source map IDs")
    for span in source_map.values():
        record(span, ("file", "line", "column", "end_line", "end_column"))
        string(span["file"])
        if any(type(span[k]) is not int or span[k] < 0 for k in ("line", "column", "end_line", "end_column")):
            raise ShapeError("invalid source span")
        if span["line"] < 1 or (span["end_line"], span["end_column"]) < (span["line"], span["column"]):
            raise ShapeError("reversed or invalid source span")


def refs(value):
    for ref in sequence(value):
        string(ref)
    if len(value) != len(set(value)):
        raise ShapeError("duplicate entry in reference list")


def contract_shape(contract, *, inline=False):
    record(contract, ("id" if inline else "scope", "phase"), ("text", "predicate", "deferred"))
    if inline:
        string(contract["id"])
    if contract["phase"] not in ("requires", "ensures", "invariant"):
        raise ShapeError("invalid contract phase")
    if len(contract.keys() & {"text", "predicate"}) != 1:
        raise ShapeError("contract needs exactly one of predicate or text")
    if "deferred" in contract and type(contract["deferred"]) is not bool:
        raise ShapeError("deferred must be Boolean")
    if "predicate" in contract:
        expression(contract["predicate"])
    else:
        string(contract["text"])
