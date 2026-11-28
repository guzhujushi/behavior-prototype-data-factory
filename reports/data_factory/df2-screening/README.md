# DF2 screening implementation and acceptance

Branch: `codex/df2-screening-agent`, based on main `8e0bac6`.

## Acceptance status

Implementation and local regression complete. **Real repository acceptance is blocked, not passed.**
On 2026-11-28 the official anonymous GitHub API returned HTTP 403 with remaining
quota 0; reset advertised as 11:40:45 UTC. Sandbox DNS also requires network
approval. No GitHub CLI login is configured. No candidate output is fabricated.
Attempted targets: mahmoud/boltons, more-itertools/more-itertools, pallets/click.
See [run.json](./run.json). No API keys or environment configuration were read.

## Re-run after API quota resets

Create a trusted temporary copy of the normal config with `network_enabled: true`
and `max_total_calls: 20` (original config remains offline and unchanged), then:

```sh
.venv-df/bin/python -B -m data_factory.screening_run --config TRUSTED_CONFIG.json \
  --repo mahmoud/boltons --repo more-itertools/more-itertools --repo pallets/click
```

The runner writes metadata.json and candidates.jsonl beside this report, validates
each record against the authoritative schema, and saves eligible review records
only to `data/review/projects.jsonl`. Excluded records remain in the report, never
in the review candidate store. All review statuses remain pending. No dataset
admission or reviewer events are performed. A blocked run must not be interpreted
as a successful current run even if output from an older run exists.

## Behavior and limits

- Search goals accept words, spaces and limited punctuation; injected GitHub
  qualifiers, paths, URLs and shell syntax are rejected. Only fixed GitHub API
  endpoints are called; README links never cause requests or execution.
- Default branch resolved to a 40-character SHA before tree/blob reads. Truncated
  trees fail closed. File inventory determines has_tests, recorded explicitly in
  quality evidence; schema has no separate has_tests property. Age means days.
- README purpose/usage extraction is deterministic and conservative, not a claim
  that the text is trustworthy. Description remains independent metadata.
- MIT, Apache-2.0 and BSD license fingerprints must agree with SPDX metadata.
  Unrecognized/missing/conflicting licenses become UNKNOWN with blocking risks.
- Metadata and content criteria/evidence/risks use dimension prefixes, preserving
  the existing schema. Optional discovery filters cover minimum stars, minimum
  age in days and license allowlist. Archived/fork status is flagged for review.
- Test presence is not reproducibility proof: dependency/CI paths are evidence,
  contents and actual isolated test execution remain UNKNOWN. Reproducibility
  and incomplete lineage are explicit blockers pending human evidence.
- Four benchmark projects and named evaluation families are conservatively
  excluded by identity/lineage tokens, including forks with known parents. The
  exclusion document does not enumerate every CoderEval/BaxBench/etc. upstream;
  therefore an unmatched project is never represented as lineage-cleared.
- Suggested tasks are labeled unreviewed suggestions; primitives can remain empty.
- Fixed save facade accepts only a record. Existing Store root configuration and
  CLI --root remain trusted application arguments for backwards compatibility;
  model tool schemas accept neither paths, shell, download URLs nor approvals.
  JSONL is atomically republished from immutable SQLite rows, with deduplication;
  review events do not rewrite candidates. Excluded records return excluded.
- Public API has a separate in-memory request count bounded by max_total_calls;
  no model requests or paid routes are needed. Live CLI proposals enforce enabled
  network and free bulk routing. No retries bypass an API rate-limit response.

## Tests

Normal and optimized full suites: 79 tests each, 78 passed and 1 skipped
(dataset extras absent). Baseline 75 plus 4 new screening tests.
D1/D2 oracle: 6 passed. Logs: [normal](./tests-normal.txt),
[optimized](./tests-optimized.txt), [d1-d2](./tests-d1-d2.txt).

New tests cover query validation, real inventory parsing, license agreement and
UNKNOWN, pinned tree requests, network/budget guards, exclusion, fixed-save
parameter rejection, schema rejection of approvals, and untrusted text retention
without execution. Existing CLI/deduplication/reviewer-event tests remain passing.
