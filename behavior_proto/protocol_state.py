"""B3.1 finite relational state ledger, independent of language and candidates.

References are allocated by a context, never reconstructed from source sites.
Alternatives retain complete worlds (bindings, states, dependencies and facts).
This structural model neither grants admission nor certifies a Python protocol.
"""
from copy import deepcopy
from dataclasses import dataclass, field
from itertools import count


@dataclass(frozen=True)
class Reference:
    ordinal: int
    _family: object


@dataclass(frozen=True)
class TransitionContract:
    name: str
    states: frozenset
    # Immutable triples: event, prior state, next state. Multiple outcomes allowed.
    transitions: tuple

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name or not self.states:
            raise ValueError('contract needs a name and nonempty states')
        if not isinstance(self.states, frozenset) or any(not isinstance(s, str) or not s for s in self.states):
            raise ValueError('state names must be immutable nonempty strings')
        if not isinstance(self.transitions, tuple) or any(not isinstance(r, tuple) or len(r) != 3 or
                not isinstance(r[0], str) or not r[0] or r[1] not in self.states or r[2] not in self.states
                for r in self.transitions):
            raise ValueError('transition outside contract')


@dataclass
class Cell:
    contract: TransitionContract
    states: frozenset
    single: bool
    valid: bool = True


@dataclass(frozen=True)
class Fact:
    node: str
    phase: str
    owner: Reference
    detail: str


@dataclass
class World:
    guards: tuple = ()
    cells: dict = field(default_factory=dict)
    bindings: dict = field(default_factory=dict)
    data: set = field(default_factory=set)
    consumption: set = field(default_factory=set)
    effects: list = field(default_factory=list)
    obligations: dict = field(default_factory=dict)

    def copy(self):
        # deepcopy would copy the trusted reference family token.
        return World(self.guards,
            {r: Cell(c.contract, c.states, c.single, c.valid) for r,c in self.cells.items()},
            dict(self.bindings), set(self.data), set(self.consumption), list(self.effects),
            dict(self.obligations))


