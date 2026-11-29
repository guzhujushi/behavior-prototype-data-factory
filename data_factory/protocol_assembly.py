"""Outer teacher protocol adapter. Core Runtime/Validator/Scorer stay frozen."""
import copy
from pathlib import Path
from behavior_proto.shape import shape
from .common.schema import ROOT, canonical, digest, parse, schema, validate
from .common.storage import safe
from .common.feedback import ConstraintError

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
    def annotate(items, depth=0, path="params.body"):
        nonlocal counter
        if depth > 16:
            raise ConstraintError('body nesting limit', field=path, actual=depth, expected='depth <= 16')
        if not isinstance(items, list):
            raise ConstraintError('statement sequence required', field=path, actual=items, expected='list')
        for index, row in enumerate(items):
            if not isinstance(row, dict):
                raise ConstraintError('structured statement required', field=path + '[' + str(index) + ']', actual=row, expected='object')
            # IDs are deterministic tool metadata, not teacher evidence.
            row.pop('id', None)
            row['id'] = f'{fid}/op:body:{counter}'
            counter += 1
            if counter > 256:
                raise ValueError('body instruction limit')
            for field in ('then', 'else', 'body'):
                if field in row:
                    annotate(row[field], depth + 1, path + '[' + str(index) + '].' + field)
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
    from .common.feedback import public_feedback
    view = public_feedback(visible)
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
        previous = self.store.get('raw', 'protocol-proposal:' + sample_id)
        if previous is not None:
            if previous['context_ref'] != event['context_ref']:
                raise ValueError('sample ID reused with different context')
            if previous['status'] == 'ASSEMBLED':
                return dict(self.store.read(previous['response_ref']), data=self.store.read(previous['action_ref']), replay=True)
            from .common.feedback import ProposalError
            raise ProposalError({k: previous[k] for k in ('stage', 'category', 'reason', 'error_type', 'context_ref', 'proposal_ref', 'details', 'public_response_id', 'request_id') if k in previous})
        phase = 'producer'
        try:
            response = self.producer.propose(view, sample_id=sample_id,
                                             candidate_index=candidate_index, call_index=call_index)
            raw = response['data']
            event['proposal_ref'] = self.store.artifact(raw)
            phase = 'parser'
            proposal = parse(raw) if isinstance(raw, str) else raw
            phase = 'assembly'
            if not isinstance(proposal, dict):
                raise ConstraintError('proposal object required', field='$', actual=proposal, expected='object')
            if proposal.get('target') not in visible['nodes']:
                raise ConstraintError('unknown target', field='target', actual=proposal.get('target'), expected=list(visible['nodes']))
            for field, expected in (('base_revision', visible['base_revision']),
                                    ('obligations', visible['nodes'][proposal['target']]['obligations'])):
                actual = proposal.get(field)
                equal = (isinstance(actual, list) and set(actual) == set(expected)) if field == 'obligations' else actual == expected
                if not equal:
                    raise ConstraintError('proposal differs from current context', field=field, actual=actual, expected=expected)
            assembled = assemble_action(proposal, projected_contracts(visible, self.contracts))
            event.update(status='ASSEMBLED', action_ref=self.store.artifact(assembled), response_ref=self.store.artifact(response))
            plan = assembled.get('params', {}).get('plan', {})
            if assembled['action'] == 'IMPLEMENT' and plan.get('kind') == 'bir':
                from .adapters.validator import ValidatorAdapter
                bundle = plan.get('bundle') if 'bundle' in plan else self.store.read(plan['bundle_ref'])
                event['validation'] = ValidatorAdapter(self.store,
                    exact_fixture_domain=self.exact_fixture_domain).check(bundle)
                event['stage'] = 'validator'
                if event['validation']['gates']['enter_behavior'] == 'FAIL':
                    event['category'] = 'STATIC_SEMANTIC_ERROR'
                elif event['validation']['gates']['enter_behavior'] == 'UNKNOWN':
                    event['category'] = 'REASONABLE_UNKNOWN'
            if hasattr(self.producer, 'receipt'):
                event['wire_receipt'] = self.producer.receipt(sample_id)
            self.store.append('raw', 'protocol-proposal:' + sample_id, event)
            return dict(response, data=assembled)
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            protocol_error = phase != 'producer' or str(error).startswith('invalid structured response')
            from .common.feedback import failure, ProposalError
            details = failure(error, phase, 'PROTOCOL_ERROR' if protocol_error else 'INFRASTRUCTURE_ERROR')
            public = self.store.get('raw', details['public_response_id']) if details.get('public_response_id') else None
            if public is not None:
                event['proposal_ref'] = self.store.artifact(public.get('content') if public.get('content') is not None else public.get('tool_calls'))
            details.update(context_ref=event['context_ref'])
            if 'proposal_ref' in event:
                details['proposal_ref'] = event['proposal_ref']
            event.update(status='REJECTED', **details)
            if hasattr(self.producer, 'receipt'):
                event['wire_receipt'] = self.producer.receipt(sample_id)
            self.store.append('raw', 'protocol-proposal:' + sample_id, event)
            raise ProposalError(details) from error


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
