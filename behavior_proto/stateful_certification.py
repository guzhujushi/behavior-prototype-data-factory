"""Explicit P4.1 experiment evidence; never a provider installation or execution.

Snapshots are supplied by a caller after procedural review. They pin the bytes
used in this run; changing disk files requires loading a new snapshot. Validation
checks captured bytes, never reopens files or executes evidence/source code.
"""
import ast
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from .profile import environment


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False).encode())


def digest_bytes(value):
    if isinstance(value, bytes):
        return sha(value)
    if isinstance(value, dict):
        return {key:digest_bytes(item) for key,item in value.items()}
    return value


def load_dossier(proposal, *, root):
    """Capture an explicit report artifact, not a catalog/provider registration."""
    root = Path(root).resolve()
    proposal = Path(proposal).resolve()
    raw = proposal.read_bytes()
    record = json.loads(raw)
    files = {}
    for entry in record.get('evidence_manifest', []):
        relative = entry['path']
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise ValueError('evidence path outside repository')
        files[relative] = path.read_bytes()
    dossier = proposal.with_suffix('.md').read_bytes()
    candidates = (root / 'reports/data_factory/semantic-kernel-v03/primitive-candidates.json').read_bytes()
    return {'proposal': raw, 'dossier': dossier, 'files': files, 'candidates': candidates}


def check_completeness(snapshot, ref):
    """Check seven substantive sections, C0, level records and their agreement."""
    record = json.loads(snapshot['proposal'])
    if record['catalog']['id'] != ref:
        raise ValueError('dossier primitive identity differs')
    cert = record['state_certification']
    if cert['route'] != 'P4.1' or cert['levels']['E1'] != 'complete' or cert['levels']['E2'] not in ('complete', 'partial') or cert['levels']['E3'] != 'NOT_RUN':
        raise ValueError('missing/unsupported evidence levels')
    if not isinstance(cert['scope'], str) or not cert['scope'].strip() or not isinstance(cert['missing'], list):
        raise ValueError('scope/missing record absent')
    text = snapshot['dossier'].decode()
    for number, title in zip('一二三四五六七', ('对象身份','共享状态','状态转换','延迟效果','异常时点','逃逸依赖','独立状态轨迹')):
        section = re.search(r'^### （' + number + r'）' + title + r'[^\n]*\n(.*?)(?=^###? |\Z)', text, re.M | re.S)
        if section is None or len(section[1].strip()) < 40:
            raise ValueError('stateful section absent/empty: ' + title)
    c0 = text.split('## C0 ', 1)
    if len(c0) != 2:
        raise ValueError('C0 absent')
    for title in ('规格追溯','语义依据','独立验证','适用域','证据失效分析','正确性标准保持'):
        if not re.search(r'^\| ' + title + r' \| .{20,}\|$', c0[1], re.M):
            raise ValueError('C0 item absent/empty: ' + title)
    candidates = json.loads(snapshot['candidates'])
    matching = [v for c in candidates if c['target'] == ref for v in c['admission_volumes']
                if v.get('state_certification') == cert and v.get('ir_equivalence') == 'NOT_RUN']
    if len(matching) != 1:
        raise ValueError('candidate/volume certification disagrees')
    return record


def check_candidate(snapshot, ref):
    """Candidate-stage boundary is separate from evidence completeness."""
    record = check_completeness(snapshot, ref)
    if record['admitted'] is not False:
        raise ValueError('candidate identity/admission boundary differs')
    return record


def _evidence_exists(pointer, files):
    if '::' in pointer:
        path, symbol = pointer.split('::', 1)
        if path not in files:
            return False
        nodes = ast.parse(files[path]).body
        for part in symbol.split('.'):
            found = [n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part]
            if len(found) != 1:
                return False
            nodes = found[0].body
        return True
    # Short case IDs resolve to captured, digest-checked execution logs, not to
    # guessed source line numbers. This also covers dynamically labeled S cases.
    if re.fullmatch(r'(?:T-|S-|O-P)\d{2}', pointer):
        return any(path.endswith('.log') and re.search(rb'^' + pointer.encode() + rb'\b', content, re.M)
                   for path, content in files.items())
    return False


