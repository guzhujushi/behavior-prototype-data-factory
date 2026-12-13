"""Trusted, opt-in pure execution. No model-provided oracle or dynamic imports.

Contracts/cases are operator input, never part of the teacher slice. Seed binding
reuses D1's frozen registry and linker. BIR keeps the existing ValidatorAdapter.
"""
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from behavior_proto import primitive, providers, lower
import behavior_proto.validator as validator_core
import behavior_proto.lowering as lowering_core
import behavior_proto.profile as profile_core
import behavior_proto.shape as shape_core
from behavior_proto.profile import compatible, environment

from ..common.schema import canonical, digest
from .validator import ValidatorAdapter
from . import stdlib_v012


def module_hash(module):
    return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()


def outcome(status, reason, **fields):
    return dict(status=status, reason=reason, **fields)


class PureExecution:
    """Finite-case verification for frozen, explicitly approved pure contracts.

    allowed_primitives is semantic operator approval, not a BM25 result. Merely
    matching types cannot authorize list.int_count for an integer sum contract.
    These Python subprocess restrictions are defense in depth, NOT an OS sandbox.
    Execute only locally reviewed inputs; untrusted repositories remain blocked.
    """

    mode = 'independent-local-cases'

    def __init__(self, store, contracts, cases=None, *, allow_execution=False,
                 timeout_seconds=5, exact_fixture_domain=False):
        self.store = store
        self.contracts = copy.deepcopy(contracts)
        self.cases = copy.deepcopy(cases or {})
        self.allow_execution = allow_execution
        if not 0 < timeout_seconds <= 30:
            raise ValueError('execution timeout outside supported bounds')
        self.timeout = timeout_seconds
        self.exact_fixture_domain = exact_fixture_domain
        self.catalog, self.providers = stdlib_v012.registry()
        self.base_contracts, self.base_cases = copy.deepcopy(self.contracts), copy.deepcopy(self.cases)
        self.snapshot = self._code_versions()
        self.name = 'pure-execution-v012:' + digest(self.snapshot)

    @staticmethod
    def _code_versions():
        return dict(catalog=digest(primitive.CATALOG), providers=digest(primitive.PROVIDERS),
                    extension=module_hash(stdlib_v012),
                    provider_code=module_hash(providers), linker=module_hash(primitive),
                    validator=module_hash(validator_core), lowering=module_hash(lowering_core),
                    profile=module_hash(profile_core), shape=module_hash(shape_core),
                    validator_adapter=hashlib.sha256(Path(__file__).with_name('validator.py').read_bytes()).hexdigest(),
                    worker=hashlib.sha256(Path(__file__).with_name('execution_worker_v012.py').read_bytes()).hexdigest(),
                    adapter=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    environment=environment())

    def fingerprint(self, node):
        return digest(dict(code=self._code_versions(), contract=self.contracts.get(node),
                           cases=self.cases.get(node), fixture_domain=self.exact_fixture_domain,
                           execution_enabled=self.allow_execution))

    def _current(self):
        return self._code_versions() == self.snapshot

    def bind(self, node, identifier):
        contract = self.contracts.get(node)
        if not self._current():
            return outcome('UNKNOWN', 'registry/code snapshot is STALE')
        if not contract or contract.get('exact_domain') is not True:
            return outcome('UNKNOWN', 'operator input contract/exact domain is unavailable')
        if identifier not in contract.get('allowed_primitives', []):
            return outcome('UNKNOWN', 'semantic compatibility has no operator evidence')
        local = contract.get('binding_contracts', {}).get(identifier, contract)
        row = self.catalog.get(identifier)
        if row is None or identifier not in stdlib_v012.IMPLEMENTATIONS:
            return outcome('UNKNOWN', 'no registered executable seed provider')
        if row.get('effects') or not set(row['contracts'].get('requires', [])) <= set(local.get('satisfied_requires', [])):
            return outcome('UNKNOWN', 'effects or preconditions unresolved')
        status, reason, provider = primitive.link_primitives(
            identifier, local['inputs'], dependencies=local.get('dependencies', []),
            catalog=self.catalog, providers=self.providers)
        if status != 'PASS':
            return outcome(status, reason)
        if compatible(row['output'], local['output']) != 'PASS':
            return outcome('FAIL', 'output contract differs')
        if provider['entry'] not in {f'behavior_proto.providers:IMPLEMENTATIONS[{identifier}]',
                                    f'data_factory.adapters.stdlib_v012:IMPLEMENTATIONS[{identifier}]'}:
            return outcome('UNKNOWN', 'provider is not a local registered seed')
        return outcome('PASS', reason, primitive=identifier, revision=row['revision'],
                       dependency=self.fingerprint(node), provider=provider['id'])

    def _type_of(self, value, inputs, steps, expected=None):
        if 'input' in value:
            return inputs[value['input']]
        if 'step' in value:
            return steps[value['step']]
        literal = value['const']
        if literal == [] and type(literal) is list and expected and 'list' in expected:
            return expected
        def infer(item):
            if type(item) is list:
                kinds = [infer(v) for v in item]
                if not kinds or any(k != kinds[0] for k in kinds):
                    raise ValueError('empty/heterogeneous literal needs an explicit supported domain')
                return {'list': kinds[0]}
            names = {int: 'int', float: 'float', str: 'str', bool: 'bool', type(None): 'none'}
            return {'builtin': names[type(item)]}
        return infer(literal)

    def prepare(self, node, plan, nodes, *, facts=None, semantic_kernel=False):
        """Validate a staged implementation, without running its business cases."""
        contract = self.contracts.get(node)
        if not self._current() or not contract or contract.get('exact_domain') is not True:
            return outcome('UNKNOWN', 'current exact input/output contract is required')
        if len(canonical(plan).encode()) > 65536:
            return outcome('FAIL', 'implementation plan too large')
        plan = copy.deepcopy(plan)
        fact_dependencies = {}
        for step in plan.get('steps', []):
            for index, ref in enumerate(step['args']):
                if 'fact' not in ref:
                    continue
                matches = [f for f in (facts or {}).values() if f['query'] == ref['fact'] and f['status'] == 'PASS']
                if not matches or len({digest(f['value']) for f in matches}) != 1:
                    return outcome('UNKNOWN', 'required attributable fact is missing/ambiguous')
                fact = matches[0]
                value = fact['value']
                try:
                    for part in ref.get('path', []):
                        value = value[part]
                except (KeyError, IndexError, TypeError):
                    return outcome('UNKNOWN', 'fact path unavailable')
                step['args'][index] = {'const': value}
                fact_dependencies[ref['fact']] = fact['revision']
        if plan['kind'] == 'bir':
            try:
                bundle = self.store.read(plan['bundle_ref']) if 'bundle_ref' in plan else copy.deepcopy(plan['bundle'])
                bundle_ref = self.store.artifact(bundle)
                if contract.get('bir_bcs_sha256') != digest(bundle.get('bcs')):
                    return outcome('UNKNOWN', 'candidate BCS differs from operator-owned interface/context',
                                   stage='implementation.interface', category='CONFIGURATION_BLOCKED')
                adapter = ValidatorAdapter(self.store, exact_fixture_domain=self.exact_fixture_domain, semantic_kernel=semantic_kernel)
                checked = adapter.check(bundle)
                gate = checked['gates']['enter_behavior']
                if gate != 'PASS':
                    return outcome(gate, 'BIR validator blocked implementation', validation=checked)
                specs = [v for v in bundle['bcs']['functions'].values() if v['name'] == plan['function']]
                if len(specs) != 1 or len(bundle['bcs']['functions']) != 1:
                    return outcome('FAIL', 'BIR function identity missing or ambiguous')
                # Interface equality is checked against trusted operator declarations.
                spec = specs[0]
                declared = contract.get('bir_function_sha256')
                if declared != digest(spec):
                    return outcome('UNKNOWN', 'BIR interface lacks operator approval',
                                   stage='implementation.interface', category='CONFIGURATION_BLOCKED')
                source = lower(bundle, assume_annotations=self.exact_fixture_domain, semantic_kernel=semantic_kernel)
                payload = dict(kind='bir', source=source, function=plan['function'])
                return outcome('PASS', 'supported BIR validated and lowered; not executed',
                               payload=payload, bundle_ref=bundle_ref, validation=checked, dependency=self.fingerprint(node))
            except (KeyError, TypeError, ValueError, OSError) as error:
                from ..common.feedback import failure
                details = failure(error, 'implementation.prepare', 'INFRASTRUCTURE_ERROR' if isinstance(error, OSError) else 'STATIC_SEMANTIC_ERROR')
                return outcome('UNKNOWN' if isinstance(error, OSError) else 'FAIL', details.pop('reason'), **details)
        if plan['kind'] != 'primitives':
            return outcome('FAIL', 'unsupported implementation kind')
        types, used = {}, []
        try:
            for step in plan['steps']:
                owner = step.get('binding_node', node)
                binding = nodes[owner]['bindings'].get(step['primitive'])
                if not binding or binding.get('status') == 'STALE' or binding['dependency'] != self.fingerprint(owner):
                    return outcome('UNKNOWN', 'binding missing or STALE')
                identifier = step['primitive']
                if step['id'] in types:
                    return outcome('FAIL', 'duplicate implementation step')
                expected = self.catalog[identifier]['inputs']
                args = [self._type_of(v, contract['inputs'], types, expected[index] if index < len(expected) else None)
                        for index, v in enumerate(step['args'])]
                status, reason, _ = primitive.link_primitives(identifier, args,
                    dependencies=contract.get('dependencies', []), catalog=self.catalog, providers=self.providers)
                if status != 'PASS':
                    return outcome(status, reason, stage='implementation.link',
                                   category='STATIC_SEMANTIC_ERROR' if status == 'FAIL' else 'REASONABLE_UNKNOWN',
                                   details=dict(node=node, step=step['id'], primitive=identifier,
                                                actual=args, expected=expected))
                # Binding already proved semantic authorization of this operation.
                types[step['id']] = self.catalog[identifier]['output']
                used.append([owner, identifier])
            returned = self._type_of(plan['output'], contract['inputs'], types)
            if compatible(returned, contract['output']) != 'PASS':
                return outcome('FAIL', 'composition output contract differs')
        except (KeyError, IndexError, TypeError, ValueError) as error:
            from ..common.feedback import failure
            details = failure(error, 'implementation.link', 'STATIC_SEMANTIC_ERROR')
            return outcome('FAIL', details.pop('reason'), **details)
        return outcome('PASS', 'pure composition linked; not independently verified',
                       payload=copy.deepcopy(plan), used_bindings=used,
                       fact_dependencies=fact_dependencies,
                       dependency=self.fingerprint(node))

    def business_scope(self, node, obligations):
        """Current operator-side evidence scope, recomputed at consumption."""
        return {
            'task_contract': digest(self.contracts[node]),
            'obligations': digest(sorted(obligations)),
            'domain': digest(self.contracts[node]['inputs']),
            'provider': digest(self._code_versions()),
            'oracle': digest(self.cases[node]),
        }

    def business_receipt(self, node, bundle, source, function, obligations, *, semantic_kernel=False):
        """Run a pinned single-function BIR against the operator's private suite.

        Returns an unsigned receipt for independent review. No approval is
        manufactured here. Neither expected values nor observations are public.
        """
        if self.exact_fixture_domain:
            return outcome('UNKNOWN', 'fixture-domain execution cannot issue business receipts')
        functions = bundle['bcs']['functions']
        if len(functions) != 1 or next(iter(functions.values()))['name'] != function:
            return outcome('UNKNOWN', 'receipt requires one complete business function')
        contract = self.contracts.get(node, {})
        if (not isinstance(source, str) or contract.get('business_source_sha256') != hashlib.sha256(source.encode()).hexdigest()
                or contract.get('business_bundle_sha256') != digest(bundle)):
            return outcome('UNKNOWN', 'source and canonical bundle lack a current operator binding')
        suite = self.cases.get(node, {})
        cases = suite.get('cases', [])
        if not obligations or not cases or len({digest(c['args']) for c in cases}) != len(cases):
            return outcome('UNKNOWN', 'missing obligations or ambiguous independent cases')
        prepared = self.prepare(node, dict(kind='bir', bundle=bundle, function=function), {}, semantic_kernel=semantic_kernel)
        if prepared['status'] != 'PASS':
            return prepared
        result = self.verify(node, prepared, obligations)
        if not result.get('executed') or result['status'] not in ('PASS', 'FAIL'):
            return result
        observed = self.store.read(result['oracle_ref'])
        if observed['status'] != result['status'] or len(observed['cases']) != len(cases):
            return outcome('UNKNOWN', 'worker receipt or independent case count changed')
        from behavior_proto.oracle_receipt import receipt_subject
        validation = validator_core.validate(bundle, source_context=source, semantic_kernel=semantic_kernel)
        receipt = {
            'version': 'independent-business-execution-v1',
            'subject': receipt_subject(bundle, source, validation['versions'], validator_core.SEMANTIC_IMPLEMENTATION),
            'functions': sorted(functions),
            **self.business_scope(node, obligations),
            'execution': result['oracle_ref'],
            'expected_cases': len(cases),
            'results': [dict(case=digest(case), status=row['status'])
                        for case, row in zip(cases, observed['cases'], strict=True)],
        }
        return outcome(result['status'], 'worker executed; receipt requires independent review',
                       receipt=receipt, receipt_ref=self.store.artifact(receipt))

    def verify(self, node, implementation, obligations, facts=None):
        if not self.allow_execution:
            return outcome('UNKNOWN', 'execution disabled by operator configuration', executed=False)
        if not self._current() or implementation['dependency'] != self.fingerprint(node):
            return outcome('UNKNOWN', 'implementation/evaluator dependencies are STALE', executed=False)
        suite = self.cases.get(node, {})
        facts = facts or {}
        fact_versions = suite.get('fact_revisions', {})
        if any(f['status'] != 'PASS' or not (
                fact_versions.get(f['query']) == f['revision'] or
                (f['query'] in suite.get('fact_values', {}) and suite['fact_values'][f['query']] == f['value']))
               for f in facts.values()):
            return outcome('UNKNOWN', 'independent cases are not pinned to current fact versions', executed=False)
        if any(not any(f['query'] == key and f['revision'] == revision and f['status'] == 'PASS'
                       for f in facts.values()) for key, revision in implementation.get('fact_dependencies', {}).items()):
            return outcome('UNKNOWN', 'implementation embeds a STALE fact; implement again', executed=False)
        cases = suite.get('cases', [])
        if not cases or not set(obligations) <= set(suite.get('covers', [])):
            return outcome('UNKNOWN', 'independent cases/obligation coverage unavailable', executed=False)
        if len(cases) > 128:
            return outcome('UNKNOWN', 'case budget exceeds worker policy', executed=False)
        contract = self.contracts[node]
        request = dict(implementation=implementation['payload'], cases=cases, inputs=contract['inputs'])
        if len(canonical(request).encode()) > 131072:
            return outcome('UNKNOWN', 'bounded execution payload exceeded', executed=False)
        try:
            flags = ['-OO'] if sys.flags.optimize == 2 else ['-O'] if sys.flags.optimize else []
            process = subprocess.run([sys.executable, '-I', '-B', *flags, str(Path(__file__).with_name('execution_worker_v012.py'))],
                                     input=canonical(request), text=True, capture_output=True, timeout=self.timeout,
                                     env={'LANG': 'C.UTF-8'})
            if process.returncode:
                return outcome('UNKNOWN', 'execution worker unavailable', executed=False,
                               stage='verification.worker', category='INFRASTRUCTURE_ERROR',
                               details=dict(actual=process.returncode, expected=0))
            result = json.loads(process.stdout)
            if not self._current():
                return outcome('UNKNOWN', 'execution dependencies changed during verification', executed=False)
            if result.get('status') not in {'PASS', 'FAIL'} or not result.get('executed'):
                return outcome('UNKNOWN', result.get('reason', 'worker did not execute a supported domain'),
                               executed=False, stage='verification.domain', category='REASONABLE_UNKNOWN')
        except (OSError, subprocess.TimeoutExpired, ValueError) as error:
            # Never include TimeoutExpired output: worker input contains private cases.
            return outcome('UNKNOWN', 'execution timeout' if isinstance(error, subprocess.TimeoutExpired) else 'invalid worker result or unavailable worker',
                           executed=False, stage='verification.worker', category='INFRASTRUCTURE_ERROR',
                           error_type=type(error).__name__)
        return dict(result, dependency=self.fingerprint(node), obligations=list(obligations),
                    oracle_ref=self.store.artifact(result), strength='finite-independent-cases',
                    implementation_sha256=digest(implementation),
                    fact_dependencies={f['query']: f['revision'] for f in facts.values()})


class D2QuerySource:
    """Reuse D2's operator-owned policy observation; never invoke its tests here."""
    name = 'registered-d2-policy-source'

    def __init__(self, d2_runner):
        self.runner = d2_runner

    def __call__(self):
        source = self.runner.read_policy()
        return dict(value=source['data'], source=digest(source), revision=source['sha256'], status='PASS')

    @property
    def fingerprint(self):
        return digest(dict(name=self.name, root=str(self.runner.source_root),
                           reader=hashlib.sha256(Path(sys.modules[type(self.runner).__module__].__file__).read_bytes()).hexdigest()))


def d1_cases(obligations):
    """Adapt the frozen independent D1 gold, without executing the pilot."""
    from ..d1_pilot import CASES
    rows = json.loads(CASES.read_text())
    return dict(covers=list(obligations), cases=[dict(args=[r['amounts']], expected=r['expected']) for r in rows])


def d2_cases(obligations):
    """Adapt D2's independent expectations; no model-supplied test outcomes."""
    from .d2_oracle import CASES
    return dict(covers=list(obligations), cases=[dict(args=[state], expected=list(expected), expected_type='tuple') for state, expected in CASES])
