"""Fixed-population, fixed-call-site reverse translation measurements (offline).

Archive historical tracked trees; never check out or mutate main. The same
manifest and interpreter are passed to all versions. Missing emitted calls are
unmodeled, never silently counted as repaired.
"""
import argparse
import ast
from collections import Counter
import hashlib
import gzip
import json
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
LIBS = [('more-itertools', Path('/tmp/mi-pilot/more_itertools')), ('boltons', Path('/tmp/boltons-pilot/boltons'))]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def calls_in(node, path='function', scope=None):
    scope = scope or node.name
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and path != 'function':
        scope += '.' + node.name
    if isinstance(node, ast.Call):
        yield {'ast_path': path, 'scope': scope, 'span': [node.lineno, node.col_offset, node.end_lineno, node.end_col_offset], 'spelling': ast.unparse(node.func)}
    for field, value in ast.iter_fields(node):
        if isinstance(value, ast.AST):
            yield from calls_in(value, path + '.' + field, scope)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                if isinstance(child, ast.AST):
                    yield from calls_in(child, f'{path}.{field}[{index}]', scope)


def manifest():
    rows, libraries = [], []
    for name, root in LIBS:
        if not root.is_dir():
            raise RuntimeError('approved checkout unavailable: ' + str(root))
        commit = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
        files = []
        for file in sorted(root.rglob('*.py')):
            relative = str(file.relative_to(root))
            if 'test' in relative.lower():
                continue
            source = file.read_text()
            files.append([relative, digest(source)])
            lines = source.splitlines(keepends=True)
            for node in ast.parse(source).body:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                start = min([node.lineno, *[x.lineno for x in node.decorator_list]])
                segment = ''.join(lines[start - 1:node.end_lineno])
                parsed = ast.parse(segment).body[0]
                sha = digest(segment)
                identifier = name + ':' + relative + ':' + node.name
                sites = list(calls_in(parsed))
                for call in sites:
                    call['id'] = digest(identifier + ':' + sha + ':' + call['ast_path'])
                rows.append({'id': identifier, 'library': name, 'module': relative, 'qualified_name': node.name,
                             'file': str(file), 'line': node.lineno, 'source_hash': sha, 'source': segment,
                             'calls': sites})
        libraries.append({'library': name, 'commit': commit, 'source_files_hash': digest(json.dumps(files)), 'files': files})
    return {'python': platform.python_version(), 'implementation': platform.python_implementation(),
            'exclude': "path contains 'test' (case insensitive); top-level FunctionDef/AsyncFunctionDef only; decorators retained",
            'libraries': libraries, 'functions': rows}


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def unsupported(bundle):
    return [row for row in walk(bundle['bir']) if row.get('op') == 'unsupported' or 'unsupported' in row]


