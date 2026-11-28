"""Local CLI for inspection, validation and source emission."""
import argparse
import json
import sys
from pathlib import Path

from .elaborate import normalize
from .resolve import scope_inventory
from .inventory import coverage, translate_source
from .lowering import lower
from .primitive import expand_body, get_summary
from .profile import PROFILE, environment, load_bundle
from .validator import validate


def main():
    cli = argparse.ArgumentParser(prog="python -m behavior_proto")
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("profile")
    for command in ("translate", "inventory", "validate", "lower", "normalize", "scopes"):
        parser = sub.add_parser(command)
        parser.add_argument("path", type=Path)
        if command in ("inventory", "validate", "lower"):
            parser.add_argument("--assume-annotations", action="store_true",
                                help="treat BCS parameter types as proven exact runtime fixture domains")
        if command == "validate":
            parser.add_argument("--allow-write", action="append", default=[], metavar="RESOURCE_ID",
                                help="trusted caller permission for a parameter resource")
    parser = sub.add_parser("primitives")
    parser.add_argument("query", nargs="?", default="")
    parser = sub.add_parser("expand")
    parser.add_argument("ref")
    args = cli.parse_args()
    status = 0
    try:
        if args.command == "profile":
            result = {"profile": PROFILE, "environment": environment()}
        elif args.command == "primitives":
            result = get_summary(args.query)
        elif args.command == "expand":
            result = expand_body(args.ref)
        elif args.command == "scopes":
            result = scope_inventory(args.path.read_text(encoding="utf-8"), str(args.path))
        elif args.command == "normalize":
            snapshot = normalize(load_bundle(args.path))
            result = {"normalized": snapshot.semantic, "provenance": snapshot.provenance,
                      "diagnostics": snapshot.diagnostics}
            status = int(any(check[1] == "FAIL" for check in snapshot.diagnostics))
        elif args.command in ("translate", "inventory"):
            result, units = translate_source(args.path.read_text(encoding="utf-8"), str(args.path))
            if args.command == "inventory":
                result = {"units": units, "coverage": coverage(
                    units, validate(result, assume_annotations=args.assume_annotations))}
        else:
            bundle = load_bundle(args.path)
            if args.command == "lower":
                sys.stdout.write(lower(bundle, assume_annotations=args.assume_annotations))
                return 0
            result = validate(bundle, assume_annotations=args.assume_annotations, allowed_writes=args.allow_write)
            if "FAIL" in result["gates"].values():
                status = 1
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return status
    except (OSError, ValueError, SyntaxError, RecursionError, KeyError) as exc:
        print(f"behavior_proto: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
