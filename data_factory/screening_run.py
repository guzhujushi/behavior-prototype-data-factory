"""Explicit network acceptance runner; uses only free official API, never a teacher.

Run with a trusted config whose network_enabled is true. The supplied config is
read only; the default offline configuration is never silently overridden.
"""
import argparse
from pathlib import Path

from .common.schema import ROOT, canonical, parse, validate
from .discover_projects import discover, github_search, save_project_candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/data_factory.json')
    parser.add_argument('--repo', action='append', required=True, help='owner/name, repeat 3-5 times')
    args = parser.parse_args()
    if not 3 <= len(args.repo) <= 5:
        parser.error('acceptance requires 3-5 repositories')
    config = parse(args.config.read_text())
    destination = ROOT / 'reports/data_factory/df2-screening'
    destination.mkdir(parents=True, exist_ok=True)
    try:
        metadata = github_search(config['discovery']['goal'], config=config, repositories=args.repo)
    except Exception as error:
        # Do not include response bodies, credentials or untrusted exception payloads.
        (destination / 'run.json').write_text(canonical({
            'status': 'blocked', 'error_type': type(error).__name__,
            'repositories': args.repo, 'candidate_count': 0,
            'note': 'No fetched candidates; inspect controlled API status. No paid routes used.'}) + '\n')
        raise SystemExit('Discovery blocked; no candidates produced') from None
    records = [validate('project_candidate', discover(row, config['discovery']['goal'],
                                                     filters=config.get('discovery'))) for row in metadata]
    (destination / 'metadata.json').write_text(canonical(metadata) + '\n')
    (destination / 'candidates.jsonl').write_text(''.join(canonical(row) + '\n' for row in records))
    results = [save_project_candidate(row) for row in records]
    (destination / 'run.json').write_text(canonical({'status': 'complete', 'candidate_count': len(records),
                                                   'saves': results, 'network': 'authenticated gh api only'}) + '\n')
    print(canonical(results))


if __name__ == '__main__':
    main()
