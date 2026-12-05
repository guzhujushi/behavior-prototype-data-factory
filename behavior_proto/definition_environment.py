"""Approved source -> deterministic abstract module instances, never module execution.

This is out-of-band evidence, not a new BCS wire protocol. Approval permits
analysis only. Every binding/default still requires an applicable static rule.
"""
import ast
import builtins
from copy import deepcopy
from dataclasses import dataclass
import hashlib

from .input_domain import digest
from .profile import PROFILE, UNKNOWN, environment, join_type
from .binding_state import Heap, signature_rows

_PINNED_OBJECT=object
_PINNED_VALUE_ERROR=ValueError


def source_hash(source):
    return hashlib.sha256(source.encode()).hexdigest()


def profile_hash():
    return digest(PROFILE)


@dataclass(eq=False)
class AbstractObject:
    """Retained object token; identity is the token, never its location label."""
    module_instance: object
    position: tuple


class Unestablished(ValueError):
    pass


def prepare(source, *, package, version, module, slice_source, dependencies=None):
    """Prepare pending evidence; never authorizes its own document."""
    sources={module:source, **(dependencies or {})}
    return {'version':1,'package':{'name':package,'version':version},'module':module,
            'slice_hash':source_hash(slice_source),
            'modules':{name:{'source':text,'sha256':source_hash(text),
                'statements':[[n.lineno,n.end_lineno] for n in ast.parse(text).body],
                'initialization_path':'module-body-in-source-order'} for name,text in sources.items()},
            'dependencies':sorted(set(sources)-{module}),
            'environment':environment(),'profile_hash':profile_hash(),
            'constraints':{'builtins':'pinned-profile','external_modification':'excluded',
                           'module_bindings':'source-order-with-rebinding','package_initialization':'namespace-package'},
            'review':{'state':'pending','reviewer':'pending','evidence_ref':'pending'},
            'invalidation':['source','dependencies','constraints','profile','runtime','analyzer']}


def scoped_statements(document, module):
    """Absent scope preserves full analysis; a missing module entry selects none."""
    statements=ast.parse(document['modules'][module]['source']).body
    if 'scope' not in document:return statements
    spans=document['scope'].get(module,[])
    return [node for node in statements if [node.lineno,node.end_lineno] in spans]


def statement_bindings(statement):
    """Yield every syntactic binding, conservatively including nested scopes.

    String-valued binders (imports, handlers, patterns and declarations) are
    deliberately included alongside Name Store/Del nodes.
    """
    for node in ast.walk(statement):
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)):
            yield node,node.id
        elif isinstance(node,(ast.Global,ast.Nonlocal)):
            for name in node.names:yield node,name
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            yield node,node.name
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            for alias in node.names:
                yield node,alias.asname or (alias.name.split('.')[0] if isinstance(node,ast.Import) else alias.name)
        elif isinstance(node,ast.ExceptHandler) and node.name:
            yield node,node.name
        elif isinstance(node,(ast.MatchAs,ast.MatchStar)) and node.name:
            yield node,node.name
        elif isinstance(node,ast.MatchMapping) and node.rest:
            yield node,node.rest


def scope_violation(document, selected):
    """Check the binding module before constructing any abstract state."""
    module=document['module']
    inside=scoped_statements(document,module)
    protected={name for statement in inside for _,name in statement_bindings(statement)}
    protected.update(node.name for node in selected)
    spans={(node.lineno,node.end_lineno) for node in inside}
    # Dependency star imports bind their own namespace, not this module's.
    # Only the binding module's out-of-scope stars violate this check.
    for statement in ast.parse(document['modules'][module]['source']).body:
        if (statement.lineno,statement.end_lineno) in spans:continue
        for node in ast.walk(statement):
            if isinstance(node,ast.ImportFrom) and any(a.name=='*' for a in node.names):
                return f'scope violation: {module}:{node.lineno} star import outside scope'
        for node,name in statement_bindings(statement):
            if name in protected:
                return f'scope violation: {module}:{node.lineno} {name} rebound outside scope'
    return None


