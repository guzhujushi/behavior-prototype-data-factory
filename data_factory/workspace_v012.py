"""Versioned Data Factory workspace; BIR/BCS and the legacy M3 remain unchanged."""
import copy

from .adapters.workspace import M3Workspace
from .common.schema import canonical, digest, validate
from .common.storage import safe
from .runner import _contains_evaluator_fields
from .retriever import tokenize

VERSION = 'workspace-0.1.2'
STAGES = {'BIND': 'bind', 'IMPLEMENT': 'implement', 'VERIFY': 'verify',
          'CLOSE': 'close', 'DECOMPOSE': 'decompose'}


def normalized(text):
    return ' '.join(text.casefold().split())


def semantic_text(text):
    # Deterministic lexical equivalence only; no claim of general NL entailment.
    return ' '.join(sorted(set(tokenize(text)) - {'a', 'an', 'the', 'please'}))


def semantic_plan(plan):
    """Alpha-normalize step labels; preserve operation, wiring and constants."""
    result = copy.deepcopy(plan)
    names = {step['id']: str(index) for index, step in enumerate(result.get('steps', []))}
    def rename(ref):
        if 'step' in ref:
            ref['step'] = names.get(ref['step'], ref['step'])
    for step in result.get('steps', []):
        step['id'] = names[step['id']]
        for ref in step['args']:
            rename(ref)
    if 'output' in result:
        rename(result['output'])
    return digest(result)


class QueryRegistry:
    """Operator-owned read-only sources/aliases; model text never supplies facts."""
    def __init__(self, sources=None, aliases=None):
        self.sources = dict(sources or {})
        self.aliases = {semantic_text(k): v for k, v in (aliases or {}).items()}
        self.reads = 0

    def identity(self, query):
        if query in self.sources:
            return query
        return self.aliases.get(semantic_text(query), normalized(query))

    @property
    def fingerprint(self):
        entries = {}
        for key, source in self.sources.items():
            if callable(source):
                code = getattr(source, '__code__', None)
                entries[key] = dict(type=type(source).__module__ + '.' + type(source).__qualname__,
                    identity=getattr(source, 'fingerprint', getattr(source, 'name', None)),
                    code=code.co_code.hex() if code else None)
            else:
                entries[key] = source
        return digest(dict(sources=entries, aliases=self.aliases))

    def read(self, key):
        self.reads += 1
        entry = self.sources.get(key)
        if entry is None:
            return dict(status='UNKNOWN', reason='no registered source')
        try:
            result = entry() if callable(entry) else copy.deepcopy(entry)
            if not isinstance(result, dict) or not {'value', 'source', 'revision', 'status'} <= result.keys():
                return dict(status='UNKNOWN', reason='source returned no attributable observation')
            if not result['source'] or not result['revision'] or result['status'] not in {'PASS', 'UNKNOWN', 'FAIL'}:
                return dict(status='UNKNOWN', reason='invalid source identity/status')
            if _contains_evaluator_fields(result):
                return dict(status='UNKNOWN', reason='evaluator fields are not visible facts')
            safe(result)
            return result
        except (OSError, ValueError, TypeError) as error:
            from .common.feedback import failure
            return dict(status='UNKNOWN', **failure(error, 'query.read', 'INFRASTRUCTURE_ERROR'))