def check_transition_table(table, *, files, expected_digest=None, raw=None):
    """Generic, independently testable schema and resolvable-evidence checker."""
    required = {'version','candidate','environment','scope','states','events','transitions'}
    if not isinstance(table, dict) or set(table) != required or table['version'] != 'p41-draft-1':
        raise ValueError('transition schema differs')
    if not isinstance(table['candidate'], str) or not table['candidate'] or not isinstance(table['scope'], str) or not table['scope']:
        raise ValueError('candidate/scope absent')
    if table['environment'] != {'implementation':'CPython','python':'3.12.3'}:
        raise ValueError('unsupported table environment')
    for name in ('states','events'):
        values = table[name]
        if not isinstance(values, list) or not values or any(not isinstance(s,str) or not s.strip() for s in values) or len(set(values)) != len(values):
            raise ValueError('invalid states/events')
    if not isinstance(table['transitions'], list) or not table['transitions']:
        raise ValueError('no transitions')
    for row in table['transitions']:
        if not isinstance(row,dict) or set(row) != {'from','event','to','effects','exception','evidence','missing'}:
            raise ValueError('transition row shape differs')
        if row['from'] not in table['states'] or row['to'] not in table['states'] or row['event'] not in table['events']:
            raise ValueError('undeclared state/event')
        if not isinstance(row['effects'],list) or any(not isinstance(x,str) or not x.strip() for x in row['effects']) or not isinstance(row['exception'],str) or not row['exception'].strip():
            raise ValueError('effects/exception absent')
        if not isinstance(row['evidence'],list) or any(not isinstance(p,str) or not _evidence_exists(p,files) for p in row['evidence']):
            raise ValueError('unresolvable evidence pointer')
        if row['missing'] is not None and (not isinstance(row['missing'],str) or not row['missing'].strip()):
            raise ValueError('invalid missing reason')
        if not row['evidence'] and row['missing'] is None:
            raise ValueError('silent missing row')
    if expected_digest is not None and (raw is None or sha(raw) != expected_digest or json.loads(raw) != table):
        raise ValueError('transition digest differs')
    return True


def check_dossier(snapshot, ref, observed=None):
    record = check_candidate(snapshot, ref)
    files = snapshot['files']
    entries = record['evidence_manifest']
    paths = [e['path'] for e in entries]
    if len(paths) != len(set(paths)):
        raise ValueError('duplicate manifest path')
    for entry in entries:
        if sha(files[entry['path']]) != entry['sha256']:
            raise ValueError('manifest digest differs: ' + entry['path'])
    native_pin = record['pins'][ref]
    if (fingerprint(record['catalog']) != native_pin['semantic_digest'] or
            fingerprint(record['provider']) != native_pin['provider_digest'] or
            not any(e['sha256'] == native_pin['independent_fixture_digest'] for e in entries)):
        raise ValueError('catalog/provider/independent-fixture proposal pins differ')
    cert = record['state_certification']
    pin = cert['transition_table']  # Phase 1 schema: path/sha256, not a second digest field.
    if not any(e == pin for e in entries):
        raise ValueError('transition table absent from manifest')
    raw = files[pin['path']]
    table = json.loads(raw)
    check_transition_table(table, files=files, expected_digest=pin['sha256'], raw=raw)
    runtime = environment() if observed is None else observed
    if table['candidate'] != ref or any(runtime.get(k) != v for k,v in table['environment'].items()):
        raise ValueError('candidate/environment differs')
    # This is a declared input policy, not an attempt to interpret arbitrary
    # natural-language scopes or inherit one candidate's contract into another.
    if cert['scope'] != 'finite exact builtin inputs (finite nesting of list/tuple/str); generator inner inputs excluded; CPython 3.12.3' or table['scope'] != 'finite exact builtin inputs: finite nesting of list/tuple/str; generator inner inputs excluded':
        raise ValueError('unsupported declared input policy')
    return record


def in_domain(types, *, keywords=(), starred=False):
    """Exact finite nested containers; unknown/generic iterators never qualify."""
    def nested(kind, depth=0):
        if not isinstance(kind,dict) or len(kind) != 1 or depth > 32:
            return False
        key, value = next(iter(kind.items()))
        if key in ('list','tuple'):
            return nested(value, depth+1)
        return key == 'builtin' and value in ('int','bool','none','str')
    def iterable(kind):
        return isinstance(kind,dict) and (kind == {'builtin':'str'} or
               len(kind) == 1 and next(iter(kind)) in ('list','tuple') and nested(next(iter(kind.values()))))
    if keywords or starred or not isinstance(types,list) or len(types) != 1:
        return False
    outer = types[0]
    return iterable(outer) and (outer == {'builtin':'str'} or iterable(next(iter(outer.values()))))


_BINDING_TOKEN = object()


@dataclass(frozen=True)
class CallBinding:
    ref: str
    args: tuple
    source_digest: str
    bundle_digests: tuple
    _token: object = None