class Analysis:
    def __init__(self,document,identity):
        self.document,self.identity=document,identity
        self.heap=Heap();self.global_writes={};self.modules={};self.definitions={};self.unknowns=[];self.events=[]
        self.active=set();self.complete=set();self.tokens={};self.tainted=set();self.unsafe_initialization=False;self.path_unproven=set()

    def unknown(self,module,node,reason,effects=False):
        self.unknowns.append({'module':module,'line':node.lineno,'reason':reason})
        self.path_unproven.add(module)
        if effects:
            self.unsafe_initialization=True
            # Unknown code can mutate globals and function.__defaults__ too.
            for bindings in self.modules.values(): bindings.clear()
            self.definitions.clear()
            self.tainted.update(self.modules)
            for aliases in getattr(self,"builtin_aliases",{}).values():aliases.clear()

    def expression(self,node,module,bindings):
        if module in self.path_unproven:raise Unestablished('prior initialization path not established')
        origin=f'{module}:{node.lineno}:{node.col_offset}'
        if isinstance(node,ast.Name):
            if node.id in bindings:return bindings[node.id]
            raise Unestablished('name dependency missing: '+node.id)
        if isinstance(node,ast.Constant) and type(node.value) in (int,bool,str,type(None)):
            return self.heap.adopt(node.value,origin=origin,evidence=self.identity)
        if isinstance(node,ast.Call) and not node.args and not node.keywords:
            target=node.func
            builtin=(isinstance(target,ast.Name) and target.id=='object' and 'object' not in bindings
                     and 'object' not in self.module_bound_names[module] and module not in self.tainted)
            qualified=(isinstance(target,ast.Attribute) and target.attr=='object'
                       and isinstance(target.value,ast.Name) and target.value.id in self.builtin_aliases[module])
            if builtin or qualified:
                token=AbstractObject(self.tokens[module],(node.lineno,node.col_offset))
                self.events.append({'module':module,'line':node.lineno,'rule':'PROFILE.BUILTINS.OBJECT','target':'builtins.object'})
                return self.heap.adopt(token,origin=origin,evidence=self.identity)
        if isinstance(node,(ast.List,ast.Tuple,ast.Set)):
            values=[self.heap.value(self.expression(x,module,bindings)) for x in node.elts]
            if isinstance(node,ast.List):value=values
            elif isinstance(node,ast.Tuple):value=tuple(values)
            else:
                if any(type(x) not in (int,bool,str,type(None)) for x in values):raise Unestablished('set hashing outside scalar domain')
                value=set(values)
            return self.heap.adopt(value,origin=origin,evidence=self.identity)
        if isinstance(node,ast.Dict):
            pairs=[]
            for key,value in zip(node.keys,node.values):
                if key is None:raise Unestablished('dict expansion')
                k=self.heap.value(self.expression(key,module,bindings))
                if type(k) not in (int,bool,str,type(None)):raise Unestablished('dict key outside scalar domain')
                pairs.append((k,self.heap.value(self.expression(value,module,bindings))))
            return self.heap.adopt(dict(pairs),origin=origin,evidence=self.identity)
        raise Unestablished('unmodeled definition expression: '+type(node).__name__)

    def module(self,name):
        if name in self.complete:return
        if name in self.active:raise Unestablished('cyclic module initialization: '+name)
        row=self.document['modules'].get(name)
        if row is None:raise Unestablished('module dependency missing: '+name)
        self.active.add(name);self.tokens[name]=object();bindings=self.modules.setdefault(name,{})
        tree=ast.parse(row['source'])
        self.module_bound_names=getattr(self,'module_bound_names',{})
        self.module_bound_names[name]={n.id for statement in tree.body if not isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef))
                                        for n in ast.walk(statement) if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Store,ast.Del))}
        assigned_names=set(self.module_bound_names[name])
        for statement in tree.body:
            if isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                self.module_bound_names[name].add(statement.name)
                assigned_names.add(statement.name)
            if isinstance(statement,(ast.Import,ast.ImportFrom)):
                self.module_bound_names[name].update(a.asname or (a.name.split('.')[0] if isinstance(statement,ast.Import) else a.name) for a in statement.names)
        self.builtin_aliases=getattr(self,'builtin_aliases',{});self.builtin_aliases[name]=set()
        for node in scoped_statements(self.document,name):
            try:
                if isinstance(node,ast.Import) and all(a.name=='builtins' for a in node.names):
                    for a in node.names:
                        alias=a.asname or a.name
                        if alias in assigned_names:raise Unestablished('builtins module alias rebound')
                        self.builtin_aliases[name].add(alias)
                elif isinstance(node,ast.ImportFrom) and all(a.name!='*' for a in node.names):
                    owner=node.module or ''
                    if node.level:
                        pieces=name.split('.')[:-node.level]
                        owner='.'.join([*pieces,*([owner] if owner else [])])
                    # Reuse the existing pinned module set; never import source.
                    # Local import avoids the validator/reverse_profile import cycle.
                    from .reverse_profile import TRUSTED_MODULES
                    pieces=owner.split('.')
                    pinned=TRUSTED_MODULES.get(pieces[0]) if not node.level else None
                    if pinned is not None:
                        for part in pieces[1:]:
                            pinned=getattr(pinned,part,None)
                        for a in node.names:
                            try:value=getattr(pinned,a.name)
                            except AttributeError:raise Unestablished('import dependency missing: '+owner+'.'+a.name) from None
                            bindings[a.asname or a.name]=value
                    else:
                        self.module(owner)
                        for a in node.names:
                            if a.name not in self.modules[owner]:raise Unestablished('import dependency missing: '+owner+'.'+a.name)
                            bindings[a.asname or a.name]=self.modules[owner][a.name]
                elif isinstance(node,(ast.Assign,ast.AnnAssign)):
                    targets=node.targets if isinstance(node,ast.Assign) else [node.target]
                    if not all(isinstance(t,ast.Name) for t in targets):raise Unestablished('non-name module write')
                    if isinstance(node,ast.AnnAssign) and node.annotation is not None:raise Unestablished('annotation evaluation not modeled')
                    ref=self.expression(node.value,name,bindings)
                    for target in targets:bindings[target.id]=ref
                elif isinstance(node,ast.FunctionDef):
                    if name in self.path_unproven:raise Unestablished('function definition path is not established')
                    if node.decorator_list or node.returns is not None or any(a.annotation is not None for a in [*node.args.posonlyargs,*node.args.args,*node.args.kwonlyargs]):
                        raise Unestablished('decorator/annotation definition evaluation not modeled')
                    params=[*node.args.posonlyargs,*node.args.args,*node.args.kwonlyargs]
                    if node.args.vararg:params.insert(len(node.args.posonlyargs)+len(node.args.args),node.args.vararg)
                    if node.args.kwarg:params.append(node.args.kwarg)
                    ids={a.arg:'fn:'+node.name+'/sym:'+a.arg for a in params}
                    spec={'name':node.name,'params':list(ids.values()),'symbols':{sid:{'name':n,'type':UNKNOWN} for n,sid in ids.items()}}
                    spec['signature']=signature_rows(node,ids,'scope:module')
                    refs={}
                    defaults=[*node.args.defaults,*[d for d in node.args.kw_defaults if d is not None]]
                    rows=[r for r in spec['signature']['parameters'] if 'default' in r]
                    for r,expr in zip(rows,defaults):refs[r['default']]=self.expression(expr,name,bindings)
                    definition=self.heap.define(spec,evidence=self.identity,default_references=refs)
                    self.definitions[name,node.name]=(definition,node)
                    # A later assignment to this name must not leave a stale definition.
                    bindings[node.name]=self.heap.adopt(definition,origin=f'{name}:{node.lineno}',evidence=self.identity)
                elif isinstance(node,ast.Pass) or isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant):pass
                else:raise Unestablished('unmodeled module initialization: '+type(node).__name__)
            except (Unestablished,ValueError,TypeError) as error:
                region=[node]
                if isinstance(node,ast.FunctionDef):
                    region=[*node.decorator_list,*node.args.defaults,*[d for d in node.args.kw_defaults if d is not None],
                            *[a.annotation for a in [*node.args.posonlyargs,*node.args.args,*node.args.kwonlyargs] if a.annotation is not None]]
                    if node.returns is not None:region.append(node.returns)
                has_effects=any(isinstance(n,(ast.Call,ast.Attribute,ast.Subscript,ast.Import,ast.ImportFrom)) for r in region for n in ast.walk(r))
                # Scoped analysis never retains bindings across an unmodeled
                # selected initialization statement, even a syntactically empty Try.
                if 'scope' in self.document:has_effects=True
                self.unknown(name,node,str(error),effects=has_effects)
                if isinstance(node,(ast.Assign,ast.AnnAssign)):
                    for target in (node.targets if isinstance(node,ast.Assign) else [node.target]):
                        if isinstance(target,ast.Name):bindings.pop(target.id,None)
            # Keep function defaults at definition time, never update them on rebinding.
        # Potential function calls can write globals during the call environment.
        self.global_writes[name]=set()
        for node in ast.walk(tree):
            if isinstance(node,ast.Global):
                self.global_writes[name].update(node.names)
                for bound in node.names:bindings.pop(bound,None)
        for node in (n for statement in scoped_statements(self.document,name) for n in ast.walk(statement)):
            if isinstance(node,ast.Attribute) and isinstance(node.ctx,(ast.Store,ast.Del)):
                root=node.value
                while isinstance(root,ast.Attribute):root=root.value
                if isinstance(root,ast.Name) and root.id in self.builtin_aliases[name]:
                    self.unknown(name,node,'source may modify pinned builtins bindings',effects=True)
                    break
        self.active.remove(name);self.complete.add(name)

    def definition(self,name):
        if self.document['module'] in self.tainted:return None
        row=self.definitions.get((self.document['module'],name))
        if row is None:return None
        definition,node=row
        ref=self.modules[self.document['module']].get(name)
        return definition if ref is not None and self.heap.value(ref) is definition else None

    def definition_for_spec(self,spec):
        definition=self.definition(spec['name'])
        def canonical(signature):
            signature=deepcopy(signature)
            for row in signature['objects'].values():row.pop('span',None)
            return signature
        if definition is None or 'signature' not in spec:return None
        return definition if canonical(definition.spec['signature'])==canonical(spec['signature']) else None

    def global_reference(self,name):
        return self.modules.get(self.document['module'],{}).get(name)

    def default_kind(self,definition,oid):
        def kind(value):
            if type(value) in (int,bool,str,type(None)):
                return {'builtin':{int:'int',bool:'bool',str:'str',type(None):'none'}[type(value)]}
            if type(value) is list:
                if not value:return {'list':UNKNOWN}
                item=kind(value[0])
                for other in value[1:]:item=join_type(item,kind(other))
                return {'list':item}
            return UNKNOWN
        return kind(self.heap.value(definition.defaults[oid]))


