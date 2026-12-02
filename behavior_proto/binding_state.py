"""P2 explicit binding and state model. Never evaluate source/default expressions.

Wire descriptions are not runtime identities. Explicit, evidence-bound definition
instances own actual default objects and capture actual shared Cell instances.
"""
import ast
from copy import deepcopy
from dataclasses import dataclass, field
import inspect
import uuid

from .profile import UNKNOWN
from .resolve import Value, alias, join

MODES = {'posonly':inspect.Parameter.POSITIONAL_ONLY,
         'positional':inspect.Parameter.POSITIONAL_OR_KEYWORD,
         'vararg':inspect.Parameter.VAR_POSITIONAL,
         'kwonly':inspect.Parameter.KEYWORD_ONLY,
         'kwarg':inspect.Parameter.VAR_KEYWORD}
MISSING = object()


def literal_wire(node):
    if isinstance(node,ast.Constant) and type(node.value) in (int,bool,str,type(None)):
        return {'const':node.value}
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)) and isinstance(node.operand,ast.Constant) and type(node.operand.value) is int:
        return {'const': -node.operand.value if isinstance(node.op,ast.USub) else node.operand.value}
    if isinstance(node,(ast.List,ast.Tuple,ast.Set)):
        key={ast.List:'list',ast.Tuple:'tuple',ast.Set:'set'}[type(node)]
        return {key:[literal_wire(x) for x in node.elts]}
    if isinstance(node,ast.Dict) and all(k is not None for k in node.keys):
        return {'dict':[[literal_wire(k),literal_wire(v)] for k,v in zip(node.keys,node.values)]}
    if isinstance(node,ast.Name): return {'binding':node.id}
    return {'unknown':'definition expression requires environment/effects evidence'}


def literal_known(wire):
    key,arg=next(iter(wire.items()))
    if key=='const': return True
    if key in {'list','tuple','set'}: return all(literal_known(x) for x in arg)
    if key=='dict': return all(literal_known(x) for pair in arg for x in pair)
    return False


def literal_ast(wire, bindings=None):
    """Produce syntax only, never parse or execute the retained source text."""
    key,arg=next(iter(wire.items()))
    if key=='const': return ast.Constant(value=arg)
    if key=='binding' and bindings is not None and arg in bindings:
        return ast.Name(id=bindings[arg],ctx=ast.Load())
    if key in {'list','tuple','set'}:
        values=[literal_ast(x,bindings) for x in arg]
        if key=='set':
            if not values: raise ValueError('empty set has no literal AST')
            return ast.Set(elts=values)
        return (ast.List if key=='list' else ast.Tuple)(elts=values,ctx=ast.Load())
    if key=='dict':
        return ast.Dict(keys=[literal_ast(k,bindings) for k,v in arg],values=[literal_ast(v,bindings) for k,v in arg])
    raise ValueError('default environment is not established')


def materialize(wire):
    """Only called for an explicitly authorized literal definition stage."""
    key,arg=next(iter(wire.items()))
    if key=='const': return arg
    if key=='list': return [materialize(x) for x in arg]
    if key=='tuple': return tuple(materialize(x) for x in arg)
    if key=='set': return {materialize(x) for x in arg}
    if key=='dict': return {materialize(k):materialize(v) for k,v in arg}
    raise ValueError('unknown default; no execution permitted')


def signature_rows(node, symbol_ids, scope):
    positional=node.args.posonlyargs+node.args.args
    defaults=[None]*(len(positional)-len(node.args.defaults))+list(node.args.defaults)
    pairs=[(a,d,'posonly' if a in node.args.posonlyargs else 'positional') for a,d in zip(positional,defaults)]
    if node.args.vararg: pairs.append((node.args.vararg,None,'vararg'))
    pairs += [(a,d,'kwonly') for a,d in zip(node.args.kwonlyargs,node.args.kw_defaults)]
    if node.args.kwarg: pairs.append((node.args.kwarg,None,'kwarg'))
    objects={};rows=[]
    for arg,default,mode in pairs:
        sid=symbol_ids[arg.arg]
        row={'parameter':sid,'mode':mode,'required':default is None and mode not in {'vararg','kwarg'}}
        if default is not None:
            oid=sid+'/default'
            expression=literal_wire(default)
            known=literal_known(expression)
            objects[oid]={'source':ast.unparse(default),
                'span':[default.lineno,default.col_offset,default.end_lineno,default.end_col_offset],
                'scope':scope,'expression':expression,'status':'literal' if known else 'UNKNOWN',
                'effects':[] if known else ['possible_exception','unknown_definition_environment']}
            row['default']=oid
        rows.append(row)
    return {'parameters':rows,'definition':{'scope':scope,
        'environment':'literal-only' if all(o['status']=='literal' for o in objects.values()) else 'UNKNOWN'},'objects':objects}


