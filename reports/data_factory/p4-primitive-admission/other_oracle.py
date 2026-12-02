"""Independent fixed-contract oracles; CPython evidence, never IR equivalence.

Documented contracts: CPython v3.12.3 Doc/library/functions.rst:982-1008,
1121-1126, functools.rst:331-359, itertools.rst:473-505.
Only the partial example below is a verbatim upstream doctest. The iter/next
cases are handwritten from prose, and islice's four examples are comments.
Take's two examples are verbatim from the source pinned by take_target().
"""
import ast
from functools import partial
import hashlib
from itertools import islice
import json
from pathlib import Path
import platform
import subprocess
import sys


def take_target():
    root = Path('/tmp/mi-pilot')
    commit = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if commit != 'aa9977698a5e6ae15d3fdfac08a5fc5621c4e179':
        raise RuntimeError('source commit drift')
    source = (root / 'more_itertools/recipes.py').read_text()
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'take')
    segment = ''.join(source.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
    if hashlib.sha256(segment.encode()).hexdigest() != 'b570dd814cdab8bf0a669c22c3d0998ac74c05b03fd43216c454144fcf792b91':
        raise RuntimeError('source digest drift')
    sys.path.insert(0, str(root))
    try:
        from more_itertools import recipes
    finally:
        sys.path.pop(0)
    if Path(recipes.__file__).resolve() != (root / 'more_itertools/recipes.py').resolve():
        raise RuntimeError('target module drift')
    return recipes.take


def observe(thunk):
    try:
        return {'value': thunk()}
    except Exception as error:
        return {'error': type(error).__name__}


def cases():
    take = take_target()
    # Expected values are fixed literals, not obtained by trial execution.
    return {
        '02a-iter': [(lambda: list(iter([1, 2])), [1, 2]), (lambda: list(iter([])), []),
                     (lambda: iter(1), 'TypeError')],
        '02b-iter-sentinel': [(lambda: list(iter(iter([1, 2, 3]).__next__, 3)), [1, 2]),
                              (lambda: list(iter(iter([[1], [2], [3]]).__next__, [2])), [[1]]),
                              (lambda: iter(1, 2), 'TypeError')],
        '03a-next': [(lambda: next(iter([7, 8])), 7), (lambda: next(iter([])), 'StopIteration'),
                     (lambda: next([]), 'TypeError')],
        '03b-next-default': [(lambda: next(iter([7]), 9), 7), (lambda: next(iter([]), 9), 9),
                             (lambda: next([], 9), 'TypeError')],
        '04-partial': [(lambda: partial(int, base=2)('10010'), 18),
                       (lambda: partial(pow, 2)(3), 8), (lambda: partial(pow, 2)(), 'TypeError')],
        '05-islice': [(lambda: list(islice('ABCDEFG', 2)), ['A', 'B']),
                      (lambda: list(islice('ABCDEFG', 2, 4)), ['C', 'D']),
                      (lambda: list(islice('ABCDEFG', 2, None)), list('CDEFG')),
                      (lambda: list(islice('ABCDEFG', 0, None, 2)), list('ACEG')),
                      (lambda: islice([], -1), 'ValueError')],
        '06-take': [(lambda: take(3, range(10)), [0, 1, 2]),
                    (lambda: take(10, range(3)), [0, 1, 2]),
                    (lambda: take(-1, []), 'ValueError')],
    }


def run():
    if platform.python_implementation() != 'CPython' or platform.python_version() != '3.12.3':
        raise RuntimeError('requires CPython 3.12.3')
    result = {}
    for volume, entries in cases().items():
        outcomes = []
        for index, (thunk, expected) in enumerate(entries):
            want = {'error': expected} if isinstance(expected, str) else {'value': expected}
            actual = observe(thunk)
            # Mechanical wrong-output/wrong-exception mutation, separately rejected.
            mutant = {'error': 'RuntimeError'} if 'error' in want else {'value': ['MUTATED']}
            outcomes.append(dict(id=index + 1, expected=want, actual=actual,
                                 positive_pass=actual == want, mutation=mutant,
                                 mutation_rejected=actual != mutant))
        result[volume] = outcomes
    return result


if __name__ == '__main__':
    result = run()
    print(json.dumps({'runtime': platform.python_version(), 'volumes': result}, indent=2))
    raise SystemExit(0 if all(c['positive_pass'] and c['mutation_rejected'] for v in result.values() for c in v) else 1)
