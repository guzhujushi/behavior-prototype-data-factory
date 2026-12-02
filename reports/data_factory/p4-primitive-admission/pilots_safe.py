"""Replay the same three source slices against historical/current code.

Supplement with imports mechanically selected from the locked original module,
never with guesses from function names. Imports/defaults are parsed, not run.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

REPO = Path('/home/guzhujushi/SSLM/behavior-prototype-data-factory-v0.1.1/behavior-prototype')
OUT = Path('/home/guzhujushi/SSLM/behavior-prototype-data-factory-v0.1.1/behavior-prototype/reports/data_factory/p4-primitive-admission')
BASE = Path('/home/guzhujushi/SSLM/behavior-prototype-data-factory-v0.1.1/behavior-prototype/reports/data_factory/semantic-kernel-v03/inputs')
CASES = [('flatten', Path('/tmp/mi-pilot/more_itertools/recipes.py')),
         ('chunked', Path('/tmp/mi-pilot/more_itertools/more.py')),
         ('first', Path('/tmp/mi-pilot/more_itertools/more.py'))]


def dependency_imports(source, module):
    names = {x.id for x in ast.walk(ast.parse(source)) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)}
    rows = []
    for node in ast.parse(module.read_text()).body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            bound = {alias.asname or (alias.name.split('.')[0] if isinstance(node, ast.Import) else alias.name) for alias in node.names}
            if names & bound:
                rows.append(ast.unparse(node))
    return '\n'.join(rows) + '\n' if rows else ''


def worker(code, label):
    sys.path.insert(0, str(code))
    from data_factory.common.storage import Store
    from data_factory.reverse_translate import reverse
    from behavior_proto.inventory import coverage, translate_source
    try:
        from behavior_proto.reverse_ast import translate_reverse
    except ImportError:
        translate_reverse = translate_source
    results = {}
    with tempfile.TemporaryDirectory(prefix='pilots-', dir=OUT) as temp:
        store = Store(temp)
        for name, original in CASES:
            original_slice = (BASE / (name + '.py')).read_text()
            variants = {'isolated': original_slice,
                        'dependency_imports': dependency_imports(original_slice, original) + original_slice}
            for context, source in variants.items():
                output = reverse(source, store, context='slice')
                bundle = store.read(output['bundle_ref'])
                report = store.read(output['validation']['report_ref'])
                validator_input = store.read(output['validation'].get('input_ref', output['validation'].get('projection_ref', output['bundle_ref'])))
                _, units = translate_reverse(source, 'selected-source.py')
                positions = []
                for unit in units:
                    measured = coverage([unit], report)
                    positions.append(dict(unit, validator_mapped=measured['counts']['E'] == 1))
                results[name + ':' + context] = {'function_source_hash': hashlib.sha256(original_slice.encode()).hexdigest(),
                    'input_hash': hashlib.sha256(source.encode()).hexdigest(), 'source_file': str(original),
                    'output': output, 'bundle': bundle, 'validator_input': validator_input,
                    'same_delivered_and_validated_bundle': bundle == validator_input,
                    'validation_report': report, 'coverage_positions': positions}
        if label == 'current':
            # Actual CLI replay, not just in-process API tests.
            for name, original in CASES:
                source = BASE / (name + '.py')
                args = [sys.executable, '-m', 'data_factory.reverse_translate', '--config', str(REPO / 'configs/data_factory.json'),
                        '--input', str(source), '--root', str(Path(temp) / 'cli'), '--context', 'slice', '--resume', 'semantic-' + name]
                run = subprocess.run(args, cwd=code, capture_output=True, text=True, check=True)
                record = json.loads(run.stdout)
                cli_store = Store(Path(temp) / 'cli')
                cli_bundle = cli_store.read(record['output']['bundle_ref'])
                if cli_bundle != results[name + ':isolated']['bundle']:
                    raise AssertionError('CLI/API canonical bundle mismatch')
                results[name + ':isolated']['cli'] = {'argv': args[1:], 'record': record, 'bundle': cli_bundle}
    (OUT / ('pilots-' + label + '.json')).write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', nargs=2)
    parser.add_argument('--version', choices=['be3b568', '5011b5e', 'f85040a', 'current'], default='current')
    args = parser.parse_args()
    if args.worker:
        worker(Path(args.worker[0]), args.worker[1])
    elif args.version == 'current':
        subprocess.run([sys.executable, __file__, '--worker', str(REPO), args.version], check=True)
    else:
        with tempfile.TemporaryDirectory(prefix='pilot-history-', dir=OUT) as temp:
            archive = Path(temp) / 'code.tar'
            with archive.open('wb') as handle:
                subprocess.run(['git', '-C', str(REPO), 'archive', args.version], stdout=handle, check=True)
            with tarfile.open(archive) as handle:
                handle.extractall(temp, filter='data')
            subprocess.run([sys.executable, __file__, '--worker', temp, args.version], check=True)


if __name__ == '__main__':
    main()
