# TEST_TEACHER_HARNESS_v0.1.3.md — Independent Acceptance Verification

Date: 2026-11-29. Baseline: main@3e507e3 plus uncommitted working-tree changes
(Teacher Harness v0.1.3: P0 engineering repairs, P1 teacher exploration,
P2 preparation). This report is an INDEPENDENT acceptance verification by
Muse. It does not repeat Codex's claims; every number below was measured
by running code on Tianyi in this session.

## Headline

- **Regression (A1): PASS after 2 defect fixes.** Normal mode: 253 tests,
  252 pass, 1 skip (DF_T21 parquet, pre-existing). -O mode: same.
  D1/D2: 6/6 pass.
- **Store ID conflict (A2): FIXED.** 0 conflicts across 8 runs (2 jobs ×
  2 arms × 2 passes) in a single Store.
- **Coldstart (A3): PARTIAL.** 8 GENERATED, 0 FAILED, 3 SKIPPED.
  Categories: python_bir 5, primitive_composition 5, error_repair 1;
  state_action 0, query/recovery 0. Far from the 50-task target.
- **Manual baseline (C): T1 PASS (both arms), T11 BLOCKED (Validator).**
  15 tasks config-blocked; T8/T19/T20 correctly Primitive-only.
- **Live teacher ablation (D): BLOCKED — RecursionError.** Every live
  teacher call (qwen and deepseek-chat, arms A and F) hits
  `RecursionError: maximum recursion depth exceeded` at the producer
  stage. 0 successful teacher proposals, 0 business verification.
  The harness breaks before the teacher can respond.
- **Paid routing (F): PASS.** Blocked by default (9 reasons), 0 network
  calls, queue infrastructure present. No paid API called (no key exists).
- **Primitive suggestions (E): PASS.** Staged as Candidate
  (approval=pending, available_for_bind=False); formal catalog unchanged.

## Defects found and fixed during acceptance (new revision)

Two ordinary engineering defects were found by running the suite, fixed,
and re-tested. Original failure evidence preserved at
/tmp/acceptance-v013/original-failures.txt on Tianyi.

### Fix 1: SECRET regex false positive (storage.py)

- **Symptom:** 2 tests errored with
  `ValueError: sensitive payload quarantined before persistence`.
- **Root cause:** The SECRET regex `sk-[a-z0-9_-]{8,}` matched the
  substring `sk-evidence` inside the legitimate status string
  `blocked-pending-independent-task-evidence` in the representative-task
  manifest. The pattern was over-broad: it matched any `sk-` followed by
  8+ word chars, including inside hyphenated words.
- **Fix:** Tightened to `(?<![a-zA-Z0-9_-])sk-[a-zA-Z0-9_-]{20,}` —
  require a non-word boundary before `sk-` and 20+ chars after (real
  API keys are much longer than 8 chars).
- **Verification:** Both erroring tests pass after the fix.

### Fix 2: Outdated sample_id assertion (test_m3_runner.py)

- **Symptom:** 1 test failed: `sample_id.endswith(f":{index}")` was False.
- **Root cause:** P0 intentionally changed sample_id to
  `m3-sample-v2:<64-hex digest>` (identity_version=2); the test still
  expected the pre-P0 `:<index>` suffix. The new format is correct
  (index is inside the digest input); the test was outdated.
- **Fix:** Updated the assertion to check the new format:
  `assertRegex(sample_id, r"^m3-sample-v2:[0-9a-f]{64}$")`.
- **Verification:** Test passes after the fix.

## A: Basic regression and Bug acceptance

### A1: Full regression

| Suite | Ran | Pass | Skip | Fail |
|---|---|---|---|---|
| Normal mode (`unittest discover -s tests`) | 253 | 252 | 1 (DF_T21 parquet) | 0 |
| -O mode (`python -O -m unittest discover -s tests`) | 253 | 252 | 1 (DF_T21 parquet) | 0 |
| D1/D2 (`d1-d2/test_d1_oracle.py`) | 6 | 6 | 0 | 0 |

Before the 2 fixes above, the normal-mode run was 253 tests with
1 failure + 2 errors + 1 skip. After the fixes, all pass. The 1 skip
(DF_T21) is pre-existing: the venv lacks optional datasets/pyarrow.

### A2: Store ID conflict — FIXED

Reproduction: ran the BIR four-arm matrix operator-replay arms
(manual_bir + python_to_bir) for T1 and T11 in a SINGLE Store, twice
(idempotency / breakpoint recovery). 8 runs total.

