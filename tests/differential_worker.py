"""Run only repository-owned fixtures inside a bounded test subprocess."""
import json
import resource
import sys

resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
resource.setrlimit(resource.RLIMIT_AS, (128 * 1024**2, 128 * 1024**2))
fixture = json.load(sys.stdin)


def reject_io(event, args):
    if event == "open" or event.startswith(("os.", "socket.", "subprocess.", "ctypes.")):
        raise RuntimeError(f"fixture attempted external I/O: {event}")


sys.addaudithook(reject_io)
oracles = {}
for key in ("original", "generated"):
    namespace = {"__builtins__": {"int": int, "list": list}}
    # Both inputs originate from fixed fixtures and their validated IR.
    exec(compile(fixture[key], f"<{key}>", "exec"), namespace)
    oracles[key] = namespace


def observe(fn, args):
    copied = tuple(list(value) if type(value) is list else value for value in args)
    try:
        value = fn(*copied)
        outcome = ("return", type(value).__name__, value)
    except ZeroDivisionError as exc:
        outcome = ("raise", type(exc).__name__, exc.args)
    return outcome, copied


cases = [
    ("choose", (0, 0), ("return", "int", 0)),
    ("choose", (2, 3), ("return", "int", 4)),
    ("choose", (2, 0), ("raise", "ZeroDivisionError", ("integer division or modulo by zero",))),
    ("choose", (-1, -5), ("return", "int", -3)),
    ("choose", (1, 30), ("return", "int", -3)),
    ("tally", ([],), ("return", "int", 0)),
    ("tally", ([1],), ("return", "int", 1)),
    ("tally", ([2, -3, 8],), ("return", "int", 7)),
    ("tally", ([10**20, 1, -10**20],), ("return", "int", 1)),
]
for name, args, oracle in cases:
    left = observe(oracles["original"][name], args)
    right = observe(oracles["generated"][name], args)
    if left != (oracle, args) or right != left:
        raise AssertionError((name, args, oracle, left, right))
print(f"{len(cases)} differential fixture cases passed")