def analyze(document,approvals=(),*,source=None,observed=None):
    """Recheck trust and source independently; no serialized status is trusted."""
    if document is None:return None,{'status':'UNKNOWN','reason':'no definition environment supplied'}
    try:
        doc=deepcopy(document);identity=digest(doc)
        if isinstance(approvals,(str,bytes)):raise ValueError('approval digest allowlist required')
        if identity not in frozenset(approvals) or doc['review']['state']!='approved':
            return None,{'status':'UNKNOWN','reason':'definition environment not authorized','digest':identity}
        if builtins.object is not _PINNED_OBJECT or builtins.ValueError is not _PINNED_VALUE_ERROR:
            raise ValueError('pinned builtin runtime bindings changed')
        if type(doc['version']) is not int or doc['version']!=1 or doc['environment']!=(observed or environment()) or doc['profile_hash']!=profile_hash():
            raise ValueError('stale environment/Profile/runtime evidence')
        if not all(isinstance(doc['package'][k],str) and doc['package'][k] for k in ('name','version')):raise ValueError('package provenance missing')
        constraints=doc['constraints']
        if (set(constraints)!={'builtins','external_modification','module_bindings','package_initialization'}
                or constraints['builtins']!='pinned-profile' or constraints['external_modification']!='excluded'
                or constraints['module_bindings']!='source-order-with-rebinding'
                or constraints['package_initialization'] not in {'namespace-package','source-modules'}):
            raise ValueError('binding/modification constraints missing')
        if constraints['package_initialization']=='source-modules':
            parts=doc['module'].split('.')[:-1]
            if any('.'.join(parts[:i])+'.__init__' not in doc['modules'] for i in range(1,len(parts)+1)):
                raise ValueError('package initialization source missing')
        if not all(isinstance(doc['review'][k],str) and doc['review'][k] for k in ('reviewer','evidence_ref')):raise ValueError('approval provenance missing')
        if doc['invalidation']!=['source','dependencies','constraints','profile','runtime','analyzer']:raise ValueError('invalidation policy missing')
        if sorted(set(doc['modules'])-{doc['module']})!=doc['dependencies']:raise ValueError('dependency inventory mismatch')
        for module,row in doc['modules'].items():
            if not module or source_hash(row['source'])!=row['sha256']:raise ValueError('source digest mismatch')
            if row['statements']!=[[n.lineno,n.end_lineno] for n in ast.parse(row['source']).body] or row['initialization_path']!='module-body-in-source-order':
                raise ValueError('source initialization path mismatch')
        if source is None:raise ValueError('slice source mismatch')
        root=ast.parse(doc['modules'][doc['module']]['source'])
        originals={n.name:ast.dump(n,include_attributes=False) for n in root.body if isinstance(n,ast.FunctionDef)}
        selected=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)]
        documented={ast.dump(n,include_attributes=False) for n in root.body}
        if any(ast.dump(n,include_attributes=False) not in documented for n in ast.parse(source).body if not isinstance(n,ast.FunctionDef)):
            raise ValueError('slice source mismatch')
        if 'scope' in doc:
            if not isinstance(doc['scope'],dict):raise ValueError('scope must be a module span table')
            for module,spans in doc['scope'].items():
                if not isinstance(spans,list):raise ValueError('scope module spans must be a list')
                for span in spans:
                    if (module not in doc['modules'] or not isinstance(span,list) or len(span)!=2
                            or any(type(n) is not int for n in span) or span not in doc['modules'][module]['statements']):
                        return None,{'status':'UNKNOWN','reason':f'scope span does not match a documented statement: {module} {span}'}
            violation=scope_violation(doc,selected)
            if violation:return None,{'status':'UNKNOWN','reason':violation}
        if not selected or any(originals.get(n.name)!=ast.dump(n,include_attributes=False) for n in selected):raise ValueError('slice differs from actual module definitions')
        analysis=Analysis(doc,identity)
        try:
            for dependency in doc['dependencies']:analysis.module(dependency)
            if analysis.unknowns:analysis.path_unproven.add(doc['module'])
            analysis.module(doc['module'])
        except Unestablished as error:analysis.unknowns.append({'module':doc['module'],'reason':str(error)})
        for node in selected:
            if analysis.definition(node.name) is None:
                analysis.unknowns.append({'module':doc['module'],'line':node.lineno,
                    'reason':'selected function definition/current binding is not established: '+node.name})
        return analysis,{'status':'UNKNOWN' if analysis.unknowns else 'PASS','digest':identity,
                         'reason':'source analyzed under approved constraints; approval is not semantic PASS',
                         'unknowns':analysis.unknowns,'events':analysis.events,'package':doc['package'],
                         'module':doc['module'],'environment':doc['environment'],'profile_hash':doc['profile_hash']}
    except (KeyError,ValueError,TypeError,SyntaxError,RecursionError) as error:
        return None,{'status':'FAIL','reason':str(error)}
