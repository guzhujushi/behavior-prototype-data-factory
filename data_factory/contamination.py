"""Read the frozen contamination table and refuse explicit benchmark sources."""
from dataclasses import dataclass
from pathlib import Path
import re

from .common.schema import ROOT, digest

DEFAULT_EXCLUSION_PATH = ROOT / "reports/data_factory/EXCLUSION_v0.1.md"
_TOKEN = re.compile(r"[a-z0-9+-]+")
_BULLET_NAME = re.compile(r"^([A-Za-z][A-Za-z0-9+_.-]*)\b")
_COMMIT = re.compile(r"^[0-9a-f]{7,64}$", re.IGNORECASE)


def _normalize(name):
    value = str(name).strip().lower().rstrip("/")
    value = value.removesuffix(".git")
    return value.rstrip("+")


def _tokens(value):
    normalized = _normalize(value)
    return {token.rstrip("+") for token in _TOKEN.findall(normalized) if token.rstrip("+")}


def _names_from_text(text):
    names = set()
    in_exclusion = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            in_exclusion = line.startswith("## 排除")
            continue
        if not in_exclusion:
            continue
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if not cells:
                continue
            first = re.split(r"[（(]", cells[0], maxsplit=1)[0].strip(" `*_")
            if re.search(r"[A-Za-z]", first):
                names.add(_normalize(first))
            continue
        if line.startswith(("* ", "- ")):
            for part in re.split(r"[/、，,]", line[2:].strip()):
                match = _BULLET_NAME.match(part.strip())
                if match:
                    names.add(_normalize(match.group(1)))
    names.discard("")
    return tuple(sorted(names))


def _commits_from_text(text):
    commits = set()
    in_exclusion = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            in_exclusion = line.startswith("## 排除")
            continue
        if not in_exclusion or not line.startswith("|"):
            continue
        for cell in (item.strip(" `*_") for item in line.strip("|").split("|")):
            if _COMMIT.fullmatch(cell):
                commits.add(cell.lower())
    return tuple(sorted(commits))


@dataclass(frozen=True)
class ExclusionTable:
    """Content-addressed view of the human-owned exclusion list."""

    names: tuple
    sha256: str
    path: str
    commits: tuple = ()

    @classmethod
    def load(cls, path=DEFAULT_EXCLUSION_PATH):
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        return cls(_names_from_text(text), digest(text), str(path), _commits_from_text(text))

    @classmethod
    def from_text(cls, text, *, path="<memory>", sha256=None):
        return cls(_names_from_text(text), sha256 or digest(text), str(path), _commits_from_text(text))

    def matches(self, values):
        found = set()
        for value in values:
            if not isinstance(value, str) or not value.strip():
                continue
            tokens = _tokens(value)
            normalized = _normalize(value)
            for name in self.names:
                if name in tokens or normalized == name or normalized.endswith("/" + name):
                    found.add(name)
            for commit in self.commits:
                if commit == normalized.lower() or commit in tokens:
                    found.add(commit)
        return sorted(found)

    def evidence(self):
        return {"path": self.path, "sha256": self.sha256, "names": list(self.names),
                "commits": list(self.commits)}


def structured_identities(*values):
    """Flatten only caller-selected provenance fields, never free-form rationale text."""
    result = []
    for value in values:
        if isinstance(value, str):
            result.append(value)
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                result.extend(structured_identities(item))
        elif isinstance(value, dict):
            for key in ("repo", "commit", "path", "source", "id", "candidate_ref", "target_ref",
                        "lineage", "clone_hashes", "task_family"):
                if key in value:
                    result.extend(structured_identities(value[key]))
    return result
