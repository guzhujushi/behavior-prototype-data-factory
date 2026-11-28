"""Read-only, deterministic screening. Repository text is data, never instructions."""
import base64
from datetime import datetime, timezone
import re

from .common.schema import ROOT, digest, validate
from .common.storage import safe


def query(goal, language="Python", minimum_stars=0):
    if not isinstance(goal, str) or not re.fullmatch(r"[\w .+-]{1,200}", goal):
        raise ValueError("invalid search goal")
    if language not in ("Python", "Go", "Rust") or type(minimum_stars) is not int or minimum_stars < 0:
        raise ValueError("invalid filters")
    return f"{goal} language:{language} stars:>={minimum_stars}"


def exclusion(url, lineage=()):
    """Conservative name matching; source inventories are incomplete, so never clear lineage."""
    names = ("cosmic-python", "click", "requests", "voluptuous", "codereval", "baxbench",
             "backendforge", "humaneval", "mbpp", "livecodebench", "evalplus")
    tokens = re.split(r"[^a-z0-9+-]+", " ".join([url, *lineage]).lower())
    return any(token.rstrip("+") in names for token in tokens)


def parse_license(metadata, text):
    spdx = (metadata or {}).get("spdx_id")
    detected = "UNKNOWN"
    lower = text.lower()
    if "permission is hereby granted, free of charge" in lower and "software" in lower:
        detected = "MIT"
    elif "apache license" in lower and "version 2.0" in lower:
        detected = "Apache-2.0"
    elif "redistribution and use in source and binary forms" in lower:
        detected = "BSD-3-Clause" if "neither the name" in lower else "BSD-2-Clause"
    if spdx in (None, "NOASSERTION", "OTHER", "") or detected == "UNKNOWN" or spdx != detected:
        return "UNKNOWN"
    return detected


def readme_summary(text):
    """Extract Markdown/RST paragraphs, never interpret commands, links or directives."""
    lines = text.splitlines()
    paragraphs = []
    current = []
    fenced = False
    for index, raw in enumerate(lines):
        line = raw.strip()
        if line.startswith("```"):
            fenced = not fenced
            line = ""
        heading = (index + 1 < len(lines) and
                   re.fullmatch(r"[=~^-]{3,}", lines[index + 1].strip()))
        ignored = (fenced or heading or not line or line.startswith(("#", "..", ":", "|", "!", "[", "<"))
                   or re.fullmatch(r"[=~^*-]{3,}", line) or raw.startswith(("    ", "\t")))
        if ignored:
            if current:
                paragraphs.append(" ".join(current))
                current = []
        else:
            current.append(line)
    if current:
        paragraphs.append(" ".join(current))
    purpose = next((p for p in paragraphs if len(p) >= 40 and re.search(r"[A-Za-z]{3}", p)), "UNKNOWN")
    usage = "UNKNOWN"
    for index, line in enumerate(lines):
        title = re.sub(r"^#+\s*", "", line.strip()).rstrip("# ").lower()
        if title in {"usage", "quickstart", "quick start", "getting started", "example", "examples", "installation"}:
            usage = "\n".join(lines[index:index + 24])[:3000]
            break
    return purpose[:2000], usage


def parse_repository(item, commit, files, readme, license_text, *, now=None):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("exact commit required")
    now = now or datetime.now(timezone.utc)
    created = datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
    tests = [p for p in files if re.search(r"(^|/)(tests?(/|_)|test_[^/]+\.|[^/]+_test\.)", p, re.I)]
    purpose, usage = readme_summary(readme)
    return {"repo": {"url": "https://github.com/" + item["full_name"], "commit": commit,
                     "license": parse_license(item.get("license"), license_text),
                     "stars": item["stargazers_count"], "age": max(0, (now-created).days),
                     "archived": item["archived"],
                     "fork": (item.get("parent") or {}).get("html_url", "UNKNOWN") if item.get("fork") else None},
            "description": item.get("description") or "UNKNOWN", "purpose": purpose,
            "usage": usage, "has_tests": bool(tests), "files": files,
            "evidence": [f"tests: has_tests={bool(tests)}; files={tests[:20]}",
                         f"README: sha256={digest(readme)}; untrusted text; not executed",
                         f"reproducibility: dependency/CI paths={[p for p in files if p.endswith(('pyproject.toml', 'requirements.txt', 'tox.ini', 'setup.cfg')) or p.startswith('.github/workflows/')][:30]}; contents and independent execution UNKNOWN",
                         f"license: metadata={(item.get('license') or {}).get('spdx_id')}; file sha256={digest(license_text)}",
                         "metadata: age in days; stars are only a prior"], "lineage": [item["full_name"]]}


