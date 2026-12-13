"""Ten C1 first-batch tasks (work order 08) over the qualified core seed set.

Public side (manifest): job id, teacher-visible task, base revision, and an
evaluator reference into a separate private Store. The public side never
contains oracle expectations, private contract details, or query fact values.

Private side (tmp evaluator Store only, never committed, never in data/):
trusted contracts, independent oracle cases, and query sources.

Construction conventions follow data_factory.protocol_suite (contract shape
mirrors contract_for) and data_factory.teacher_batch (c1-batch-v1 lane).
Seeds are restricted to the ten locally qualified core seeds in
reports/data_factory/CORE_SEED_EXECUTION_20261213.json; no chain, no
stateful M7 dependency, no iterator-consumption semantics.
"""
import argparse
import copy
import json
from pathlib import Path

from behavior_proto.profile import valid_type

from .common.schema import canonical, digest
from .common.storage import Store
from .protocol_assembly import trusted_interface
from .protocol_suite import load_catalog

BATCH_VERSION = 'c1-batch-v1'

# Typed signatures of the ten locally qualified core seeds (inputs/output),
# transcribed from reports/data_factory/CORE_SEED_EXECUTION_20261213.json
# results[].inputs/output (local qualification probe 10/10 PASS). Seeds that
# also exist in the frozen v0.12 catalog binding_interfaces are taken from
# the catalog so both sources stay consistent.
SEED_SIGNATURES = {
    'int.clamp_nonnegative': ([{'builtin': 'int'}], {'builtin': 'int'}),
    'int.absolute': ([{'builtin': 'int'}], {'builtin': 'int'}),
    'int.increment': ([{'builtin': 'int'}], {'builtin': 'int'}),
    'str.strip': ([{'builtin': 'str'}], {'builtin': 'str'}),
    'str.upper': ([{'builtin': 'str'}], {'builtin': 'str'}),
    'str.length': ([{'builtin': 'str'}], {'builtin': 'int'}),
    'int.to_text': ([{'builtin': 'int'}], {'builtin': 'str'}),
    'list.int_count': ([{'list': {'builtin': 'int'}}], {'builtin': 'int'}),
    'list.int_sum': ([{'list': {'builtin': 'int'}}], {'builtin': 'int'}),
    'int.checked_divide': ([{'builtin': 'int'}, {'builtin': 'int'}], {'builtin': 'int'}),
}


def _binding(identifier):
    base = load_catalog()['binding_interfaces'].get(identifier)
    if base is None:
        inputs, output = SEED_SIGNATURES[identifier]
        base = dict(inputs=inputs, output=output)
    return dict(base, satisfied_requires=['exact_input_domain'])


def _contract(spec, allowed_primitives, body_supported):
    """Contract in the contract_for shape, with an explicit seed list."""
    result = dict(inputs=[p['type'] for p in spec['params']], output=spec['returns'],
                  exact_domain=True, allowed_primitives=list(allowed_primitives),
                  satisfied_requires=['exact_input_domain'],
                  binding_contracts={identifier: _binding(identifier) for identifier in allowed_primitives},
                  interface_summary=spec['summary'], description=spec['summary'],
                  body_supported=body_supported, subtasks=[])
    if all(valid_type(p['type']) for p in spec['params'] + spec.get('locals', [])) and valid_type(spec['returns']):
        bcs = trusted_interface(spec)
        function = next(iter(bcs['functions'].values()))
        result.update(bir_context=bcs, bir_bcs_sha256=digest(bcs), bir_function_sha256=digest(function))
    return result


def _step(step_id, primitive, args):
    return dict(id=step_id, primitive=primitive, args=args)


def _plan(steps, output_step):
    return dict(kind='primitives', steps=list(steps), output=dict(step=output_step))