class Workspace(M3Workspace):
    """Node graph with transactional proposals and append-only observations/history.

    C3 is mechanical requirement-ID preservation, not a proof of NL entailment.
    Unknown topology semantics stay obligations; they are never inferred as PASS.
    """
    def __init__(self, store, task, base_revision, *, context, executor, queries=None):
        if _contains_evaluator_fields(task) or _contains_evaluator_fields(context):
            raise ValueError('evaluator data cannot enter workspace context')
        obligations = task.get('obligations', ['root'])
        if not isinstance(obligations, list) or any(not isinstance(o, str) or not o for o in obligations):
            raise ValueError('mandatory obligations must be nonempty string IDs')
        root = dict(target=task['target'], description=task['description'],
                    obligations=list(task.get('obligations', ['root'])),
                    unknowns=[], permissions=list(task.get('permissions', [])), catalog=task.get('catalog', []))
        if not root['obligations'] or len(root['obligations']) != len(set(root['obligations'])):
            raise ValueError('root needs unique mandatory obligations')
        super().__init__(root, base_revision=base_revision, context=context)
        self.store, self.executor = store, executor
        self.spec_level = task.get('spec_level', 0)
        self.public_requirements = task.get('public_requirements', [])
        self.retriever = None
        self.source_slicing = None
        self.queries = queries or QueryRegistry()
        self.checkpoints = {}
        node = self._node(root['target'], root['description'], None, root['obligations'], [])
        self.state.update(version=VERSION, root=root['target'], nodes={node['id']: node},
                          facts={}, queries={}, observations=[], history=[], failures=[],
                          unknown_records={}, checkpoints={}, scheduling={},
                          identities={node['id']: digest([node['description'], None, node['obligations']])})
        for index, raw in enumerate(task.get('unknowns', [])):
            item = dict(raw) if isinstance(raw, dict) else dict(subject=raw)
            key = item.get('id', f'initial:{index}')
            necessity = item.get('necessity', 'UNDETERMINED')
            owner = item.get('owner_node', node['id'])
            if necessity not in {'REQUIRED', 'OPTIONAL', 'UNDETERMINED'} or owner != node['id']:
                raise ValueError('invalid initial unknown ownership/necessity')
            kind = item.get('kind', 'INPUT')
            default_stages = [] if necessity == 'OPTIONAL' else ['close'] if kind == 'VERIFICATION' else ['bind', 'implement', 'verify', 'close']
            stages = item.get('stages', default_stages)
            if not set(stages) <= set(STAGES.values()):
                raise ValueError('invalid blocking stage')
            self.state['unknown_records'][key] = dict(id=key, subject=item.get('subject', key),
                owner_node=owner, necessity=necessity, kind=kind,
                requirement_refs=list(item.get('requirement_refs', root['obligations'])),
                stages=list(stages), status='UNKNOWN')
        safe(self.state)

    @staticmethod
    def _node(key, description, parent, obligations, dependencies):
        return dict(id=key, description=description, parent=parent, obligations=list(obligations),
                    depends_on=list(dependencies), children=[], status='OPEN', generation=0,
                    bindings={}, implementation=None, verification=None)

    def fork(self):
        result = copy.copy(self)
        result.state = copy.deepcopy(self.state)
        result.checkpoints = copy.deepcopy(self.checkpoints)
        result.seen = set(self.seen)
        result.executor = copy.copy(self.executor)
        result.executor.contracts = copy.deepcopy(self.executor.contracts)
        if hasattr(self.executor, 'cases'):
            result.executor.cases = copy.deepcopy(self.executor.cases)
        return result

    def snapshot(self):
        return dict(state=copy.deepcopy(self.state), checkpoints=copy.deepcopy(self.checkpoints),
                    seen=sorted(self.seen))

    def restore(self, snapshot):
        if snapshot['state']['version'] != VERSION or snapshot['state']['root'] != self.state['root']:
            raise ValueError('checkpoint belongs to another workspace')
        self.state = copy.deepcopy(snapshot['state'])
        self.checkpoints = copy.deepcopy(snapshot['checkpoints'])
        self.seen = set(snapshot['seen'])
        self._contracts_from_nodes()

    def _contracts_from_nodes(self):
        if not hasattr(self.executor, 'base_contracts'):
            return
        self.executor.contracts = copy.deepcopy(self.executor.base_contracts)
        self.executor.cases = copy.deepcopy(self.executor.base_cases)
        for key, node in self.state['nodes'].items():
            ref = node.get('contract_ref')
            if ref:
                self.executor.contracts[key] = copy.deepcopy(self.executor.base_contracts[ref])
                self.executor.cases[key] = copy.deepcopy(self.executor.base_cases.get(ref, {}))

    def task_frontier(self):
        """HTN postorder: leaves first, parent integration only after children close."""
        ready, waiting = [], []
        def visit(key):
            node = self.state['nodes'][key]
            if node['status'] == 'CLOSED':
                return
            if any(self.state['nodes'][dep]['status'] != 'CLOSED' for dep in node['depends_on']):
                waiting.append(key)
                return
            children = [child for child in node['children'] if self.state['nodes'][child]['status'] != 'CLOSED']
            if children:
                for child in children:
                    visit(child)
                waiting.append(key)
            else:
                (waiting if self.state.get('scheduling', {}).get(key, {}).get('deferred_at') == self.node_signature(key)
                 else ready).append(key)
        visit(self.state['root'])
        ready.sort(key=lambda key: self.state.get('scheduling', {}).get(key, {}).get('stalls', 0))
        return dict(ready=ready, waiting=waiting, active=ready[0] if ready else None)

    def node_signature(self, key):
        node = self.state['nodes'][key]
        return digest([node, self._stamp(key), self.executor.fingerprint(key),
                       [f for f in self.state['facts'].values() if f['owner_node'] in self.ancestors(key)]])

    def next_actions(self, key):
        node = self.state['nodes'][key]
        if node['status'] == 'VERIFIED':
            return ['CLOSE']
        if any(binding['status'] == 'STALE' for binding in node['bindings'].values()):
            return ['BIND', 'IMPLEMENT', 'REQUIRE', 'BACKTRACK']
        if node['implementation'] and (
                node['implementation']['dependency'] != self.executor.fingerprint(key) or
                any(not any(f['query'] == q and f['revision'] == revision and f['status'] == 'PASS'
                            for f in self.state['facts'].values())
                    for q, revision in node['implementation'].get('fact_dependencies', {}).items())):
            return ['IMPLEMENT', 'REQUIRE', 'BACKTRACK']
        if node['verification'] and node['verification']['status'] == 'FAIL':
            return ['IMPLEMENT', 'BACKTRACK', 'REQUIRE']
        if node['implementation']:
            return ['VERIFY', 'IMPLEMENT', 'REQUIRE', 'BACKTRACK']
        if node['bindings']:
            return ['IMPLEMENT', 'BIND', 'REQUIRE', 'BACKTRACK']
        return ['REQUIRE', 'BIND', 'IMPLEMENT', 'DECOMPOSE', 'DEFER']

    def decision(self):
        """Rebuild the Context Slice and catalog for the actual active task."""
        view = self.visible()
        active = view['frontier']['active']
        if active:
            from .runner import normalize_slice_context
            node = self.state['nodes'][active]
            context = normalize_slice_context(dict(target=active, description=node['description']), self.source_slicing)
            view['context_slice']['source_context'] = context
            if context['used'] == 'full':
                view['context_slice']['inherited_source_context'] = self.state['context']
        if active and self.retriever is not None:
            from .retrieval_v012 import CompatibleRetriever
            retrieval = CompatibleRetriever(self.executor, top_k=self.retriever.top_k,
                                             min_score=self.retriever.min_score)
            view['catalog'], view['retrieval'] = retrieval.for_node(active, self.state['nodes'][active]['description'])
        return view

    def ancestors(self, key):
        result = []
        while key is not None:
            result.append(key)
            key = self.state['nodes'][key]['parent']
        return result

    def descendants(self, key):
        result, pending = set(), [key]
        while pending:
            item = pending.pop()
            if item in result:
                continue
            result.add(item)
            pending.extend(self.state['nodes'][item]['children'])
        return result

    def blockers(self, key, kind):
        stage = STAGES.get(kind)
        if stage is None:
            return []
        owners = set(self.ancestors(key))
        return [u['id'] for u in self.state['unknown_records'].values()
                if u['owner_node'] in owners and u['status'] != 'PASS'
                and ((kind == 'CLOSE' and u['necessity'] != 'OPTIONAL') or stage in u['stages'])]

    def _stamp(self, key):
        node = self.state['nodes'][key]
        related = node['children'] + node['depends_on']
        return digest(dict(service=self.executor.fingerprint(key), generation=node['generation'],
            implementation=node['implementation'], bindings=node['bindings'],
            facts={k: v for k, v in self.state['facts'].items() if v['owner_node'] in self.ancestors(key)},
            related={k: {f: self.state['nodes'][k][f] for f in
                          ('generation', 'status', 'implementation', 'verification')} for k in related}))

    def _invalidate(self, keys):
        for key in keys:
            node = self.state['nodes'][key]
            if node['verification']:
                node['verification']['status'] = 'STALE'
                node['status'] = 'IMPLEMENTED' if node['implementation'] else 'OPEN'
                for binding in node['bindings'].values():
                    if binding['status'] == 'Verified':
                        binding['status'] = 'Implemented' if node['implementation'] else 'Bound'
        if self.state['nodes'][self.state['root']]['status'] != 'CLOSED':
            self.state['phase'] = 'open'

    def refresh(self):
        """Reliable changed observations survive even if they refute a candidate."""
        previous = digest(self.state)
        for fact_id, fact in list(self.state['facts'].items()):
            observed = self.queries.read(fact['query'])
            if observed.get('status') != 'PASS':
                fact['status'] = 'STALE'
            elif (observed['revision'], digest(observed['value']), observed['source'], 'PASS') != (fact['revision'], digest(fact['value']), fact['source'], fact['status']):
                fact.update(value=observed['value'], revision=observed['revision'], source=observed['source'], status='PASS')
                self.state['observations'].append(dict(fact_id=fact_id, observation=observed))
            unknown = self.state['unknown_records'].get(fact_id)
            if unknown:
                unknown['status'] = fact['status']
        self._invalidate_changed()
        if previous != digest(self.state):
            self.state['revision'] = digest(['observation-refresh', previous, self.state])

    def _invalidate_changed(self):
        # Children first; dependency edges may require several passes. No global
        # workspace revision in evidence stamps: unrelated siblings stay fresh.
        for _ in range(len(self.state['nodes']) + 1):
            changed = False
            for key in sorted(self.state['nodes'], key=lambda k: -len(self.ancestors(k))):
                node = self.state['nodes'][key]
                for binding in node['bindings'].values():
                    if binding['dependency'] != self.executor.fingerprint(key):
                        binding['status'] = 'STALE'
                if node['verification'] and node['verification']['status'] != 'STALE':
                    if node['verification']['stamp'] != self._stamp(key):
                        self._invalidate([key])
                        changed = True
            if not changed:
                break

    def visible(self):
        nodes = {}
        for key, node in self.state['nodes'].items():
            contract = self.executor.contracts.get(key, {})
            nodes[key] = dict(id=key, description=node['description'], parent=node['parent'],
                obligations=node['obligations'], depends_on=node['depends_on'], children=node['children'],
                status=node['status'], primitives={k: v['status'] for k, v in node['bindings'].items()},
                implementation_present=node['implementation'] is not None,
                verification_status=node['verification']['status'] if node['verification'] else 'NOT_RUN',
                interface={k: contract[k] for k in ('inputs', 'output', 'bir_context') if k in contract},
                subtask_interfaces=[dict(ref=ref, **{k: self.executor.contracts.get(ref, {}).get(k)
                                                     for k in ('description', 'inputs', 'output')})
                                    for ref in contract.get('subtasks', [])],
                blocking_by_action={kind: self.blockers(key, kind) for kind in STAGES})
        checkpoints = {ref: dict(owner=cp['owner'], source_revision=cp['source_revision'],
            nodes={key: dict(status=n['status'], children=n['children'], primitives=list(n['bindings']))
                   for key, n in cp['nodes'].items()})
            for ref, cp in self.checkpoints.items() if cp['owner'] in nodes}
        view = dict(version=VERSION, root=self.state['root'], base_revision=self.state['revision'],
                    nodes=nodes, unknowns=list(self.state['unknown_records'].values()),
                    facts=self.state['facts'], catalog=self.state['catalog'],
                    checkpoints=checkpoints, permissions=self.state['permissions'])
        frontier = self.task_frontier()
        active = frontier['active']
        lineage = self.ancestors(active) if active else []
        view.update(frontier=frontier, active_target=active, spec_level=self.spec_level,
                    public_requirements=self.public_requirements,
                    context_slice=dict(target=active, ancestors=lineage,
                        description=nodes[active]['description'] if active else None,
                        facts={k: f for k, f in self.state['facts'].items() if f['owner_node'] in lineage},
                        source_context=self.state['context'],
                        last_failed_candidate=next((copy.deepcopy(row) for row in reversed(self.state['history'])
                                                    if row['feedback']['gate'] != 'PASS'), None)),
                    next_actions=self.next_actions(active) if active else [],
                    recent_feedback=self.state['history'][-3:],
                    recovery=self.state.get('scheduling', {}))
        if _contains_evaluator_fields(view):
            raise ValueError('evaluator fields in projection')
        from .common.feedback import public_feedback
        return public_feedback(view)

    def checkpoint(self, key):
        subtree = {k: copy.deepcopy(self.state['nodes'][k]) for k in sorted(self.descendants(key))}
        value = dict(owner=key, nodes=subtree, source_revision=self.state['revision'])
        ref = self.store.artifact(value)
        self.checkpoints[ref] = value
        self.state['checkpoints'][ref] = key
        return ref

    def _query(self, node, query):
        key = self.queries.identity(query)
        owners = self.ancestors(node['id'])
        owner = next((u['owner_node'] for u in self.state['unknown_records'].values()
                      if u['owner_node'] in owners and self.queries.identity(u['subject']) == key), node['id'])
        registered = key in self.queries.sources
        if registered and key not in self.state['permissions']:
            return dict(gate='FAIL', reason='query source is not authorized', category='PERMISSION')
        observation = self.queries.read(key)
        stamp = digest([self.executor.fingerprint(owner), key, observation])
        query_id = digest([owner, key])
        previous = self.state['queries'].get(query_id)
        if previous and previous['stamp'] == stamp:
            fact = self.state['facts'].get(query_id)
            if fact is None or fact['status'] == 'PASS':
                return dict(gate='PASS' if fact else 'UNKNOWN',
                            reason='reuse existing attributed fact' if fact else 'source still unavailable; choose another ready task',
                            duplicate_query=True, reused_fact=query_id if fact else None)
        self.state['observations'].append(dict(query_id=query_id, observation=observation))
        self.state['queries'][query_id] = dict(query=key, owner_node=owner, stamp=stamp)
        self.state['unknown_records'].setdefault(query_id, dict(id=query_id, subject=key,
            owner_node=owner, necessity='REQUIRED', kind='INPUT', requirement_refs=list(node['obligations']),
            stages=['bind', 'implement', 'verify', 'close'], status='UNKNOWN'))
        gain = 0
        if observation.get('status') == 'PASS':
            self.state['facts'][query_id] = dict(owner_node=owner, query=key,
                value=observation['value'], source=observation['source'], revision=observation['revision'], status='PASS')
            self.state['unknown_records'][query_id]['status'] = 'PASS'
            # Only a matching, operator-owned unknown is resolved, never all unknowns.
            for unknown in self.state['unknown_records'].values():
                if unknown['owner_node'] in owners and self.queries.identity(unknown['subject']) == key:
                    if unknown['status'] != 'PASS':
                        gain += 1
                    unknown['status'] = 'PASS'
            gain += 1 if previous is None else 0
        return dict(gate='PASS' if observation.get('status') == 'PASS' else 'UNKNOWN', reason='observation recorded' if gain else 'query pending; no fact assumed',
                    query_id=query_id, information_gain=gain, observation_status=observation.get('status', 'UNKNOWN'))

    def _decompose(self, node, children):
        if node['children']:
            return dict(gate='UNKNOWN', reason='decomposition already selected; backtrack for alternatives', duplicate_decomposition=True)
        ids = [c['id'] for c in children]
        if len(set(ids)) != len(ids) or set(ids) & set(self.state['nodes']):
            return dict(gate='FAIL', reason='child IDs collide')
        if len({semantic_text(c['description']) for c in children}) != len(children):
            return dict(gate='FAIL', reason='duplicate child meanings')
        for child in children:
            ref = child.get('contract_ref')
            if ref and (ref not in self.executor.contracts or
                        ref not in self.executor.contracts.get(node['id'], {}).get('subtasks', [])):
                return dict(gate='UNKNOWN', reason='child contract is not an operator-approved subtask interface')
            identity = digest([child['description'], node['id'], child['obligations']])
            if child['id'] in self.state['identities'] and self.state['identities'][child['id']] != identity:
                return dict(gate='FAIL', reason='stable node ID reused for different requirements')
        required = set(node['obligations'])
        if set().union(*(set(c['obligations']) for c in children)) != required:
            return dict(gate='FAIL', reason='decomposition must preserve every parent requirement')
        graph = {}
        for child in children:
            if not set(child['obligations']) <= required or not set(child.get('depends_on', [])) <= set(ids) - {child['id']}:
                return dict(gate='FAIL', reason='invalid requirement/dependency edge')
            graph[child['id']] = set(child.get('depends_on', []))
        pending = dict(graph)
        while pending:
            ready = [k for k, v in pending.items() if not v & pending.keys()]
            if not ready:
                return dict(gate='FAIL', reason='cyclic child dependencies')
            for key in ready:
                del pending[key]
        for child in children:
            self.state['identities'][child['id']] = digest([child['description'], node['id'], child['obligations']])
            self.state['nodes'][child['id']] = self._node(child['id'], child['description'], node['id'],
                                                         child['obligations'], child.get('depends_on', []))
            if child.get('contract_ref'):
                self.state['nodes'][child['id']]['contract_ref'] = child['contract_ref']
        self._contracts_from_nodes()
        node['children'] = ids
        node['generation'] += 1
        node['status'] = 'DECOMPOSED'
        return dict(gate='PASS', reason='necessary child mapping retained; semantic entailment unverified')

    def _perform(self, action):
        node = self.state['nodes'][action['target']]
        kind, params = action['action'], action['params']
        if kind in {'REQUIRE', 'CLARIFY'}:
            return self._query(node, params['query'])
        if kind == 'DECOMPOSE':
            return self._decompose(node, params['children'])
        if kind == 'BIND':
            identifier = params['primitive']
            # Retrieval is a proposal only; an explicitly named registry ID can
            # also be checked directly, without a ceremonial decomposition.
            result = self.executor.bind(node['id'], identifier)
            if result['status'] != 'PASS':
                return dict(gate=result['status'], reason=result['reason'], binding=result)
            if identifier in node['bindings'] and node['bindings'][identifier]['status'] != 'STALE':
                return dict(gate='UNKNOWN', reason='binding already exists', duplicate_binding=True)
            node['bindings'][identifier] = dict(result, status='Bound')
            node['generation'] += 1
            node['status'] = 'BOUND'
            return dict(gate='PASS', reason='contract-compatible binding established', effective_bindings=1)
        if kind == 'IMPLEMENT':
            proposed = semantic_plan(params['plan'])
            if (node['implementation'] and node['implementation'].get('proposal_semantics') == proposed
                    and node['implementation']['dependency'] == self.executor.fingerprint(node['id'])
                    and all(any(f['query'] == q and f['revision'] == revision and f['status'] == 'PASS'
                                for f in self.state['facts'].values())
                            for q, revision in node['implementation'].get('fact_dependencies', {}).items())):
                return dict(gate='PASS', reason='reuse existing implementation; proceed to independent VERIFY', duplicate_action=True)
            for step in params['plan'].get('steps', []):
                owner = step.get('binding_node', node['id'])
                if owner != node['id'] and (owner not in self.descendants(node['id'])
                                           or self.state['nodes'][owner]['status'] != 'CLOSED'):
                    return dict(gate='FAIL', reason='cross-node binding must belong to a closed descendant')
            if hasattr(self.executor, 'base_contracts'):
                facts = {k: f for k, f in self.state['facts'].items() if f['owner_node'] in self.ancestors(node['id'])}
                result = self.executor.prepare(node['id'], params['plan'], self.state['nodes'], facts=facts)
            else:
                result = self.executor.prepare(node['id'], params['plan'], self.state['nodes'])
            if result['status'] != 'PASS':
                return dict(gate=result['status'], reason=result['reason'], preparation=result,
                            stage=result.get('stage', 'implementation.prepare'), category=result.get('category',
                            'STATIC_SEMANTIC_ERROR' if result['status'] == 'FAIL' else 'REASONABLE_UNKNOWN'))
            node['implementation'] = result
            node['implementation']['proposal_semantics'] = proposed
            node['generation'] += 1
            node['status'] = 'IMPLEMENTED'
            for owner, identifier in result.get('used_bindings', []):
                if owner == node['id']:
                    node['bindings'][identifier]['status'] = 'Implemented'
            return dict(gate='PASS', reason='implementation prepared; independent verification pending')
        if kind == 'VERIFY':
            if not node['implementation']:
                return dict(gate='UNKNOWN', reason='no implementation artifact')
            if any(self.state['nodes'][k]['status'] != 'CLOSED' for k in node['children']):
                return dict(gate='UNKNOWN', reason='required children not closed')
            owners = set(self.ancestors(node['id'])) | self.descendants(node['id']) | set(node['depends_on'])
            facts = {k: f for k, f in self.state['facts'].items() if f['owner_node'] in owners}
            result = self.executor.verify(node['id'], node['implementation'], node['obligations'], facts=facts)
            if (result['status'] == 'PASS' and
                    (result.get('executed') is not True or
                     not set(node['obligations']) <= set(result.get('obligations', [])))):
                result = dict(result, status='UNKNOWN', reason='independent execution/obligation coverage incomplete')
            # Verification may produce a real counterexample. Keep the artifact
            # and failed verification, rather than deleting the candidate.
            node['verification'] = dict(result, stamp=self._stamp(node['id']))
            if result['status'] == 'PASS' and result.get('executed') is True:
                node['status'] = 'VERIFIED'
                for unknown in self.state['unknown_records'].values():
                    if (unknown['owner_node'] == node['id'] and unknown['kind'] == 'VERIFICATION'
                            and set(unknown['requirement_refs']) <= set(result['obligations'])):
                        unknown['status'] = 'PASS'
                for owner, identifier in node['implementation'].get('used_bindings', []):
                    if owner == node['id']:
                        node['bindings'][identifier]['status'] = 'Verified'
                node['verification']['stamp'] = self._stamp(node['id'])
                return dict(gate='PASS', reason='independent finite-case evidence recorded', obligation_progress=len(node['obligations']))
            return dict(gate='FAIL' if result['status'] == 'FAIL' else 'UNKNOWN', reason=result['reason'] if 'reason' in result else 'independent case failure',
                        stage=result.get('stage', 'verification'),
                        category=result.get('category', 'BUSINESS_ERROR' if result.get('executed') and result['status'] == 'FAIL' else 'REASONABLE_UNKNOWN'),
                        verification=result)
        if kind == 'CLOSE':
            verification = node['verification']
            if not node['implementation'] or node['status'] not in {'VERIFIED', 'CLOSED'}:
                return dict(gate='UNKNOWN', reason='implementation and independent verification are required')
            if any(self.state['nodes'][k]['status'] != 'CLOSED' for k in node['children']):
                return dict(gate='UNKNOWN', reason='required child remains open')
            if not verification or verification.get('status') != 'PASS' or verification.get('executed') is not True:
                return dict(gate='UNKNOWN', reason='current independent evidence missing or STALE')
            if verification['stamp'] != self._stamp(node['id']) or not set(node['obligations']) <= set(verification.get('obligations', [])):
                return dict(gate='UNKNOWN', reason='evidence freshness/obligation coverage failed')
            node['status'] = 'CLOSED'
            if node['id'] == self.state['root']:
                self.state['phase'] = 'closed'
            return dict(gate='PASS', reason='node closed with current implementation and evidence',
                        terminal='PASS' if node['id'] == self.state['root'] else 'UNKNOWN')
        if kind == 'BACKTRACK':
            checkpoint = self.checkpoints.get(params['checkpoint'])
            if not checkpoint or checkpoint['owner'] != node['id']:
                return dict(gate='FAIL', reason='checkpoint is not owned by this node')
            old_ids = self.descendants(node['id'])
            restored = copy.deepcopy(checkpoint['nodes'])
            for key in old_ids:
                del self.state['nodes'][key]
            self.state['nodes'].update(restored)
            self._contracts_from_nodes()
            # Observations and unknowns remain, but removed nodes' obligations
            # are conservatively attached to the surviving owner.
            for unknown in self.state['unknown_records'].values():
                if unknown['owner_node'] in old_ids - restored.keys():
                    unknown['owner_node'] = node['id']
            for fact in self.state['facts'].values():
                if fact['owner_node'] in old_ids - restored.keys():
                    fact['owner_node'] = node['id']
            self.state['nodes'][node['id']]['generation'] += 1
            self._invalidate(restored.keys())
            return dict(gate='PASS', reason='candidate rolled back; facts/failures/attempts/budget retained')
        return dict(gate='UNKNOWN', reason='node deferred; independent nodes may continue')

    def apply(self, action):
        self.refresh()
        before = copy.deepcopy(self.state)
        try:
            if _contains_evaluator_fields(action):
                raise ValueError('evaluator fields in proposed action')
            validate('workspace_action_v012', action)
            node = self.state['nodes'].get(action['target'])
            if (not node or action['base_revision'] != self.state['revision']
                    or set(action['obligations']) != set(node['obligations'])):
                feedback = dict(gate='FAIL', reason='target, revision or mandatory obligations differ')
            elif node['status'] == 'CLOSED' and action['action'] != 'BACKTRACK':
                feedback = dict(gate='FAIL', reason='node already closed')
            elif (action['action'] not in {'REQUIRE', 'CLARIFY', 'BACKTRACK'} and node['children']
                  and any(self.state['nodes'][k]['status'] != 'CLOSED' for k in node['children'])):
                feedback = dict(gate='UNKNOWN', reason='schedule unfinished children before parent integration',
                                duplicate_decomposition=action['action'] == 'DECOMPOSE')
            elif self.blockers(node['id'], action['action']):
                feedback = dict(gate='UNKNOWN', reason='action-specific unresolved obligation',
                                blockers=self.blockers(node['id'], action['action']))
            elif (action['action'] in {'BIND', 'IMPLEMENT', 'VERIFY', 'CLOSE'}
                  and any(self.state['nodes'][k]['status'] != 'CLOSED' for k in node['depends_on'])):
                feedback = dict(gate='UNKNOWN', reason='required dependency node not closed')
            else:
                key = digest([action['target'], action['action'], action['params'], node['generation'],
                              node['status'], node['verification'], self._stamp(node['id']),
                              self.executor.fingerprint(node['id']), self.state['facts']])
                if key in self.seen and action['action'] not in {'REQUIRE', 'CLARIFY', 'VERIFY'}:
                    feedback = dict(gate='UNKNOWN', reason='same alternative already attempted under these dependencies', duplicate_action=True,
                                    duplicate_decomposition=action['action'] == 'DECOMPOSE')
                else:
                    self.seen.add(key)
                    self.checkpoint(node['id'])
                    feedback = self._perform(action)
                    self._invalidate_changed()
        except (KeyError, IndexError, TypeError, ValueError) as error:
            # No partial structural changes on malformed input. Observations
            # acquired by a successful query remain attributable in its event.
            self.state = before
            from .common.feedback import failure
            feedback = dict(gate='FAIL', **failure(error, 'workspace.transition'))
        if feedback['gate'] != 'PASS':
            verification = feedback.get('verification', {})
            feedback.setdefault('stage', 'workspace.' + str(action.get('action', 'schema') if isinstance(action, dict) else 'schema').lower())
            feedback.setdefault('category', 'BUSINESS_ERROR' if verification.get('executed') and verification.get('status') == 'FAIL' else
                                'REASONABLE_UNKNOWN' if feedback['gate'] == 'UNKNOWN' else 'PROTOCOL_ERROR')
        target = action.get('target') if isinstance(action, dict) else None
        if target in self.state['nodes']:
            # Local recovery changes scheduling/feedback, never invents an answer,
            # successful binding or implementation. Independent nodes can continue.
            entry = self.state.setdefault('scheduling', {}).setdefault(target, {'stalls': 0})
            unchanged = before['nodes'].get(target) == self.state['nodes'][target]
            stalled = unchanged and not feedback.get('information_gain')
            entry['stalls'] = entry['stalls'] + 1 if stalled else 0
            if action.get('action') == 'DEFER' or entry['stalls'] >= 2:
                entry['deferred_at'] = self.node_signature(target)
            elif not stalled:
                entry.pop('deferred_at', None)
            feedback.update(active_target=self.task_frontier()['active'],
                            next_actions=self.next_actions(target),
                            recovery='defer-local-and-schedule-ready-task' if entry.get('deferred_at') else 'continue-local',
                            state_changed=not unchanged)
        self.state['history'].append(dict(action=copy.deepcopy(action), feedback=copy.deepcopy(feedback)))
        if feedback['gate'] != 'PASS':
            self.state['failures'].append(dict(node=action.get('target') if isinstance(action, dict) else None,
                status=feedback['gate'], category=feedback.get('category', 'REASONABLE_UNKNOWN'),
                reason=feedback['reason'], diagnostic=copy.deepcopy(feedback), business_counterexample=bool(feedback.get('verification', {}).get('executed'))))
        after = copy.deepcopy(self.state)
        self.state = before
        self._commit(action, feedback, after)
        return feedback
