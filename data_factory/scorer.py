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


# Versioned progress scoring deliberately leaves v0.1 signatures and historical
# prompt/record hashes unchanged. There are no learned success probabilities.
PROGRESS_VERSION = 'workspace-progress-0.1.2'


def progress_features(before, after, feedback, *, cost):
    nodes_before, nodes_after = before['nodes'], after['nodes']
    required = sum(len(n['obligations']) for n in nodes_after.values())
    verified = sum(len(n['obligations']) for n in nodes_after.values()
                   if n['verification'] and n['verification'].get('status') == 'PASS'
                   and n['verification'].get('executed') is True)
    changed = any(before.get(k) != after.get(k) for k in
                  ('nodes', 'facts', 'unknown_records'))
    return dict(kind='heuristic', scorer=PROGRESS_VERSION, success_probability=None,
        trusted_information_gain=feedback.get('information_gain', 0),
        obligation_progress=feedback.get('obligation_progress', 0),
        obligation_coverage=ratio(verified, required),
        required_obligations=required, verified_obligations=verified,
        effective_bindings=feedback.get('effective_bindings', 0),
        duplicate_query=int(bool(feedback.get('duplicate_query'))),
        duplicate_decomposition=int(bool(feedback.get('duplicate_decomposition'))),
        duplicate_action=int(bool(feedback.get('duplicate_action'))),
        state_changed=changed, new_nodes=len(set(nodes_after) - set(nodes_before)),
        honest_unknowns=sum(u['status'] != 'PASS' for u in after['unknown_records'].values()),
        verified_node_delta=sum(n['status'] in {'VERIFIED', 'CLOSED'} for n in nodes_after.values())
            - sum(n['status'] in {'VERIFIED', 'CLOSED'} for n in nodes_before.values()),
        cost=dict(cost))


def rank_progress(candidates):
    """Compare only siblings from exactly the same decision state.

    UNKNOWN is neither an error count nor a negative label. Hard FAIL cannot be
    compensated by efficiency. Only independently closed roots are successes.
    """
    if not candidates:
        return []
    context = candidates[0]['comparison']
    if any(c['comparison'] != context for c in candidates):
        raise ValueError('progress ranking requires the same state/policy/evaluator/budget')
    def key(candidate):
        f = candidate['features']
        cost = f['cost']
        return (candidate['gate'] == 'FAIL', candidate['terminal'] != 'PASS',
                -f['verified_obligations'], -f['trusted_information_gain'],
                -f['effective_bindings'], -f['verified_node_delta'],
                f['duplicate_query'] + f['duplicate_decomposition'] + f['duplicate_action'],
                not f['state_changed'],
                cost.get('money') is None, cost.get('money') or 0,
                cost.get('tokens') is None, cost.get('tokens') or 0,
                cost.get('seconds', 0), candidate['id'])
    return sorted(candidates, key=key)


def progress_preference(left, right):
    rank_progress([left, right])
    # Unexplored, pending, tool errors and honest UNKNOWN never become negatives.
    if left.get('outcome') not in {'verified_success', 'business_counterexample'}:
        return None
    if right.get('outcome') not in {'verified_success', 'business_counterexample'}:
        return None
    if left['outcome'] == right['outcome']:
        return None
    return dict(chosen=left['id'] if left['outcome'] == 'verified_success' else right['id'],
                rejected=right['id'] if left['outcome'] == 'verified_success' else left['id'],
                scope='same-state-independent-executed-evidence-only')
