# DF2 screening implementation and acceptance

Branch: `codex/df2-screening-agent`, based on main `8e0bac6`.

## Acceptance status

Three real repositories successfully inspected using **authenticated `gh api`**.
The earlier anonymous HTTP 403 blocker is resolved. No token was read into Python,
printed, or persisted. No paid provider was called and no external code was run.

| Repository | Pinned commit | License | has_tests | Result |
|---|---|---|---|---|
| mahmoud/boltons | d31d821d56c8f7756af9c30a864077f2e5855321 | UNKNOWN | true | pending, license risk blocks admission |
| more-itertools/more-itertools | aa9977698a5e6ae15d3fdfac08a5fc5621c4e179 | MIT | true | pending |
| pallets/click | 08b803cf32ceb2ae6a772c62d5da42757a897d44 | BSD-3-Clause | true | excluded; not saved as review candidate |

All three pass schema validation and retain `review_status: pending`.
Boltons API metadata says NOASSERTION; the license is conservatively UNKNOWN with
an explicit risk despite retaining its LICENSE text. Nothing is approved.

Outputs: [candidate records](./candidates.jsonl), [source metadata and README/LICENSE
text](./metadata.json), [per-field audit](./audit.json), [run result](./run.json).
The fixed review destination is [projects.jsonl](../../../data/review/projects.jsonl):
exactly two pending records and zero reviewer events; excluded click is absent.
`has_tests` comes from each complete pinned file inventory (114 / 39 / 179 files),
not from repository descriptions. Presence does not establish reproducibility;
independent execution and incomplete lineage remain explicit human-review risks.

The real run exposed RST section underline parsing; the parser now skips headings,
separators and directives and extracts full descriptive paragraphs. A regression
covers RST, Markdown fences and untrusted text. Raw text is only evidence.

## Re-run after API quota resets

Create a trusted temporary copy of the normal config with `network_enabled: true`
and `max_total_calls: 30` (original config remains offline and unchanged), then:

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
  network and free bulk routing. All live GitHub API reads use `gh api` with the
  logged-in token; httpx transports remain only for offline unit fixtures.
  Every search sleeps 2 seconds before requesting. A quota 403/429 waits until
  X-RateLimit-Reset (+1 second); Retry-After is supported for secondary limits.
  Missing reset information or generic permission 403 fails safely. Retried
  calls count against the configured request budget. No immediate retry occurs.

## Tests

Normal and optimized full suites: 84 tests each, 83 passed and 1 skipped
(dataset extras absent). Baseline 75 plus 9 new screening/transport tests.
D1/D2 oracle: 6 passed. Logs: [normal](./tests-normal.txt),
[optimized](./tests-optimized.txt), [d1-d2](./tests-d1-d2.txt).

New tests cover query validation, real inventory parsing, license agreement and
UNKNOWN, pinned tree requests, network/budget guards, exclusion, fixed-save
parameter rejection, schema rejection of approvals, and untrusted text retention
without execution. Transport tests also verify authenticated CLI arguments,
search spacing, reset waits, quota retry budgets, ordinary permission denials,
and redaction of authentication errors. Existing CLI/deduplication/reviewer-event
tests remain passing.
