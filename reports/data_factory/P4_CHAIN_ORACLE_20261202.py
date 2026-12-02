#!/usr/bin/env python3
"""P4 evidence oracle for itertools.chain.from_iterable (CPython 3.12.3).

This file only compares fixed inputs with fixed expectations.  It does not
implement chain.from_iterable, propose admission, or claim IR equivalence.

The positive expectations are copied from CPython 3.12.3 sources:

* Lib/test/test_itertools.py:236-242 (direct chain.from_iterable assertions)
* Lib/test/test_itertools.py:1888-1889 (direct chain.from_iterable assertion)
* Lib/test/test_itertools.py:2485-2491 (long chain of empty iterables)
* Doc/library/itertools.rst:829-831 (flatten recipe)
* Doc/library/itertools.rst:1228-1230 (flatten list-of-lists doctest)
* Doc/library/itertools.rst:1500-1501 (flatten tuple/empty-inner doctest)

The negative cases are mechanical mutations of those expectations.

Line citations verified and corrected by Muse against CPython v3.12.3 (2026-12-02); expectations unchanged.  They are
not evidence that the mutated expectation is correct; they only show that the
oracle rejects the mutation.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import chain, islice, repeat
import platform
import sys
from typing import Callable, Type


def flatten(list_of_lists):
    """CPython 3.12.3 Doc/library/itertools.rst:829-831, verbatim shape."""
    return chain.from_iterable(list_of_lists)


def take(n, seq):
    """CPython 3.12.3 Lib/test/test_itertools.py:80-82."""
    return list(islice(seq, n))


@dataclass(frozen=True)
class OracleCase:
    case_id: str
    kind: str
    source: str
    input_text: str
    want_text: str
    want: object
    thunk: Callable[[], object]
    expect_exception: Type[BaseException] | None = None
    note: str = ""


def case(
    case_id: str,
    kind: str,
    source: str,
    input_text: str,
    want_text: str,
    want: object,
    thunk: Callable[[], object],
    expect_exception: Type[BaseException] | None = None,
    note: str = "",
) -> OracleCase:
    return OracleCase(
        case_id=case_id,
        kind=kind,
        source=source,
        input_text=input_text,
        want_text=want_text,
        want=want,
        thunk=thunk,
        expect_exception=expect_exception,
        note=note,
    )


def build_cases() -> list[OracleCase]:
    return [
        case(
            "O-P01",
            "positive",
            "Lib/test/test_itertools.py:237 (test_chain_from_iterable)",
            "list(chain.from_iterable(['abc', 'def']))",
            "list('abcdef')",
            list("abcdef"),
            lambda: list(chain.from_iterable(["abc", "def"])),
        ),
        case(
            "O-P02",
            "positive",
            "Lib/test/test_itertools.py:238 (test_chain_from_iterable)",
            "list(chain.from_iterable(['abc']))",
            "list('abc')",
            list("abc"),
            lambda: list(chain.from_iterable(["abc"])),
        ),
        case(
            "O-P03",
            "positive",
            "Lib/test/test_itertools.py:239 (test_chain_from_iterable)",
            "list(chain.from_iterable(['']))",
            "[]",
            [],
            lambda: list(chain.from_iterable([""])),
        ),
        case(
            "O-P04",
            "positive",
            "Lib/test/test_itertools.py:240 (test_chain_from_iterable)",
            "take(4, chain.from_iterable(['abc', 'def']))",
            "list('abcd')",
            list("abcd"),
            lambda: take(4, chain.from_iterable(["abc", "def"])),
        ),
        case(
            "O-P05",
            "positive",
            "Lib/test/test_itertools.py:241 (test_chain_from_iterable)",
            "list(chain.from_iterable([2, 3]))",
            "TypeError",
            None,
            lambda: list(chain.from_iterable([2, 3])),
            expect_exception=TypeError,
            note="Upstream asserts that a bad inner value is rejected.",
        ),
        case(
            "O-P06",
            "positive",
            "Lib/test/test_itertools.py:242 (test_chain_from_iterable)",
            "list(islice(chain.from_iterable(repeat(range(5))), 2))",
            "[0, 1]",
            [0, 1],
            lambda: list(islice(chain.from_iterable(repeat(range(5))), 2)),
        ),
        case(
            "O-P07",
            "positive",
            "Lib/test/test_itertools.py:1889",
            "''.join(chain.from_iterable(['ABC', 'DEF']))",
            "'ABCDEF'",
            "ABCDEF",
            lambda: "".join(chain.from_iterable(["ABC", "DEF"])),
        ),
        case(
            "O-P08",
            "positive",
            "Doc/library/itertools.rst:1228-1230 via flatten recipe at 829-831",
            "list(flatten([[1, 2, 3], [4, 5, 6]]))",
            "[1, 2, 3, 4, 5, 6]",
            [1, 2, 3, 4, 5, 6],
            lambda: list(flatten([[1, 2, 3], [4, 5, 6]])),
            note="Required list-of-lists shape; through the documented flatten wrapper.",
        ),
        case(
            "O-P09",
            "positive",
            "Doc/library/itertools.rst:1500-1501 via flatten recipe at 829-831",
            "list(flatten([('a', 'b'), (), ('c', 'd', 'e'), ('f',), ('g', 'h', 'i')]))",
            "['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i']",
            ["a", "b", "c", "d", "e", "f", "g", "h", "i"],
            lambda: list(
                flatten(
                    [
                        ("a", "b"),
                        (),
                        ("c", "d", "e"),
                        ("f",),
                        ("g", "h", "i"),
                    ]
                )
            ),
            note="Covers tuples and an empty inner iterable through flatten.",
        ),
        case(
            "O-P10",
            "positive",
            "Lib/test/test_itertools.py:2485-2491 (test_long_chain_of_empty_iterables)",
            "next(chain.from_iterable(() for unused in range(10_000_000)))",
            "StopIteration",
            None,
            lambda: next(chain.from_iterable(() for unused in range(10_000_000))),
            expect_exception=StopIteration,
            note="Exact upstream size; fixed input, no extrapolation.",
        ),
        case(
            "O-N01",
            "negative",
            "Mechanical mutation of O-P01: drop final expected element",
            "list(chain.from_iterable(['abc', 'def']))",
            "list('abcde')",
            list("abcde"),
            lambda: list(chain.from_iterable(["abc", "def"])),
            note="Wrong expectation must be rejected by the oracle.",
        ),
        case(
            "O-N02",
            "negative",
            "Mechanical mutation of O-P05: change inner values to non-iterables",
            "list(chain.from_iterable([1, 2]))",
            "[1, 2]",
            [1, 2],
            lambda: list(chain.from_iterable([1, 2])),
            note="TypeError occurs instead of the claimed value; mutation must be rejected.",
        ),
        case(
            "O-N03",
            "negative",
            "Mechanical empty-outer mutation of O-P01",
            "list(chain.from_iterable([]))",
            "['unexpected']",
            ["unexpected"],
            lambda: list(chain.from_iterable([])),
            note="Empty outer yields []; wrong non-empty expectation must be rejected.",
        ),
        case(
            "O-N04",
            "negative",
            "Mechanical empty-inner mutation of O-P03",
            "list(chain.from_iterable([[]]))",
            "[[]]",
            [[]],
            lambda: list(chain.from_iterable([[]])),
            note="An empty inner contributes no element; nested-list expectation is wrong.",
        ),
        case(
            "O-N05",
            "negative",
            "Mechanical mutation of O-P01: reverse the expected group order",
            "list(chain.from_iterable(['ab', 'cd']))",
            "list('cdab')",
            list("cdab"),
            lambda: list(chain.from_iterable(["ab", "cd"])),
            note="Order-preserving behavior must reject the reversed expectation.",
        ),
    ]


def describe_exception(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def run_case(c: OracleCase) -> tuple[bool, str]:
    try:
        got = c.thunk()
    except BaseException as exc:
        if c.expect_exception is not None and isinstance(exc, c.expect_exception):
            return True, describe_exception(exc)
        if c.kind == "negative":
            return True, describe_exception(exc)
        return False, describe_exception(exc)

    if c.expect_exception is not None:
        return False, repr(got)

    if c.kind == "positive":
        return got == c.want, repr(got)
    return got != c.want, repr(got)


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
    for c in build_cases():
        passed, got_text = run_case(c)
        outcome = "PASS" if passed else "FAIL"
        if not passed:
            failures += 1
        print(f"{c.case_id} {c.kind} {outcome}")
        print(f"  source={c.source}")
        print(f"  input={c.input_text}")
        print(f"  want={c.want_text}")
        print(f"  got={got_text}")
        if c.note:
            print(f"  note={c.note}")
        print()

    positives = sum(1 for c in build_cases() if c.kind == "positive")
    negatives = sum(1 for c in build_cases() if c.kind == "negative")
    print(f"summary: positive={positives} negative={negatives} failures={failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
