"""Deterministic reverse elaboration to the existing frozen wire grammar.

AST/symtable are the internal sparse representation. Unsupported semantics are
retained as explicit obligations, with full source diagnostics outside the wire
bundle. The exact delivered bundle is sent to the existing ValidatorAdapter.
"""
import ast
from copy import copy, deepcopy
import symtable

from .elaborate import normalize
from .inventory import OP_NAMES, Translate, span, translate_source
from .identity_membership import membership_expansion
from .profile import UNKNOWN
from .reverse_profile import PythonReverseProfile, ReturnInference, PINNED_BUILTINS, TRUSTED_MODULES
from .shape import VERSION, shape
from .definition_environment import analyze as analyze_definition_environment, scoped_statements
from .binding_state import signature_rows  # Preload before fixture I/O audits.


def _position(node):
    return [node.lineno, node.col_offset, node.end_lineno, node.end_col_offset]


class SemanticTranslate(Translate):
    def __init__(self, node, table, filename, profile, spec, *, fid=None, parent=None):
        super().__init__(node, table, filename)
        if fid is not None:
            old=self.fid
            self.fid=fid
            self.symbol_ids={k:v.replace(old,fid,1) for k,v in self.symbol_ids.items()}
            self.spans={k.replace(old,fid,1):v for k,v in self.spans.items()}
            def remap(value):
                if isinstance(value,str): return value.replace(old,fid,1) if value.startswith(old) else value
                if isinstance(value,dict): return {remap(k):remap(v) for k,v in value.items()}
                if isinstance(value,list): return [remap(v) for v in value]
                return value
            spec=remap(spec)
        self.parent=parent
        self.spec = deepcopy(spec)
        if parent is not None:
            captures=[]
            for symbol in table.get_symbols():
                if symbol.is_free():
                    outer=parent.symbol_ids.get(symbol.get_name())
                    if outer is None: continue
                    local=self.fid+'/free:'+symbol.get_name()
                    self.symbol_ids[symbol.get_name()]=local
                    self.spec['symbols'][local]={'name':symbol.get_name(),'type':UNKNOWN}
                    captures.append({'local':local,'outer':outer})
            self.spec['closure']={'parent':parent.fid,'captures':captures,
                'nonlocals':[self.symbol_ids[x.get_name()] for x in table.get_symbols() if x.is_nonlocal() and x.get_name() in self.symbol_ids]}
        self.nested={}

        for parameter in self.params:
            self.spec['symbols'][self.symbol_ids[parameter.arg]]['type']=profile.annotation_type(parameter.annotation)
        self.inference = ReturnInference(node, table, profile)
        self.return_info = self.inference.run()
        self.obligations, self.traces, self.defaults = [], [], []
        self.emitted_calls = set()
        self.call_wires = {}
        self.temp_count = 0
        self.semantic_kernel = getattr(profile, "semantic_kernel", False)
        self.membership_proofs = []

    def unknown(self, node, reason, kind='semantic_unsupported'):
        self.mapped.discard(node)
        self.obligations.append({'kind': kind, 'reason': reason, 'span': _position(node),
                                 'syntax': ast.dump(node, include_attributes=False)})
        return {'unsupported': kind + ': ' + reason}

    def trace(self, node, rule, canonical=None):
        self.traces.append({'span': _position(node), 'rule': rule, 'canonical_id': canonical})

    def expr(self, node):
        if node is None:
            return {'const': None}
        if isinstance(node, ast.Call):
            info = self.inference.calls.get(node)
            if info is None:
                info, _ = self.inference.profile.call(self.inference, node, {})
                self.inference.calls[node] = info
            if info.get('native'):
                args = [self.expr(x) for x in node.args]
                value = ({'const': False} if not args else {'expr': 'not', 'args': [{'expr': 'not', 'args': args}]}) if info['native'] == 'bool' else {'expr': info['native'], 'args': []}
            elif info.get('primitive'):
                args = [self.expr(node.func.value)] if info.get('receiver_argument') else [self.expr(x) for x in node.args]
                value = {'expr': 'call', 'primitive': info['primitive'], 'args': args}
            elif str(info.get('target','')).startswith('local:') and isinstance(node.func,ast.Name) and node.func.id in self.symbol_ids and not any(isinstance(a,ast.Starred) for a in node.args) and all(k.arg is not None for k in node.keywords):
                value={'expr':'invoke','callee':{'ref':self.symbol_ids[node.func.id]},
                       'args':[self.expr(a) for a in node.args],
                       'keywords':[{'name':k.arg,'value':self.expr(k.value)} for k in node.keywords]}
                info.update(state='CALL_PARTIALLY_MODELED',reason='lexical composition; binding and captured environment checked separately',binding_protocol='P2',argument_binding='UNKNOWN')
            elif info.get('pending_primitive') and getattr(self.inference.profile, 'semantic_kernel', False):
                # Retain a non-executable obligation, never a catalog call.
                return self.unknown(node, 'pending primitive: ' + info['pending_primitive'], 'primitive_admission_pending')
            else:
                return self.unknown(node, info['reason'], 'external_contract_missing' if info['target'] else 'name_unresolved')
            self.emitted_calls.add(node)
            self.call_wires[node] = value
            self.mapped.add(node)
            self.mapped.add(node.func)
            # Only simple trusted callee paths are represented by the canonical
            # target ID; receiver computations must be separately elaborated.
            if not info.get('receiver_argument'):
                self.mapped.update(x for x in ast.walk(node.func) if isinstance(x, ast.expr))
            self.trace(node, info.get('rule', 'PRIMITIVE.LINK'))
            return value
        if isinstance(node, ast.BoolOp) and type(node.op) in OP_NAMES:
            values = list(map(self.expr, node.values))
            result = values[-1]
            for value in reversed(values[:-1]):
                result = {'expr': OP_NAMES[type(node.op)], 'args': [value, result]}
            self.mapped.add(node)
            self.trace(node, 'PY.SHORT')
            return result
        if self.semantic_kernel and isinstance(node, ast.Compare) and len(node.ops) == 1:
            if isinstance(node.ops[0], (ast.Is, ast.IsNot)):
                self.mapped.add(node)
                self.trace(node, 'P3.IDENTITY: pure relation; P2 evidence checked separately')
                return {'expr': 'identity' if isinstance(node.ops[0], ast.Is) else 'not_identity',
                        'args': [self.expr(node.left), self.expr(node.comparators[0])]}
            if isinstance(node.ops[0], (ast.In, ast.NotIn)):
                proved = membership_expansion(node)
                if proved is None:
                    return self.unknown(node, 'P3.2 exact closed literal domain/effect proof absent; general membership and shared iterator state require P3.3 review', 'membership_domain_missing')
                value, proof = proved
                proof['span'] = _position(node)
                self.membership_proofs.append(proof)
                self.mapped.update(x for x in ast.walk(node) if isinstance(x, ast.expr))
                self.trace(node, proof['rule'])
                return value
        if isinstance(node, ast.Compare) and len(node.ops) > 1:
            operands = [node.left, *node.comparators]
            if (all(type(op) in OP_NAMES for op in node.ops)
                    and all(isinstance(x, (ast.Name, ast.Constant)) for x in operands)
                    and all(self.inference.facts.get(x) and self.inference.facts[x].exact for x in operands)):
                values = [self.expr(x) for x in operands]
                parts = [{'expr': OP_NAMES[type(op)], 'args': [values[i], values[i + 1]]} for i, op in enumerate(node.ops)]
                result = parts[0]
                for part in parts[1:]:
                    result = {'expr': 'and', 'args': [result, part]}
                self.mapped.add(node)
                self.trace(node, 'PY.SHORT/PY.NUMERIC')
                return result
            return self.unknown(node, 'chained comparison needs single-evaluation temporaries and short circuit; no safe expansion established')
        if isinstance(node, ast.Compare) and any(type(op) not in OP_NAMES for op in node.ops):
            return self.unknown(node, 'identity/membership operators are absent from frozen OPS', 'frozen_wire_gap')
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            self.mapped.add(node)
            self.trace(node, 'PY.GET_ITEM: exact-domain checks deferred to kernel')
            return {'expr':'get_item','args':[self.expr(node.value),self.expr(node.slice)]}
        if isinstance(node, (ast.Subscript, ast.Slice)):
            return self.unknown(node, 'slice object construction is not implemented', 'semantic_unsupported')
        if isinstance(node, ast.Name) and node.id not in self.symbol_ids:
            return self.unknown(node, 'global/free value is not established: ' + node.id, 'name_unresolved')
        value = super().expr(node)
        if 'unsupported' in value:
            return self.unknown(node, value['unsupported'], 'syntax_unsupported')
        return value

    def temp(self, node, value, suffix=''):
        self.temp_count += 1
        name = '_reverse_value_' + str(self.temp_count)
        while name in {s['name'] for s in self.spec['symbols'].values()}:
            name += '_'
        sid = self.fid + '/temporary:' + str(self.temp_count)
        self.spec['symbols'][sid] = {'name': name, 'type': UNKNOWN}
        self.spans[sid] = span(node, self.filename)
        iid = self.fid + '/temporary-op:' + str(self.temp_count) + suffix
        self.spans[iid] = span(node, self.filename)
        return sid, {'id': iid, 'op': 'assign', 'target': sid, 'value': value}

    def suite(self, nodes):
        rows = []
        for node in nodes:
            iid = f'{self.fid}/op:{node.lineno}:{node.col_offset}'
            if isinstance(node, ast.Expr) and node is self.node.body[0] and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                self.spec.setdefault('properties', {})['description'] = node.value.value
                self.mapped.update((node, node.value))
                self.trace(node, 'PY.DOCSTRING: metadata retained in BCS.description')
                continue
            if isinstance(node,ast.Nonlocal):
                self.mapped.add(node)
                continue
            if isinstance(node, ast.Pass):
                self.mapped.add(node)
                self.trace(node, 'PY.PASS: no runtime operation')
                continue
            self.spans[iid] = span(node, self.filename)
            self.mapped.add(node)
            row = {'id': iid}
            if isinstance(node,ast.FunctionDef) and not node.decorator_list and not getattr(node,'type_params',[]):
                child_table=next((t for t in self.table.get_children() if t.get_name()==node.name and t.get_lineno()==node.lineno),None)
                if child_table is not None and node.name in self.symbol_ids:
                    legacy=Translate(node,child_table,self.filename)
                    child_spec,_=legacy.translate()
                    child=SemanticTranslate(node,child_table,self.filename,self.inference.profile,child_spec,
                        fid=self.fid+'/function:'+node.name+':'+str(node.lineno),parent=self)
                    child_spec,child_body=child.translate()
                    self.inference.profile.nested[child.fid]=(child_spec,child_body,child)
                    self.nested[node.name]=child.fid
                    self.spans.update(child.spans)
                    self.mapped.update(child.mapped)
                    row.update(op='define_function',target=self.symbol_ids[node.name],function=child.fid)
                else:
                    self.unknown(node,'lexical child table is unavailable','binding_protocol_gap')
                    row.update(op='unsupported',reason='lexical child table is unavailable')
            elif isinstance(node, ast.Return):
                row.update(op='return', value=self.expr(node.value))
            elif isinstance(node, ast.Assign) and all(isinstance(x, ast.Name) and x.id in self.symbol_ids for x in node.targets):
                value = self.expr(node.value)
                if len(node.targets) == 1:
                    row.update(op='assign', target=self.symbol_ids[node.targets[0].id], value=value)
                else:
                    sid, first = self.temp(node, value)
                    rows.append(first)
                    for index, target in enumerate(node.targets):
                        identity = iid if index == 0 else iid + '/target:' + str(index)
                        self.spans[identity] = span(node, self.filename)
                        rows.append({'id': identity, 'op': 'assign', 'target': self.symbol_ids[target.id], 'value': {'ref': sid}})
                    self.trace(node, 'PY.BIND: RHS once; chained assignments preserve sharing', iid)
                    continue
            elif (isinstance(node, ast.Assign) and len(node.targets) == 1
                  and isinstance(node.targets[0], (ast.Tuple, ast.List)) and isinstance(node.value, (ast.Tuple, ast.List))
                  and len(node.targets[0].elts) == len(node.value.elts)
                  and all(isinstance(x, ast.Name) and x.id in self.symbol_ids for x in node.targets[0].elts)):
                temporary = []
                for value in node.value.elts:
                    sid, first = self.temp(value, self.expr(value))
                    rows.append(first)
                    temporary.append(sid)
                for index, (target, sid) in enumerate(zip(node.targets[0].elts, temporary)):
                    identity = iid if index == 0 else iid + '/unpack:' + str(index)
                    self.spans[identity] = span(node, self.filename)
                    rows.append({'id': identity, 'op': 'assign', 'target': self.symbol_ids[target.id], 'value': {'ref': sid}})
                self.mapped.add(node.value)
                self.mapped.add(node.targets[0])
                self.trace(node, 'PY.BIND: literal sequence evaluation precedes unpack writes', iid)
                continue
            elif (isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id in self.symbol_ids
                  and type(node.op) in OP_NAMES and self.inference.facts.get(node.target)
                  and self.inference.facts[node.target].exact and self.inference.facts[node.target].type == {'builtin': 'int'}):
                row.update(op='assign', target=self.symbol_ids[node.target.id],
                           value={'expr': OP_NAMES[type(node.op)], 'args': [{'ref': self.symbol_ids[node.target.id]}, self.expr(node.value)]})
            elif isinstance(node,ast.While):
                row.update(op='while',cond=self.expr(node.test),body=self.suite(node.body),**{'else':self.suite(node.orelse)})
            elif isinstance(node,(ast.Break,ast.Continue)):
                row.update(op='break' if isinstance(node,ast.Break) else 'continue')
            elif isinstance(node,ast.Raise) and node.exc is None and node.cause is None:
                row.update(op='raise',exception=None,args=[])
            elif isinstance(node,ast.Raise) and isinstance(node.exc,ast.Call) and not node.exc.keywords and not any(isinstance(a,ast.Starred) for a in node.exc.args):
                from .kernel_control import EXCEPTIONS
                target,value,_=self.inference.profile.resolve(self.inference,self.table,node.exc.func,{})
                if target in {'builtins.'+name for name in EXCEPTIONS} and value is EXCEPTIONS[target.split('.')[-1]]:
                    row.update(op='raise',exception=target.split('.')[-1],args=[self.expr(a) for a in node.exc.args])
                    if node.cause is not None:row['cause']=self.expr(node.cause)
                    self.mapped.update((node.exc,node.exc.func))
                    self.emitted_calls.add(node.exc)
                    self.call_wires[node.exc] = row
                    info=self.inference.calls.get(node.exc)
                    if info:info.update(state='CALL_MODELED',semantically_modeled=True,argument_binding='BOUND',unknowns=[],reason='exact builtin exception construction in existing raise semantics')
                else:
                    self.unknown(node,'exception constructor binding is not established','semantic_unsupported')
                    row.update(op='unsupported',reason='exception constructor binding is not established')
            elif isinstance(node,ast.Try) and all((h.name is None or h.name in self.symbol_ids) and (h.type is None or isinstance(h.type,(ast.Name,ast.Attribute))) for h in node.handlers):
                from .kernel_control import EXCEPTIONS
                handlers=[]
                valid=True
                for handler in node.handlers:
                    target,value,_=(None,None,None) if handler.type is None else self.inference.profile.resolve(self.inference,self.table,handler.type,{})
                    if handler.type is not None and not (target in {'builtins.'+name for name in EXCEPTIONS} and value is EXCEPTIONS[target.split('.')[-1]]):
                        valid=False;break
                    handlers.append((handler,None if handler.type is None else target.split('.')[-1]))
                if valid:
                    clauses=[]
                    for handler,exception in handlers:
                        clause={'exception':exception,'body':self.suite(handler.body)}
                        if handler.name is not None:clause['target']=self.symbol_ids[handler.name]
                        clauses.append(clause)
                        if handler.type is not None:self.mapped.update(n for n in ast.walk(handler.type) if isinstance(n,ast.expr))
                    row.update(op='try_catch',body=self.suite(node.body),handlers=clauses,
                               **{'else':self.suite(node.orelse),'finally':self.suite(node.finalbody)})
                else:
                    self.unknown(node,'exception handler binding is not established','semantic_unsupported')
                    row.update(op='unsupported',reason='exception handler binding is not established')
            elif isinstance(node, ast.If):
                row.update(op='branch', cond=self.expr(node.test), then=self.suite(node.body), **{'else': self.suite(node.orelse)})
            elif isinstance(node, ast.For) and not node.orelse and isinstance(node.target, ast.Name) and node.target.id in self.symbol_ids:
                row.update(op='foreach', target=self.symbol_ids[node.target.id], iter=self.expr(node.iter), body=self.suite(node.body))
            elif isinstance(node, ast.Expr):
                # Existing append semantics are retained, including UNKNOWN effects.
                value = node.value
                if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == 'append'
                        and isinstance(value.func.value, ast.Name) and value.func.value.id in self.symbol_ids
                        and len(value.args) == 1 and not value.keywords):
                    row.update(op='append', target=self.symbol_ids[value.func.value.id], value=self.expr(value.args[0]))
                    self.mapped.update((value, value.func, value.func.value))
                    self.emitted_calls.add(value)
                    info = self.inference.calls.get(value)
                    if info:
                        info.update(state='CALL_PARTIALLY_MODELED', reason='existing append protocol; receiver/effect domain still checked by kernel')
                else:
                    sid, first = self.temp(node, self.expr(value))
                    first['id'] = iid
                    self.spans.pop(self.fid + '/temporary-op:' + str(self.temp_count), None)
                    row = first
            else:
                reason = {'Try': 'non-local handler binding or dynamic/compound exception targets are not implemented',
                          'Raise': 'bare raise or explicit exception cause not implemented',
                          'FunctionDef': 'nested FunctionDef requires closure/cell and definition-time binding model',
                          'AsyncFunctionDef': 'nested FunctionDef requires closure/cell and definition-time binding model'}.get(type(node).__name__, type(node).__name__ + ' has no established canonical expansion')
                kind='implementation_gap' if isinstance(node,(ast.Try,ast.Raise)) else 'binding_protocol_gap' if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) else 'syntax_unsupported'
                self.unknown(node, reason, kind)
                row.update(op='unsupported', reason=kind + ': ' + reason)
            rows.append(row)
            self.trace(node, 'PY.BIND' if row['op'] == 'assign' else 'PY.KIND' if row['op'] == 'return' else 'PY.DYNAMIC', iid)
        return rows

    def signature(self):
        node = self.node
        positional = node.args.posonlyargs + node.args.args
        defaults = [None] * (len(positional) - len(node.args.defaults)) + list(node.args.defaults)
        rows = []
        pairs = [(a, d, 'posonly' if a in node.args.posonlyargs else 'positional') for a, d in zip(positional, defaults)]
        pairs += [(a, d, 'kwonly') for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults)]
        pairs += [(a, None, mode) for a, mode in [(node.args.vararg, 'vararg'), (node.args.kwarg, 'kwarg')] if a]
        for arg, default, mode in pairs:
            row = {'parameter': self.symbol_ids[arg.arg], 'mode': mode, 'required': default is None and mode not in {'vararg', 'kwarg'}}
            if default is not None:
                row['default'] = {'source': ast.unparse(default), 'evaluation': 'definition-time module scope',
                                  'span': _position(default), 'state': 'UNKNOWN',
                                  'reason': 'frozen BCS grammar has no parameter default or omission-binding fields',
                                  'shared_across_calls': True,
                                  'mutable_literal_default': isinstance(default, (ast.List, ast.Dict, ast.Set)),
                                  'identity': 'UNKNOWN'}
                if isinstance(default, ast.Constant) and type(default.value) in (int, bool, str, type(None)):
                    row['default']['literal'] = default.value
                if isinstance(default, ast.Name):
                    row['default']['binding'] = self.inference.profile.scopes['scope:module']['symbols'].get(default.id, {'target': None, 'value_status': 'UNKNOWN'})
            rows.append(row)
        return rows

    def translate(self):
        self.defaults = self.signature()
        # The frozen checker uses returns for body-level Return instructions,
        # including a generator's final value. Invocation category is separately
        # retained in return_info and must not be compared to an internal None.
        self.spec['returns'] = self.return_info['body_return_type']
        from .binding_state import signature_rows
        signature=signature_rows(self.node,self.symbol_ids,self.parent.fid if self.parent else 'scope:module')
        needs_signature=bool(self.parent or self.node.args.defaults or self.node.args.posonlyargs or self.node.args.kwonlyargs or self.node.args.vararg or self.node.args.kwarg or any(t.get_type()=='function' for t in self.table.get_children()))
        if needs_signature: self.spec['signature']=signature
        for row in self.defaults:
            if 'default' not in row: continue
            oid=row['parameter']+'/default'
            descriptor=signature['objects'][oid]
            row['default'].update(object_reference=oid,state='LITERAL_DESCRIPTOR' if descriptor['status']=='literal' else 'UNKNOWN',
                reason='definition-instance literal descriptor; no static runtime identity' if descriptor['status']=='literal' else 'definition environment/default identity remains unresolved')
        self.spec['params']=[row['parameter'] for row in signature['parameters']]
        body = self.suite(self.node.body)
        args = self.node.args
        contexts=list(getattr(self.inference.profile,'environment_obligations',[]))
        annotations=[p.annotation for p in self.params]+[self.node.returns]
        if any(a is not None and self.inference.profile.annotation_type(a)==UNKNOWN for a in annotations):
            contexts.append('explicit type declaration is unresolved; reviewed domain does not prove compatibility with an unknown declaration')
        if contexts:
            identity=self.fid+'/context-obligation'
            reason='environment_or_type_information_missing: '+'; '.join(contexts)
            body.insert(0,{'id':identity,'op':'unsupported','reason':reason})
            self.spans[identity]=span(self.node,self.filename)
            contract_id=self.fid+'/context-contract'
            self.spec.setdefault('contracts',[]).append({'id':contract_id,'phase':'requires','text':reason})
            self.spans[contract_id]=span(self.node,self.filename)
        if self.node.decorator_list or getattr(self.node, 'type_params', []):
            identity = self.fid + '/decorator-obligation'
            body.insert(0, {'id': identity, 'op': 'unsupported', 'reason': 'definition-time decorator/type parameter semantics are not established'})
            self.spans[identity] = span(self.node, self.filename)
        # Keep only calls physically present in the final canonical body. A
        # tentative child expansion discarded with an unsupported parent is
        # analysis, never a repaired source call site.
        def objects(value):
            if isinstance(value,dict):
                yield id(value)
                for child in value.values():yield from objects(child)
            elif isinstance(value,list):
                for child in value:yield from objects(child)
        present=set(objects(body))
        self.emitted_calls={node for node,wire in self.call_wires.items() if id(wire) in present}
        # Never infer source call repairs merely from their absence in BIR.
        tables = {(self.node.name, self.node.lineno): self.table}
        def visit_table(table):
            for child in table.get_children():
                tables[child.get_name(), child.get_lineno()] = child
                visit_table(child)
        visit_table(self.table)
        def audit(node, table, inference):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not self.node:
                table = tables.get((node.name, node.lineno), table)
                inference = ReturnInference(node, table, self.inference.profile)
            if isinstance(node, ast.Call) and node not in self.inference.calls:
                info, _ = self.inference.profile.call(inference, node, {})
                self.inference.calls[node] = info
            for child in ast.iter_child_nodes(node):
                audit(child, table, inference)
        audit(self.node, self.table, self.inference)
        prelude = {}
        parents = {child: parent for parent in ast.walk(self.node) for child in ast.iter_child_nodes(parent)}
        for definition in ast.walk(self.node):
            if not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            expressions = list(definition.args.defaults) + [value for value in definition.args.kw_defaults if value is not None]
            expressions += list(getattr(definition, 'decorator_list', []))
            for expression in expressions:
                for child in ast.walk(expression):
                    if isinstance(child, ast.Call):
                        parent = parents.get(definition)
                        while parent is not None and not isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                            parent = parents.get(parent)
                        prelude[child] = parent
        for node, info in list(self.inference.calls.items()):
            if node in prelude:
                parent = prelude[node]
                context = copy(self.inference)
                context.calls, context.facts = {}, {}
                context.table = tables.get((parent.name, parent.lineno), self.table) if parent is not None else self.inference.profile.module_table
                context.node = parent if parent is not None else self.node
                context.profile=copy(self.inference.profile)
                context.profile.environment_obligations=[]
                corrected, _ = context.profile.call(context, node, {})
                info.update(corrected)
                candidate = info.get('target')
                info.update(candidate_target=candidate, target=None, evaluation_scope='enclosing lexical definition-time' if parent is not None else 'module definition-time',
                            state='CALL_IDENTIFIED' if candidate or info.get('binding_ref') else 'CALL_UNKNOWN',
                            semantically_modeled=False,
                            reason='environment_missing: definition-time binding/value not executed or established',
                            unknowns=[{'kind':'environment_missing','detail':'definition-time values remain unresolved'}])
            info['emitted'] = node in self.emitted_calls
            if not info['emitted'] and info.get('semantically_modeled'):
                info.update(state='CALL_PARTIALLY_MODELED', semantically_modeled=False,
                            reason='canonical expansion is blocked by its enclosing signature/control region')
        # These lexical regions are not lowered. Never assign a target by
        # accidentally analyzing their locals with the enclosing function table.
        opaque_calls = {call for region in ast.walk(self.node)
                        if isinstance(region, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.ClassDef))
                        for call in ast.walk(region) if isinstance(call, ast.Call)}
        for call in opaque_calls:
            info = self.inference.calls.get(call)
            if info is not None and not info.get('emitted'):
                info.update(candidate_target=info.get('target'), target=None, state='CALL_UNKNOWN',
                            semantically_modeled=False,
                            reason='name_unresolved: unsupported lambda/comprehension/class lexical region',
                            unknowns=[{'kind':'name_unresolved','detail':'lexical region is not lowered'}])
        return self.spec, body


