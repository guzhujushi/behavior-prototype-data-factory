"""Bounded independent behavior comparison for repository-owned fixtures only.

This is test infrastructure, not a replacement Runtime/Validator. The small
interpreter executes only canonical operations occurring in these fixed tests;
it never executes unsupported/source fallback. Original CPython is the oracle.
"""
import ast
import json
import operator
import resource
import sys
from pathlib import Path

from behavior_proto import lower, validate
from behavior_proto.providers import IMPLEMENTATIONS
from behavior_proto.reverse_ast import elaborate_reverse

# Review and hash-check two tiny real-corpus functions before any execution.
CORPUS = [
    ('timeutils.py', '_cardinalize_time_unit', '395159b35e6ae382951e8b57ae2d50c6cecf191712b184f47622d1a626f0868d', [('day', 1), ('day', 2), ('', 0)]),
    ('iterutils.py', 'default_visit', '4923243778546049c12b072b888e6f1913df08a4d3d11ebb9e765ef0ae972aee', [((), 'key', 1), ((), None, [])]),
]
import hashlib
actual = []
manifest = json.loads((Path(__file__).resolve().parents[1] / 'reports/data_factory/reverse-semantic/manifest.json').read_text())
for path, name, expected, cases in CORPUS:
    source = next(row['source'] for row in manifest['functions'] if row['id'] == 'boltons:' + path + ':' + name)
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    segment = ''.join(source.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
    if hashlib.sha256(segment.encode()).hexdigest() != expected:
        raise RuntimeError('approved fixture source changed')
    actual.append((segment, name, cases))

resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
resource.setrlimit(resource.RLIMIT_AS, (192 * 1024**2, 192 * 1024**2))


def reject_io(event, args):
    if event == 'open' or event.startswith(('os.', 'socket.', 'subprocess.', 'ctypes.')):
        raise RuntimeError('fixture attempted external I/O: ' + event)


sys.addaudithook(reject_io)
OPERATORS = {'add': operator.add, 'sub': operator.sub, 'mul': operator.mul,
             'floor_div': operator.floordiv, 'mod': operator.mod, 'neg': operator.neg,
             'eq': operator.eq, 'ne': operator.ne, 'lt': operator.lt, 'le': operator.le,
             'gt': operator.gt, 'ge': operator.ge, 'not': operator.not_}


class Returned(Exception):
    pass


def interpret(bundle, name, args):
    fid = 'fn:' + name
    spec = bundle['bcs']['functions'][fid]
    state = dict(zip(spec['params'], args))
    def expr(value):
        if 'const' in value:
            return value['const']
        if 'ref' in value:
            return state[value['ref']]
        if 'unsupported' in value:
            raise RuntimeError('cannot execute unsupported IR')
        operation, values = value['expr'], value['args']
        if operation == 'and':
            return expr(values[0]) and expr(values[1])
        if operation == 'or':
            return expr(values[0]) or expr(values[1])
        evaluated = [expr(x) for x in values]
        if operation == 'list':
            return evaluated
        if operation == 'tuple':
            return tuple(evaluated)
        if operation == 'call':
            return IMPLEMENTATIONS[value['primitive']](*evaluated)
        return OPERATORS[operation](*evaluated)
    def suite(rows):
        for row in rows:
            if row['op'] == 'return':
                raise Returned(expr(row['value']))
            if row['op'] == 'assign':
                state[row['target']] = expr(row['value'])
            elif row['op'] == 'branch':
                suite(row['then'] if expr(row['cond']) else row['else'])
            elif row['op'] == 'foreach':
                for item in expr(row['iter']):
                    state[row['target']] = item
                    suite(row['body'])
            elif row['op'] == 'append':
                state[row['target']].append(expr(row['value']))
            else:
                raise RuntimeError('cannot execute operation: ' + row['op'])
    try:
        suite(bundle['bir'][fid])
    except Returned as returned:
        return returned.args[0]
    return None


def observe(call):
    try:
        return ('return', call())
    except (ZeroDivisionError, ValueError) as error:
        return ('raise', type(error).__name__, error.args)


FIXTURES = [
    ('def f(x: int) -> bool: return bool(x)', 'f', [(0,), (1,), (-2,)]),
    ('def f(): return list()', 'f', [()]),
    ('def f():\n a = 1\n b = "text"\n a,b = (b,a)\n return a,b', 'f', [()]),
    ('def f():\n x = 3\n x += 4\n return x', 'f', [()]),
    ('def f(x: int, y: int) -> int: return x // y', 'f', [(5, 2), (-5, 2), (1, 0)]),
    ('def f(): return sum([1, 2, -4])', 'f', [()]),
    ('def f(): return len("λ🙂")', 'f', [()]),
    ('def f(): return abs(-3)', 'f', [()]),
    ('def f(): return "  λ  ".strip()', 'f', [()]),
    ('def f(): return "straße".upper()', 'f', [()]),
    ('def f(): return str(-123)', 'f', [()]),
    ('def f():\n a=b=[]\n return a is b', 'f', []),  # identity operator is intentionally NOT_RUN
]
verified, lowered, blocked = 0, 0, []
for source, name, cases in FIXTURES + actual:
    bundle, _, _ = elaborate_reverse(source)
    namespace = {}
    exec(compile(source, '<fixed-native-fixture>', 'exec'), namespace)
    for args in cases:
        expected = observe(lambda: namespace[name](*args))
        try:
            observed = observe(lambda: interpret(bundle, name, args))
        except RuntimeError as error:
            raise AssertionError((source, bundle['bir'])) from error
        if expected != observed:
            raise AssertionError((name, args, expected, observed))
        verified += 1
    if not cases:
        blocked.append('identity operation unsupported; no behavior test claimed')
        continue
    try:
        generated = lower(bundle, assume_annotations=True)
    except ValueError:
        blocked.append('existing lower blocked; independent limited IR interpretation used')
    else:
        compiled = {}
        exec(compile(generated, '<existing-lower>', 'exec'), compiled)
        for args in cases:
            if observe(lambda: namespace[name](*args)) != observe(lambda: compiled[name](*args)):
                raise AssertionError('existing lowering mismatch')
            lowered += 1

# An effectful truth object makes an accidental left-fold of and/or observable.
class Truth:
    def __init__(self, label, value, log):
        self.label, self.value, self.log = label, value, log
    def __bool__(self):
        self.log.append(self.label)
        if self.value == 'raise':
            raise ValueError('truth failed')
        return self.value

for expression in ('bool(a)', 'a and b and c', 'a or b or c'):
    source = 'def f(a,b,c): return ' + expression
    bundle, _, _ = elaborate_reverse(source)
    namespace = {}
    exec(compile(source, '<fixed-truth-fixture>', 'exec'), namespace)
    for flags in [(False, True, True), (True, False, True), (True, True, False), ('raise', True, True)]:
        left_log, right_log = [], []
        left = [Truth(k, v, left_log) for k, v in zip('abc', flags)]
        right = [Truth(k, v, right_log) for k, v in zip('abc', flags)]
        expected = observe(lambda: namespace['f'](*left))
        result = observe(lambda: interpret(bundle, 'f', right))
        simplify = lambda x: ('return', x[1].label if isinstance(x[1], Truth) else x[1]) if x[0] == 'return' else x
        if simplify(expected) != simplify(result) or left_log != right_log:
            raise AssertionError((expression, flags, left_log, right_log))
        verified += 1
# Native type observations are kept separate from behavioral IR execution.
# The corresponding iterator/generator operations are intentionally unsupported.
import collections.abc
TYPE_FIXTURES = [
    ('from itertools import chain\ndef f(xs): return chain.from_iterable(xs)', [([],), ([[1],[2]],)], collections.abc.Iterator),
    ('def f(flag,xs):\n if flag:\n  def inner(): yield from xs\n  return inner()\n return iter(xs)', [(True, []), (False, [1,2])], collections.abc.Iterator),
    ('def f():\n yield 1\n return "done"', [()], collections.abc.Generator),
]
type_observations = 0
for source, cases, runtime_class in TYPE_FIXTURES:
    bundle, _, diagnostic = elaborate_reverse(source)
    namespace = {}
    exec(compile(source, '<fixed-type-fixture>', 'exec'), namespace)
    fact = diagnostic['returns']['fn:f']['type']
    expected_category = 'python.Generator' if runtime_class is collections.abc.Generator else 'python.Iterator'
    if fact.get('named', {}).get('id') != expected_category:
        raise AssertionError(('wrong outer category', fact))
    for args in cases:
        returned = namespace['f'](*args)
        if not isinstance(returned, runtime_class):
            raise AssertionError('native outer category mismatch')
        type_observations += 1
print(json.dumps({'independent_fixture_comparisons': verified, 'existing_lower_comparisons': lowered,
                  'real_corpus_functions': [x[1] for x in actual], 'limitations': blocked,
                  'native_outer_type_observations': type_observations,
                  'iterator_generator_IR_execution': 'NOT_RUN: frozen execution grammar unsupported',
                  'scope': 'finite independent fixture comparisons; no task admission or universal equivalence verdict'}))
