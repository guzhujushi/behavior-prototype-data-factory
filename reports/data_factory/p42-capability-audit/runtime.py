"""CPython observation only; separate from static-validator evidence."""
from itertools import chain
import platform

class Inner:
    def __init__(self, events): self.events, self.n = events, 0
    def __iter__(self): self.events.append('inner.iter'); return self
    def __next__(self):
        self.n += 1
        self.events.append('inner.next:'+str(self.n))
        if self.n == 1: raise RuntimeError('audit-inner')
        if self.n == 2: return 7
        raise StopIteration

class Outer:
    def __init__(self, events): self.events, self.n = events, 0
    def __iter__(self): self.events.append('outer.iter'); return self
    def __next__(self):
        self.n += 1
        self.events.append('outer.next:'+str(self.n))
        if self.n == 1: return Inner(self.events)
        raise StopIteration

def main():
    print('runtime', platform.python_implementation(), platform.python_version())
    e = []; a = chain.from_iterable(Outer(e)); b = a
    print('construct', e, 'same_object', a is b)
    for label, obj in [('first', a), ('alias-second', b), ('exhaust', a), ('after-exhaust', b)]:
        try: print(label, 'value', next(obj), 'events', e)
        except Exception as error: print(label, type(error).__name__, str(error), 'events', e)
    a = chain.from_iterable([[1,2],[3,4]]); b = a
    print('builtin-alias', a is b, next(a), next(b), list(a))
    for label,data in [('generator',[(x for x in [1,2])]), ('deep',[[[1,2]]]), ('tuple',((1,2),(3,4))), ('scalar',42)]:
        try: print(label, list(chain.from_iterable(data)))
        except Exception as error: print(label,type(error).__name__)

if __name__ == '__main__': main()