def python_signature(spec, defaults=None):
    parameters=[]
    for row in spec['signature']['parameters']:
        sid=row['parameter'];mode=row['mode'];name=spec['symbols'][sid]['name']
        default=inspect.Parameter.empty
        if 'default' in row: default=(defaults or {}).get(row['default'], MISSING)
        parameters.append(inspect.Parameter(name,MODES[mode],default=default))
    return inspect.Signature(parameters)


def bind(spec, args, keywords, defaults):
    """Use Python's binder on supplied values; None is never the omission marker."""
    # inspect.Signature.bind on 3.12 rejects a defaulted posonly name in **kw
    # even though Python accepts it. Remove those keys before binding and put
    # them back into the variadic mapping in original evaluation order.
    rows=spec['signature']['parameters']
    var_keyword=next((spec['symbols'][r['parameter']]['name'] for r in rows if r['mode']=='kwarg'),None)
    posonly={spec['symbols'][r['parameter']]['name'] for r in rows if r['mode']=='posonly'}
    extra={k:v for k,v in keywords.items() if var_keyword and k in posonly}
    filtered={k:v for k,v in keywords.items() if k not in extra}
    bound=python_signature(spec,defaults).bind(*args,**filtered)
    explicit=set(bound.arguments)
    bound.apply_defaults()
    if extra:
        existing=bound.arguments[var_keyword]
        bound.arguments[var_keyword]={k:v for k,v in keywords.items() if k in extra or k in existing}
        explicit.add(var_keyword)
    result={};sources={}
    for row in spec['signature']['parameters']:
        sid=row['parameter'];name=spec['symbols'][sid]['name']
        value=bound.arguments[name]
        if value is MISSING: raise ValueError('default object has no definition-instance binding')
        result[sid]=value
        sources[sid]='explicit' if name in explicit else 'variadic' if row['mode'] in {'vararg','kwarg'} else 'default'
    return result,sources


@dataclass(eq=False)
class ObjectRecord:
    value: object
    origin: str
    evidence: str
    allocation: int
    lifecycle: str = 'live'
    events: list = field(default_factory=list)


@dataclass(frozen=True)
class ObjectRef:
    heap: object
    allocation: int


@dataclass(eq=False)
class Cell:
    owner: object
    symbol: str
    reference: ObjectRef | None
    lifecycle: str = 'live'
    events: list = field(default_factory=list)


class Heap:
    def __init__(self):
        self.context=uuid.uuid4().hex
        self.records={};self.events=[];self.cells=[];self.activations=[];self.definitions=[]

    def adopt(self,value,*,origin,evidence):
        if not isinstance(origin,str) or not origin or not isinstance(evidence,str) or not evidence: raise ValueError('binding requires provenance and evidence')
        # Object identity comes from the retained actual object, never an input string.
        for serial,record in self.records.items():
            if record.lifecycle=='live' and record.value is value: return ObjectRef(self,serial)
        serial=len(self.records)+1
        record=ObjectRecord(value,origin,evidence,serial)
        self.records[serial]=record
        self.events.append({'event':'bind','allocation':serial,'origin':origin,'evidence':evidence})
        return ObjectRef(self,serial)

    def record(self,ref):
        if not isinstance(ref,ObjectRef) or ref.heap is not self or ref.allocation not in self.records:
            raise ValueError('reference outside owning heap')
        record=self.records[ref.allocation]
        if record.lifecycle!='live': raise ValueError('released object reference')
        return record

    def value(self,ref): return self.record(ref).value

    def relation(self,left,right):
        if left is None or right is None: return 'UNKNOWN'
        try: a,b=self.record(left),self.record(right)
        except ValueError: return 'UNKNOWN'
        # Exact mutable objects have distinct known allocations. Other object
        # identities remain conservative rather than inventing scalar freshness.
        if a is b:
            location='alloc:'+self.context+':'+str(a.allocation)
            return alias(Value(UNKNOWN,frozenset({location})).locations,
                         Value(UNKNOWN,frozenset({location})).locations)
        if type(a.value) in (list,dict,set) and type(b.value) in (list,dict,set):
            return alias(frozenset({'alloc:'+self.context+':'+str(a.allocation)}),
                         frozenset({'alloc:'+self.context+':'+str(b.allocation)}))
        return 'UNKNOWN'

    def possible_relation(self,left,right):
        def abstract(refs):
            states=[]
            for ref in refs:
                if ref is None:
                    states.append({'value':Value(UNKNOWN,frozenset({'unknown:binding'}))})
                else:
                    record=self.record(ref)
                    states.append({'value':Value(UNKNOWN,frozenset({'alloc:'+self.context+':'+str(record.allocation)}))})
            if not states: return Value()
            merged=states[0]
            for state in states[1:]: merged=join(merged,state,semantic_kernel=True)
            return merged['value']
        try: return alias(abstract(left).locations,abstract(right).locations)
        except ValueError: return 'UNKNOWN'

    def append(self,ref,value):
        record=self.record(ref)
        if type(record.value) is not list: raise TypeError('exact list required')
        record.value.append(value)
        record.events.append({'event':'append','length':len(record.value)})

    def define(self,spec,*,evidence=None,captures=None,parent=None,default_references=None):
        if not isinstance(evidence,str) or not evidence: raise ValueError('explicit definition-stage authorization required')
        if 'signature' not in spec:
            spec=deepcopy(spec)
            spec['signature']={'parameters':[{'parameter':sid,'mode':'positional','required':True} for sid in spec['params']],
                'definition':{'scope':'legacy:explicit-definition','environment':'literal-only'},'objects':{}}
        signature_shape(spec['signature'],spec['symbols'],spec['params'])
        definition=Definition(self,spec,evidence,captures or {},parent,default_references)
        self.definitions.append(definition)
        return definition

    def release(self):
        for record in self.records.values(): record.lifecycle='released'
        for cell in self.cells: cell.lifecycle='released'
        for frame in self.activations: frame.lifecycle='released'
        for definition in self.definitions: definition.lifecycle='released'


