"""Outer teacher protocol adapter. Core Runtime/Validator/Scorer stay frozen."""
import copy
from pathlib import Path
from behavior_proto.shape import shape
from .common.schema import ROOT, canonical, digest, parse, schema, validate
from .common.storage import safe

VERSION = 'protocol-body-0.1.2'


def trusted_interface(spec):
    """Build an immutable BCS from operator declarations, never teacher output."""
    fid = 'fn:' + spec['function']
    params = [fid + '/sym:' + row['name'] for row in spec['params']]
    symbols = {fid + '/sym:' + row['name']: {'name': row['name'], 'type': copy.deepcopy(row['type'])}
               for row in spec['params'] + spec.get('locals', [])}
    if len(symbols) != len(spec['params']) + len(spec.get('locals', [])):
        raise ValueError('duplicate operator symbol')
    function = dict(name=spec['function'], kind='sync', symbols=symbols,
                    params=params, returns=copy.deepcopy(spec['returns']))
    bcs = {'functions': {fid: function}}
    return bcs


def assemble(contract, function, body):
    """Only replace a body's instructions. BCS/evidence are never merge inputs."""
    bcs = copy.deepcopy(contract['bir_context'])
    specs = bcs['functions']
    if len(specs) != 1:
        raise ValueError('single approved function required')
    fid, spec = next(iter(specs.items()))
    if (spec['name'] != function or digest(bcs) != contract['bir_bcs_sha256'] or
            digest(spec) != contract['bir_function_sha256']):
        raise ValueError('operator interface identity/hash mismatch')
    if not isinstance(body, list) or not body or len(canonical(body).encode()) > 65536:
        raise ValueError('bounded nonempty body required')
    rows = copy.deepcopy(body)
    counter = 0
    def annotate(items, depth=0):
        nonlocal counter
        if depth > 16:
            raise ValueError('body nesting limit')
        for row in items:
            if not isinstance(row, dict):
                raise ValueError('structured statement required')
            # IDs are deterministic tool metadata, not teacher evidence.
            row.pop('id', None)
            row['id'] = f'{fid}/op:body:{counter}'
            counter += 1
            if counter > 256:
                raise ValueError('body instruction limit')
            for field in ('then', 'else', 'body'):
                if field in row:
                    annotate(row[field], depth + 1)
    annotate(rows)
    bundle = dict(version='prototype-0.2', profile='python-3.12', bcs=bcs,
                  bir={fid: rows}, source_map={})
    shape(bundle)  # Existing structural grammar, no code execution or new ops.
    return bundle


def assemble_action(proposal, contracts):
    if proposal.get('version') != VERSION:
        validate('workspace_action_v012', proposal)
        plan = proposal.get('params', {}).get('plan', {})
        if plan.get('kind') == 'bir' and 'bundle' in plan:
            contract = contracts[proposal['target']]
            if digest(plan['bundle']['bcs']) != contract['bir_bcs_sha256']:
                raise ValueError('teacher cannot alter trusted BCS')
            if plan['bundle'].get('source_map'):
                raise ValueError('teacher cannot supply source evidence; use tool-owned metadata')
        return copy.deepcopy(proposal)
    validate('protocol_body_v012', proposal)
    target, params = proposal['target'], proposal['params']
    if contracts[target].get('body_supported') is False:
        raise ValueError('BIR body route is not supported by this configured interface')
    bundle = assemble(contracts[target], params['function'], params['body'])
    result = copy.deepcopy(proposal)
    result.update(version='workspace-0.1.2', params={'plan': {
        'kind': 'bir', 'function': params['function'], 'bundle': bundle}})
    validate('workspace_action_v012', result)
    return result


def projected_contracts(visible, contracts):
    result = copy.deepcopy(contracts)
    pending = dict(visible['nodes'])
    while pending:
        changed = False
        for key, node in list(pending.items()):
            if node['parent'] in pending:
                continue
            if key not in result:
                context = node.get('interface', {}).get('bir_context')
                parent = result.get(node['parent'], {})
                matches = [ref for ref in parent.get('subtasks', [])
                           if ref in contracts and context is not None
                           and contracts[ref].get('bir_context') == context]
                if len(matches) == 1:
                    result[key] = copy.deepcopy(contracts[matches[0]])
            del pending[key]
            changed = True
        if not changed:
            raise ValueError('cyclic projected task ownership')
    return result


def public_protocol(visible, contracts, *, examples=False):
    """Whitelist projection excludes gold, approvals, source implementations."""
    validate('workspace_context_v012', visible)
    view = copy.deepcopy(visible)
    interfaces = {}
    for key in visible['nodes']:
        contract = contracts.get(key, {})
        if contract.get('bir_context') is not None:
            interfaces[key] = dict(bcs=copy.deepcopy(contract['bir_context']),
                summary=contract.get('interface_summary', ''), body_supported=contract.get('body_supported', False))
    view['protocol'] = dict(version=VERSION, interfaces=interfaces, examples_enabled=examples)
    if examples:
        view['protocol']['example'] = parse((ROOT / 'examples/protocol-v012/body-example.json').read_text())
    safe(view)
    return view