def elaborate_reverse(source, filename='<source>', *, parameter_types=None, semantic_kernel=False, definition_environment=None, environment_approvals=()):
    if type(semantic_kernel) is not bool:
        raise TypeError('semantic_kernel must be Boolean')
    legacy, legacy_units = translate_source(source, filename)
    tree = ast.parse(source, filename, feature_version=(3, 12))
    table = symtable.symtable(source, filename, 'exec')
    profile = PythonReverseProfile(source, tree, filename)
    profile.semantic_kernel = semantic_kernel
    profile.module_table = table
    profile.nested = {}
    profile.parameter_types = parameter_types or {}
    profile.semantic_kernel = semantic_kernel
    profile.environment_obligations = profile.prelude_obligations()
    definition_analysis, definition_evidence = analyze_definition_environment(definition_environment,environment_approvals,source=source)
    if definition_analysis is not None:
        profile.module_names.update(getattr(definition_analysis,'module_bound_names',{}).get(definition_analysis.document['module'],set()))
        profile.global_writes.update(definition_analysis.global_writes.get(definition_analysis.document['module'],set()))
        profile.global_writes.update(name for name in profile.functions if definition_analysis.definition(name) is None)
        if definition_analysis.unknowns:
            profile.environment_obligations.append('related definition/initialization path is not established')
        if not definition_analysis.unsafe_initialization:
            profile.independent_builtins=set(PINNED_BUILTINS)-profile.module_names-profile.global_writes
        if not definition_analysis.unknowns:
            profile.environment_obligations=[]
            if not definition_analysis.unsafe_initialization and 'scope' in definition_analysis.document:
                doc=definition_analysis.document
                bindings=definition_analysis.modules[doc['module']]
                stores={name for name,entry in profile.scopes['scope:module']['symbols'].items() if entry['assigns']}
                # imports originate only in slice source (reverse_profile.py:100-136).
                # Inject proven imports so resolve():206-208 can reach them before
                # module_names (:472 above) would reject the name at resolve():211.
                for node in scoped_statements(doc,doc['module']):
                    if (isinstance(node,ast.ImportFrom) and not node.level and node.module
                            and node.module.split('.')[0] in TRUSTED_MODULES):
                        for alias in node.names:
                            name=alias.asname or alias.name
                            if alias.name!='*' and name in bindings and name not in stores | profile.global_writes:
                                profile.imports[name]=(node.module+'.'+alias.name,bindings[name])
    tables = {(t.get_name(), t.get_lineno()): t for t in table.get_children()}
    units, calls, returns, signatures, obligations, traces = [], [], {}, {}, [], []
    membership_proofs = []
    bundle = deepcopy(legacy)
    bundle['version'] = VERSION
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        fid = 'fn:' + node.name
        scope = tables.get((node.name, node.lineno))
        if scope is None:
            units.extend(row for row in legacy_units if row['function'] == fid)
            continue
        unit = SemanticTranslate(node, scope, filename, profile, bundle['bcs']['functions'][fid])
        spec, body = unit.translate()
        bundle['bcs']['functions'][fid], bundle['bir'][fid] = spec, body
        # Preserve stable legacy symbol/source identities; add generated ones.
        bundle['source_map'].update(unit.spans)
        units.extend(dict(span(item, filename), function=fid, node=type(item).__name__, category='E' if item in unit.mapped else 'U0') for item in unit.units)
        calls.extend(dict(info, owner_function=fid) for info in unit.inference.calls.values())
        returns[fid], signatures[fid] = unit.return_info, unit.defaults
        obligations.extend(dict(item, function=fid) for item in unit.obligations)
        traces.extend(dict(item, function=fid) for item in unit.traces)
        membership_proofs.extend(dict(item, function=fid) for item in unit.membership_proofs)
    for fid,(spec,body,unit) in profile.nested.items():
        bundle['bcs']['functions'][fid]=spec
        bundle['bir'][fid]=body
        bundle['source_map'].update(unit.spans)
        calls.extend(dict(info,owner_function=fid) for info in unit.inference.calls.values())
        returns[fid],signatures[fid]=unit.return_info,unit.defaults
        obligations.extend(dict(item,function=fid) for item in unit.obligations)
        traces.extend(dict(item,function=fid) for item in unit.traces)
    # Legacy statement IDs removed during metadata/no-op elaboration are not
    # identities of canonical operations. Original spans remain in the trace.
    used = set(bundle['bcs']['functions'])
    for spec in bundle['bcs']['functions'].values():
        used.update(spec['symbols'])
        used.update(contract['id'] for contract in spec.get('contracts', []))
    def identities(rows):
        for row in rows:
            used.add(row['id'])
            for key in ('then', 'else', 'body', 'finally'):
                identities(row.get(key, []))
            for handler in row.get('handlers',[]):identities(handler['body'])
    for rows in bundle['bir'].values():
        identities(rows)
    bundle['source_map'] = {k: v for k, v in bundle['source_map'].items() if k in used}
    shape(bundle)
    expanded = normalize(bundle)
    diagnostic = {'definition_environment':definition_evidence, 'membership_proofs': membership_proofs, 'semantic_kernel': semantic_kernel, 'scopes': profile.scopes, 'calls': sorted(calls, key=lambda x: x['span']),
                  'returns': returns, 'signatures': signatures, 'unknowns': obligations,
                  'elaboration_trace': traces, 'provenance': expanded.provenance,
                  'normalization_diagnostics': expanded.diagnostics,
                  'source': source, 'status': 'PARTIAL' if obligations else 'STRUCTURED'}
    return bundle, units, diagnostic


def translate_reverse(source, filename='<source>', *, parameter_types=None, semantic_kernel=False, definition_environment=None, environment_approvals=()):
    """Compatibility entry: now returns canonical wire, never an analysis dialect."""
    bundle, units, _ = elaborate_reverse(source, filename, parameter_types=parameter_types, semantic_kernel=semantic_kernel, definition_environment=definition_environment, environment_approvals=environment_approvals)
    return bundle, units


def kernel_projection(bundle):
    """Deprecated identity-only compatibility; refuses obsolete analysis dialects."""
    shape(bundle)
    return deepcopy(bundle)
