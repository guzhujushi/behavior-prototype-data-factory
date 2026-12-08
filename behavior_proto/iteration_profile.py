"""B3.2 exact nested-int iteration rules, without source/provider execution.

Unknown-length inputs have an overapproximate yield/exhaust split. Closed literal
inputs have a finite remaining-count contract and optional exact literal values.
The rules are analysis only: neither admission nor formal certification follows.
"""
from dataclasses import dataclass
from copy import deepcopy

from .input_domain import matches
from .profile import environment
from .protocol_state import StateLedger, TransitionContract

VERSION = 'nested-exact-int-v1'
INPUT = {'list': {'list': {'builtin': 'int'}}}
OUTPUT = {'iterator': {'element': {'builtin': 'int'}}}
_DATA = TransitionContract('exact-data-v1', frozenset({'known'}), ())


def _contract(size):
    if size is None:
        return TransitionContract(VERSION + ':symbolic', frozenset({'fresh', 'active', 'exhausted'}),
            (('yield', 'fresh', 'active'), ('yield', 'active', 'active'),
             ('exhaust', 'fresh', 'exhausted'), ('exhaust', 'active', 'exhausted'),
             ('exhaust', 'exhausted', 'exhausted'),
             ('drain', 'fresh', 'exhausted'), ('drain', 'active', 'exhausted'),
             ('drain', 'exhausted', 'exhausted')))
    states = frozenset({'fresh:' + str(size), 'exhausted'} | {'remain:' + str(i) for i in range(size + 1)})
    rows = []
    for state in states:
        rows.append(('drain', state, 'exhausted'))
        if state == 'exhausted':
            rows.append(('exhaust', state, 'exhausted'))
        else:
            remaining = int(state.split(':')[1])
            rows.append(('yield', state, 'remain:' + str(remaining-1)) if remaining else
                        ('exhaust', state, 'exhausted'))
    return TransitionContract(VERSION + ':literal', states, tuple(rows))


@dataclass
class Advance:
    status: str
    normal: object = None
    exception: object = None
    values: frozenset | None = None
    reason: str = ''


