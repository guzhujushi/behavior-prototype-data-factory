"""Emit source from validated structured operations using Python's own AST."""
import ast

from .identity_membership import IDENTITY_OPS
from .profile import OPS
from .validator import validate
from .primitive_semantics import expansion, NATIVE_TARGETS
from copy import deepcopy


def lower(bundle, *, assume_annotations=False, semantic_kernel=False, input_domain=None, domain_approvals=()):
    input_domain = deepcopy(input_domain)
    domain_approvals = tuple(domain_approvals)
    result = validate(bundle, assume_annotations=assume_annotations, semantic_kernel=semantic_kernel,
                      input_domain=input_domain, domain_approvals=domain_approvals)
    if result["gates"]["enter_behavior"] != "PASS" or result["gates"]["final_acceptance"] == "FAIL":
        raise ValueError("lowering blocked; inspect validate diagnostics")

    used_names = {entry['name'] for fn in bundle['bcs']['functions'].values() for entry in fn['symbols'].values()}
    used_names.update(fn['name'] for fn in bundle['bcs']['functions'].values())
    def fresh(stem):
        name = stem
        while name in used_names:
            name += '_'
        used_names.add(name)
        return name
    helper_names, helper_nodes = {}, []
    guard_name = fresh('__bir_domain_guard')
    native_name=fresh('__bir_native_contract')
    native_used=False
    builtins_name=fresh('__bir_builtins')

    def function(spec, statements, fid=None, outer_names=None):
        names = {sid: entry["name"] for sid, entry in spec["symbols"].items()}

        def name(ref, context=ast.Load):
            return ast.Name(id=names[ref], ctx=context())

        def expr(entry):
            nonlocal native_used
            if "const" in entry:
                return ast.Constant(value=entry["const"])
            if "ref" in entry:
                return name(entry["ref"])
            if entry.get('expr')=='invoke':
                return ast.Call(func=expr(entry['callee']),args=[expr(a) for a in entry['args']],
                    keywords=[ast.keyword(arg=k['name'],value=expr(k['value'])) for k in entry['keywords']])
            op = entry["expr"]
            args = list(map(expr, entry["args"]))
            if op == 'get_item':
                return ast.Subscript(value=args[0], slice=args[1], ctx=ast.Load())
            if op == 'call':
                ref = entry['primitive']
                if ref in NATIVE_TARGETS:
                    native_used=True
                    return ast.Call(func=ast.Name(id=native_name,ctx=ast.Load()),args=[ast.Constant(value=ref),*args],keywords=[])
                if ref not in helper_names:
                    body = expansion(ref)
                    if body is None:
                        raise ValueError('semantic lowering unavailable')
                    helper_names[ref] = fresh('__bir_primitive_' + str(len(helper_names)))
                    helper_spec = deepcopy(body['bcs']['functions']['fn:primitive'])
                    helper_spec['name'] = helper_names[ref]
                    helper_nodes.append(function(helper_spec, body['bir']['fn:primitive']))
                return ast.Call(func=ast.Name(id=helper_names[ref],ctx=ast.Load()),args=args,keywords=[])
            if op in ("list", "tuple"):
                kind = ast.List if op == "list" else ast.Tuple
                return kind(elts=args, ctx=ast.Load())
            node = IDENTITY_OPS[op]() if op in IDENTITY_OPS else OPS[op][0]()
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
                    case 'define_function':
                        child=bundle['bcs']['functions'][row['function']]
                        items.append(function(child,bundle['bir'][row['function']],row['function'],names))
                    case 'append':
                        items.append(ast.Expr(value=ast.Call(func=ast.Attribute(value=name(row['target']),attr='append',ctx=ast.Load()),args=[expr(row['value'])],keywords=[])))
                    case "assign":
                        items.append(ast.Assign(targets=[name(row["target"], ast.Store)],
                                                value=expr(row["value"])))
                    case "return":
                        items.append(ast.Return(value=expr(row["value"])))
                    case "branch":
                        items.append(ast.If(test=expr(row["cond"]), body=suite(row["then"], True),
                                            orelse=suite(row["else"])))
                    case 'while':
                        items.append(ast.While(test=expr(row['cond']),body=suite(row['body'],True),orelse=suite(row['else'])))
                    case 'break':items.append(ast.Break())
                    case 'continue':items.append(ast.Continue())
                    case 'raise':
                        exception=None if row['exception'] is None else ast.Call(func=ast.Attribute(value=ast.Name(id=builtins_name,ctx=ast.Load()),attr=row['exception'],ctx=ast.Load()),args=[expr(a) for a in row['args']],keywords=[])
                        items.append(ast.Raise(exc=exception,cause=expr(row['cause']) if 'cause' in row else None))
                    case 'try_catch':
                        handlers=[ast.ExceptHandler(type=None if h['exception'] is None else
                            ast.Attribute(value=ast.Name(id=builtins_name,ctx=ast.Load()),attr=h['exception'],ctx=ast.Load()),
                            name=names[h['target']] if 'target' in h else None,body=suite(h['body'],True)) for h in row['handlers']]
                        items.append(ast.Try(body=suite(row['body'],True),handlers=handlers,
                                             orelse=suite(row['else']),finalbody=suite(row['finally'],not handlers)))
                    case "foreach":
                        items.append(ast.For(target=name(row["target"], ast.Store), iter=expr(row["iter"]),
                                             body=suite(row["body"], True), orelse=[]))
                    case _:
                        raise ValueError(f"no lowering for {row['op']}")
            return items or ([ast.Pass()] if fill else [])

        if 'signature' in spec:
            if not semantic_kernel: raise ValueError('P2 lowering requires semantic kernel')
            from .binding_state import literal_ast
            signature=spec['signature']; groups={mode:[] for mode in ('posonly','positional','kwonly')}
            defaults=[];kw_defaults=[];vararg=None;kwarg=None
            for row in signature['parameters']:
                argument=ast.arg(arg=names[row['parameter']]);mode=row['mode']
                default=None
                if 'default' in row:
                    descriptor=signature['objects'][row['default']]
                    # Only an actual outer lexical binding may be emitted as a name.
                    lexical={bundle['bcs']['functions'][spec['closure']['parent']]['symbols'][sid]['name']:n for sid,n in (outer_names or {}).items()} if 'closure' in spec else None
                    default=literal_ast(descriptor['expression'],lexical)
                if mode=='vararg': vararg=argument
                elif mode=='kwarg': kwarg=argument
                else: groups[mode].append(argument)
                if mode=='kwonly': kw_defaults.append(default)
                elif mode in {'posonly','positional'} and default is not None: defaults.append(default)
            args=ast.arguments(posonlyargs=groups['posonly'],args=groups['positional'],
                vararg=vararg,kwonlyargs=groups['kwonly'],kw_defaults=kw_defaults,kwarg=kwarg,defaults=defaults)
        else:
            args = ast.arguments(posonlyargs=[], args=[ast.arg(arg=names[sid]) for sid in spec['params']],
                                 kwonlyargs=[], kw_defaults=[], defaults=[])
        body = suite(statements, True)
        if spec.get('closure',{}).get('nonlocals'):
            body.insert(0,ast.Nonlocal(names=[names[sid] for sid in spec['closure']['nonlocals']]))
        if input_domain is not None and fid in input_domain['functions']:
            values = ast.Dict(keys=[ast.Constant(value=sid) for sid in spec['params']],
                              values=[name(sid) for sid in spec['params']])
            body.insert(0, ast.Expr(value=ast.Call(func=ast.Name(id=guard_name,ctx=ast.Load()),
                args=[ast.parse(repr(input_domain),mode='eval').body,ast.Constant(value=fid),values],keywords=[])))
        return ast.FunctionDef(name=spec["name"], args=args, body=body,
                               decorator_list=[], type_params=[])

    functions = [function(fn, bundle['bir'][fid],fid) for fid,fn in bundle['bcs']['functions'].items() if 'closure' not in fn]
    imports = [ast.ImportFrom(module='behavior_proto.input_domain',
               names=[ast.alias(name='enforce_arguments',asname=guard_name)],level=0)] if input_domain is not None else []
    def needs_builtins(value):
        if isinstance(value,dict):
            return value.get('op') == 'raise' or ('exception' in value and value['exception'] is not None) or any(needs_builtins(v) for v in value.values())
        return isinstance(value,list) and any(needs_builtins(v) for v in value)
    if native_used:
        imports.insert(0,ast.ImportFrom(module='behavior_proto.primitive_semantics',names=[ast.alias(name='invoke_native',asname=native_name)],level=0))
    if needs_builtins(bundle['bir']):
        imports.insert(0,ast.Import(names=[ast.alias(name='builtins',asname=builtins_name)]))
    module = ast.Module(body=imports + helper_nodes + functions, type_ignores=[])
    source = ast.unparse(ast.fix_missing_locations(module)) + "\n"
    compile(source, "<lowered BIR>", "exec", dont_inherit=True)
    return source