def historical_sites(source, bundle):
    """Recover only exact AST/wire pairs, never match repeated calls by name."""
    tree = ast.parse(source)
    statements = {(n.lineno, n.col_offset): n for n in ast.walk(tree) if isinstance(n, ast.stmt)}
    found = {}
    def expr(node, value):
        if node is None or not isinstance(value, dict):
            return
        if isinstance(node, ast.Call):
            entry = value.get('details', value)
            record = {'state': 'CALL_UNKNOWN', 'semantically_modeled': False,
                      'reason': entry.get('unsupported', value.get('unsupported', 'historical call is not canonical semantic support'))}
            if entry.get('python') == 'call' and 'target' in entry:
                if entry.get('resolution', '').startswith('UNKNOWN'):
                    record.update(state='CALL_IDENTIFIED', candidate_target=entry['target'], reason=entry['resolution'])
                else:
                    record.update(state='CALL_RESOLVED', target=entry['target'], reason='historical analysis identity; actual kernel input has unsupported call')
            elif entry.get('python') == 'method_call':
                record.update(state='CALL_IDENTIFIED', candidate_target=entry.get('receiver_type', '') + '.' + entry['method'], reason='historical exact-receiver diagnostic without canonical contract')
            found[tuple([node.lineno, node.col_offset, node.end_lineno, node.end_col_offset])] = record
            for argument, wire in zip(node.args, entry.get('args', [])):
                expr(argument, wire)
            for keyword, wire in zip(node.keywords, entry.get('keywords', [])):
                expr(keyword.value, wire.get('value'))
            if isinstance(node.func, ast.Attribute) and 'receiver' in entry:
                expr(node.func.value, entry['receiver'])
        elif isinstance(node, (ast.List, ast.Tuple)):
            for argument, wire in zip(node.elts, value.get('args', [])):
                expr(argument, wire)
        elif isinstance(node, ast.BinOp):
            for argument, wire in zip([node.left, node.right], value.get('args', [])):
                expr(argument, wire)
        elif isinstance(node, ast.UnaryOp):
            if value.get('args'):
                expr(node.operand, value['args'][0])
        elif isinstance(node, ast.BoolOp):
            for argument, wire in zip(node.values, value.get('args', value.get('values', []))):
                expr(argument, wire)
        elif isinstance(node, ast.Compare):
            for argument, wire in zip([node.left, *node.comparators], value.get('args', value.get('operands', []))):
                expr(argument, wire)
        elif isinstance(node, ast.IfExp):
            for argument, field in [(node.test, 'cond'), (node.body, 'then'), (node.orelse, 'otherwise')]:
                expr(argument, value.get(field))
        elif isinstance(node, ast.Subscript):
            expr(node.value, value.get('value'))
            expr(node.slice, value.get('index'))
    for row in walk(bundle['bir']):
        if 'id' not in row:
            continue
        location = bundle.get('source_map', {}).get(row['id'])
        statement = statements.get((location['line'], location['column'])) if location else None
        if statement is None:
            continue
        if isinstance(statement, ast.Expr) and row.get('op') == 'append' and isinstance(statement.value, ast.Call):
            call = statement.value
            found[(call.lineno, call.col_offset, call.end_lineno, call.end_col_offset)] = {'state': 'CALL_PARTIALLY_MODELED', 'semantically_modeled': False, 'reason': 'existing append protocol; effects and exact receiver domain unresolved'}
        elif isinstance(statement, (ast.Return, ast.Assign, ast.AnnAssign, ast.Expr)):
            expr(statement.value, row.get('value'))
        elif isinstance(statement, ast.If):
            expr(statement.test, row.get('cond'))
        elif isinstance(statement, ast.For):
            expr(statement.iter, row.get('iter'))
    return found


def read_result(label):
    compressed = OUT / (label + '.json.gz')
    return json.loads(gzip.decompress(compressed.read_bytes())) if compressed.exists() else json.loads((OUT / (label + '.json')).read_text())


