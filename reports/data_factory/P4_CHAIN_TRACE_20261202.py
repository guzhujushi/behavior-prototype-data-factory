#!/usr/bin/env python3
"""P4 state-trace evidence for itertools.chain.from_iterable (CPython 3.12.3).

Every case is a fixed-input observation of CPython's iterator protocol.  The
expected event sequences are hand-written from the candidate contract and
verified by actually running this file.  No implementation or admission
decision is made here.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import chain
import platform
import sys
from typing import Any


class ProbeIterator:
    """An iterator that records every protocol method invocation."""

    def __init__(self, label: str, values: list[Any], events: list[str]) -> None:
        self.label = label
        self.values = list(values)
        self.events = events
        self.index = 0

    def __iter__(self) -> "ProbeIterator":
        self.events.append(f"{self.label}.__iter__")
        return self

    def __next__(self) -> Any:
        self.events.append(f"{self.label}.__next__")
        if self.index >= len(self.values):
            raise StopIteration
        value = self.values[self.index]
        self.index += 1
        return value


@dataclass(frozen=True)
class TraceResult:
    case_id: str
    title: str
    contract: str
    expected: dict[str, Any]
    actual: dict[str, Any]

    @property
    def passed(self) -> bool:
        return self.expected == self.actual


def capture_next(iterator) -> list[Any]:
    try:
        return ["value", next(iterator)]
    except BaseException as exc:
        return ["error", type(exc).__name__]


def make_chain_trio() -> tuple[list[str], ProbeIterator, ProbeIterator, ProbeIterator, Any]:
    events: list[str] = []
    inner1 = ProbeIterator("inner1", [10, 11], events)
    inner2 = ProbeIterator("inner2", [20], events)
    outer = ProbeIterator("outer", [inner1, inner2], events)
    return events, inner1, inner2, outer, chain.from_iterable(outer)


def trace_01_construction() -> TraceResult:
    events, inner1, inner2, outer, _iterator = make_chain_trio()
    actual = {
        "events": list(events),
        "outer_index": outer.index,
        "inner1_index": inner1.index,
        "inner2_index": inner2.index,
    }
    expected = {
        "events": ["outer.__iter__"],
        "outer_index": 0,
        "inner1_index": 0,
        "inner2_index": 0,
    }
    return TraceResult(
        "T-01",
        "construction acquires only the outer iterator",
        "No inner iterator is acquired or consumed at construction.",
        expected,
        actual,
    )


def trace_02_first_next() -> TraceResult:
    events, inner1, inner2, outer, iterator = make_chain_trio()
    kind, value = capture_next(iterator)
    actual = {
        "result": [kind, value],
        "events": list(events),
        "outer_index": outer.index,
        "inner1_index": inner1.index,
        "inner2_index": inner2.index,
    }
    expected = {
        "result": ["value", 10],
        "events": [
            "outer.__iter__",
            "outer.__next__",
            "inner1.__iter__",
            "inner1.__next__",
        ],
        "outer_index": 1,
        "inner1_index": 1,
        "inner2_index": 0,
    }
    return TraceResult(
        "T-02",
        "first next starts the first inner iterator",
        "The outer is advanced before the inner is acquired and consumed.",
        expected,
        actual,
    )


def trace_03_progression() -> TraceResult:
    events, inner1, inner2, outer, iterator = make_chain_trio()
    values = [capture_next(iterator)[1] for _ in range(3)]
    actual = {
        "values": values,
        "events": list(events),
        "outer_index": outer.index,
        "inner1_index": inner1.index,
        "inner2_index": inner2.index,
    }
    expected = {
        "values": [10, 11, 20],
        "events": [
            "outer.__iter__",
            "outer.__next__",
            "inner1.__iter__",
            "inner1.__next__",
            "inner1.__next__",
            "inner1.__next__",
            "outer.__next__",
            "inner2.__iter__",
            "inner2.__next__",
        ],
        "outer_index": 2,
        "inner1_index": 2,
        "inner2_index": 1,
    }
    return TraceResult(
        "T-03",
        "repeated next preserves inner-to-outer transition order",
        "Consume one inner to exhaustion before advancing the outer.",
        expected,
        actual,
    )


def trace_04_repeated_exhaustion() -> TraceResult:
    events, inner1, inner2, outer, iterator = make_chain_trio()
    values = [capture_next(iterator)[1] for _ in range(3)]
    first_end = capture_next(iterator)
    second_end = capture_next(iterator)
    actual = {
        "values": values,
        "ends": [first_end, second_end],
        "events": list(events),
        "outer_index": outer.index,
        "inner1_index": inner1.index,
        "inner2_index": inner2.index,
    }
    expected = {
        "values": [10, 11, 20],
        "ends": [["error", "StopIteration"], ["error", "StopIteration"]],
        "events": [
            "outer.__iter__",
            "outer.__next__",
            "inner1.__iter__",
            "inner1.__next__",
            "inner1.__next__",
            "inner1.__next__",
            "outer.__next__",
            "inner2.__iter__",
            "inner2.__next__",
            "inner2.__next__",
            "outer.__next__",
        ],
        "outer_index": 2,
        "inner1_index": 2,
        "inner2_index": 1,
    }
    return TraceResult(
        "T-04",
        "exhaustion is sticky; repeated next raises StopIteration",
        "After exhaustion, later calls do not replay earlier inputs.",
        expected,
        actual,
    )


def trace_05_empty_outer() -> TraceResult:
    events: list[str] = []
    outer = ProbeIterator("outer", [], events)
    iterator = chain.from_iterable(outer)
    first_end = capture_next(iterator)
    second_end = capture_next(iterator)
    actual = {
        "ends": [first_end, second_end],
        "events": list(events),
        "outer_index": outer.index,
    }
    expected = {
        "ends": [["error", "StopIteration"], ["error", "StopIteration"]],
        "events": ["outer.__iter__", "outer.__next__"],
        "outer_index": 0,
    }
    return TraceResult(
        "T-05",
        "empty outer yields StopIteration after one outer probe",
        "Construction succeeds; the failed outer probe is not retried.",
        expected,
        actual,
    )


def trace_06_empty_inner() -> TraceResult:
    events: list[str] = []
    empty_inner = ProbeIterator("inner0", [], events)
    nonempty_inner = ProbeIterator("inner1", [7], events)
    outer = ProbeIterator("outer", [empty_inner, nonempty_inner], events)
    iterator = chain.from_iterable(outer)
    first = capture_next(iterator)
    end = capture_next(iterator)
    actual = {
        "first": first,
        "end": end,
        "events": list(events),
        "outer_index": outer.index,
        "empty_inner_index": empty_inner.index,
        "nonempty_inner_index": nonempty_inner.index,
    }
    expected = {
        "first": ["value", 7],
        "end": ["error", "StopIteration"],
        "events": [
            "outer.__iter__",
            "outer.__next__",
            "inner0.__iter__",
            "inner0.__next__",
            "outer.__next__",
            "inner1.__iter__",
            "inner1.__next__",
            "inner1.__next__",
            "outer.__next__",
        ],
        "outer_index": 2,
        "empty_inner_index": 0,
        "nonempty_inner_index": 1,
    }
    return TraceResult(
        "T-06",
        "empty inner is skipped without losing the remaining outer items",
        "An empty inner consumes one next and then advances the outer.",
        expected,
        actual,
    )


def trace_07_shared_inner_no_rewind() -> TraceResult:
    events: list[str] = []
    inner = ProbeIterator("inner", [1, 2, 3], events)
    preconsumed = capture_next(inner)
    iterator = chain.from_iterable([inner])
    second = capture_next(iterator)
    remaining = list(iterator)
    end = capture_next(iterator)
    actual = {
        "preconsumed": preconsumed,
        "second": second,
        "remaining": remaining,
        "end": end,
        "events": list(events),
        "inner_index": inner.index,
    }
    expected = {
        "preconsumed": ["value", 1],
        "second": ["value", 2],
        "remaining": [3],
        "end": ["error", "StopIteration"],
        "events": [
            "inner.__next__",
            "inner.__iter__",
            "inner.__next__",
            "inner.__next__",
            "inner.__next__",
        ],
        "inner_index": 3,
    }
    return TraceResult(
        "T-07",
        "a shared partially consumed inner is not rewound",
        "chain observes the input iterator state and emits only remaining items.",
        expected,
        actual,
    )


def trace_08_shared_outer_no_replay() -> TraceResult:
    events: list[str] = []
    first_inner = ProbeIterator("first", [1], events)
    second_inner = ProbeIterator("second", [7], events)
    outer = ProbeIterator("outer", [first_inner, second_inner], events)
    preconsumed = capture_next(outer)
    iterator = chain.from_iterable(outer)
    first = capture_next(iterator)
    remaining = list(iterator)
    actual = {
        "preconsumed_is_first_inner": preconsumed[0] == "value" and preconsumed[1] is first_inner,
        "first": first,
        "remaining": remaining,
        "events": list(events),
        "outer_index": outer.index,
        "first_inner_index": first_inner.index,
        "second_inner_index": second_inner.index,
    }
    expected = {
        "preconsumed_is_first_inner": True,
        "first": ["value", 7],
        "remaining": [],
        "events": [
            "outer.__next__",
            "outer.__iter__",
            "outer.__next__",
            "second.__iter__",
            "second.__next__",
            "second.__next__",
            "outer.__next__",
        ],
        "outer_index": 2,
        "first_inner_index": 0,
        "second_inner_index": 1,
    }
    return TraceResult(
        "T-08",
        "a shared partially consumed outer is not replayed",
        "A previously advanced outer item is not revisited by chain.",
        expected,
        actual,
    )


def trace_09_bad_outer_timing() -> TraceResult:
    try:
        chain.from_iterable(1)
    except BaseException as exc:
        actual = {
            "construction": ["error", type(exc).__name__],
            "next_reached": False,
        }
    else:
        actual = {
            "construction": ["value", "constructed"],
            "next_reached": True,
        }
    expected = {
        "construction": ["error", "TypeError"],
        "next_reached": False,
    }
    return TraceResult(
        "T-09",
        "non-iterable outer fails during construction",
        "The outer acquisition point is visible before any next call.",
        expected,
        actual,
    )


def trace_10_bad_inner_timing() -> TraceResult:
    events: list[str] = []
    outer = ProbeIterator("outer", [1], events)
    try:
        iterator = chain.from_iterable(outer)
    except BaseException as exc:
        actual = {
            "construction": ["error", type(exc).__name__],
            "next": ["not_reached", None],
            "events": list(events),
            "outer_index": outer.index,
        }
    else:
        next_result = capture_next(iterator)
        actual = {
            "construction": ["value", "constructed"],
            "next": list(next_result),
            "events": list(events),
            "outer_index": outer.index,
        }
    expected = {
        "construction": ["value", "constructed"],
        "next": ["error", "TypeError"],
        "events": ["outer.__iter__", "outer.__next__"],
        "outer_index": 1,
    }
    return TraceResult(
        "T-10",
        "non-iterable inner fails on the first next",
        "The inner value is not checked during construction.",
        expected,
        actual,
    )


def build_results() -> list[TraceResult]:
    return [
        trace_01_construction(),
        trace_02_first_next(),
        trace_03_progression(),
        trace_04_repeated_exhaustion(),
        trace_05_empty_outer(),
        trace_06_empty_inner(),
        trace_07_shared_inner_no_rewind(),
        trace_08_shared_outer_no_replay(),
        trace_09_bad_outer_timing(),
        trace_10_bad_inner_timing(),
    ]


def main() -> int:
    if platform.python_implementation() != "CPython" or sys.version.split()[0] != "3.12.3":
        print(
            "REFUSE: expected CPython 3.12.3, got "
            f"{platform.python_implementation()} {sys.version.split()[0]}"
        )
        return 2

    print(f"runtime = {platform.python_implementation()} {sys.version.split()[0]}")
    print(f"version = {sys.version.splitlines()[0]}")
    print()

    failures = 0
    results = build_results()
    for result in results:
        outcome = "PASS" if result.passed else "FAIL"
        if not result.passed:
            failures += 1
        print(f"{result.case_id} {outcome} {result.title}")
        print(f"  contract={result.contract}")
        print(f"  expected={result.expected}")
        print(f"  actual={result.actual}")
        print()

    print(f"summary: trace={len(results)} failures={failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