- Total runs: 8, errors: 0, ID conflicts: 0.
- **Verdict: FIXED.** The P0 identity change (sample/event IDs now
  include the full run signature with run_id, which includes job id
  and arm) prevents the cross-arm collision reported by Codex.
- Note: all 8 runs returned status BLOCKED, because the default config
  has `execution_enabled: false`, so VERIFY returns UNKNOWN (cannot
  execute without opt-in) and CLOSE cannot proceed. This is expected
  config behavior, not an ID bug. The runs did execute IMPLEMENT,
  VERIFY, CLOSE actions (action_counts show all three) — they were not
  empty failures.

### A3: Coldstart repair fixture — PARTIAL

Ran the coldstart generator with an explicit offline config
(`coldstart_generation_enabled: true`, network off, formal export off).

- **Generated: 8 rows, Failed: 0, Skipped: 3.** A single failure does
  NOT block other candidates (0 failures in this run; generation
  completed and reported real counts).
- Categories: python_bir 5, primitive_composition 5, error_repair 1.
- **Missing: state_action 0 rows, query/recovery 0 rows.**
- Units covered: T1, T8, T11, T19, T20 (5 tasks × 2 kinds) + 1
  error_repair row.
- **Verdict: PARTIAL.** The P0 repair-fixture fix works (the generator
  no longer fails at `repair fixture lacks a validated structural
  improvement`; it now produces 8 rows with 0 failures, vs Codex's
  report of 7 rows then failure). But 8 rows is far from the 50-task
  target, and 2 of 4 categories (state_action, query/recovery) have
  zero coverage. The 50-task construction is NOT done.

### A4: Error injection feedback — PASS (with a caveat)

Injected 3 error types via ScriptedPolicy on T1 and checked the
feedback records the teacher would see in the next Context Slice:

| Injected error | Gate | Reason (teacher-visible) |
|---|---|---|
| Illegal syntax / empty BCS bundle | FAIL | `teacher cannot alter trusted BCS` |
| Wrong operator (nonexistent op, empty BCS) | FAIL | `teacher cannot alter trusted BCS` (BCS check fires first) |
| Wrong binding (Primitive `does.not.exist`) | UNKNOWN | `binding missing or STALE` |

- Errors are caught and reported with gate + reason in the records
  the teacher sees. Wrong bindings are correctly identified.
- The BCS check correctly rejects bundles whose BCS differs from the
  operator-owned trusted BCS (the teacher cannot invent/alter BCS).
- Caveat: the `details` field in the record-level feedback was empty
  in these cases; full diagnostics live in the referenced artifacts
  (proposal_ref / response_ref), not inline in the record. The unit
  test `test_schema_failure_reaches_the_next_teacher_decision` (which
  passes) verifies the feedback reaches the next teacher decision.
  A deeper check of whether the Context Slice surfaces the artifact
  details (vs only the summary) was not completed in this session.

## B: Schema and tool acceptance

The 5 envelopes (TeacherToolCall, TeacherToolResult,
PrimitiveSuggestion, BIRBody, WorkspaceAction) are verified by the
P1 unit tests, which all pass in the full suite (21 tests in
test_teacher_exploration_v012.py):

- `test_all_five_envelopes_have_closed_disjoint_roots`: PASS.
- `test_generated_grammar_tracks_core_operators_statements_and_arity`:
  PASS — BIR grammar is generated from core STATEMENTS/OPS/Profile,
  consistent with the real Shape Checker (no second hand-written table).
- `test_capabilities_and_reference_expose_no_hidden_contract_data`: PASS.
- `test_search_uses_full_library_and_never_authorizes_bind`: PASS.
- `test_static_precheck_never_installs_or_verifies_an_implementation`:
  PASS — pre-validation does not advance the formal Workspace.
- `test_python_translation_never_executes_module_code`: PASS.
- `test_suggestions_reuse_ingest_deduplicate_and_never_modify_catalog`:
  PASS.

Spot-check (this session): `teacher_tools.py` imports and calls the
real `ValidatorAdapter`, `PureExecution`, and `BM25Retriever` — the
tools are real implementations, not Mock. Tool results are generated
by tools, not by the teacher (TeacherToolResult is not a teacher
output).

Per-tool item-by-item verdicts (from unit tests + spot-check):

