"""Explicit out-of-band installation registry with immutable, digest-bound records.

The external admission digest allowlist is the trust root, like input_domain.
Nothing here grants admission, executes providers, or reads a default registry.
Every resolution rechecks live revocations and dependencies in one transaction.
"""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                      allow_nan=False).encode()).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _hash(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


KINDS = frozenset({'evidence', 'admission', 'contract', 'provider', 'effect_policy', 'input_domain'})
STRATEGIES = frozenset({'semantic_expansion', 'native', 'stateful'})


class InstallationRegistry:
    """Caller-selected registry; JSON cannot supply its own admission allowlist.

    isolated=True is only for mechanism tests and never yields a formal verdict.
    The root must be an existing real directory; references are database IDs,
    never filenames. The SQLite database and its parent may not be symlinks.
    """
    def __init__(self, root, *, admission_approvals=(), isolated=False, connection_timeout=10):
        path = Path(root).absolute()
        if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_dir():
            raise ValueError('registry root must be an existing directory without symlinks')
        self.path = path / 'installations.sqlite'
        if self.path.is_symlink():
            raise ValueError('registry database may not be a symlink')
        if type(isolated) is not bool:
            raise TypeError('isolated must be Boolean')
        if isinstance(admission_approvals, (str, bytes)):
            raise ValueError('admission approvals must be an external digest allowlist')
        self.approvals = frozenset(admission_approvals)
        if not all(_hash(v) for v in self.approvals):
            raise ValueError('invalid admission approval digest')
        if not isinstance(connection_timeout, (int, float)) or connection_timeout <= 0:
            raise ValueError('invalid registry connection timeout')
        self.connection_timeout = connection_timeout
        self.isolated = isolated
        with self._connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS objects(kind TEXT, id TEXT, digest TEXT, payload TEXT,
                    PRIMARY KEY(kind,id));
                CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY, primitive TEXT,
                    digest TEXT, payload TEXT);
                CREATE TABLE IF NOT EXISTS current(primitive TEXT PRIMARY KEY, version TEXT);
                CREATE TABLE IF NOT EXISTS revocations(admission TEXT PRIMARY KEY,
                    digest TEXT, reason TEXT);
            ''')

    def _connect(self):
        if self.path.is_symlink() or any(p.is_symlink() for p in self.path.parents):
            raise ValueError('registry path changed to symlink')
        return sqlite3.connect(self.path, timeout=self.connection_timeout)

    @staticmethod
    def _object(db, kind, ref):
        if not isinstance(ref, dict) or set(ref) != {'id', 'digest'} or not _text(ref['id']) or not _hash(ref['digest']):
            raise ValueError('invalid dependency reference')
        row = db.execute('SELECT digest,payload FROM objects WHERE kind=? AND id=?', (kind, ref['id'])).fetchone()
        if row is None:
            raise ValueError('missing dependency: ' + kind)
        value = json.loads(row[1])
        if row[0] != ref['digest'] or fingerprint(value) != ref['digest']:
            raise ValueError('dependency digest differs: ' + kind)
        return value

    def put(self, kind, identity, payload):
        """Persist immutable evidence only; this does not authorize or install it."""
        if kind not in KINDS or not _text(identity) or not isinstance(payload, dict):
            raise ValueError('invalid immutable record')
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True, allow_nan=False)
        digest = fingerprint(payload)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT digest,payload FROM objects WHERE kind=? AND id=?', (kind, identity)).fetchone()
            if old is not None and old != (digest, encoded):
                raise ValueError('conflicting immutable record')
            if old is None:
                db.execute('INSERT INTO objects VALUES(?,?,?,?)', (kind, identity, digest, encoded))
        return {'id': identity, 'digest': digest}

    def revoke(self, admission, *, reason):
        """Trusted operator entry; revocation persists even if active stays true."""
        if not _text(reason):
            raise ValueError('revocation needs a reason')
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._object(db, 'admission', admission)
            old = db.execute('SELECT digest,reason FROM revocations WHERE admission=?', (admission['id'],)).fetchone()
            if old is not None and old != (admission['digest'], reason):
                raise ValueError('conflicting immutable revocation')
            if old is None:
                db.execute('INSERT INTO revocations VALUES(?,?,?)', (admission['id'], admission['digest'], reason))

    def _check(self, db, record, *, observed=None):
        required = {'version', 'id', 'primitive_id', 'contract_version', 'certification_strategy',
                    'references', 'scope', 'status', 'previous'}
        if not isinstance(record, dict) or set(record) != required or type(record['version']) is not int or record['version'] != 1:
            raise ValueError('invalid installation record')
        if (not all(_text(record[k]) for k in ('id', 'primitive_id')) or
                record['certification_strategy'] not in STRATEGIES or record['status'] not in {'active', 'inactive'} or
                record['previous'] is not None and not _hash(record['previous'])):
            raise ValueError('installation identity/strategy/status differs')
        refs = record['references']
        if not isinstance(refs, dict) or set(refs) != KINDS:
            raise ValueError('installation references incomplete')
        deps = {kind: self._object(db, kind, refs[kind]) for kind in KINDS}
        admission, evidence = deps['admission'], deps['evidence']
        if refs['admission']['digest'] not in self.approvals:
            raise ValueError('admission not authorized by external trust root')
        if db.execute('SELECT 1 FROM revocations WHERE admission=?', (refs['admission']['id'],)).fetchone():
            raise ValueError('admission revoked')
        if (admission.get('decision') != 'allow' or admission.get('primitive_id') != record['primitive_id'] or
                not _text(admission.get('decision_source')) or not _text(admission.get('decision_quote'))):
            raise ValueError('admission decision or provenance differs')
        expected = {k: refs[k] for k in KINDS - {'admission'}}
        if admission.get('references') != expected or admission.get('scope') != record['scope']:
            raise ValueError('admission references or scope differ')
        if not isinstance(record['scope'], dict) or set(record['scope']) != {'environment', 'input_domain', 'effects'}:
            raise ValueError('invalid installation scope')
        scope = record['scope']
        if (scope['input_domain'] != refs['input_domain']['digest'] or
                scope['effects'] != refs['effect_policy']['digest'] or not isinstance(scope['environment'], dict)):
            raise ValueError('scope dependencies differ')
        if observed is not None and observed != scope['environment']:
            raise ValueError('installation environment differs')
        if (deps['contract'].get('id') != record['primitive_id'] or
                type(record['contract_version']) is not int or
                deps['contract'].get('revision') != record['contract_version'] or
                deps['provider'].get('semantic_revision') != record['contract_version']):
            raise ValueError('contract/provider identity or revision differs')
        if (evidence.get('status') != 'PASS' or evidence.get('independent') is not True or
                evidence.get('contract_digest') != refs['contract']['digest'] or
                evidence.get('provider_digest') != refs['provider']['digest'] or
                evidence.get('scope') != scope or
                not isinstance(evidence.get('levels'), dict) or not evidence['levels'] or
                not isinstance(evidence.get('missing'), list) or
                not _text(evidence.get('method'))):
            raise ValueError('independent evidence incomplete or scope differs')
        levels = evidence['levels']
        minimum = admission.get('minimum_levels')
        allowed_levels = {'E1', 'E2', 'E3'}
        if (not set(levels) <= allowed_levels or
                any(v not in {'complete', 'partial', 'NOT_RUN'} for v in levels.values()) or
                not isinstance(minimum, dict) or not minimum or not set(minimum) <= allowed_levels or
                any(v != 'complete' or levels.get(k) != v for k, v in minimum.items())):
            raise ValueError('evidence levels do not meet admission requirements')
        if not self.isolated and (evidence.get('kind') != 'independent' or evidence['missing'] or
                                 admission.get('test_only') is not False):
            raise ValueError('fixture/missing evidence is not formal authorization')
        policy = deps['effect_policy']
        if (not isinstance(policy.get('effects'), list) or
                policy.get('effects') != deps['contract'].get('effects') or
                any(policy.get(k) is not True for k in ('declared', 'supported', 'verified', 'permitted', 'bounded'))):
            raise ValueError('effect policy has unresolved conditions')
        if deps['input_domain'].get('type') != deps['contract'].get('inputs'):
            raise ValueError('input domain differs from contract')
        return deps

    def install(self, record):
        """Validate, then publish a new immutable version and current pointer atomically."""
        record = deepcopy(record)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._check(db, record)
            encoded = json.dumps(record, sort_keys=True, ensure_ascii=True, allow_nan=False)
            digest = fingerprint(record)
            old = db.execute('SELECT digest,payload FROM versions WHERE id=?', (record['id'],)).fetchone()
            if old is not None:
                if old != (digest, encoded):
                    raise ValueError('conflicting immutable installation')
                current = db.execute('SELECT version FROM current WHERE primitive=?', (record['primitive_id'],)).fetchone()
                if current != (record['id'],):
                    raise ValueError('historical installation cannot be replayed as current')
                return digest
            current = db.execute('SELECT v.digest FROM current c JOIN versions v ON c.version=v.id WHERE c.primitive=?',
                                 (record['primitive_id'],)).fetchone()
            if record['previous'] != (current[0] if current else None):
                raise ValueError('stale installation predecessor')
            db.execute('INSERT INTO versions VALUES(?,?,?,?)', (record['id'], record['primitive_id'], digest, encoded))
            db.execute('INSERT OR REPLACE INTO current VALUES(?,?)', (record['primitive_id'], record['id']))
        return digest

    def contains(self, ref):
        try:
            with self._connect() as db:
                return db.execute('SELECT 1 FROM current WHERE primitive=?', (ref,)).fetchone() is not None
        except (ValueError, sqlite3.Error, OSError):
            return True  # Unreadable registry must not grant the seed fallback.

    def resolve(self, ref, *, observed=None):
        """Fresh coherent read; no cached PASS survives a revoke or byte change."""
        try:
            with self._connect() as db:
                db.execute('BEGIN')
                row = db.execute('SELECT v.digest,v.payload FROM current c JOIN versions v ON c.version=v.id WHERE c.primitive=?', (ref,)).fetchone()
                if row is None:
                    raise ValueError('primitive not installed')
                record = json.loads(row[1])
                if fingerprint(record) != row[0] or record.get('primitive_id') != ref:
                    raise ValueError('installation digest/identity differs')
                deps = self._check(db, record, observed=observed)
                if record['status'] != 'active':
                    raise ValueError('installation inactive')
            return 'PASS', {'reason': 'current installation references and authorization valid',
                            'installation_digest': row[0], 'installation': record,
                            'dependencies': deps, 'formal': not self.isolated}
        except (ValueError, TypeError, KeyError, sqlite3.Error, OSError, RecursionError) as error:
            return 'UNKNOWN', {'reason': str(error), 'formal': False}

    def state_digest(self):
        """Cache identity covers every stored byte, current pointer and revocation."""
        with self._connect() as db:
            db.execute('BEGIN')
            snapshot = {table: db.execute('SELECT * FROM ' + table + ' ORDER BY 1').fetchall()
                        for table in ('objects', 'versions', 'current', 'revocations')}
        return fingerprint([snapshot, sorted(self.approvals), self.isolated])

    def release_guard(self):
        """Report structural validity separately from supported certification."""
        with self._connect() as db:
            refs = [row[0] for row in db.execute('SELECT primitive FROM current ORDER BY primitive')]
        result = {}
        for ref in refs:
            status, proof = self.resolve(ref)
            if self.isolated or status != 'PASS':
                result[ref] = {'status': 'UNKNOWN', 'reason': proof['reason'], 'formal': False}
            else:
                from .primitive_semantics import certify
                from .primitive import CATALOG, PROVIDERS
                from .primitive_semantics import NATIVE_TARGETS
                expected = 'native' if ref in NATIVE_TARGETS else 'semantic_expansion'
                deps = proof['dependencies']
                if (proof['installation']['certification_strategy'] != expected or
                        deps['contract'] != CATALOG.get(ref) or deps['provider'] != PROVIDERS.get(ref)):
                    result[ref] = {'status': 'UNKNOWN', 'reason': 'protocol/seed certification not established', 'formal': False}
                else:
                    verdict, certification = certify(ref)
                    result[ref] = {'status': verdict, 'reason': certification['reason'], 'formal': verdict == 'PASS'}
        return result


# Identity credentials are minted only from externally approved source/call maps.
# They cannot be restored from a model JSON envelope or a previous proof.
_CALL_TOKEN = object()


@dataclass(frozen=True)
class InstalledCall:
    primitive: str
    node: str
    bundle_digest: str
    source_digest: str
    installation_digest: str
    _token: object = None


def bind_call(registry, descriptor, *, approvals=()):
    """External trusted resolver approves this exact source/bundle/node mapping."""
    required = {'primitive', 'node', 'bundle_digest', 'source_digest', 'installation_digest'}
    if (not isinstance(registry, InstallationRegistry) or not isinstance(descriptor, dict) or
            set(descriptor) != required or isinstance(approvals, (str, bytes)) or
            fingerprint(descriptor) not in frozenset(approvals) or
            not all(_text(descriptor[k]) for k in ('primitive', 'node')) or
            not all(_hash(descriptor[k]) for k in required - {'primitive', 'node'})):
        raise ValueError('call identity not authorized by external resolver')
    status, proof = registry.resolve(descriptor['primitive'])
    if status != 'PASS' or proof['installation_digest'] != descriptor['installation_digest']:
        raise ValueError('call installation is stale or unavailable')
    return InstalledCall(**descriptor, _token=_CALL_TOKEN)


def check_call(registry, ref, call, *, node, bundle_digest, source_digest, observed=None):
    if (not isinstance(call, InstalledCall) or call._token is not _CALL_TOKEN or
            (call.primitive, call.node, call.bundle_digest, call.source_digest) !=
            (ref, node, bundle_digest, source_digest)):
        return 'UNKNOWN', {'reason': 'installed call source/bundle/node identity missing or differs'}
    status, proof = registry.resolve(ref, observed=observed)
    if status == 'PASS' and call.installation_digest != proof['installation_digest']:
        return 'UNKNOWN', {'reason': 'installed call credential is stale'}
    return status, proof