class IterationProfile:
    def __init__(self, *, max_literal_items=32, max_guard_items=4096, **ledger_options):
        if any(type(n) is not int or n < 1 for n in (max_literal_items, max_guard_items)):
            raise ValueError('profile budgets must be positive exact integers')
        self.environment = environment()
        self.ledger = StateLedger(versions={'profile': VERSION, 'environment': self.environment}, **ledger_options)
        self.max_literal_items, self.max_guard_items = max_literal_items, max_guard_items
        self.values = {}  # Immutable public source literals only; not Oracle results.
        self.data = {}    # Data reference -> may-share provenance, not runtime identity.

    def clone(self):
        other = object.__new__(IterationProfile)
        other.__dict__ = dict(self.__dict__)
        other.ledger = self.ledger.clone()
        other.values, other.data = dict(self.values), dict(self.data)
        return other

    def fork(self, condition, outcome):
        other = self.clone()
        other.ledger = self.ledger.fork(condition, outcome)
        return other

    def join(self, other):
        if (not isinstance(other, IterationProfile) or other.environment != self.environment or
                other.max_literal_items != self.max_literal_items or other.max_guard_items != self.max_guard_items):
            raise ValueError('profile scopes differ')
        merged = self.clone()
        merged.ledger = self.ledger.join(other.ledger)
        for name in ('values', 'data'):
            combined = getattr(merged, name)
            for key, value in getattr(other, name).items():
                if key in combined and combined[key] != value:
                    merged.ledger.invalidate_all('profile metadata conflict')
                combined[key] = value
        return merged

    def _environment_valid(self):
        if (environment() != self.environment or self.environment['implementation'] != 'CPython' or
                self.environment['python'].split('.')[:2] != ['3', '12']):
            self.ledger.invalidate_all('profile environment differs or is unsupported')
        return not self.ledger.unknown

    def guard(self, value):
        """Reuse the exact runtime-domain predicate, with an explicit scan budget."""
        if type(value) is not list or len(value) > self.max_guard_items:
            return 'UNKNOWN'
        size = len(value)
        for group in value:
            if type(group) is not list:
                return 'UNKNOWN'
            size += len(group)
            if size > self.max_guard_items:
                return 'UNKNOWN'
        return 'PASS' if self._environment_valid() and matches(value, INPUT) else 'UNKNOWN'

    @staticmethod
    def _provenance(locations):
        if isinstance(locations, (str, bytes)):
            raise ValueError('data provenance must be an iterable of locations')
        result = frozenset(locations)
        if not all(isinstance(loc, str) and loc for loc in result):
            raise ValueError('invalid data provenance')
        # Distinct parameters may alias. This marker grants no object identity.
        return result | {'param:*'} if any(loc.startswith('param:') for loc in result) else result

    def construct(self, symbol, kind, *, node, provenance=(), literal_groups=None, repeated=False):
        if any(not isinstance(s, str) or not s for s in (symbol, node)) or type(repeated) is not bool:
            raise ValueError('construction identity/provenance/precision absent')
        if kind != INPUT or not self._environment_valid():
            self.ledger.invalidate_all('input outside exact nested-int profile')
            return 'UNKNOWN', None
        values = None
        if literal_groups is not None:
            if (type(literal_groups) is not tuple or
                    any(type(group) is not tuple or any(type(v) is not int for v in group) for group in literal_groups)):
                self.ledger.invalidate_all('literal domain differs')
                return 'UNKNOWN', None
            values = tuple(value for group in literal_groups for value in group)
            if len(values) > self.max_literal_items:
                self.ledger.invalidate_all('literal-state budget exhausted')
                return 'UNKNOWN', None
        data = self.ledger.allocate(_DATA, 'known', single=False)
        contract = _contract(None if values is None else len(values))
        initial = 'fresh' if values is None else 'fresh:' + str(len(values))
        ref = self.ledger.allocate(contract, initial, single=not repeated)
        if data is None or ref is None:
            return 'UNKNOWN', None
        self.data[data] = self._provenance(provenance)
        self.values[ref] = values
        self.ledger.depend(ref, data, relation='data')
        self.ledger.bind(symbol, [ref])
        from .protocol_state import Fact
        for world in self.ledger.worlds:
            world.effects.append(Fact(node, 'construct', ref, 'no inner consumption'))
        return 'PASS', ref

    def bind(self, symbol, refs):
        refs = frozenset(refs)
        if not refs or not all(self.ledger._owns(r) and r in self.values for r in refs):
            self.ledger.invalidate_all('cursor identity unavailable')
            return 'UNKNOWN'
        for world in self.ledger.worlds:
            candidates = refs & world.cells.keys()
            if len(candidates) != 1:
                self.ledger.invalidate_all('cursor target ambiguous in a branch')
                return 'UNKNOWN'
            world.bindings[symbol] = frozenset(candidates)
        return 'UNKNOWN' if self.ledger.unknown else 'PASS'

    def _branch(self, symbol, event, node, phase):
        branch = self.clone()
        retained = []
        for world in branch.ledger.worlds:
            refs = world.bindings.get(symbol, frozenset())
            if len(refs) != 1:
                return None, 'UNKNOWN'
            cell = world.cells[next(iter(refs))]
            if not cell.single or not cell.valid or len(cell.states) != 1:
                return None, 'UNKNOWN'
            before = next(iter(cell.states))
            if any(action == event and state == before for action,state,after in cell.contract.transitions):
                retained.append(world)
        branch.ledger.worlds = retained
        if not retained:
            return None, 'PASS'  # This outcome has no feasible normal/exceptional path.
        status = branch.ledger.transition(symbol, event, node=node, phase=phase)
        return (branch if status == 'PASS' else None), status

    def advance(self, symbol, *, node):
        if not self._environment_valid() or self.ledger.inspect(symbol)['status'] != 'PASS':
            return Advance('UNKNOWN', reason='cursor or dependency invalid')
        normal, left = self._branch(symbol, 'yield', node, 'advance')
        exceptional, right = self._branch(symbol, 'exhaust', node, 'exhaust')
        if left != 'PASS' or right != 'PASS':
            self.ledger.invalidate_all('insufficient cursor instance/state precision')
            return Advance('UNKNOWN', reason=self.ledger.reason)
        known, values = True, set()
        for world in self.ledger.worlds:
            for ref in world.bindings[symbol]:
                sequence = self.values[ref]
                before = next(iter(world.cells[ref].states))
                if sequence is None:
                    known = False
                elif before != 'exhausted':
                    remaining = int(before.split(':')[1])
                    if remaining:
                        values.add(sequence[len(sequence)-remaining])
        return Advance('PASS', normal, exceptional, frozenset(values) if known else None)

    def drain(self, symbol, *, node):
        """Only a proven normal, finite, read-only full loop may call this rule."""
        if not self._environment_valid():
            return 'UNKNOWN'
        branch, status = self._branch(symbol, 'drain', node, 'normal-loop-exit')
        if status != 'PASS' or branch is None:
            self.ledger.invalidate_all('full-consumption scope not established')
            return 'UNKNOWN'
        self.ledger = branch.ledger
        return 'PASS'

    def interfere(self, locations=None):
        if locations is None or not locations:
            self.ledger.invalidate_all('unknown call or interference')
            return 'UNKNOWN'
        locations = self._provenance(locations)
        for data, provenance in self.data.items():
            if provenance & locations:
                self.ledger.invalidate(data)
        return 'UNKNOWN'

    def summary(self):
        """No source literals, runtime inputs or independent Oracle values escape."""
        self._environment_valid()
        return {'version': VERSION, 'environment': deepcopy(self.environment),
                'status': 'PASS' if self.ledger.worlds and not self.ledger.unknown and
                    all(c.valid for w in self.ledger.worlds for r,c in w.cells.items() if r in self.values) else 'UNKNOWN',
                'reason': self.ledger.reason,
                'alternatives': [{'guards': list(w.guards),
                    'cursors': {str(r.ordinal): {'states': sorted(c.states), 'valid': c.valid, 'single': c.single}
                                for r,c in w.cells.items() if r in self.values},
                    'effects': [{'node': f.node, 'phase': f.phase, 'owner': f.owner.ordinal, 'detail': f.detail}
                                for f in w.effects]} for w in self.ledger.worlds]}
