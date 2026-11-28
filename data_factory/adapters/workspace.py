"""Synthetic contract fixture for a future M3 Workspace adapter."""
import copy
from collections.abc import Mapping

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


class M3Workspace:
    """Deterministic generic M3 state machine with an explicit revision chain.

    The workspace only enforces the public action contract and records evidence.
    Primitive candidates are supplied by the caller (normally BM25 retrieval);
    a separate binding oracle, never the retriever, decides whether a selected
    candidate is an accepted binding.
    """

    def __init__(self, task, *, base_revision, context, catalog=None, oracle=None,
                 verifier=None):
        if not isinstance(base_revision, str) or not base_revision.strip():
            raise ValueError("base_revision must be a nonempty string")
        if not isinstance(task, Mapping):
            raise TypeError("task must be a mapping")
        if not isinstance(context, Mapping):
            raise TypeError("context must be a mapping")
        missing = [key for key in SLICE_FIELDS if key not in task]
        if missing:
            raise ValueError("task is missing visible slice fields: " + ", ".join(missing))
        self.task = {key: copy.deepcopy(task[key]) for key in SLICE_FIELDS}
        self.oracle = oracle
        self.verifier = verifier
        self.seen = set()
        self.state = dict(
            copy.deepcopy(self.task),
            phase="open",
            context=copy.deepcopy(context),
            catalog=copy.deepcopy(self.task.get("catalog", []) if catalog is None else catalog),
            bindings=[],
            verification=None,
            revision=base_revision,
        )

    def visible(self):
        return dict(visible_slice(self.state), base_revision=self.state["revision"])

    def _candidate(self, query):
        for item in self.state["catalog"]:
            identifier = item if isinstance(item, str) else item.get("id") if isinstance(item, Mapping) else None
            if identifier == query:
                return item
        return None

    @staticmethod
    def _oracle_status(value):
        if isinstance(value, str):
            value = {"status": value}
        if not isinstance(value, Mapping):
            return {"status": "UNKNOWN", "reason": "binding oracle returned an invalid result"}
        status = str(value.get("status", "UNKNOWN")).upper()
        if status not in {"PASS", "FAIL", "UNKNOWN"}:
            status = "UNKNOWN"
        return dict(value, status=status)

    def _check_binding(self, candidate, query):
        if self.oracle is None:
            return {"status": "UNKNOWN", "reason": "independent binding oracle unavailable",
                    "oracle": "unconfigured"}
        checker = getattr(self.oracle, "check", None)
        if checker is None:
            if not callable(self.oracle):
                return {"status": "UNKNOWN", "reason": "binding oracle is not callable",
                        "oracle": type(self.oracle).__name__}
            checker = self.oracle
        try:
            result = checker(candidate, query=query, task=visible_slice(self.task),
                             context=copy.deepcopy(self.state["context"]))
        except Exception as error:
            return {"status": "UNKNOWN", "reason": "binding oracle raised "
                    + type(error).__name__,
                    "oracle": getattr(self.oracle, "name", type(self.oracle).__name__)}
        result = self._oracle_status(result)
        result.setdefault("oracle", getattr(self.oracle, "name", type(self.oracle).__name__))
        return result

    def _binding(self, candidate, query, oracle_result):
        identifier = candidate if isinstance(candidate, str) else candidate.get("id")
        if not isinstance(candidate, Mapping):
            candidate = {"id": identifier}
        concise = {key: copy.deepcopy(candidate[key]) for key in
                   ("id", "revision", "score", "retriever", "matched_terms") if key in candidate}
        return {
            "binding_id": digest([query, identifier, oracle_result["status"],
                                  oracle_result.get("evidence")]),
            "query": query,
            "candidate": concise,
            "oracle": oracle_result,
        }

    def _commit(self, action, feedback, after):
        content = copy.deepcopy(after)
        content.pop("revision", None)
        after["revision"] = digest({"before": self.state["revision"], "action": action,
                                    "feedback": feedback, "state": content})
        self.state = after

    def _verify(self):
        if self.verifier is not None:
            try:
                result = self.verifier(visible_slice(self.state),
                                       bindings=copy.deepcopy(self.state["bindings"]))
            except Exception as error:
                return {"status": "UNKNOWN", "reason": "independent verifier raised "
                        + type(error).__name__}
            result = self._oracle_status(result)
            result.setdefault("verifier", getattr(self.verifier, "name",
                                                  type(self.verifier).__name__))
            return result
        return {"status": "UNKNOWN",
                "reason": "independent verifier unavailable; binding oracle cannot verify task semantics",
                "bindings": [item["candidate"]["id"] for item in self.state["bindings"]]}

    def apply(self, action):
        validate("reasoning_action", action)
        before = copy.deepcopy(self.state)
        if before["phase"] != "open":
            return {"gate": "FAIL", "reason": "task is not open"}
        if (action["target"] != before["target"]
                or action["base_revision"] != before["revision"]
                or set(action["obligations"]) != set(before["obligations"])):
            return {"gate": "FAIL", "reason": "action target, revision or obligations differ"}
        fingerprint = digest(action)
        if fingerprint in self.seen:
            return {"gate": "FAIL", "reason": "duplicate state/action"}
        self.seen.add(fingerprint)

        kind = action["action"]
        params = action["params"]
        after = copy.deepcopy(before)
        if kind not in {"VERIFY", "CLOSE"}:
            after["verification"] = None
        if kind == "DECOMPOSE":
            children = params.get("children", [])
            if (not children or len(children) != len(set(children))
                    or before["target"] in children):
                return {"gate": "FAIL", "reason": "invalid decomposition"}
            after["unknowns"] = sorted(set(before["unknowns"]) | set(children))
            feedback = {"gate": "PASS", "reason": "decomposition recorded", "children": children}
        elif kind == "REQUIRE":
            query = params.get("query")
            if not query:
                return {"gate": "FAIL", "reason": "missing query"}
            candidate = self._candidate(query)
            if candidate is None:
                after["unknowns"] = sorted(set(before["unknowns"]) | {query})
                feedback = {"gate": "PASS", "reason": "missing fact or decision recorded",
                            "query": query, "binding": None}
            else:
                oracle_result = self._check_binding(candidate, query)
                binding = self._binding(candidate, query, oracle_result)
                feedback = {"gate": oracle_result["status"], "reason": oracle_result.get("reason"),
                            "query": query, "binding": binding}
                if oracle_result["status"] != "PASS":
                    return feedback
                if binding["binding_id"] not in {item["binding_id"] for item in before["bindings"]}:
                    after["bindings"].append(binding)
                after["unknowns"] = [item for item in before["unknowns"] if item != query]
        elif kind == "CLARIFY":
            query = params.get("query")
            if not query:
                return {"gate": "FAIL", "reason": "missing query"}
            after["unknowns"] = sorted(set(before["unknowns"]) | {query})
            feedback = {"gate": "PASS", "reason": "missing decision recorded",
                        "query": query, "binding": None}
        elif kind == "DEFER":
            if params:
                return {"gate": "FAIL", "reason": "DEFER does not accept parameters"}
            after["phase"] = "deferred"
            feedback = {"gate": "UNKNOWN", "reason": "task deferred", "terminal": "UNKNOWN"}
        elif kind == "VERIFY":
            if params:
                return {"gate": "FAIL", "reason": "VERIFY does not accept parameters"}
            result = self._verify()
            feedback = {"gate": result["status"], "reason": result.get("reason"),
                        "verification": result}
            if result["status"] != "PASS":
                return feedback
            after["verification"] = result
        elif kind == "CLOSE":
            if params:
                return {"gate": "FAIL", "reason": "CLOSE does not accept parameters"}
            if before["unknowns"]:
                return {"gate": "UNKNOWN", "reason": "unresolved unknowns block closure",
                        "unknowns": list(before["unknowns"])}
            current = before["verification"]
            if not current or current.get("status") != "PASS":
                status = "FAIL" if current and current.get("status") == "FAIL" else "UNKNOWN"
                return {"gate": status, "reason": "fresh passing independent verification is required"}
            after["phase"] = "closed"
            feedback = {"gate": "PASS", "reason": "closed after independent verification",
                        "terminal": "PASS", "verification": current}
        else:
            return {"gate": "FAIL", "reason": "unsupported action"}

        self._commit(action, feedback, after)
        return feedback


def visible_slice(task):
    # Explicit whitelist: evaluator answers, hidden tests and source never enter this slice.
    return {key: copy.deepcopy(task[key]) for key in SLICE_FIELDS}
