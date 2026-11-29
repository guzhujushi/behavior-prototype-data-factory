"""Data Factory-only pure capabilities. Does not mutate the core L0 registry.

Provider evidence is explicitly provisional until the accompanying tests run.
The same functions are used by the opt-in worker; gold lives elsewhere.
"""
import operator
from copy import deepcopy
from behavior_proto.primitive import CATALOG, PROVIDERS
from behavior_proto.providers import IMPLEMENTATIONS as CORE_IMPLEMENTATIONS

INT, STR, BOOL, FLOAT = ({'builtin': name} for name in ('int', 'str', 'bool', 'float'))


def choose_text(condition, yes, no):
    return yes if condition else no


def bool_text_pair(condition, text):
    return condition, text


EXTRA = {
    'str.lower': ([STR], STR, str.lower, 'Lowercase a string using Unicode lowercase semantics'),
    'str.casefold': ([STR], STR, str.casefold, 'Casefold a string for caseless matching'),
    'str.startswith': ([STR, STR], BOOL, str.startswith, 'Check whether text starts with a prefix'),
    'str.in_list': ([STR, {'list': STR}], BOOL, lambda text, values: text in values, 'Membership of a string in a string list'),
    'bool.choose_text': ([BOOL, STR, STR], STR, choose_text, 'Select one of two strings using a boolean condition'),
    'bool_text.pair': ([BOOL, STR], {'tuple': [BOOL, STR]}, bool_text_pair, 'Construct a boolean and string result pair'),
    'int.add': ([INT, INT], INT, operator.add, 'Add two exact integers'),
    'int.subtract': ([INT, INT], INT, operator.sub, 'Subtract exact integers'),
    'int.multiply': ([INT, INT], INT, operator.mul, 'Multiply exact integers'),
    'float.subtract': ([FLOAT, FLOAT], FLOAT, operator.sub, 'Subtract finite floating point numbers'),
    'float.multiply': ([FLOAT, FLOAT], FLOAT, operator.mul, 'Multiply finite floating point numbers'),
    'float.divide': ([FLOAT, FLOAT], FLOAT, operator.truediv, 'Divide finite floating point numbers; zero divisor raises'),
    'float.round': ([FLOAT, INT], FLOAT, round, 'Round a float to the specified decimal digits with Python semantics'),
    'float.clamp_nonnegative': ([FLOAT], FLOAT, lambda value: max(0.0, value), 'Clamp a finite float at zero'),
}
IMPLEMENTATIONS = dict(CORE_IMPLEMENTATIONS, **{key: row[2] for key, row in EXTRA.items()})


def registry():
    catalog, providers = deepcopy(CATALOG), deepcopy(PROVIDERS)
    for key, (inputs, output, _, description) in EXTRA.items():
        catalog[key] = dict(id=key, revision=1, inputs=inputs, output=output, description=description,
                            tags=key.split('.'), errors=['ZeroDivisionError'] if key == 'float.divide' else [],
                            effects=[], contracts={'requires': ['exact_input_domain'], 'ensures': []},
                            obligations=[], expandable=False, evidence_status='UNTESTED',
                            provenance={'source': 'locally authored Data Factory stdlib adapter'})
        providers[key] = dict(id='workspace:' + key, revision=1, semantic_revision=1,
            implementation='CPython', python='3.12.*', dependencies=[],
            entry=f'data_factory.adapters.stdlib_v012:IMPLEMENTATIONS[{key}]',
            evidence={'kind': 'fixture_tests', 'reference': 'tests/test_runtime_frontier.py (written, NOT RUN)'})
    return catalog, providers
