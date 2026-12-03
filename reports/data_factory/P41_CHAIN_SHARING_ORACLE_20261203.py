#!/usr/bin/env python3
"""P4.1 fixed sharing/identity observations; no admission or IR proof.

Exact list/tuple/str inputs are domain evidence (S-01/02). Iterators derived
from them (S-03..06) are supplemental boundary probes, NOT a scope extension.
"""
from itertools import chain
import platform
import sys


def main():
    if (platform.python_implementation(), platform.python_version()) != ('CPython', '3.12.3'):
        raise SystemExit('REFUSE: CPython 3.12.3 required')
    observations = []
    for label, source in [('list', [1, 2, 3]), ('tuple', (1, 2, 3))]:
        inner = [source, 'x']
        result = chain.from_iterable(inner)
        observations.append((f'S-0{len(observations)+1}',
            [result is inner, result is source, iter(result) is result, list(result)],
            [False, False, True, [1, 2, 3, 'x']]))
    for source in ([1, 2, 3], (1, 2, 3)):
        it = iter(source)
        before = next(it)
        result = chain.from_iterable([it])
        via_chain = next(result)
        via_caller = next(it)
        observations.append((f'S-0{len(observations)+1}',
            [before, via_chain, via_caller, list(result), iter(it) is it],
            [1, 2, 3, [], True]))
    for source in ([[1], [2], [3]], ([1], [2], [3])):
        it = iter(source)
        before = next(it)
        result = chain.from_iterable(it)
        via_chain = next(result)
        via_caller = next(it)
        observations.append((f'S-0{len(observations)+1}',
            [before, via_chain, via_caller, list(result), result is it],
            [[1], 2, [3], [], False]))
    failures = 0
    for label, actual, expected in observations:
        ok = actual == expected
        failures += not ok
        print(f'{label} matched={ok} expected={expected!r} actual={actual!r}')
    print(f'summary: sharing={len(observations)} failures={failures}')
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
