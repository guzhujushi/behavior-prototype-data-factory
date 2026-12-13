"""Consume externally reviewed business execution receipts without running code."""
from hashlib import sha256

from .input_domain import digest


def receipt_subject(bundle, source, versions, implementation):
    return {
        'bundle': digest(bundle),
        'source': sha256(source.encode()).hexdigest(),
        'validation': digest(versions),
        'implementation': implementation,
    }


def _hash(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def assess(receipt, approvals, *, subject, functions, scope):
    """Approvals come from the current trusted verifier, never from a bundle.

    The verifier reviews the entire receipt, including artifact provenance,
    execution identity, the declared domain and the adequacy of its oracle.
    A receipt attests only to the pinned independent business checks.
    """
    unknown = 'UNKNOWN', 'current reviewed independent execution receipt missing or stale'
    if not isinstance(receipt, dict) or not isinstance(approvals, (tuple, list, set, frozenset)):
        return unknown
    if receipt.get('version') != 'independent-business-execution-v1' or digest(receipt) not in approvals:
        return unknown
    if receipt.get('subject') != subject or receipt.get('functions') != sorted(functions):
        return unknown
    required = {'task_contract', 'oracle', 'domain', 'provider', 'obligations'}
    if (not isinstance(scope, dict) or scope.keys() != required
            or any(not _hash(scope[k]) or scope[k] != receipt.get(k) for k in required)
            or not _hash(receipt.get('execution')) or receipt['oracle'] == subject['source']):
        return unknown
    results = receipt.get('results')
    if not isinstance(results, list) or not results or type(receipt.get('expected_cases')) is not int or receipt['expected_cases'] != len(results):
        return unknown
    if any(not isinstance(r, dict) or not _hash(r.get('case')) or r.get('status') not in ('PASS', 'FAIL')
           for r in results) or len({r['case'] for r in results}) != len(results):
        return unknown
    if any(r['status'] == 'FAIL' for r in results):
        return 'FAIL', 'reviewed independent business execution found a counterexample'
    return 'PASS', 'current reviewed independent business execution passed its declared scope'