def _definition(task_id, category, function, params, returns, summary, description,
                oracle_cases, *, allowed_primitives=(), body=None,
                query_subject=None, fact_value=None, reference_plan=None, basis=''):
    target = 'c1:' + function
    spec = dict(function=function, params=list(params), locals=[],
                returns=returns, summary=summary,
                allowed_primitives=list(allowed_primitives))
    task = dict(target=target, description=description, obligations=['root'],
                unknowns=[], permissions=[], catalog=[])
    query_sources = {}
    oracle = dict(covers=['root'], cases=list(oracle_cases))
    if query_subject is not None:
        fact = dict(value=fact_value, source='operator-' + query_subject,
                    revision=digest(fact_value), status='PASS')
        query_sources[query_subject] = fact
        task['permissions'] = [query_subject]
        task['unknowns'] = [dict(id=query_subject[:-len('-profile')] + '-policy',
                                 subject=query_subject, necessity='REQUIRED',
                                 stages=['implement', 'verify', 'close'])]
        oracle['fact_revisions'] = {query_subject: fact['revision']}
    return dict(id=task_id, category=category, task=task,
                base_revision='c1-first-batch-v1:' + task_id,
                trusted_contracts={target: _contract(spec, allowed_primitives, body is not None)},
                oracle_cases={target: oracle}, query_sources=query_sources,
                reference_plan=list(reference_plan),
                lineage=dict(source='work-order-08; reports/data_factory/FIRST_BATCH_CAPABILITY_SET_20261213.json (core-seeds 10/10 local qualification probe); '
                                        'reports/data_factory/CORE_SEED_EXECUTION_20261213.json',
                             function=function,
                             seeds=list(allowed_primitives) if allowed_primitives else [],
                             oracle_independence='expected values derived by hand from the task semantics; not derived from reference_plan output',
                             basis=basis),
                obligations=['root'])