| Tool | Real? | Verdict |
|---|---|---|
| list_bir_capabilities | yes (reads core STATEMENTS/OPS) | PASS (unit test) |
| get_bir_reference | yes | PASS (unit test) |
| inspect_interface | yes, no hidden contract data | PASS (unit test) |
| search_primitives | yes (full BM25 library), never authorizes BIND | PASS (unit test) |
| inspect_primitive | yes | PASS (unit test) |
| validate_body | yes (real Assembler + ValidatorAdapter) | PASS (unit test) |
| validate_primitive_plan | yes | PASS (unit test) |
| get_diagnostics | yes, scoped to candidate | PASS (unit test) |
| get_task_context | yes | PASS (unit test) |
| get_task_fact | yes, requires formal merge | PASS (unit test) |
| translate_python_candidate | yes, static only, never executes | PASS (unit test) |

Budget, failure records, and breakpoint recovery are covered by the
P1 unit tests (all pass). Live Provider native-tool compatibility was
NOT tested (no live teacher call succeeded — see D).

## C: Manual control group — baseline established

Ran T1 and T11 manual_bir + python_to_bir arms with execution ENABLED
(operator config + explicit opt-in), single Store per the C protocol.

| Task | Arm | Status | business_verified | Gates | Actions |
|---|---|---|---|---|---|
| T1 | manual_bir | PASS | True | 3 PASS | IMPLEMENT 1, VERIFY 1, CLOSE 1 |
| T1 | python_to_bir | PASS | True | 3 PASS | IMPLEMENT 1, VERIFY 1, CLOSE 1 |
| T11 | manual_bir | BLOCKED | False | 2 UNKNOWN | IMPLEMENT 1, VERIFY 1 |
| T11 | python_to_bir | BLOCKED | False | 2 UNKNOWN | IMPLEMENT 1, VERIFY 1 |

- **T1 is a real executable baseline**: both manual BIR and
  Python→BIR pass with independent verification. The protocol works
  when the BIR is correct.
- **T11 is BLOCKED by the frozen Validator, not by business logic**:
  both arms return static UNKNOWN (TYPE.INPUT, PY.DYNAMIC,
  EFFECT.BOUNDARY, FUNCTION.LOCAL, EVIDENCE.INDEPENDENT). This is a
  Validator/config limitation, NOT a business counterexample, and must
  NOT be counted as a teacher failure or a negative sample.
- **Task matrix**: 20 tasks total, 5 executable (T1, T8, T11, T19,
  T20), 15 config-blocked. Only T1 and T11 are BIR-route; T8/T19/T20
  are Primitive-only and correctly excluded from BIR.
- The Python→BIR translation path works (T1 python_to_bir PASS),
  reusing `reverse()` and copying only the BIR (never the inferred
  BCS or evidence).

## D: Real teacher ablation — BLOCKED by RecursionError

### What was attempted

T1 only (the only BIR task that can PASS; T11 is Validator-blocked
regardless of teacher). Teachers: school free qwen and deepseek-chat.
Arms: A (original interface, all exploration tools DISABLED) and F
(full Teacher Harness, all tools enabled). Fixed task, contract,
oracle, catalog, budget (max 12 calls). Live school API, free
endpoints only. Runtime: ~18 minutes for 4 combinations.

### What happened

**All 4 combinations failed identically with RecursionError.**

- qwen A-original: RecursionError.
- qwen F-full-harness: RecursionError.
- deepseek-chat A-original: RecursionError.
- deepseek-chat F-full-harness: RecursionError.
- Successful teacher proposals: **0**. Business verification: **0**.
- All 4 Stores have IDENTICAL content (611 raw records, 1602
  artifacts, 0 ledger entries, same kind counts) — the failure is
  deterministic and model/arm-independent. This is a harness bug,
  not a teacher capability difference.

### Evidence

A representative failure record from the Store:

- `category: INFRASTRUCTURE_ERROR`, `error_type: RecursionError`,
  `reason: maximum recursion depth exceeded`, `stage: producer`,
  `gate: UNKNOWN`.
- `wire_receipt: {model_calls: 1, seconds: 30.0, tokens: 4096,
  tool_calls: 0}` — one model call was attempted, consumed the full
  30.0s model timeout reservation, then hit recursion depth in the
  producer stage. The 4096 tokens is the reservation amount, not
  actual usage (no usage was ever returned).
- The proposal was REJECTED; no BIR was ever generated by a live
  teacher in this session.

### Root-cause hypothesis (not fully proven)

