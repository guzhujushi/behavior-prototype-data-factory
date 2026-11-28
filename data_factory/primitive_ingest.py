"""Stage immutable proposals without editing the v0.2 catalog."""
from behavior_proto.primitive import CATALOG, PROVIDERS, expand_body, get_summary, link_primitives
from behavior_proto.profile import valid_type

from .common.schema import digest, validate


def ingest(proposal, store):
    validate("primitive_proposal", proposal)
    semantic = proposal["semantic_record"]
    if not all(valid_type(t) for t in [*semantic["inputs"], semantic["output"]]):
        raise ValueError("unsupported semantic type")
    ref = proposal["target_ref"]
    snapshot = digest({"catalog": CATALOG, "providers": PROVIDERS})
    status, reason, provider = "UNKNOWN", "candidate registry requires M2", None
    if proposal["operation"] == "reuse" and ref in CATALOG:
        if semantic != CATALOG[ref]:
            status, reason = "FAIL", "same identity with different semantics"
        else:
            status, reason, provider = link_primitives(ref, semantic["inputs"])
    if proposal["provider_proposal"]:
        pp = proposal["provider_proposal"]
        if pp["semantic_revision"] != semantic["revision"] or pp["python"] != "3.12.*":
            status, reason = "FAIL", "incompatible proposed provider"
        else:
            status, reason = "UNKNOWN", "proposed provider has no trusted evidence"
    result = {"proposal": proposal, "snapshot": snapshot, "state": "Candidate",
              "compatibility": status, "reason": reason,
              "matches": [row["id"] for row in get_summary(semantic["id"].split(".")[0])]}
    store.append("primitives", digest(proposal), result)
    return result


def main():
    from .cli import run
    run("ingest")


if __name__ == "__main__":
    main()