def worker(code, label, manifest_path):
    sys.path.insert(0, str(code))
    from data_factory.common.storage import Store
    from data_factory.reverse_translate import reverse
    from behavior_proto.shape import shape
    from behavior_proto.primitive import CATALOG
    frozen = json.loads(manifest_path.read_text())
    if platform.python_version() != frozen['python']:
        raise ValueError('interpreter differs from locked manifest')
    records = []
    with tempfile.TemporaryDirectory(prefix='reverse-scan-', dir=OUT) as temp:
        store = Store(temp)
        for index, row in enumerate(frozen['functions']):
            result = {'id': row['id'], 'source_hash': row['source_hash']}
            try:
                output = reverse(row['source'], store, context='slice')
                bundle = store.read(output['bundle_ref'])
                validation = store.read(output['validation']['report_ref'])
                try:
                    shape(bundle)
                    canonical = True
                except ValueError:
                    canonical = False
                # Historical 5011b5e is evaluated on its actual kernel input,
                # not on the apparent call names in its diagnostic dialect.
                kernel = store.read(output['validation']['projection_ref']) if 'projection_ref' in output['validation'] else bundle
                primitive_calls = [x for x in walk(kernel['bir']) if x.get('expr') == 'call' and x.get('primitive') in CATALOG]
                diagnostics = output.get('translation', {})
                call_records = diagnostics.get('calls', [])
                by_span = {tuple(x['span']): x for x in call_records}
                historical = historical_sites(row['source'], bundle) if not call_records else {}
                sites = []
                for call in row['calls']:
                    recorded = by_span.get(tuple(call['span']))
                    if recorded is not None:
                        info = {key: value for key, value in recorded.items() if key != 'span'}
                    elif tuple(call['span']) in historical:
                        info = historical[tuple(call['span'])]
                    else:
                        info = {'state': 'CALL_UNKNOWN', 'semantically_modeled': False,
                                'reason': 'historical translator has no source-site call evidence; no canonical primitive calls emitted' if not primitive_calls else 'historical emitted calls cannot be associated to this source site',
                                'comparison': 'semantic unsupported is known; finer historical resolution status unavailable'}
                    sites.append(dict(call, **info))
                hits = unsupported(bundle)
                result.update(slice_passed=output['context'] == 'slice', canonical=canonical,
                              coverage=output['coverage'], syntax_coverage=output.get('syntax_coverage'),
                              gates=output['validation']['gates'], levels=validation['levels'],
                              checks=validation['checks'], returns={key: spec['returns'] for key, spec in bundle['bcs']['functions'].items()},
                              no_unsupported=not hits, unsupported=hits, calls=sites,
                              # Keep each cohort's exact population and all UNKNOWNs.
                              return_facts=diagnostics.get('returns', {}))
            except Exception as error:
                result.update(error=type(error).__name__ + ': ' + str(error), calls=[dict(c, state='CALL_UNKNOWN', semantically_modeled=False, reason='translation failed') for c in row['calls']])
            records.append(result)
            if (index + 1) % 100 == 0:
                print(label, index + 1, flush=True)
    payload = {'label': label, 'python': frozen['python'], 'manifest_hash': digest(manifest_path.read_text()), 'records': records}
    (OUT / (label + '.json.gz')).write_bytes(gzip.compress((json.dumps(payload, ensure_ascii=False) + '\n').encode(), mtime=0))


def summarize(rows):
    calls = [c for r in rows for c in r.get('calls', [])]
    counts = Counter(c['state'] for c in calls)
    unresolved = sum(not c.get('semantically_modeled', False) for c in calls)
    coverage = Counter()
    for row in rows:
        coverage.update(row.get('coverage', {}).get('counts', {}))
    total = sum(coverage.values())
    return {'total_functions': len(rows), 'slice_passed': sum(r.get('slice_passed', False) for r in rows),
            'slice_failed': sum(not r.get('slice_passed', False) for r in rows),
            'canonical_bundle_count': sum(r.get('canonical', False) for r in rows),
            'raw_no_unsupported_functions': sum(r.get('slice_passed', False) and r.get('no_unsupported', False) for r in rows),
            'total_source_calls': len(calls), 'resolved_calls': sum(c.get('target') is not None for c in calls),
            'semantically_modeled_calls': len(calls) - unresolved,
            'partially_modeled_calls': counts['CALL_PARTIALLY_MODELED'], 'unmodelable_calls': unresolved,
            'unmodelable_call_rate': unresolved / len(calls) if calls else None,
            'call_states': dict(counts),
            'fully_covered_functions': sum(r.get('coverage', {}).get('total', 0) > 0 and r['coverage']['mapped'] == 1 for r in rows),
            'known_return_type_count': sum(any('unknown' not in t for t in r.get('returns', {}).values()) for r in rows),
            'unknown_return_type_count': sum(not any('unknown' not in t for t in r.get('returns', {}).values()) for r in rows),
            'coverage_counts': dict(coverage), 'coverage_total': total,
            'explicit_coverage': coverage['E'] / total if total else None,
            'mapped_coverage': (coverage['E'] + coverage['P'] + coverage['A']) / total if total else None,
            'validator_status_distribution': dict(Counter(r.get('gates', {}).get('enter_behavior', 'ERROR') for r in rows)),
            'errors': sum('error' in r for r in rows)}