class Definition:
    def __init__(self,heap,spec,evidence,captures,parent,default_references=None):
        self.heap,self.spec,self.evidence=heap,spec,evidence
        self.lifecycle='live';self.defaults={};self.captures=dict(captures)
        self.parent=parent
        closure=spec.get('closure',{})
        if closure and (not isinstance(parent,Activation) or parent.heap is not heap or parent.lifecycle!='live'):
            raise ValueError('nested definition requires a live parent activation')
        required={row['local'] for row in closure.get('captures',[])}
        if set(captures)!=required: raise ValueError('capture bindings do not match lexical declaration')
        for row in closure.get('captures',[]):
            if row['outer'] not in parent.definition.spec['symbols'] or parent.cell(row['outer']) is not captures[row['local']]:
                raise ValueError('capture is not the declared parent cell')
        for cell in captures.values():
            if not isinstance(cell,Cell) or cell.owner.heap is not heap or cell.lifecycle!='live':
                raise ValueError('captured cell has unknown/foreign lifetime')
        references=dict(default_references or {})
        if references and set(references)!=set(spec['signature']['objects']):
            raise ValueError('trusted default references must cover exactly the declared defaults')
        for ref in references.values():heap.record(ref)
        if not references:
            if spec['signature']['definition']['environment'] not in {'literal-only','lexical'}:
                raise ValueError('unknown definition environment')
            for oid,row in spec['signature']['objects'].items():
                if row['status']!='literal' or not literal_known(row['expression']):
                    raise ValueError('unknown default must retain its evidence obligation')
            values={oid:materialize(row['expression']) for oid,row in spec['signature']['objects'].items()}
            references={oid:heap.adopt(value,origin=oid,evidence=evidence) for oid,value in values.items()}
        self.defaults.update(references)
        heap.events.append({'event':'define','instance':len(heap.definitions)+1,'scope':spec['signature']['definition']['scope']})

    def activate(self,args=(),keywords=None):
        if self.lifecycle!='live': raise ValueError('definition instance released')
        defaults={oid:self.heap.value(ref) for oid,ref in self.defaults.items()}
        values,sources=bind(self.spec,args,keywords or {},defaults)
        frame=Activation(self,self.captures)
        for sid,value in values.items():
            row=next(p for p in self.spec['signature']['parameters'] if p['parameter']==sid)
            ref=self.defaults[row['default']] if sources[sid]=='default' else self.heap.adopt(value,origin=sid,evidence=self.evidence)
            frame.bindings[sid]=ref
        frame.sources=sources
        self.heap.activations.append(frame)
        self.heap.events.append({'event':'call','activation':len(self.heap.activations),'definition':id(self)})
        return frame


class Activation:
    def __init__(self,definition,captures):
        self.definition,self.heap=definition,definition.heap
        self.bindings={};self.sources={};self.cells=dict(captures);self.lifecycle='live'

    def cell(self,symbol):
        if self.lifecycle!='live': raise ValueError('activation ended')
        if symbol not in self.cells:
            cell=Cell(self,symbol,self.bindings.get(symbol))
            self.cells[symbol]=cell;self.heap.cells.append(cell)
        return self.cells[symbol]

    def read(self,cell):
        if cell.lifecycle!='live' or cell.reference is None: raise ValueError('unbound/released cell')
        return self.heap.value(cell.reference)

    def write(self,cell,value,*,evidence):
        if cell.lifecycle!='live' or cell.owner.heap is not self.heap: raise ValueError('foreign/released cell')
        cell.reference=self.heap.adopt(value,origin=cell.symbol,evidence=evidence)
        cell.events.append({'event':'cell_write','allocation':cell.reference.allocation})

    def finish(self):
        self.lifecycle='returned'
        # Real cells are retained by closures; their contents survive this frame.
        for cell in self.cells.values(): cell.events.append({'event':'owner_return','owner':id(self)})