class AssemblyPolicy:
    """Inject any authorized producer; preserve raw proposals before assembly.

    producer.propose receives a public view only. No Client/network is created.
    A producer may be an offline fixture or externally authorized live adapter.
    """
    def __init__(self, store, producer, contracts, *, examples=False, exact_fixture_domain=False):
        if hasattr(producer, 'client') and producer.client.store.root != store.root:
            raise ValueError('producer and Runtime must share the same budget/evidence Store')
        self.store, self.producer = store, producer
        self.contracts = copy.deepcopy(contracts)
        self.examples = examples
        self.exact_fixture_domain = exact_fixture_domain
        self.mode = getattr(producer, 'mode', 'mock')
        self.name = 'body-assembly-policy'
        self.fingerprint = digest(dict(contracts=contracts, examples=examples, fixture_domain=exact_fixture_domain,
            producer=getattr(producer, 'fingerprint', None),
            code=digest(Path(__file__).read_text()),
            response_schema=schema('protocol_action_v012'), body_schema=schema('protocol_body_v012'),
            prompt=(ROOT / 'prompts/protocol_action_v012.md').read_text(),
            example=(ROOT / 'examples/protocol-v012/body-example.json').read_text() if examples else None))

    def propose(self, visible, *, sample_id, candidate_index, call_index):
        view = public_protocol(visible, projected_contracts(visible, self.contracts), examples=self.examples)
        event = dict(sample_id=sample_id, context_ref=self.store.artifact(view),
                     mode=self.mode, examples=self.examples, status='REQUESTED', training_eligible=False)
        self.store.append('raw', 'protocol-request:' + sample_id, event)
        phase = 'producer'
        try:
            response = self.producer.propose(view, sample_id=sample_id,
                                             candidate_index=candidate_index, call_index=call_index)
            raw = response['data']
            event['proposal_ref'] = self.store.artifact(raw)
            phase = 'parser'
            proposal = parse(raw) if isinstance(raw, str) else raw
            phase = 'assembly'
            if (not isinstance(proposal, dict) or proposal.get('target') not in visible['nodes'] or
                    proposal.get('base_revision') != visible['base_revision'] or
                    set(proposal.get('obligations', [])) != set(visible['nodes'][proposal['target']]['obligations'])):
                raise ValueError('proposal target/revision/obligations differ from current context')
            assembled = assemble_action(proposal, projected_contracts(visible, self.contracts))
            event.update(status='ASSEMBLED', action_ref=self.store.artifact(assembled))
            plan = assembled.get('params', {}).get('plan', {})
            if assembled['action'] == 'IMPLEMENT' and plan.get('kind') == 'bir':
                from .adapters.validator import ValidatorAdapter
                bundle = plan.get('bundle') if 'bundle' in plan else self.store.read(plan['bundle_ref'])
                event['validation'] = ValidatorAdapter(self.store,
                    exact_fixture_domain=self.exact_fixture_domain).check(bundle)
                if event['validation']['gates']['enter_behavior'] == 'FAIL':
                    event['category'] = 'PROTOCOL_ERROR'
                elif event['validation']['gates']['enter_behavior'] == 'UNKNOWN':
                    event['category'] = 'VALIDATION_UNKNOWN'
            if hasattr(self.producer, 'receipt'):
                event['wire_receipt'] = self.producer.receipt(sample_id)
            self.store.append('raw', 'protocol-proposal:' + sample_id, event)
            return dict(response, data=assembled)
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            protocol_error = phase != 'producer' or str(error).startswith('invalid structured response')
            event.update(status='REJECTED', category='PROTOCOL_ERROR' if protocol_error else 'TOOL_UNAVAILABLE',
                         stage=phase, error_type=type(error).__name__)
            if hasattr(self.producer, 'receipt'):
                event['wire_receipt'] = self.producer.receipt(sample_id)
            self.store.append('raw', 'protocol-proposal:' + sample_id, event)
            raise ValueError('protocol proposal unavailable: ' + phase) from None


def capture_feedback(store, records):
    """Join Runtime's unchanged event to the actual proposal/context artifacts."""
    for record in records:
        sample_id = record['id']
        proposal = store.get('raw', 'protocol-proposal:' + sample_id)
        if proposal is None:
            continue
        value = dict(sample_id=sample_id, proposal=proposal, runtime_event_ref=store.artifact(record),
                     feedback=record.get('feedback'), after_ref=record.get('after_ref'), training_eligible=False)
        store.append('raw', 'protocol-feedback:' + sample_id, value)