def comparison():
    versions = {name: read_result(name) for name in ('be3b568', '5011b5e', 'current')}
    before = versions['be3b568']['records']
    a = {r['id'] for r in before}
    b = {r['id'] for r in before if r.get('slice_passed')}
    c = {r['id'] for r in versions['current']['records'] if r['id'] not in b and r.get('slice_passed')}
    cohorts = {'A_all': sorted(a), 'B_original_sliced': sorted(b), 'C_newly_sliced': sorted(c)}
    frozen_calls = {call['id'] for r in before for call in r['calls'] if not call.get('semantically_modeled')}
    values = {}
    for label, data in versions.items():
        if {r['id'] for r in data['records']} != a or data['manifest_hash'] != versions['be3b568']['manifest_hash']:
            raise ValueError('incomparable population or source hashes')
        values[label] = {name: summarize([r for r in data['records'] if r['id'] in ids]) for name, ids in cohorts.items()}
        values[label]['fixed_original_unmodeled_sites'] = dict(Counter(call['state'] for r in data['records'] for call in r['calls'] if call['id'] in frozen_calls))
    result = {'cohorts': cohorts, 'fixed_original_unmodeled_call_ids': sorted(frozen_calls), 'versions': values,
              'complete_function_evidence': {label: [r['id'] for r in data['records'] if r.get('coverage', {}).get('total', 0) and r['coverage']['mapped'] == 1] for label, data in versions.items()},
              'legacy_115_cohort': {label: {'baseline_function_ids': sorted(r['id'] for r in before if r.get('slice_passed') and any('callable' in str(x) for x in r.get('unsupported', []))), 'still_callable_unsupported': sum(r['id'] in {q['id'] for q in before if q.get('slice_passed') and any('callable' in str(x) for x in q.get('unsupported', []))} and any('callable' in str(x) for x in r.get('unsupported', [])) for r in data['records'])} for label, data in versions.items()},
              'definitions': {'unmodelable': 'not semantically modeled at this exact source call site; missing/skipped output never counts as repaired', 'fully_covered': 'original inventory.coverage mapped==1 with nonempty original denominator', 'raw_no_unsupported': 'legacy structural metric, reported separately from semantic coverage', 'historical_resolution': 'recover exact AST/wire expression pairs only; retain UNKNOWN where historical source-site evidence is unavailable; never retrospectively assume imports'}}
    (OUT / 'comparison.json').write_text(json.dumps(result, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', nargs=2, metavar=('CODE', 'LABEL'))
    parser.add_argument('--version', choices=['be3b568', '5011b5e', 'f85040a', 'current', 'compare', 'manifest'])
    args = parser.parse_args()
    frozen = OUT / 'manifest.json'
    if args.worker:
        worker(Path(args.worker[0]), args.worker[1], frozen)
    elif args.version == 'manifest':
        data = manifest()
        if len(data['functions']) != 361:
            raise ValueError('population differs from 361-function baseline')
        frozen.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    elif args.version == 'compare':
        comparison()
    else:
        label = args.version or 'current'
        if label == 'current':
            subprocess.run([sys.executable, __file__, '--worker', str(REPO), label], check=True)
        else:
            with tempfile.TemporaryDirectory(prefix='historical-', dir=OUT) as temp:
                archive = Path(temp) / 'code.tar'
                with archive.open('wb') as output:
                    subprocess.run(['git', '-C', str(REPO), 'archive', label], stdout=output, check=True)
                with tarfile.open(archive) as archived:
                    archived.extractall(temp, filter='data')
                subprocess.run([sys.executable, __file__, '--worker', temp, label], check=True)


if __name__ == '__main__':
    main()