def signature_shape(signature, symbols, params):
    from .shape import record,sequence,string,ShapeError
    record(signature,('parameters','definition','objects'))
    definition=record(signature['definition'],('scope','environment'))
    string(definition['scope'])
    if definition['environment'] not in {'literal-only','lexical','UNKNOWN'}: raise ShapeError('invalid definition environment')
    if not isinstance(signature['objects'],dict): raise ShapeError('invalid default object index')
    def literal(t):
        if not isinstance(t,dict) or len(t)!=1: raise ShapeError('invalid default expression')
        key,arg=next(iter(t.items()))
        if key=='const' and type(arg) in (int,bool,str,type(None)): return
        if key in {'binding','unknown'}:
            string(arg);return
        if key in {'list','tuple','set'}:
            for item in sequence(arg): literal(item)
            return
        if key=='dict':
            for pair in sequence(arg):
                if len(sequence(pair))!=2: raise ShapeError('invalid literal dict pair')
                for item in pair: literal(item)
            return
        raise ShapeError('invalid default literal constructor')
    for oid,row in signature['objects'].items():
        string(oid);record(row,('source','span','scope','expression','status','effects'))
        string(row['source']);string(row['scope']);literal(row['expression'])
        span=sequence(row['span'])
        if (len(span)!=4 or any(type(n) is not int or n<0 for n in span) or span[0]<1 or tuple(span[2:])<tuple(span[:2])): raise ShapeError('invalid default source span')
        if row['scope']!=definition['scope'] or row['status'] not in {'literal','UNKNOWN'}: raise ShapeError('invalid default scope/status')
        if (row['status']=='literal') != literal_known(row['expression']): raise ShapeError('default status conflicts with expression')
        for effect in sequence(row['effects']): string(effect)
        if row['status']=='UNKNOWN' and not row['effects']: raise ShapeError('unknown default needs obligations')
    seen=[];defaults=[];modes=[]
    for row in sequence(signature['parameters']):
        record(row,('parameter','mode','required'),('default',))
        if not isinstance(row['parameter'],str) or not isinstance(row['mode'],str) or row['parameter'] not in symbols or row['mode'] not in MODES or type(row['required']) is not bool: raise ShapeError('invalid signature parameter')
        if row['mode'] in {'vararg','kwarg'}:
            if row['required'] or 'default' in row: raise ShapeError('variadic parameter cannot be required/defaulted')
        elif row['required'] == ('default' in row): raise ShapeError('required/default mismatch')
        if 'default' in row:
            if row['default'] not in signature['objects']: raise ShapeError('undefined default object')
            defaults.append(row['default'])
        seen.append(row['parameter']);modes.append(row['mode'])
    if seen!=params or len(seen)!=len(set(seen)) or len(defaults)!=len(set(defaults)) or set(defaults)!=signature['objects'].keys(): raise ShapeError('signature/params/default index mismatch')
    if modes.count('vararg')>1 or modes.count('kwarg')>1: raise ShapeError('duplicate variadic parameter')
    try: python_signature({'signature':signature,'symbols':symbols})
    except (TypeError,ValueError) as error: raise ShapeError('invalid parameter ordering: '+str(error)) from error


def closure_shape(closure, symbols):
    from .shape import record,sequence,string,ShapeError
    record(closure,('parent','captures','nonlocals'));string(closure['parent'])
    locals=[]
    for row in sequence(closure['captures']):
        record(row,('local','outer'));string(row['outer'])
        if row['local'] not in symbols: raise ShapeError('undefined free symbol')
        locals.append(row['local'])
    nonlocals=sequence(closure['nonlocals'])
    if len(set(locals))!=len(locals) or len(set(nonlocals))!=len(nonlocals) or not set(nonlocals)<=set(locals): raise ShapeError('invalid closure capture/nonlocal list')


def literal_kind(wire):
    """Static type description only; no object creation or source evaluation."""
    from .profile import join_type
    key,arg=next(iter(wire.items()))
    if key=='const': return {'builtin':{int:'int',bool:'bool',str:'str',type(None):'none'}[type(arg)]}
    if key=='list':
        if not arg: return {'list':UNKNOWN}
        item=literal_kind(arg[0])
        for other in arg[1:]: item=join_type(item,literal_kind(other))
        return {'list':item}
    return UNKNOWN