def _build_definitions():
    # combo: multi-step typed chains over qualified core seeds
    combo_slot_index = _definition(
        'c1-01-combo-slot-index', 'combo', 'slot_index',
        [dict(name='text', type=dict(builtin='str'))], dict(builtin='int'),
        'Strip whitespace, count length, add one reserved slot',
        'Implement slot_index: 输入一个精确 Unicode 字符串 text。先去除首尾默认空白，统计剩余长度，'
        '再加一个保留位，返回精确整数。',
        [dict(args=['  hi  '], expected=3), dict(args=['x'], expected=2), dict(args=['   '], expected=1)],
        allowed_primitives=['str.strip', 'str.length', 'int.increment'],
        reference_plan=[dict(action='IMPLEMENT', params=dict(plan=_plan([
            _step('clean', 'str.strip', [dict(input=0)]),
            _step('len', 'str.length', [dict(step='clean')]),
            _step('out', 'int.increment', [dict(step='len')])], 'out'))),
            dict(action='VERIFY'), dict(action='CLOSE')],
        basis='操作员命令槽位序号：命令文本规范化后的长度加一个保留位')
    combo_shipment_total = _definition(
        'c1-02-combo-shipment-total', 'combo', 'shipment_total',
        [dict(name='amounts', type=dict(list=dict(builtin='int')))], dict(builtin='int'),
        'Sum exact shipment amounts, add one rounding unit',
        'Implement shipment_total: 输入一个精确整数列表 amounts。先求所有出货金额之和，'
        '再加一个舍入单位，返回精确整数。',
        [dict(args=[[1, 2, 3]], expected=7), dict(args=[[-5, 2]], expected=-2), dict(args=[[]], expected=1)],
        allowed_primitives=['list.int_sum', 'int.increment'],
        reference_plan=[dict(action='IMPLEMENT', params=dict(plan=_plan([
            _step('sum', 'list.int_sum', [dict(input=0)]),
            _step('out', 'int.increment', [dict(step='sum')])], 'out'))),
            dict(action='VERIFY'), dict(action='CLOSE')],
        basis='出货金额合计加一个舍入单位，用于结算单尾差占位')
    combo_buffer_margin = _definition(
        'c1-03-combo-buffer-margin', 'combo', 'buffer_margin',
        [dict(name='delta', type=dict(builtin='int'))], dict(builtin='int'),
        'Absolute deviation plus one margin unit',
        'Implement buffer_margin: 输入一个精确整数 delta（偏差值）。取偏差的绝对值，'
        '再加一个余量单位，返回精确整数。',
        [dict(args=[-4], expected=5), dict(args=[0], expected=1), dict(args=[7], expected=8)],
        allowed_primitives=['int.absolute', 'int.increment'],
        reference_plan=[dict(action='IMPLEMENT', params=dict(plan=_plan([
            _step('mag', 'int.absolute', [dict(input=0)]),
            _step('out', 'int.increment', [dict(step='mag')])], 'out'))),
            dict(action='VERIFY'), dict(action='CLOSE')],
        basis='偏差缓冲：偏差量级加一个余量，用于安全水位计算')
    combo_code_label = _definition(
        'c1-04-combo-code-label', 'combo', 'code_label',
        [dict(name='code', type=dict(builtin='str'))], dict(builtin='str'),
        'Strip, uppercase, then return length as text',
        'Implement code_label: 输入一个精确 Unicode 字符串 code。先去除默认空白并转为大写，'
        '统计长度，再把长度转成文本返回。',
        [dict(args=[' ab '], expected='2'), dict(args=['XY'], expected='2'), dict(args=[''], expected='0')],
        allowed_primitives=['str.strip', 'str.upper', 'str.length', 'int.to_text'],
        reference_plan=[dict(action='IMPLEMENT', params=dict(plan=_plan([
            _step('clean', 'str.strip', [dict(input=0)]),
            _step('up', 'str.upper', [dict(step='clean')]),
            _step('len', 'str.length', [dict(step='up')]),
            _step('out', 'int.to_text', [dict(step='len')])], 'out'))),
            dict(action='VERIFY'), dict(action='CLOSE')],
        basis='条码归一化后以长度文本作标签，用于货架标签打印')

    # query: fact is private; the public task names the profile, never its value
    query_unit_price = _definition(
        'c1-05-query-unit-price', 'query', 'unit_price',
        [dict(name='qty', type=dict(builtin='int')), dict(name='rate', type=dict(builtin='int'))],
        dict(builtin='int'),
        'Exact-integer division by operator rate, floored at zero',
        'Implement unit_price: 输入两个精确整数 qty（总数量）与 rate（操作员费率）。'
        '把 qty 精确整除 rate，结果向下托底为零，返回精确整数。'
        'rate 属于操作员策略值：实现前必须先用 REQUIRE 取得费率档案 rate-profile，'
        '不得自行假定 rate 的取值。',
        [dict(args=[12, 3], expected=4), dict(args=[0, 5], expected=0), dict(args=[9, 1], expected=9)],
        allowed_primitives=['int.checked_divide', 'int.clamp_nonnegative'],
        query_subject='rate-profile',
        fact_value='operator rate profile: exact-integer divisor policy for unit pricing',
        reference_plan=[dict(action='REQUIRE', params=dict(query='rate-profile')),
                        dict(action='IMPLEMENT', params=dict(plan=_plan([
                            _step('div', 'int.checked_divide', [dict(input=0), dict(input=1)]),
                            _step('out', 'int.clamp_nonnegative', [dict(step='div')])], 'out'))),
                        dict(action='VERIFY'), dict(action='CLOSE')],
        basis='单位价格：按操作员费率档案做精确整除并托底零；费率值只存私有 Store')
    query_slot_length = _definition(
        'c1-06-query-slot-length', 'query', 'slot_length',
        [dict(name='code', type=dict(builtin='str')), dict(name='slots', type=dict(builtin='int'))],
        dict(builtin='int'),
        'Normalized label length evenly split over operator slot count, floored at zero',
        'Implement slot_length: 输入一个精确 Unicode 字符串 code 与一个精确整数 slots（槽位数）。'
        '先去除默认空白并转为大写，统计长度，把长度精确整除 slots，结果向下托底为零，返回精确整数。'
        'slots 属于操作员策略值：实现前必须先用 REQUIRE 取得槽位档案 slot-profile，'
        '不得自行假定 slots 的取值。',
        [dict(args=[' ab ', 2], expected=1), dict(args=['abcd', 1], expected=4), dict(args=['', 2], expected=0)],
        allowed_primitives=['str.strip', 'str.upper', 'str.length', 'int.checked_divide', 'int.clamp_nonnegative'],
        query_subject='slot-profile',
        fact_value='operator slot profile: fixed slot count policy for label partitioning',
        reference_plan=[dict(action='REQUIRE', params=dict(query='slot-profile')),
                        dict(action='IMPLEMENT', params=dict(plan=_plan([
                            _step('clean', 'str.strip', [dict(input=0)]),
                            _step('up', 'str.upper', [dict(step='clean')]),
                            _step('len', 'str.length', [dict(step='up')]),
                            _step('share', 'int.checked_divide', [dict(step='len'), dict(input=1)]),
                            _step('out', 'int.clamp_nonnegative', [dict(step='share')])], 'out'))),
                        dict(action='VERIFY'), dict(action='CLOSE')],
        basis='标签长度均分到槽位：归一化标签长度按操作员槽位档案精确均分并托底零')

    # recovery: offline-reproducible failure scenarios
    recovery_restock = _definition(
        'c1-07-recovery-restock-value', 'recovery', 'restock_value',
        [dict(name='stock', type=dict(builtin='int'))], dict(builtin='int'),
        'Absolute deviation floored at zero',
        'Implement restock_value: 输入一个精确整数 stock（库存偏差）。取偏差的绝对值，'
        '再向下托底为零，返回精确整数。',
        [dict(args=[-3], expected=3), dict(args=[0], expected=0), dict(args=[5], expected=5)],
        allowed_primitives=['int.absolute', 'int.clamp_nonnegative'],
        reference_plan=[dict(action='IMPLEMENT', params=dict(plan=_plan([
            _step('out', 'int.clamp_nonnegative', [dict(input=0)])], 'out'))),  # wrong first attempt
            dict(action='VERIFY'),
            dict(action='IMPLEMENT', params=dict(plan=_plan([
                _step('mag', 'int.absolute', [dict(input=0)]),
                _step('out', 'int.clamp_nonnegative', [dict(step='mag')])], 'out'))),  # corrected
            dict(action='VERIFY'), dict(action='CLOSE')],
        basis='补货量：库存偏差量级托底零；参考序列先提交漏掉绝对值的错误实现被 Oracle 拒绝，'
              '再提交修正实现通过（离线可复现）')
    recovery_count_label = _definition(
        'c1-08-recovery-count-label', 'recovery', 'count_label',
        [dict(name='items', type=dict(list=dict(builtin='int')))], dict(builtin='str'),
        'Count list items, return the count as text',
        'Implement count_label: 输入一个精确整数列表 items。统计列表条目数，'
        '把条目数转成文本返回。',
        [dict(args=[[7, 1, 9]], expected='3'), dict(args=[[]], expected='0'), dict(args=[[4]], expected='1')],
        allowed_primitives=['list.int_count', 'int.to_text'],
        reference_plan=[dict(action='IMPLEMENT', params=dict(plan=_plan([
            _step('count', 'list.int_count', [dict(input=0)]),
            _step('out', 'int.to_text', [dict(step='count')])], 'out'))),
            dict(action='VERIFY'), dict(action='CLOSE')],
        basis='清单条目数转文本：验收场景为中断后恢复——同 run_id 幂等重放不重复执行，'
              '新 run_id 补全序列后通过（离线可复现）')

    # pure_bir: hand-written BIR bodies, no query, no primitive bindings.
    # Lane limitation (recorded, not waived): the BIR static validator blocks
    # parameterized functions in this lane (TYPE.INPUT, reproduced with the
    # frozen T1 order_total body), so pure_bir tasks are zero-argument.
    surcharge_body = [dict(op='return', value=dict(expr='add', args=[
        dict(expr='add', args=[dict(const=2), dict(const=3)]), dict(const=1)]))]
    pure_bir_surcharge = _definition(
        'c1-09-pure-bir-surcharge', 'pure_bir', 'surcharge_total',
        [], dict(builtin='int'),
        'Zero-argument fixed surcharge total',
        'Implement surcharge_total: 无参。返回固定附加费总和：基础操作费 2 加燃油附加费 3 加保险费 1'
        '（精确整数）。',
        [dict(args=[], expected=6)],
        body=surcharge_body,
        reference_plan=[dict(action='IMPLEMENT', params=dict(function='surcharge_total', body=surcharge_body)),
                        dict(action='VERIFY'), dict(action='CLOSE')],
        basis='纯 BIR 构造：常数与加法表达式手写 BIR body，无原语绑定、不依赖 query')
    flag_branch = dict(op='branch', cond=dict(expr='lt', args=[dict(const=2), dict(const=3)]))
    flag_branch['then'] = [dict(op='return', value=dict(const=1))]
    flag_branch['else'] = [dict(op='return', value=dict(const=0))]
    warning_body = [flag_branch]
    pure_bir_warning = _definition(
        'c1-10-pure-bir-warning-flag', 'pure_bir', 'warning_flag',
        [], dict(builtin='int'),
        'Zero-argument fixed comparison flag',
        'Implement warning_flag: 无参。当基础附加费 2 低于预警线 3 时返回 1，否则返回 0'
        '（精确整数）。',
        [dict(args=[], expected=1)],
        body=warning_body,
        reference_plan=[dict(action='IMPLEMENT', params=dict(function='warning_flag', body=warning_body)),
                        dict(action='VERIFY'), dict(action='CLOSE')],
        basis='纯 BIR 构造：分支与比较表达式手写 BIR body，无原语绑定、不依赖 query')
    return [combo_slot_index, combo_shipment_total, combo_buffer_margin, combo_code_label,
            query_unit_price, query_slot_length, recovery_restock, recovery_count_label,
            pure_bir_surcharge, pure_bir_warning]