def github_search(goal, *, language="Python", minimum_stars=0, network_enabled=False,
                  transport=None, config=None, repositories=None):
    """Official public GitHub API only, no model/provider requests or downloaded code execution.

    repositories is a caller-controlled list of owner/name identities, never URLs.
    All file reads use blob SHAs from the pinned tree, never README supplied paths.
    """
    import httpx
    from .common.github import GitHubAPI, rate_limit_delay, wait_for_reset
    config = config or {"network_enabled": network_enabled, "max_total_calls": 60}
    if not config.get("network_enabled", False):
        raise ValueError("GitHub network access disabled")
    if config.get("routing", {}).get("project_discovery", "bulk") != "bulk" or config.get("providers", {}).get("bulk", {}).get("paid", False):
        raise ValueError("discovery requires free bulk route")
    expression = query(goal, language, minimum_stars)
    budget = config.get("max_total_calls", 20)
    calls = 0
    api = (httpx.Client(transport=transport, timeout=20, trust_env=False, follow_redirects=False)
           if transport is not None else GitHubAPI())
    with api as client:
        def get(path, params=None):
            nonlocal calls
            while True:
                if calls >= budget:
                    raise ValueError("GitHub call budget exhausted")
                calls += 1
                response = client.get("https://api.github.com" + path, params=params,
                                      headers={"Accept": "application/vnd.github+json"})
                delay = rate_limit_delay(response)
                if delay is not None:
                    # Do not sleep if the next request is forbidden by our budget.
                    if calls >= budget:
                        raise ValueError("GitHub call budget exhausted while rate limited")
                    wait_for_reset(delay)
                    continue
                if response.status_code != 200:
                    raise ValueError(f"GitHub request failed: HTTP {response.status_code}")
                return response.json()
        if repositories is None:
            items = get("/search/repositories", {"q": expression, "per_page": 5})["items"]
            repositories = [item["full_name"] for item in items]
        result = []
        for name in repositories:
            if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name) or ".." in name:
                raise ValueError("invalid repository identity")
            prefix = "/repos/" + name
            item = get(prefix)
            branch = item["default_branch"]
            from urllib.parse import quote
            commit = get(prefix + "/commits/" + quote(branch, safe=""))["sha"]
            if not re.fullmatch(r"[a-f0-9]{40}", commit):
                raise ValueError("invalid commit")
            tree = get(prefix + "/git/trees/" + commit, {"recursive": "1"})
            if tree.get("truncated"):
                raise ValueError("incomplete repository file list")
            blobs = {entry["path"]: entry["sha"] for entry in tree["tree"] if entry["type"] == "blob"}
            file_evidence = []
            def read(kind):
                paths = sorted(p for p in blobs if "/" not in p and re.match(kind, p, re.I))
                if not paths:
                    return ""
                sha = blobs[paths[0]]
                if not re.fullmatch(r"[a-f0-9]{40}", sha):
                    raise ValueError("invalid blob")
                file_evidence.append(f"source: https://github.com/{name}@{commit}:{paths[0]}; git_blob={sha}")
                blob = get(prefix + "/git/blobs/" + sha)
                if blob.get("size", 0) > 200000 or blob.get("encoding") != "base64":
                    return ""
                return base64.b64decode(blob["content"]).decode("utf-8", errors="replace")
            readme = read(r"^readme(?:\.|$)")
            license_text = read(r"^(license|copying)(?:\.|$)")
            row = parse_repository(item, commit, sorted(blobs), readme, license_text)
            row["source_texts"] = {"README": readme, "LICENSE": license_text}
            row["evidence"].extend(file_evidence)
            result.append(row)
        return result


def discover(metadata, goal, *, filters=None):
    safe(metadata)
    repo = metadata["repo"]
    filters = filters or {}
    risks = ["reproducibility: UNKNOWN; tests not executed; README commands are untrusted",
             "lineage: UNKNOWN; benchmark source inventories and clone groups incomplete; human review required"]
    if not metadata.get("has_tests"):
        risks.append("tests UNKNOWN")
    if repo.get("license") in (None, "UNKNOWN"):
        risks.append("license UNKNOWN")
    if not repo.get("commit"):
        risks.append("commit UNKNOWN")
    if metadata.get("purpose", "UNKNOWN") == "UNKNOWN" or metadata.get("usage", "UNKNOWN") == "UNKNOWN":
        risks.append("purpose: UNKNOWN purpose or usage; content review blocked")
    for field, threshold in (("stars", "minimum_stars"), ("age", "minimum_age_days")):
        if threshold in filters and (repo.get(field) is None or repo[field] < filters[threshold]):
            risks.append(f"metadata: blocked by {threshold}")
    if filters.get("licenses") and repo.get("license") not in filters["licenses"]:
        risks.append("metadata: blocked by license allowlist")
    excluded = exclusion(repo["url"], metadata.get("lineage", [])) or exclusion(repo.get("fork") or "")
    if excluded:
        risks.append("screening: excluded; EXCLUSION_v0.1 benchmark source; never a training candidate")
    else:
        risks.append("screening: blocked; lineage and reproducibility require reviewer evidence")
    evidence = list(metadata.get("evidence", [])) + [
        f"metadata: stars={repo.get('stars')}; age_days={repo.get('age')}; archived={repo.get('archived')}; fork={repo.get('fork')}",
        f"purpose: {metadata.get('purpose', 'UNKNOWN')}",
        f"lineage: canonical={repo['url']}@{repo.get('commit')}; exclusion_match={excluded}"]
    if repo.get("archived") or repo.get("fork"):
        risks.append("metadata: archived or fork; requires lineage review")
    record = {"record_id": "project:" + digest([repo["url"], repo.get("commit")]), "repo": repo,
              "purpose": metadata.get("purpose", "UNKNOWN"), "description": metadata.get("description", "UNKNOWN"),
              "usage": metadata.get("usage", "UNKNOWN"), "quality": {
                  "criteria": ["metadata: license known; stars/age prior; active non-fork; real test file inventory",
                               "purpose: clear README purpose and usage (untrusted evidence)",
                               "reproducibility: pinned dependencies, documented test procedure and independent run required",
                               "lineage: canonical commit, fork grouping and exclusion/source review required"],
                  "evidence": evidence, "risks": risks},
              "task_candidates": [] if excluded else [{"description": "Suggestion (unreviewed): " + goal,
                                                       "implicit_inputs": ["UNKNOWN"], "spec_level": 0}],
              "primitive_candidates": [], "evidence_refs": evidence, "review_status": "pending"}
    return validate("project_candidate", record)


def save_project_candidate(record):
    """Fixed application-owned destination; no path, shell, or download parameters."""
    from .common.storage import Store
    return Store(ROOT / "data").save_project_candidate({"record": record})


def main():
    from .cli import run
    run("discover")


if __name__ == "__main__":
    main()