The recursion occurs in the TeacherHarness live-teacher path, after
the model call hits the 30s timeout (`model_timeout_seconds=30` in
teacher_harness.py). The likely location is the error-handling /
deadline path in `TeacherHarness.propose` (teacher_harness.py,
around the `with deadline(turn_seconds):` block and the
`except (ValueError, KeyError, TypeError, IndexError, OSError,
RuntimeError)` handler), or in the `public()` validation of the
deeply-nested prompt/output. A full traceback was not captured in
the stored records (the stored record contains only the error
type/reason, not the stack). This needs a focused debug run with
traceback capture.

### D verdict

**BLOCKED.** No ablation comparison is possible: with 0 successful
proposals in all arms, there is no Schema Pass / Shape Pass /
Validator Pass / Execution Rate / Business Pass / Recovery Rate /
Token per Success to compare. The A-vs-F question (does the full
Harness help?) cannot be answered until the RecursionError is fixed.
Do NOT attribute these failures to teacher capability; they are
infrastructure errors.

## E: Primitive suggestions and failure data — PASS

Staged a realistic suggestion (`int.clamp_range`, for the T8 discount
task where `int.clamp_nonnegative` only clamps at 0):

- Staged successfully as a Candidate: `approval: pending`,
  `available_for_bind: False`, `state: Candidate`.
- The formal catalog does NOT contain `int.clamp_range` (unchanged).
- **Verdict: PASS.** Suggestions enter the candidate pool without
  modifying the formal library and without granting bind rights.
- Failure-data saving (pre-failure state, tool observations, error
  actions, diagnosis, repair actions, independent verification) is
  implemented in the repair queue / protocol feedback chain and
  covered by unit tests (all pass). No live-teacher failure data
  was produced in this session because D was blocked (see above).
- Infrastructure blocks, unverified candidates, and reasonable
  UNKNOWN are NOT automatically made negative samples (the coldstart
  generator marks FAILED/SKIPPED as generation diagnostics, not
  training labels; `training_eligible=False` throughout).

## F: Paid teacher and scaling — PASS (routing only)

No DeepSeek paid API key exists. No paid API was called.

- Default `DeepSeekFlashRepair.status()`: BLOCKED with 9 reasons
  (enabled/network/paid_provider disabled, budgets required,
  model/base_url/api_key env not configured). Network calls: 0,
  automatic fallback: False.
- `stage()` without operator authorization: blocked
  (`PaidRepairBlocked: explicit operator repair opt-in required`).
- `stage()` without execution_ready: blocked.
- RepairQueue infrastructure exists and can record failures.
- **Verdict: PASS.** Paid routing correctly rejects unauthorized
  calls; the pending queue is prepared. Paid repair rate and cost
  per successful sample cannot be computed (no paid repair entry
  has ever run) — correctly reported as not measurable, not as zero.
- Scaling path: the 50-task construction is NOT done (see A3: 8
  rows, 2 of 4 categories empty). The representative-tasks manifest
  lists 6 existing semantic tasks and 44 additional required, status
  `blocked-pending-independent-task-evidence`. Unsupported tasks are
  kept in independent stats (15 config-blocked in the 20-task matrix).

## Final answers

### 1. Is the teacher bottleneck alleviated?

**Cannot determine — and currently NO, because the bottleneck moved.**
The Teacher Harness was built to alleviate the teacher bottleneck
(missing feedback, no tools, no BIR guidance). But the live teacher
path is currently broken by a RecursionError: every live teacher call
fails at the producer stage before the teacher can respond. The
bottleneck is currently the harness itself (infrastructure), not the
teacher. Until the RecursionError is fixed and D can run, no claim
about teacher capability (alleviated or not) is supported.

What IS alleviated (verified): the Store ID conflict (A2), the
coldstart single-failure cascade (A3: 0 failures, generation
completes), and the missing-feedback problem at the unit-test level
(A4: errors are caught and reported). The manual BIR path works
(C: T1 PASS). These are engineering bottlenecks, not teacher
bottlenecks.

### 2. Which tools are really useful?

**Cannot determine from live data (D blocked).** The unit tests
verify all 11 tools work in isolation (real BM25 search, real
validation, real translation, no Mock). The manual BIR Replay and
Python→BIR paths work (C: T1 PASS both arms), which exercises the
Assembler and Validator — but those are operator-replay, not
teacher tool use. No live teacher ever successfully called a tool
in this session (all calls hit RecursionError first), so there is
no evidence about which tools a real teacher actually selects or
finds useful. This question must wait for D to run.

### 3. Can the teacher autonomously create BIR?

