"""Deterministic Primitive retrieval over the read-only L0 catalog."""
import math
import re
from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from typing import Protocol

from behavior_proto.primitive import CATALOG


class Retriever(Protocol):
    """Interface shared by lexical and future vector retrievers."""

    name: str

    def retrieve(self, query, *, limit=10):
        """Return ranked Primitive candidates for a natural-language task."""


_WORD = re.compile(r"[a-z0-9]+")
_CAMEL = re.compile(r"([a-z0-9])([A-Z])")
_IRREGULAR = {"adding": "add", "added": "add", "summing": "sum", "summed": "sum"}


def _stem(token):
    if token in _IRREGULAR:
        return _IRREGULAR[token]
    if len(token) > 5 and token.endswith("ing"):
        token = token[:-3]
    elif len(token) > 4 and token.endswith("ed"):
        token = token[:-2]
    if len(token) > 4 and token.endswith("ies"):
        token = token[:-3] + "y"
    elif len(token) > 4 and token.endswith("sses"):
        token = token[:-2]
    elif len(token) > 4 and token.endswith(("ches", "shes", "xes", "zes")):
        token = token[:-2]
    elif len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        token = token[:-1]
    return token


def tokenize(text):
    """Split prose and identifiers into lowercase, lightly normalized terms."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    spaced = _CAMEL.sub(r"\1 \2", text)
    return [_stem(term) for term in _WORD.findall(spaced.casefold())]


def _collect_text(value, parts):
    if isinstance(value, Mapping):
        for key, item in value.items():
            parts.append(str(key))
            _collect_text(item, parts)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_text(item, parts)
    elif value is not None:
        parts.append(str(value))


def _document_tokens(entry):
    parts = []
    for field in ("id", "description", "tags", "inputs", "output", "errors", "effects",
                  "contracts", "obligations"):
        _collect_text(entry.get(field), parts)
    return tokenize(" ".join(parts))


class BM25Retriever:
    """Lexical BM25 ranking with deterministic ID tie-breaking."""

    name = "bm25"

    def __init__(self, catalog=None, *, k1=1.5, b=0.75):
        if isinstance(k1, bool) or not isinstance(k1, (int, float)) or k1 <= 0:
            raise ValueError("k1 must be a positive number")
        if isinstance(b, bool) or not isinstance(b, (int, float)) or not 0 <= b <= 1:
            raise ValueError("b must be between 0 and 1")
        catalog = CATALOG if catalog is None else catalog
        if not isinstance(catalog, Mapping):
            raise TypeError("catalog must be a mapping")
        if any(not isinstance(entry, Mapping) for entry in catalog.values()):
            raise ValueError("catalog entries must be mappings")
        self.k1 = float(k1)
        self.b = float(b)
        self.catalog = deepcopy(dict(catalog))
        self._documents = []
        for key in sorted(self.catalog):
            tokens = _document_tokens(self.catalog[key])
            self._documents.append((key, self.catalog[key], len(tokens), Counter(tokens)))
        self._average_length = (
            sum(length for _, _, length, _ in self._documents) / len(self._documents)
            if self._documents else 0.0
        )

    @staticmethod
    def _limit(limit):
        if limit is None:
            return None
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer or None")
        return limit

    def retrieve(self, query, *, limit=10):
        limit = self._limit(limit)
        terms = sorted(set(tokenize(query)))
        if not terms or not self._documents:
            return []
        total = len(self._documents)
        ranked = []
        for key, entry, length, frequencies in self._documents:
            matched = [term for term in terms if term in frequencies]
            if not matched:
                continue
            score = 0.0
            for term in matched:
                frequency = frequencies[term]
                document_frequency = sum(1 for _, _, _, counts in self._documents if term in counts)
                inverse_frequency = math.log(
                    1 + (total - document_frequency + 0.5) / (document_frequency + 0.5))
                normalizer = frequency + self.k1 * (
                    1 - self.b + self.b * length / self._average_length)
                score += inverse_frequency * frequency * (self.k1 + 1) / normalizer
            candidate = deepcopy(entry)
            candidate.update({"score": score, "matched_terms": matched, "retriever": self.name})
            ranked.append((key, candidate))
        ranked.sort(key=lambda item: (-item[1]["score"], item[0]))
        if limit is not None:
            ranked = ranked[:limit]
        return [candidate for _, candidate in ranked]


def make_retriever(kind="bm25", *, catalog=None):
    """Construct a retriever; the vector slot is reserved for later work."""
    normalized = kind.strip().casefold()
    if normalized == "bm25":
        return BM25Retriever(catalog=catalog)
    if normalized == "vector":
        raise NotImplementedError("vector retrieval is reserved for a later task")
    raise ValueError(f"unknown retriever: {kind}")


def retrieve(query, *, limit=10, catalog=None):
    """Convenience entry point for BM25 retrieval over the default catalog."""
    return BM25Retriever(catalog=catalog).retrieve(query, limit=limit)


__all__ = ["BM25Retriever", "Retriever", "make_retriever", "retrieve", "tokenize"]
