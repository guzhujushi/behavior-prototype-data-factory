"""Emit source from validated structured operations using Python's own AST."""
import ast

from .profile import OPS
from .validator import validate


def lower(bundle, *, assume_annotations=False):
    result = validate(bundle, assume_annotations=assume_annotations)
    if result["gates"]["enter_behavior"] != "PASS" or result["gates"]["final_acceptance"] == "FAIL":
        raise ValueError("lowering blocked; inspect validate diagnostics")

    def function(spec, statements):
        names = {sid: entry["name"] for sid, entry in spec["symbols"].items()}

        def name(ref, context=ast.Load):
            return ast.Name(id=names[ref], ctx=context())

        def expr(entry):
            if "const" in entry:
                return ast.Constant(value=entry["const"])
            if "ref" in entry:
                return name(entry["ref"])
            op = entry["expr"]
            args = list(map(expr, entry["args"]))
            if op in ("list", "tuple"):
                kind = ast.List if op == "list" else ast.Tuple
                return kind(elts=args, ctx=ast.Load())
            node = OPS[op][0]()
            if isinstance(node, ast.boolop):
                return ast.BoolOp(op=node, values=args)
            if isinstance(node, ast.cmpop):
                return ast.Compare(left=args[0], ops=[node], comparators=args[1:])
            if isinstance(node, ast.unaryop):
                return ast.UnaryOp(op=node, operand=args[0])
            return ast.BinOp(left=args[0], op=node, right=args[1])

        def suite(rows, fill=False):
            items = []
            for row in rows:
                match row["op"]:
                    case "assign":
                        items.append(ast.Assign(targets=[name(row["target"], ast.Store)],
                                                value=expr(row["value"])))
                    case "return":
                        items.append(ast.Return(value=expr(row["value"])))
                    case "branch":
                        items.append(ast.If(test=expr(row["cond"]), body=suite(row["then"], True),
                                            orelse=suite(row["else"])))
                    case "foreach":
                        items.append(ast.For(target=name(row["target"], ast.Store), iter=expr(row["iter"]),
                                             body=suite(row["body"], True), orelse=[]))
                    case _:
                        raise ValueError(f"no lowering for {row['op']}")
            return items or ([ast.Pass()] if fill else [])

        args = ast.arguments(posonlyargs=[], args=[ast.arg(arg=names[sid]) for sid in spec["params"]],
                             kwonlyargs=[], kw_defaults=[], defaults=[])
        return ast.FunctionDef(name=spec["name"], args=args, body=suite(statements, True),
                               decorator_list=[], type_params=[])

    module = ast.Module(body=[function(fn, bundle["bir"][fid])
                             for fid, fn in bundle["bcs"]["functions"].items()], type_ignores=[])
    source = ast.unparse(ast.fix_missing_locations(module)) + "\n"
    compile(source, "<lowered BIR>", "exec", dont_inherit=True)
    return source
