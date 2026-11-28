"""Synthetic contract fixture for a future M3 Workspace adapter."""
import copy

from ..common.schema import digest, validate
from ..common.teacher_input import SLICE_FIELDS


class MockRunner:
    mode = "mock"

    def __init__(self, state, max_calls=4):
        self.state = copy.deepcopy(state)
        self.max_calls = max_calls
        self.calls = 0
        self.seen = set()

    def propose(self, action):
        validate("reasoning_action", action)
        if self.calls >= self.max_calls:
            raise ValueError("mock call budget exhausted")
        self.calls += 1
        before = copy.deepcopy(self.state)
        if action["base_revision"] != digest(before) or action["target"] != before["target"]:
            return before, {"gate": "FAIL", "reason": "revision/target", "mode": "mock"}
        if not set(before["obligations"]) <= set(action["obligations"]):
            return before, {"gate": "FAIL", "reason": "required obligations omitted", "mode": "mock"}
        fingerprint = digest(action)
        if fingerprint in self.seen:
            return before, {"gate": "FAIL", "reason": "duplicate state/action", "mode": "mock"}
        self.seen.add(fingerprint)
        if action["action"] in ("CLOSE", "VERIFY"):
            return before, {"gate": "UNKNOWN", "reason": "M3 and independent evidence unavailable", "mode": "mock"}
        after = copy.deepcopy(before)
        if action["action"] == "DECOMPOSE":
            children = action["params"].get("children", [])
            if not children or len(children) != len(set(children)):
                return before, {"gate": "FAIL", "reason": "invalid decomposition", "mode": "mock"}
            after["unknowns"] = sorted(set(before["unknowns"]) | set(children))
        elif action["action"] in ("REQUIRE", "CLARIFY"):
            if not action["params"].get("query"):
                return before, {"gate": "FAIL", "reason": "missing query", "mode": "mock"}
        return after, {"gate": "PASS", "reason": "mock contract only", "mode": "mock"}

    def apply(self, action):
        after, feedback = self.propose(action)
        if feedback["gate"] == "PASS":
            self.state = after
        return feedback


def visible_slice(task):
    # Explicit whitelist: evaluator answers, hidden tests and source never enter this slice.
    return {key: copy.deepcopy(task[key]) for key in SLICE_FIELDS}
