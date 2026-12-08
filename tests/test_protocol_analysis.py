"""B3.3 source-bound closed analysis, independent CPython fixtures and refusal."""
from copy import deepcopy
from unittest import TestCase, mock
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.protocol_analysis import analyze_protocol, digest, source_digest, ProtocolContext, Analyzer
from behavior_proto.profile import environment
from behavior_proto.validator import validate

REF = 'itertools.chain.from_iterable'
PREFIX = 'from itertools import chain\n'


def fixture(body):
    return PREFIX + 'def f() -> int:\n ' + body + '\n'


def domain_for(source, bundle, types):
    functions = {}
    for fid, values in types.items():
        spec = bundle['bcs']['functions'][fid]
        functions[fid] = {sid: {'type': values[spec['symbols'][sid]['name']], 'constraints': {}}
                          for sid in spec['params']}
    return {'version':1, 'functions':functions, 'source':{'kind':'fixture','reference':'B3.3 self-authored fixture'},
            'environment':environment(), 'review':{'state':'approved','reviewer':'fixture','evidence_ref':'fixture'},
            'bundle_digest':digest(bundle),'source_hash':source_digest(source),'boundary':'exact-builtin-task-domain'}


class ProtocolAnalysisTests(TestCase):
    def analyze(self, source, types=None, **options):
        bundle, _, _ = elaborate_reverse(source, semantic_kernel=True)
        domain = domain_for(source, bundle, types) if types else None
        approvals = [digest(domain)] if domain else []
        context = analyze_protocol(source, bundle, target='fn:f', primitive=REF,
            input_domain=domain, domain_approvals=approvals, **options)
        return bundle, context, domain, approvals

    def oracle(self, source, *arguments):
        # Only the explicit, bounded, self-authored strings below are executed.
        # Analysis itself never calls exec, imports input modules, or runs source.
        namespace = {}
        exec(compile(source, '<self-authored-CPython-fixture>', 'exec'), namespace)
        return namespace['f'](*arguments)

    def test_straight_alias_and_independent_objects_keep_references_and_values(self):
        source = fixture('a=chain.from_iterable([[1,2]])\n b=a\n other=chain.from_iterable([[9]])\n x=next(b)\n y=next(other)\n return next(a)')
        bundle, context, _, _ = self.analyze(source)
        result = context.result
        self.assertEqual(result['status'], 'PASS', result['reason'])
        self.assertEqual(self.oracle(source), 2)
        constructed = [v['returned_references'][0] for v in result['calls'].values() if v['kind'] == 'construct']
        self.assertEqual(len(set(constructed)), 2)
        terminal = result['terminals'][0]
        states = terminal['states']['alternatives'][0]['cursors']
        self.assertEqual(states[str(constructed[0])]['states'], ['remain:0'])
        self.assertEqual(states[str(constructed[1])]['states'], ['remain:0'])

    def test_branch_alias_state_and_same_predicate_remain_correlated(self):
        source = PREFIX + 'def f(flag: bool) -> int:\n a=chain.from_iterable([[1,2]])\n b=chain.from_iterable([[3,4]])\n if flag:\n  chosen=a\n  x=next(chosen)\n else:\n  chosen=b\n return next(chosen)\n'
        bundle, context, _, _ = self.analyze(source, {'fn:f': {'flag': {'builtin':'bool'}}})
        self.assertEqual(context.result['status'], 'PASS', context.result['reason'])
        self.assertEqual(len(context.result['terminals']), 2)
        self.assertEqual([self.oracle(source, flag) for flag in [True, False]], [2, 3])
        phases = [t['states']['alternatives'][0] for t in context.result['terminals']]
        self.assertNotEqual(phases[0]['guards'], phases[1]['guards'])
        self.assertNotEqual(phases[0]['cursors'], phases[1]['cursors'])

    def test_loop_worklist_reaches_exhaustion_and_break_preserves_active_state(self):
        complete = fixture('a=chain.from_iterable([[1,2]])\n total=0\n for x in a:\n  total=total+x\n try:\n  y=next(a)\n except StopIteration:\n  return total\n return 100')
        early = fixture('a=chain.from_iterable([[1,2]])\n for x in a:\n  break\n return next(a)')
        for source, expected in [(complete, 3), (early, 2)]:
            bundle, context, _, _ = self.analyze(source)
            self.assertEqual(context.result['status'], 'PASS', context.result['reason'])
            self.assertEqual(self.oracle(source), expected)
            self.assertTrue(context.result['loops'])
        a = self.analyze(complete)[1].result['terminals'][0]['states']['alternatives'][0]['cursors']
        b = self.analyze(early)[1].result['terminals'][0]['states']['alternatives'][0]['cursors']
        self.assertEqual(next(iter(a.values()))['states'], ['exhausted'])
        self.assertEqual(next(iter(b.values()))['states'], ['remain:0'])

    def test_symbolic_loop_uses_fixed_point_and_retains_conditional_break_exits(self):
        source = PREFIX + 'def f(data: list[list[int]]) -> int:\n a=chain.from_iterable(data)\n result=0\n for x in a:\n  if x > 0:\n   break\n  result=result+1\n return result\n'
        bundle, context, _, _ = self.analyze(source, {'fn:f':{'data':{'list':{'list':{'builtin':'int'}}}}})
        result = context.result
        self.assertEqual(result['status'], 'PASS', result['reason'])
        self.assertGreater(len(result['terminals']), 1)
        states = {tuple(v['states']) for t in result['terminals'] for w in t['states']['alternatives'] for v in w['cursors'].values()}
        self.assertIn(('exhausted',), states)
        self.assertIn(('active',), states)
        self.assertEqual([self.oracle(source, value) for value in [[], [[-1,-2]], [[-1,3,4]]]], [0,2,1])

    def test_function_parameter_advancement_and_internal_return_preserve_same_object(self):
        source = PREFIX + 'def make(data):\n return chain.from_iterable(data)\ndef advance(it):\n x=next(it)\n return it\ndef f() -> int:\n a=make([[5,6]])\n b=advance(a)\n return next(b)\n'
        bundle, context, _, _ = self.analyze(source)
        result = context.result
        self.assertEqual(result['status'], 'PASS', result['reason'])
        self.assertEqual(self.oracle(source), 6)
        function_calls = [c for c in result['calls'].values() if c['kind'] == 'function']
        self.assertEqual(len(function_calls), 2)
        refs = [c['returned_references'][0] for c in function_calls]
        self.assertEqual(refs[0], refs[1])
        self.assertTrue(all('fn:f' in o['detail'] for t in result['terminals'] for ws in t['obligations'] for o in ws))

    def test_builtin_exception_after_advance_preserves_state_across_call_and_handler(self):
        source = PREFIX + 'def consume(it):\n x=next(it)\n raise ValueError("bounded fixture")\ndef f() -> int:\n a=chain.from_iterable([[5,6]])\n try:\n  unused=consume(a)\n except ValueError:\n  return next(a)\n return 0\n'
        bundle, context, _, _ = self.analyze(source)
        self.assertEqual(context.result['status'], 'PASS', context.result['reason'])
        self.assertEqual(self.oracle(source), 6)
        calls = [c for c in context.result['calls'].values() if c['kind'] == 'function']
        self.assertEqual(calls[0]['exceptions'], ['ValueError'])
        self.assertFalse(calls[0]['normal_possible'])

    def test_exhaustion_exception_handler_and_reraise_keep_terminal_state(self):
        source = fixture('a=chain.from_iterable([])\n try:\n  x=next(a)\n except StopIteration:\n  try:\n   raise\n  except StopIteration:\n   return 7\n return 0')
        bundle, context, _, _ = self.analyze(source)
        self.assertEqual(context.result['status'], 'PASS', context.result['reason'])
        self.assertEqual(self.oracle(source), 7)
        calls = [c for c in context.result['calls'].values() if c['kind'] == 'advance']
        self.assertFalse(calls[0]['normal_possible'])

    def test_unknown_escape_closure_recursion_finally_and_interference_refuse(self):
        bodies = [
            'a=chain.from_iterable([[1]])\n return a',
            'a=chain.from_iterable([[1]])\n def callback():\n  return next(a)\n return callback()',
            'a=chain.from_iterable([[1]])\n x=unknown(a)\n return next(a)',
            'a=chain.from_iterable([[1]])\n try:\n  return next(a)\n finally:\n  pass',
            'def recurse(x):\n  return recurse(x)\n a=chain.from_iterable([[1]])\n return recurse(a)',
            'a=chain.from_iterable([[1]])\n data=[1]\n data[0]=2\n return next(a)',
            'a=chain.from_iterable([[1]])\n while True:\n  pass\n return next(a)',
        ]
        for body in bodies:
            source = fixture(body)
            if body.endswith('return a'):
                source = source.replace('def f() -> int:', 'def f():')
            result = self.analyze(source)[1].result
            self.assertEqual(result['status'], 'UNKNOWN', body)
            self.assertFalse(result['formal'])

    def test_forged_source_bundle_domain_and_context_cannot_grant_protocol_evidence(self):
        source = fixture('a=chain.from_iterable([[1]])\n return next(a)')
        bundle, context, _, _ = self.analyze(source)
        wrong = deepcopy(bundle)
        wrong['bir']['fn:f'][-1]['value'] = {'const': 999}
        self.assertFalse(context.check(wrong, source))
        self.assertFalse(context.check(bundle, source+'\n'))
        forged = ProtocolContext(source, digest(bundle), None, 'fn:f', REF, environment(), '{"status":"PASS"}')
        self.assertFalse(forged.check(bundle, source))
        self.assertEqual(analyze_protocol(source, wrong, target='fn:f', primitive=REF).result['status'], 'UNKNOWN')
        source = PREFIX + 'def f(data: list[list[int]]) -> int:\n a=chain.from_iterable(data)\n return next(a)\n'
        bundle, context, domain, approvals = self.analyze(source, {'fn:f':{'data':{'list':{'list':{'builtin':'int'}}}}})
        self.assertTrue(context.check(bundle, source, domain, approvals))
        self.assertFalse(context.check(bundle, source, domain, []))
        self.assertEqual(analyze_protocol(source, bundle, target='fn:f', primitive=REF).result['status'], 'UNKNOWN')

    def test_rebinding_shadowed_uninitialized_local_and_definition_side_effects_refuse(self):
        sources = [
            'def helper(x):\n return 1\n'+PREFIX+'def f() -> int:\n a=chain.from_iterable([[1]])\n value=helper(a)\n helper=1\n return value\n',
            PREFIX+'def f() -> int:\n a=chain.from_iterable([[1]])\n next=0\n return next(a)\n',
            PREFIX+'def ignored(x=unknown()):\n return x\ndef f() -> int:\n a=chain.from_iterable([[1]])\n return next(a)\n',
            PREFIX+'def ignored(x: unknown()):\n return x\ndef f() -> int:\n a=chain.from_iterable([[1]])\n return next(a)\n',
        ]
        for source in sources:
            self.assertEqual(self.analyze(source)[1].result['status'], 'UNKNOWN', source)

    def test_budget_exhaustion_is_unknown_and_does_not_select_a_favorable_path(self):
        source = fixture('a=chain.from_iterable([[1,2]])\n total=0\n for x in a:\n  total=total+x\n return total')
        for options in [{'max_steps':1}, {'max_loop_states':1}]:
            result = self.analyze(source, **options)[1].result
            self.assertEqual(result['status'], 'UNKNOWN')
            self.assertIn('budget', result['reason'])

    def test_validator_consumes_explicit_source_bound_context_without_hiding_existing_unknowns(self):
        source = fixture('a=chain.from_iterable([[1]])\n return next(a)')
        bundle, context, _, _ = self.analyze(source)
        report = validate(bundle, semantic_kernel=True, source_context=source, protocol_context=context)
        self.assertEqual([c['status'] for c in report['checks'] if c['rule_id']=='P4.CONTEXT'], ['PASS'])
        self.assertEqual(report['effective_view']['fn:f']['protocol_analysis']['status'], 'PASS')
        self.assertNotEqual(report['gates']['final_acceptance'], 'PASS')
        self.assertEqual(validate(bundle, semantic_kernel=True, source_context=source, protocol_context={})['gates']['final_acceptance'], 'UNKNOWN')
        plain = validate(bundle, semantic_kernel=True, source_context=source)
        self.assertNotIn('protocol_analysis', plain['effective_view']['fn:f'])

    def test_negative_controls_detect_lost_return_reference_and_break_as_exhaustion(self):
        source = PREFIX + 'def same(it):\n return it\ndef f() -> int:\n a=chain.from_iterable([[1,2]])\n b=same(a)\n return next(b)\n'
        bundle, context, _, _ = self.analyze(source)
        self.assertEqual(context.result['status'], 'PASS')
        real_invoke = Analyzer.invoke
        def lose_return(analyzer, function, arguments, caller, repeated, stack):
            results = real_invoke(analyzer, function, arguments, caller, repeated, stack)
            if function.name == 'same':
                for result in results:
                    if result.value is not None:
                        result.value = type(result.value)(result.value.type, result.value.origin)
            return results
        with mock.patch.object(Analyzer, 'invoke', lose_return):
            mutated = analyze_protocol(source, bundle, target='fn:f', primitive=REF)
            self.assertNotEqual(mutated.result['status'], 'PASS')
        source = fixture('a=chain.from_iterable([[1,2]])\n for x in a:\n  break\n return next(a)')
        bundle, context, _, _ = self.analyze(source)
        actual_next = [c for c in context.result['calls'].values() if c['kind']=='advance'][-1]
        self.assertTrue(actual_next['normal_possible'])
        real_loop = Analyzer.for_loop
        def wrong_break(analyzer, node, path, fid, site, stack):
            results = real_loop(analyzer, node, path, fid, site, stack)
            for result in results:
                for world in result.path.profile.ledger.worlds:
                    for ref, cell in world.cells.items():
                        if ref in result.path.profile.values:
                            cell.states = frozenset({'exhausted'})
            return results
        with mock.patch.object(Analyzer, 'for_loop', wrong_break):
            mutated = analyze_protocol(source, bundle, target='fn:f', primitive=REF)
            changed = [c for c in mutated.result['calls'].values() if c['kind']=='advance'][-1]
            self.assertFalse(changed['normal_possible'])

    def test_source_budget_retains_partial_obligations_without_claiming_complete_inventory(self):
        source = fixture('a=chain.from_iterable([[1,2]])\n x=next(a)\n return next(a)')
        bundle, context, _, _ = self.analyze(source, max_steps=12)
        result = context.result
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertFalse(result['obligation_inventory_complete'])
        self.assertTrue(result['terminals'][0]['obligations'][0])

    def test_loop_exit_evidence_names_break_and_exhaustion_separately(self):
        source = fixture('a=chain.from_iterable([[1,2]])\n for x in a:\n  break\n return next(a)')
        result = self.analyze(source)[1].result
        exits = next(iter(result['loops'].values()))['exit_states']
        self.assertEqual([entry['kind'] for entry in exits], ['break'])
        self.assertNotIn('exhausted', next(iter(exits[0]['states']['alternatives'][0]['cursors'].values()))['states'])