def bind_calls(source, bundle, *, input_domain=None, domain_approvals=(),
               definition_environment=None, environment_approvals=()):
    """Recover direct call arguments through the EXISTING identity checker.

No source execution, spelling-based identity, new wire fields, or deserialization
of user-supplied identity tokens. An optional existing call wire is accepted only
as the exact projection of an identity-checked pending obligation.
"""
    from .reverse_ast import elaborate_reverse
    from .input_domain import authorize
    maps = bundle.get('source_map', {})
    filename = next(iter(maps.values()), {}).get('file', '<source>')
    _, parameter_types, _ = authorize(input_domain, domain_approvals, source=source)
    original, _, diagnostic = elaborate_reverse(source, filename, semantic_kernel=True,
        parameter_types=parameter_types, definition_environment=definition_environment,
        environment_approvals=environment_approvals)
    projected = deepcopy(original)
    calls = {tuple(c['span']): c for c in diagnostic['calls'] if c.get('pending_primitive')}
    statements = {(n.lineno,n.col_offset): n for n in ast.walk(ast.parse(source)) if isinstance(n,(ast.Return,ast.Assign,ast.AnnAssign))}
    found = {}
    def argument(node, spec):
        if isinstance(node,ast.Constant) and type(node.value) in (int,bool,str,type(None)):
            return {'const':node.value}
        if isinstance(node,ast.Name):
            candidates = [sid for sid,s in spec['symbols'].items() if s['name'] == node.id]
            if len(candidates) == 1:
                return {'ref':candidates[0]}
        if isinstance(node,(ast.List,ast.Tuple)):
            return {'expr':'list' if isinstance(node,ast.List) else 'tuple','args':[argument(n,spec) for n in node.elts]}
        raise ValueError('unsupported argument expression')
    def walk(rows, fid):
        for row in rows:
            loc = original['source_map'][row['id']]
            statement = statements.get((loc['line'],loc['column']))
            node = getattr(statement,'value',None)
            if isinstance(node,ast.Call) and not node.keywords and not any(isinstance(a,ast.Starred) for a in node.args):
                info = calls.get((node.lineno,node.col_offset,node.end_lineno,node.end_col_offset))
                if info and info['owner_function'] == fid and 'unsupported' in row.get('value',{}):
                    try:
                        args = [argument(a,original['bcs']['functions'][fid]) for a in node.args]
                    except ValueError:
                        args = None
                    if args is not None:
                        ref = info['pending_primitive']
                        found[row['id']+'/value'] = (ref,args)
                        row['value'] = {'expr':'call','primitive':ref,'args':args}
            for key in ('body','then','else','finally'):
                walk(row.get(key,[]),fid)
            for handler in row.get('handlers',[]):
                walk(handler['body'],fid)
    for fid,rows in projected['bir'].items():
        walk(rows,fid)
    identities = (fingerprint(original),fingerprint(projected))
    if fingerprint(bundle) not in identities:
        return {}
    return {site:CallBinding(ref,tuple(args),sha(source.encode()),identities,_BINDING_TOKEN) for site,(ref,args) in found.items()}


def certify_stateful(ref, *, semantic_kernel=False, snapshot=None, types=None, binding=None,
                     bundle_digest=None, observed=None, keywords=(), starred=False):
    """Bounded mechanism verdict, never a Primitive admission or E3 claim."""
    try:
        if not semantic_kernel:
            raise ValueError('stateful experiment requires semantic_kernel=True')
        if not isinstance(binding,CallBinding) or binding._token is not _BINDING_TOKEN or binding.ref != ref or bundle_digest not in binding.bundle_digests:
            raise ValueError('existing pinned-descriptor call identity not established')
        if not in_domain(types,keywords=keywords,starred=starred):
            raise ValueError('input outside declared exact finite builtin domain')
        record = check_dossier(snapshot,ref,observed)
        cert = record['state_certification']
        return 'PASS', {'reason':'P4.1 bounded mechanism demonstration; not admission or IR equivalence',
            'primitive':ref,'dossier_digest':sha(snapshot['dossier']), 'proposal_digest':sha(snapshot['proposal']),
            'transition_table_digest':cert['transition_table']['sha256'],
            'source_digest':binding.source_digest,'contract_checks':{'exact_input_domain':'PASS'},
            'levels':deepcopy(cert['levels']),'missing':deepcopy(cert['missing']),
            'execution':'no source/provider invocation; explicit captured report evidence',
            'effects':deepcopy(record['catalog']['effects']), 'admitted':False,'ir_equivalence':'NOT_RUN'}
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,SyntaxError) as error:
        return 'UNKNOWN', {'reason':'stateful evidence unresolved: ' + str(error)}