class StateLedger:
    def __init__(self, *, versions=None, max_worlds=32, max_objects=256, max_states=64):
        if any(type(n) is not int or n < 1 for n in (max_worlds, max_objects, max_states)):
            raise ValueError('ledger budgets must be positive exact integers')
        if versions is not None and not isinstance(versions, dict):
            raise ValueError('analysis versions must be a mapping')
        self.versions = deepcopy(versions or {})
        self.max_worlds, self.max_objects, self.max_states = max_worlds, max_objects, max_states
        self._family, self._counter = object(), count()
        self._known = set()
        self.worlds = [World()]
        self.unknown = False
        self.reason = ''

    def _owns(self, ref):
        return isinstance(ref, Reference) and ref._family is self._family and ref in self._known

    def allocate(self, contract, initial, *, single=True):
        if not isinstance(contract, TransitionContract) or initial not in contract.states or type(single) is not bool:
            raise ValueError('invalid allocation contract/state/precision')
        if len(contract.states) > self.max_states:
            self.invalidate_all('state budget exhausted')
            return None
        if len(self._known) >= self.max_objects:
            self.invalidate_all('object budget exhausted')
            return None
        ref = Reference(next(self._counter), self._family)
        self._known.add(ref)
        for world in self.worlds:
            world.cells[ref] = Cell(contract, frozenset({initial}), single)
        return ref

    def bind(self, symbol, refs):
        refs = frozenset(refs)
        if not isinstance(symbol, str) or not symbol or not refs or not all(self._owns(r) for r in refs):
            raise ValueError('untrusted reference or empty binding')
        for world in self.worlds:
            if not all(r in world.cells for r in refs):
                self.invalidate_all('reference absent from a branch')
                return 'UNKNOWN'
            world.bindings[symbol] = refs
        return 'UNKNOWN' if self.unknown else 'PASS'

    def alias(self, target, source):
        if not isinstance(target, str) or not target or not isinstance(source, str) or not source:
            raise ValueError('invalid alias binding')
        for world in self.worlds:
            if source not in world.bindings:
                self.invalidate_all('alias source absent')
                return 'UNKNOWN'
            world.bindings[target] = world.bindings[source]
        return 'UNKNOWN' if self.unknown else 'PASS'

    def depend(self, target, source, *, relation):
        if relation not in {'data', 'consumption'} or not self._owns(target) or not self._owns(source):
            raise ValueError('invalid dependency relation/reference')
        for world in self.worlds:
            if target not in world.cells or source not in world.cells:
                self.invalidate_all('dependency absent from a branch')
                return 'UNKNOWN'
            getattr(world, relation).add((source, target))
        return 'UNKNOWN' if self.unknown else 'PASS'

    @staticmethod
    def _invalidate_dependents(world, roots, *, relation):
        affected = set()
        edges = world.consumption if relation == 'consumption' else world.data | world.consumption
        frontier = set(roots)
        while frontier:
            new = {target for source,target in edges if source in frontier} - affected
            affected |= new
            frontier = new
        for ref in affected:
            world.cells[ref].valid = False

    def transition(self, symbol, event, *, node, phase):
        if any(not isinstance(s, str) or not s for s in (symbol, event, node, phase)):
            raise ValueError('transition provenance or event absent')
        if self.unknown:
            return 'UNKNOWN'
        statuses = []
        for world in self.worlds:
            refs = world.bindings.get(symbol, frozenset())
            if not refs:
                statuses.append('UNKNOWN')
                continue
            # Atomic per-world checks precede any update.
            updates = []
            for ref in refs:
                cell = world.cells.get(ref)
                if cell is None or not cell.valid:
                    statuses.append('UNKNOWN')
                    continue
                outcomes = {after for action,before,after in cell.contract.transitions
                            if action == event and before in cell.states}
                covered = {before for action,before,after in cell.contract.transitions if action == event}
                if not cell.states <= covered or not outcomes:
                    statuses.append('CONFLICT')
                    continue
                strong = len(refs) == 1 and cell.single
                updates.append((ref, frozenset(outcomes) if strong else cell.states | outcomes))
            if len(updates) != len(refs):
                for ref in refs:
                    if ref in world.cells:
                        world.cells[ref].valid = False
                continue
            for ref, states in updates:
                world.cells[ref].states = states
                self._invalidate_dependents(world, {ref}, relation='consumption')
                world.effects.append(Fact(node, phase, ref, event))
            statuses.append('PASS' if all(world.cells[r].valid for r in refs) else 'UNKNOWN')
        return 'UNKNOWN' if not statuses or 'UNKNOWN' in statuses else 'CONFLICT' if 'CONFLICT' in statuses else 'PASS'

    def invalidate(self, ref, *, relation='data'):
        if not self._owns(ref) or relation not in {'data', 'consumption'}:
            raise ValueError('invalid invalidation reference/relation')
        for world in self.worlds:
            if ref in world.cells:
                world.cells[ref].valid = False
                self._invalidate_dependents(world, {ref}, relation=relation)
        return 'UNKNOWN'

    def invalidate_all(self, reason):
        self.unknown, self.reason = True, reason
        for world in self.worlds:
            for cell in world.cells.values():
                cell.valid = False

    def obligation(self, identity, owner, *, node, phase, detail):
        if any(not isinstance(s, str) or not s for s in (identity, node, phase, detail)) or not self._owns(owner):
            raise ValueError('invalid obligation identity/owner')
        for world in self.worlds:
            if owner not in world.cells or identity in world.obligations:
                raise ValueError('obligation duplicate or owner absent')
        for world in self.worlds:
            world.obligations[identity] = Fact(node, phase, owner, detail)

    def transfer(self, identity, owner):
        if not self._owns(owner) or any(identity not in w.obligations or owner not in w.cells for w in self.worlds):
            raise ValueError('obligation or new owner absent')
        for world in self.worlds:
            old = world.obligations[identity]
            world.obligations[identity] = Fact(old.node, old.phase, owner, old.detail)

    def clone(self):
        """Independent worlds, same trusted allocation family and ID allocator."""
        child = object.__new__(StateLedger)
        child.__dict__ = dict(self.__dict__)
        child.versions = deepcopy(self.versions)
        child.worlds = [world.copy() for world in self.worlds]
        return child

    def fork(self, condition, outcome):
        if not isinstance(condition, str) or not condition or type(outcome) is not bool:
            raise ValueError('invalid branch condition')
        child = object.__new__(StateLedger)
        child.__dict__ = dict(self.__dict__)
        child.versions = deepcopy(self.versions)
        child.worlds = []
        for world in self.worlds:
            guards = dict(world.guards)
            if condition in guards and guards[condition] != outcome:
                continue
            copy = world.copy()
            guards[condition] = outcome
            copy.guards = tuple(sorted(guards.items()))
            child.worlds.append(copy)
        return child

    def join(self, other):
        if (not isinstance(other, StateLedger) or other._family is not self._family or
                other.versions != self.versions or other.max_worlds != self.max_worlds or other.max_objects != self.max_objects or
                other.max_states != self.max_states):
            raise ValueError('contexts cannot be joined')
        merged = object.__new__(StateLedger)
        merged.__dict__ = dict(self.__dict__)
        merged.versions = deepcopy(self.versions)
        merged.worlds = [w.copy() for w in self.worlds + other.worlds]
        merged.unknown = self.unknown or other.unknown
        if len(merged.worlds) > self.max_worlds:
            # Preserve all effects/obligations and dependencies; never select a
            # convenient branch. Precision is lost and further proof is UNKNOWN.
            summary = World()
            for alternative, world in enumerate(merged.worlds):
                for ref,cell in world.cells.items():
                    states = summary.cells[ref].states | cell.states if ref in summary.cells else cell.states
                    summary.cells[ref] = Cell(cell.contract, states, False, False)
                for name,refs in world.bindings.items():
                    summary.bindings[name] = summary.bindings.get(name, frozenset()) | refs
                summary.data |= world.data
                summary.consumption |= world.consumption
                summary.effects.extend(world.effects)
                for identity,fact in world.obligations.items():
                    summary.obligations[(alternative, world.guards, identity)] = fact
            merged.worlds = [summary]
            merged.invalidate_all('alternative budget exhausted')
        return merged

    def inspect(self, symbol):
        alternatives = []
        for world in self.worlds:
            refs = world.bindings.get(symbol, frozenset())
            alternatives.append({'guards': world.guards, 'references': refs,
                'states': {r: world.cells[r].states for r in refs if r in world.cells},
                'valid': bool(refs) and all(r in world.cells and world.cells[r].valid for r in refs)})
        return {'status': 'PASS' if alternatives and not self.unknown and all(a['valid'] for a in alternatives) else 'UNKNOWN',
                'alternatives': alternatives, 'reason': self.reason}

    def valid_context(self, versions):
        if versions != self.versions:
            self.invalidate_all('analysis context dependencies changed')
        return not self.unknown