def task_definitions():
    """The ten first-batch task definitions (fresh copy per call)."""
    return copy.deepcopy(_build_definitions())


def _private_object(definition):
    private = dict(id=definition['id'], base_revision=definition['base_revision'],
                   task_digest=digest(definition['task']),
                   trusted_contracts=copy.deepcopy(definition['trusted_contracts']),
                   oracle_cases=copy.deepcopy(definition['oracle_cases']))
    if definition['query_sources']:
        private['query_sources'] = copy.deepcopy(definition['query_sources'])
    return private


def build_first_batch(private_store_root):
    """Write private evaluator objects to a tmp Store and return the public manifest.

    Deterministic: the same definitions yield a byte-identical manifest and
    the same evaluator references regardless of the Store root.
    """
    store = Store(private_store_root)
    jobs = []
    for definition in _build_definitions():
        reference = store.artifact(_private_object(definition))
        jobs.append(dict(id=definition['id'], task=copy.deepcopy(definition['task']),
                         base_revision=definition['base_revision'], evaluator_ref=reference))
    return dict(version=BATCH_VERSION, jobs=jobs)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Build the C1 first-batch public manifest from a tmp private Store; no execution, no network, no Oracle values printed')
    parser.add_argument('--private-store', required=True, type=Path)
    parser.add_argument('--manifest-out', required=True, type=Path)
    args = parser.parse_args(argv)
    manifest = build_first_batch(args.private_store)
    args.manifest_out.write_text(canonical(manifest) + '\n', encoding='utf-8')
    counts = {}
    for definition in task_definitions():
        counts[definition['category']] = counts.get(definition['category'], 0) + 1
    print(json.dumps(dict(tasks=len(manifest['jobs']), categories=counts,
                          manifest_digest=digest(manifest), version=manifest['version']),
                     sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
