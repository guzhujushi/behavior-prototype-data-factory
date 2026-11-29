"""Opt-in local worker. Importing this module does not execute any cases."""
import json
import sys
import math


def main():
    import resource
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from data_factory.adapters.stdlib_v012 import IMPLEMENTATIONS
    raw = sys.stdin.read(131073)
    if len(raw.encode()) > 131072:
        raise ValueError('worker input limit')
    request = json.loads(raw)
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_AS, (192 * 1024**2, 192 * 1024**2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))

    def deny_io(event, args):
        if event == 'open' or event.startswith(('os.', 'socket.', 'subprocess.', 'ctypes.')):
            raise RuntimeError('external I/O is outside pure execution')
    sys.addaudithook(deny_io)

    def in_domain(value, kind):
        if 'builtin' in kind:
            return {'int': type(value) is int, 'str': type(value) is str,
                    'float': type(value) is float and math.isfinite(value) if type(value) is float else False,
                    'bool': type(value) is bool, 'none': value is None, 'NoneType': value is None}.get(kind['builtin'], False)
        return (type(value) is list and len(value) <= 4096 and 'list' in kind
                and all(in_domain(v, kind['list']) for v in value))

    plan = request['implementation']
    if plan['kind'] == 'bir':
        namespace = {'__builtins__': {'int': int, 'list': list}}
        exec(compile(plan['source'], '<validated-bir>', 'exec'), namespace)
        execute = namespace[plan['function']]
    else:
        def execute(*inputs):
            values = {}
            def value(ref):
                if 'input' in ref:
                    return inputs[ref['input']]
                return values[ref['step']] if 'step' in ref else ref['const']
            for step in plan['steps']:
                values[step['id']] = IMPLEMENTATIONS[step['primitive']](*(value(v) for v in step['args']))
            return value(plan['output'])

    def typed(value):
        return [type(value).__name__, [typed(v) for v in value] if type(value) in (list, tuple) else value]

    rows = []
    for case in request['cases']:
        inputs = case['args']
        if len(inputs) != len(request['inputs']) or not all(in_domain(v, k) for v, k in zip(inputs, request['inputs'])):
            print(json.dumps(dict(status='UNKNOWN', executed=False, reason='case outside exact supported domain')))
            return
        before = json.dumps(inputs, sort_keys=True)
        try:
            observed = execute(*inputs)
            expected = tuple(case['expected']) if case.get('expected_type') == 'tuple' else case.get('expected')
            passed = 'expected' in case and typed(observed) == typed(expected)
            observation = dict(kind='return', value=observed, type=type(observed).__name__)
        except Exception as error:
            passed = case.get('raises') == type(error).__name__
            observation = dict(kind='raise', exception=type(error).__name__)
        passed = passed and before == json.dumps(inputs, sort_keys=True)
        rows.append(dict(status='PASS' if passed else 'FAIL', observed=observation))
    result = dict(status='PASS' if rows and all(r['status'] == 'PASS' for r in rows) else 'FAIL',
                  executed=True, cases=rows)
    text = json.dumps(result)
    if len(text.encode()) > 65536:
        raise ValueError('worker output limit')
    print(text)


if __name__ == '__main__':
    main()
