"""Real state transitions for the D2 cancellation-policy path."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from . import d2_oracle
from .workspace import visible_slice
from ..common.records import versions
from ..common.schema import ROOT, digest, parse, schema, validate

CASE_REPO = "https://github.com/guzhujushi/behavior-prototype-data-factory"
POLICY_FILE = "examples/d2/cancellation-policy.json"
POLICY_FACT = "order.cancellation_policy"
ORDER_FLOW = "order.cancel"
CASE_FAMILY = "d2-order-cancellation"
REQUIRED = ["preserve-order-state", "apply-current-cancellation-policy"]


class D2Runner:
    """The operator registers one local source. Actions can only name its fact ID."""

    def __init__(self, store, *, source_root=ROOT):
        self.store = store
        self.source_root = Path(source_root).resolve()
        self.state = {
            "target": ORDER_FLOW, "description": "Cancel an order when the order policy allows it.",
            "obligations": REQUIRED.copy(), "permissions": [POLICY_FACT],
            "unknowns": [POLICY_FACT], "catalog": [], "phase": "open",
            "binding_check": "PASS", "policy_ref": None, "rule_check": "UNKNOWN", "business_check": None,
        }

    def visible(self):
        return dict(visible_slice(self.state), base_revision=digest(self.state))

    def read_policy(self):
        path = (self.source_root / POLICY_FILE).resolve()
        if not path.is_relative_to(self.source_root):
            raise ValueError("D2 policy source left the configured root")
        raw = path.read_bytes()
        policy = validate("d2_cancellation_policy", parse(raw.decode("utf-8")))
        return {"repo": CASE_REPO, "path": POLICY_FILE, "sha256": sha256(raw).hexdigest(),
                "line": 1, "end_line": len(raw.splitlines()), "data": policy}

    def dependencies(self, policy_ref):
        return {
            "policy": policy_ref,
            "oracle": sha256(Path(d2_oracle.__file__).read_bytes()).hexdigest(),
            "checker": sha256(Path(__file__).read_bytes()).hexdigest(),
            "policy_schema": digest(schema("d2_cancellation_policy")),
            "runtime_versions": versions("reasoning_action"),
        }

    def apply(self, action):
        validate("reasoning_action", action)
        before = deepcopy(self.state)
        if before["phase"] == "closed":
            return {"gate": "FAIL", "reason": "task closed"}
        if (action["target"] != before["target"] or action["base_revision"] != digest(before)
                or set(action["obligations"]) != set(before["obligations"])
                or not set(action["dependencies"]) <= {POLICY_FACT} - set(before["unknowns"])):
            return {"gate": "FAIL", "reason": "action target, revision, obligations or dependencies differ"}
        kind = action["action"]
        if kind == "REQUIRE":
            if action["params"] != {"query": POLICY_FACT} or POLICY_FACT not in before["permissions"]:
                return {"gate": "FAIL", "reason": "query outside registered D2 source"}
        elif kind not in {"VERIFY", "CLOSE"} or action["params"]:
            return {"gate": "FAIL", "reason": "action outside the D2 contract"}
        elif before["policy_ref"] is None:
            return {"gate": "UNKNOWN", "reason": "request the policy first"}

        try:
            source = self.read_policy()
        except (OSError, ValueError):
            if before["business_check"]:
                self.state["business_check"] = dict(before["business_check"], status="STALE")
            self.state["rule_check"] = "STALE" if before["policy_ref"] else "UNKNOWN"
            self.state["unknowns"] = [POLICY_FACT]
            return {"gate": "UNKNOWN", "reason": "registered policy source unavailable or invalid"}
        source_ref = self.store.artifact(source)
        dependencies = self.dependencies(source_ref)
        previous = before["business_check"]
        invalidated = None
        if previous and (previous["dependencies"] != dependencies or previous["status"] == "STALE"):
            invalidated = dict(previous, status="STALE")
            self.state["business_check"] = invalidated

        self.state["policy_ref"] = source_ref
        self.state["rule_check"] = "PASS"
        self.state["unknowns"] = []
        feedback = {"gate": "PASS", "source_ref": source_ref, "invalidated": invalidated}
        if kind == "REQUIRE":
            return feedback
        if kind == "VERIFY":
            allowed = frozenset(source["data"]["cancellable_states"])

            def cancel(order_status):
                return (True, "cancelled") if order_status in allowed else (False, order_status)

            oracle = d2_oracle.check_cancellation(cancel)
            self.state["business_check"] = {
                "node": ORDER_FLOW, "status": oracle["status"], "dependencies": dependencies,
                "oracle_ref": self.store.artifact(oracle),
            }
            return dict(feedback, gate=oracle["status"], business_check=self.state["business_check"])
        current = self.state["business_check"]
        if not current or current["status"] != "PASS":
            return dict(feedback, gate="FAIL" if current and current["status"] == "FAIL" else "UNKNOWN",
                        reason="a fresh passing independent business check is required")
        self.state["phase"] = "closed"
        return dict(feedback, terminal="PASS", business_check=current)
