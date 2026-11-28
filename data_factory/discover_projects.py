"""Discovery accepts metadata fixtures or explicitly supplied GitHub API responses."""

from .common.schema import digest, validate
from .common.storage import safe


def query(goal, language="Python", minimum_stars=0):
    if not isinstance(goal, str) or len(goal) > 200 or any(c in goal for c in "\r\n"):
        raise ValueError("invalid search goal")
    if language not in ("Python", "Go", "Rust") or type(minimum_stars) is not int or minimum_stars < 0:
        raise ValueError("invalid filters")
    return f"{goal} language:{language} stars:>={minimum_stars}"


def github_search(goal, *, language="Python", minimum_stars=0, network_enabled=False, transport=None):
    """Official API metadata only. Commit/README/test fields remain unknown until pinned."""
    if not network_enabled:
        raise ValueError("GitHub network access disabled")
    import httpx
    expression = query(goal, language, minimum_stars)
    with httpx.Client(transport=transport, timeout=20, trust_env=False, follow_redirects=False) as client:
        response = client.get("https://api.github.com/search/repositories",
                              params={"q": expression, "per_page": 10},
                              headers={"Accept": "application/vnd.github+json"})
    if response.status_code != 200:
        raise ValueError(f"GitHub metadata request failed: HTTP {response.status_code}")
    return [{"repo": {"url": item["html_url"], "commit": None,
                      "license": (item.get("license") or {}).get("spdx_id"),
                      "stars": item["stargazers_count"], "age": None, "archived": item["archived"],
                      "fork": item.get("parent", {}).get("html_url") if item.get("fork") else None},
             "description": item.get("description") or "UNKNOWN", "purpose": "UNKNOWN",
             "usage": "UNKNOWN", "has_tests": None, "evidence": ["github-repository-search-metadata"]}
            for item in response.json()["items"]]


def discover(metadata, goal):
    safe(metadata)
    repo = metadata["repo"]
    risks = []
    if not metadata.get("has_tests"):
        risks.append("tests UNKNOWN")
    if not repo.get("license"):
        risks.append("license UNKNOWN")
    if not repo.get("commit"):
        risks.append("commit UNKNOWN")
    record = {"record_id": "project:" + digest(repo["url"]), "repo": repo,
              "purpose": metadata.get("purpose", "UNKNOWN"), "description": metadata.get("description", "UNKNOWN"),
              "usage": metadata.get("usage", "UNKNOWN"), "quality": {
                  "criteria": ["test reproducibility", "license", "lineage"], "evidence": metadata.get("evidence", []),
                  "risks": risks}, "task_candidates": [{"description": goal, "implicit_inputs": ["UNKNOWN"],
                                                       "spec_level": 0}],
              "primitive_candidates": [], "evidence_refs": metadata.get("evidence", []), "review_status": "pending"}
    return validate("project_candidate", record)


def main():
    from .cli import run
    run("discover")


if __name__ == "__main__":
    main()
