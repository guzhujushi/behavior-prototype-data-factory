"""Static, source-pinned Primitive mining; staging never certifies or installs code.

Contracts are supplied by the reviewer. The inventory deliberately leaves effects,
types and correctness UNKNOWN rather than inferring guarantees from Python syntax.
"""
import base64
import hashlib
import re
from copy import deepcopy

from .common.schema import digest, validate
from .primitive_ingest import ingest
from .reverse_translate import analyze_slices


def _identity(repo, commit, path):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or ".." in repo:
        raise ValueError("invalid repository identity")
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("exact commit required")
    if not path or path.startswith("/") or "\\" in path or any(
            part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError("invalid source path")


class SourceReader:
    """One shared free GitHub request budget for pinned trees and source blobs."""

    def __init__(self, config, *, client=None):
        self.config = config
        self.client = client
        self.calls = 0

    def _get(self, path, params=None):
        from .common.github import GitHubAPI, rate_limit_delay, wait_for_reset
        if not self.config.get("network_enabled", False):
            raise ValueError("GitHub network access disabled")
        if self.config.get("providers", {}).get("bulk", {}).get("paid", False):
            raise ValueError("mining requires free bulk route")
        while True:
            if self.calls >= self.config.get("max_total_calls", 20):
                raise ValueError("GitHub call budget exhausted")
            self.calls += 1
            if self.client is None:
                with GitHubAPI() as client:
                    response = client.get("https://api.github.com" + path, params=params)
            else:
                response = self.client.get("https://api.github.com" + path, params=params)
            delay = rate_limit_delay(response)
            if delay is not None:
                if self.calls >= self.config.get("max_total_calls", 20):
                    raise ValueError("GitHub call budget exhausted while rate limited")
                wait_for_reset(delay)
                continue
            if response.status_code != 200:
                raise ValueError(f"GitHub request failed: HTTP {response.status_code}")
            return response.json()

    def read(self, repo, commit, path):
        _identity(repo, commit, path)
        prefix = "/repos/" + repo
        tree = self._get(prefix + "/git/trees/" + commit, {"recursive": "1"})
        if tree.get("truncated"):
            raise ValueError("incomplete repository tree")
        entries = [item for item in tree["tree"] if item["path"] == path
                   and item["type"] == "blob" and item.get("mode") == "100644"]
        if len(entries) != 1 or not re.fullmatch(r"[a-f0-9]{40}", entries[0]["sha"]):
            raise ValueError("source must be a regular pinned blob")
        expected = entries[0]["sha"]
        blob = self._get(prefix + "/git/blobs/" + expected)
        ceiling = self.config.get("mining_max_source_bytes", 200000)
        if blob.get("encoding") != "base64" or not isinstance(blob.get("size"), int):
            raise ValueError("invalid source blob encoding or size")
        if not 0 <= blob["size"] <= ceiling:
            raise ValueError("source blob exceeds size limit")
        content = blob.get("content", "")
        if len(content) > (ceiling * 4 // 3 + 4) * 2:
            raise ValueError("encoded source blob exceeds size limit")
        raw = base64.b64decode("".join(content.split()), validate=True)
        if len(raw) != blob["size"] or len(raw) > ceiling:
            raise ValueError("source blob size mismatch")
        return checked_source(raw, repo=repo, commit=commit, path=path, git_blob=expected)


def checked_source(raw, *, repo, commit, path, git_blob):
    """Validate cached or fetched raw bytes against the pinned tree's Git blob."""
    _identity(repo, commit, path)
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if actual != git_blob:
        raise ValueError("source Git blob mismatch")
    return {"repo": repo, "commit": commit, "path": path, "git_blob": git_blob,
            "sha256": hashlib.sha256(raw).hexdigest(), "source": raw.decode("utf-8")}


def inventory(source):
    """Inventory supported function dependency components without executing code."""
    # Revalidate content even when the caller loaded a serialized source record.
    checked = checked_source(source["source"].encode("utf-8"), **{
        key: source[key] for key in ("repo", "commit", "path", "git_blob")})
    if checked["sha256"] != source["sha256"]:
        raise ValueError("source sha256 mismatch")
    plan = analyze_slices(source["source"], source["path"])
    candidates = []
    for part in plan["slices"]:
        units = {target: [item for item in plan["units"]
                          if item["name"] == target.removeprefix("fn:")
                          and item["kind"] == "function"
                          and item["boundary"] == "top-level-function"]
                 for target in part["targets"]}
        # Overloads or repeated definitions are ambiguous source regions. Do not
        # silently pair the first definition with the last definition's closure.
        if any(len(items) != 1 for items in units.values()):
            continue
        for target in part["targets"]:
            name = target.removeprefix("fn:")
            unit = units[target][0]
            ranges = deepcopy(part["ranges"])
            refs = [{key: source[key] for key in ("repo", "commit", "path", "sha256")}
                    | {"line": span["line"], "end_line": span["end_line"]} for span in ranges]
            candidates.append({"candidate_ref": "mined:" + digest([refs, target]),
                               "symbol": name, "range": unit["range"],
                               "source_refs": refs, "slice": deepcopy(part),
                               "assessment": {"dependencies": deepcopy(part["dependencies"]),
                                              "effects": "UNKNOWN", "input_output": "UNKNOWN",
                                              "generality": "review required",
                                              "reuse_value": "review required",
                                              "independent_validation_cost": "review required"}})
    return {"source": {key: source[key] for key in ("repo", "commit", "path", "git_blob", "sha256")},
            "candidates": candidates, "analysis": plan}


def stage(source, symbol, proposal, store):
    """Bind an explicitly reviewed proposal to actual source ranges and ingest it.

    The caller's semantic claims stay untrusted Candidate claims; unresolved source
    and license reviews must remain in obligations/unknowns. No promotion occurs.
    """
    matches = [item for item in inventory(source)["candidates"] if item["symbol"] == symbol]
    if len(matches) != 1:
        raise ValueError("symbol has no supported function slice")
    candidate = matches[0]
    bound = deepcopy(proposal)
    if bound.get("source_refs") and bound["source_refs"] != candidate["source_refs"]:
        raise ValueError("proposal source references differ from pinned dependency closure")
    bound["source_refs"] = candidate["source_refs"]
    bound["candidate_ref"] = candidate["candidate_ref"]
    validate("primitive_proposal", bound)
    result = ingest(bound, store)
    return {"inventory": candidate, "result": result}