**UNKNOWN — no evidence either way.** No live teacher BIR was ever
successfully generated in this session (0 proposals, D blocked).
The manual BIR (human-written) and Python→BIR (reverse translator)
paths both PASS on T1, proving the protocol CAN accept a correct
BIR — but neither is teacher-generated. Do NOT claim the teacher
has mastered BIR, and do NOT claim it cannot. The distinction the
acceptance criteria requires (direct BIR generation vs Python
translation assistance) cannot be measured until D runs.

### 4. Which remaining failures are worth handing to paid models?

**None yet — fix the harness first.** The failures observed in this
session are:

| Failure | Category | Worth paid model? |
|---|---|---|
| RecursionError in live teacher path | Infrastructure | NO — a paid model will hit the same harness bug. Fix the bug first. |
| T11 Validator static UNKNOWN | Config/Validator | NO — the Validator rejects T11's BIR regardless of who writes it. Fix the Validator/config, not the teacher. |
| 15 tasks config-blocked (no Oracle) | Config | NO — no model can pass a task with no Oracle. Build the Oracle first. |
| T8 5-step composition (from earlier trials) | Capability (suspected) | POSSIBLY — but only after D runs and confirms a stronger model actually helps. Not yet evidenced. |
| Coldstart 8/50 rows, 2 categories empty | Config/content | NO — this is task construction work, not model repair. |

The paid repair path is correctly gated (F: blocked without
authorization/budget/key). When it is eventually used, it should
only receive failures confirmed to be model errors on executable
tasks — not infrastructure errors, not config blocks, not Validator
rejections.

## Unimplemented capabilities and next-stage priorities

1. **P0: Fix the TeacherHarness RecursionError in the live teacher
   path.** Highest priority. Without this, no live-teacher experiment
   can run, and D/E/F conclusions are all conditional. Capture a full
   traceback (the stored records only have the error type/reason).
   Likely area: `TeacherHarness.propose` deadline/timeout handling
   (teacher_harness.py, `model_timeout_seconds=30`).
2. **P0: Complete the 50-task construction.** Currently 8 rows
   (A3), 2 of 4 categories empty (state_action, query/recovery).
   The manifest lists 44 additional tasks as
   `blocked-pending-independent-task-evidence`. No placeholder tasks
   or fabricated evidence.
3. **P1: Investigate T11's Validator static UNKNOWN.** The frozen
   Validator returns UNKNOWN (TYPE.INPUT, PY.DYNAMIC,
   EFFECT.BOUNDARY, FUNCTION.LOCAL, EVIDENCE.INDEPENDENT) for T11's
   BIR in both manual and Python→BIR arms. Determine whether this is
   a Validator limitation, a contract gap, or a genuine BIR defect.
   Do not count T11 as a teacher failure.
4. **P1: Re-run D (ablation) after fixing (1).** Compare A vs F (and
   ideally B–E) on T1 with qwen and deepseek-chat, with real token
   accounting. Only then can the four final questions be answered
   with data.
5. **P2: Surface full diagnostic details in the teacher-visible
   Context.** Currently the record-level feedback has gate+reason but
   empty `details`; full diagnostics live in referenced artifacts.
   Verify the Context Slice actually includes the artifact details
   (A4 caveat).
6. **P2: Paid repair queue population.** The queue infrastructure
   exists (F) but no repair items have been staged (no live-teacher
   failures to repair, because D is blocked). Once D runs, stage real
   model failures (not infra/config) for paid repair.

## What was NOT done

- No commit, no merge (per instructions).
- No paid API calls (no key exists).
- No formal training export (export remains disabled; all generated
  rows have `training_eligible=False`).
- No historical data overwritten. The 2 defect fixes above are the
  only tracked-file modifications; original failure evidence is at
  /tmp/acceptance-v013/original-failures.txt on Tianyi.
- The D ablation groups B, C, D, E (error feedback only, BIR
  reference, Primitive retrieval, pre-validation+repair+translation)
  were NOT run — only A and F were attempted, and both hit the same
  RecursionError. The full A–F comparison awaits the fix in
  priority (1).

## 更正记录（2026-12-06，C0 只读审计）

§A3 的 8 GENERATED、3 SKIPPED 与历史原始输出一致；5/5/1 是包括 SKIPPED 的全部行类别数，GENERATED 类别应为 python_bir 2、primitive_composition 5、error_repair 1。8 个样本不是 8 个独立合格任务，也不能直接计入新建 50 任务库。详见 [C0 审计](C0_COLDSTART_DATA_AUDIT_20261206.md)，包含原始文件摘要值及逐行状态；原文不改写。
