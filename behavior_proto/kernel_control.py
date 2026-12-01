"""Structured existing BIR control operators in the v0.3 implementation context.

No identity/default/iterator protocol extension is defined here. Exception
constructors are restricted to exact trusted builtin classes, without aliases,
handler bindings, bare re-raise or explicit causes.
"""
import builtins
from .resolve import join, Value
from .profile import compatible, UNKNOWN

EXCEPTIONS={name:getattr(builtins,name) for name in ('BaseException','Exception','ArithmeticError',
 'LookupError','ValueError','TypeError','IndexError','KeyError','ZeroDivisionError',
 'RuntimeError','StopIteration','OverflowError','AssertionError')}


def merge(states):
    states=[s for s in states if s is not None]
    if not states:return None
    result=states[0].copy()
    for state in states[1:]:result=join(result,state,semantic_kernel=True)
    return result


def carry(checker, entry, states, report):
    for state in states:
        if state is None:continue
        for ref,value in entry.items():
            after=state.get(ref)
            if after is None or after != value and (after.type != value.type or value.type not in checker.scalar_types):
                report('FLOW.CARRY','UNKNOWN','unverified loop-carried binding: '+ref)


def contains_transfer(rows):
    for row in rows:
        if row['op'] in {'break','continue'}:return True
        for key in ('body','then','else','finally'):
            if contains_transfer(row.get(key,[])):return True
        if any(contains_transfer(h['body']) for h in row.get('handlers',[])):return True
    return False


def transfer(checker,record):
    for scope in reversed(checker.completion_scopes):
        if scope['loop'] is record['context']:
            scope['pending'].append(record)
            return
    record['context'][record['kind']].append(record['state'])


def publish(checker,record):
    if record['kind'] in {'break','continue'}:
        transfer(checker,record)
    elif checker.return_frames:
        checker.return_frames[-1].append(record)
    else:
        checker.report('TYPE.RETURN',compatible(record['value'].type,checker.spec['returns']),
            'pending return after finally; observed '+str(record['value'].type),record['node'])


def flow_statement(checker, row, state, report, repeated, loop_context):
    op=row['op']
    if op in {'break','continue'}:
        if loop_context is None:
            report('FLOW.LOOP_CONTEXT','FAIL','loop transfer outside a loop')
        else:transfer(checker,{'kind':op,'context':loop_context,'state':state.copy(),'node':row['id']})
        return None
    if op=='raise':
        for index,arg in enumerate(row['args']):
            checker.expression(arg,state,report,row['id']+'/arg:'+str(index),repeated)
        if row['exception'] is None:
            active=checker.active_exceptions[-1] if checker.active_exceptions else set()
            if not active:
                report('FLOW.RERAISE','UNKNOWN','ambient active exception is not established')
            else:
                for name in sorted(active):checker.note_error(name,state)
                report('FLOW.RERAISE','PASS','re-raise preserves the active exception object')
        else:
            if 'cause' in row:
                cause=checker.expression(row['cause'],state,report,row['id']+'/cause',repeated)
                status='PASS' if cause.type == {'builtin':'none'} or cause.type.get('named',{}).get('id','').startswith('python.Exception.') else 'UNKNOWN' if cause.type == UNKNOWN else 'FAIL'
                report('TYPE.RAISE_CAUSE',status,'explicit builtin exception cause or None')
            checker.note_error(row['exception'],state)
            report('FLOW.RAISE','PASS','exact builtin exception construction and abrupt termination')
        return None
    if op=='while':
        checker.truth(checker.expression(row['cond'],state,report,row['id']+'/cond',repeated),report)
        context={'break':[],'continue':[]}
        after=checker.flow(row['body'],state.copy(),True,loop_context=context)
        back=[after,*context['continue']]
        carry(checker,state,back,report)
        for entry in back:
            if entry is not None:
                checker.truth(checker.expression(row['cond'],entry,report,row['id']+'/back-cond',True),report)
        constant=row['cond'].get('const',None)
        exits=None if 'const' in row['cond'] and bool(constant) else merge([state,*back])
        if exits is not None:exits=checker.flow(row['else'],exits,repeated,loop_context=loop_context)
        report('FLOW.WHILE','PASS','structured loop transfer; no termination guarantee')
        return merge([exits,*context['break']])
    if op=='try_catch':
        prefixes=[]
        pending=[]
        start_event=len(checker.raise_events)
        checker.return_frames.append(pending)
        checker.completion_scopes.append({'loop':loop_context,'pending':pending})
        checker.exception_regions.append(prefixes)
        try:normal=checker.flow(row['body'],state.copy(),repeated,loop_context=loop_context)
        finally:checker.exception_regions.pop()
        body_events=checker.raise_events[start_event:]
        prefix=merge([state,*prefixes])
        handlers=[]
        for handler in row['handlers']:
            selected=handler['exception']
            caught=[event for event in body_events if not event['handled'] and event['exception'] in EXCEPTIONS and
                    (selected is None or issubclass(EXCEPTIONS[event['exception']],EXCEPTIONS[selected]))]
            for event in caught:event['handled']=True
            checker.sync_errors()
            caught_state=merge([event['state'] for event in caught])
            handler_state=caught_state if caught_state is not None else prefix.copy()
            target=handler.get('target')
            start_pending=len(pending)
            starts={kind:len(loop_context[kind]) for kind in ('break','continue')} if loop_context else {}
            if target:
                handler_state[target]=Value({'named':{'id':'python.Exception.'+(handler['exception'] or 'BaseException'),'base':UNKNOWN}})
            start_handler_event=len(checker.raise_events)
            checker.active_exceptions.append({event['exception'] for event in caught} or ({selected} if selected else set(EXCEPTIONS)))
            try:after_handler=checker.flow(handler['body'],handler_state,repeated,loop_context=loop_context)
            finally:checker.active_exceptions.pop()
            if target:
                if after_handler is not None:after_handler.pop(target,None)
                for event in checker.raise_events[start_handler_event:]:
                    if not event['handled']:event['state'].pop(target,None)
                for record in pending[start_pending:]:record['state'].pop(target,None)
                if loop_context:
                    for kind,start in starts.items():
                        for entry in loop_context[kind][start:]:entry.pop(target,None)
            handlers.append(after_handler)
        if normal is not None:normal=checker.flow(row['else'],normal,repeated,loop_context=loop_context)
        normal=merge([normal,*handlers])
        checker.return_frames.pop()
        checker.completion_scopes.pop()
        exceptional=[event for event in checker.raise_events[start_event:] if not event['handled']]
        if row['finally']:
            if normal is not None:
                normal=checker.flow(row['finally'],normal,repeated,loop_context=loop_context)
            for record in pending:
                final=checker.flow(row['finally'],record['state'].copy(),repeated,loop_context=loop_context)
                if final is not None:
                    record['state']=final
                    publish(checker,record)
            for event in exceptional:
                checker.active_exceptions.append({event['exception']})
                try:final=checker.flow(row['finally'],event['state'].copy(),repeated,loop_context=loop_context)
                finally:checker.active_exceptions.pop()
                if final is None:event['handled']=True
                else:event['state']=final
        else:
            for record in pending:publish(checker,record)
        checker.sync_errors()
        report('FLOW.TRY_CATCH','PASS','ordered handlers, exception identities and abrupt-completion propagation')
        return normal
    raise ValueError('unsupported control operator')
