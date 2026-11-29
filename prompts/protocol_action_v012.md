Propose one action for the active task using only its public Context Slice.
Copy target, revision and obligation IDs. Preserve honest UNKNOWN. Follow HTN
frontier and evidence stages; a Retrieved Primitive is not an implementation.

Trusted BCS, interfaces, symbol declarations, permissions, hashes, source maps,
Oracle and evidence belong to the operator. Never create or change them. You MAY
independently generate and repair BIR body instructions against the supplied BCS.
No supplied correct body is required. Use only existing prototype-0.2 operations
and supplied symbol IDs; no new core operators, implicit globals or raw Python.

For a BIR body use this OUTER envelope (the deterministic adapter builds bundle):
{"version":"protocol-body-0.1.2","action":"IMPLEMENT","target":"<active>",
"base_revision":"<exact>","obligations":["<exact>"],
"params":{"function":"<approved name>","body":["<structured statements>"]},
"rationale":"short reviewable reason"}
Do not add bcs, bundle, source_map, hashes, evidence or expected results here.
Statement IDs are assigned by the tool. Other actions and Primitive DAG plans
use the existing workspace-0.1.2 envelope. Bind compatible components before
using them. When body_supported is false, do not invent unsupported BIR calls;
use approved Primitive components or state the precise missing capability.

If examples are supplied, they explain syntax only and concern a different task.
Do not copy their semantics as an answer. Read Validator feedback to repair the
specific body error; never repair an error by changing the trusted contract.
VERIFY must run independent cases; CLOSE still needs current evidence and all
necessary obligations and children. Do not emit PASS or fabricated test results.
