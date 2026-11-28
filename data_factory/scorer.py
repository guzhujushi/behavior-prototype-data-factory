"""Transparent feature extraction, never an estimated correctness probability."""
from .common.schema import digest

VERSION = "lexicographic-0.1"
COMPARABILITY = ("state", "policy", "catalog", "evaluator", "budget", "domain")


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def features(checks, required_obligations, *, tokens=None, calls=0, seconds=0, terminal="UNKNOWN"):
    statuses = [row["status"] for row in checks]
    obligations = list(required_obligations)
    return {"kind": "heuristic", "scorer": VERSION, "checks": len(statuses),
            "pass": statuses.count("PASS"), "fail": statuses.count("FAIL"),
            "unknown": statuses.count("UNKNOWN"), "unchecked": statuses.count("UNCHECKED"),
            "stale": statuses.count("STALE"), "required_count": len(obligations),
            "unresolved_rate": ratio(sum(o["status"] != "PASS" for o in obligations), len(obligations)),
            "contract_coverage": ratio(sum(o["status"] == "PASS" for o in obligations), len(obligations)),
            "tokens": tokens, "calls": calls, "seconds": seconds, "terminal": terminal,
            "success_probability": None}


def rank(candidates):
    if not candidates:
        return []
    reference = tuple(candidates[0]["context"][key] for key in COMPARABILITY)
    for item in candidates:
        if tuple(item["context"][key] for key in COMPARABILITY) != reference:
            raise ValueError("incomparable candidates")
    def key(item):
        # Hard failures and blocking UNKNOWN cannot be compensated by cost.
        eligibility = {"PASS": 0, "UNKNOWN": 1, "FAIL": 2}[item["gate"]]
        final = {"PASS": 0, "UNKNOWN": 1, "NOT_RUN": 1, "FAIL": 2}[item["terminal"]]
        tokens = item["cost"].get("tokens")
        return eligibility, final, tokens is None, tokens or 0, item["cost"]["calls"], item["id"]
    return sorted(candidates, key=key)


def preference(left, right):
    rank([left, right])  # Enforce all context identities before comparing labels.
    if left["terminal"] not in ("PASS", "FAIL") or right["terminal"] not in ("PASS", "FAIL"):
        return None
    if left["gate"] != "PASS" or right["gate"] != "PASS":
        return None
    if left["terminal"] == right["terminal"]:
        return None
    return {"chosen": left["id"] if left["terminal"] == "PASS" else right["id"],
            "rejected": right["id"] if left["terminal"] == "PASS" else left["id"],
            "scope": "evaluated_fixture_only"}
