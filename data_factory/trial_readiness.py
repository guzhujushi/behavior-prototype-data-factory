"""Readiness assessment for the C1 trial-production launch (ticket 09).

Pure, offline checks over an operator-supplied config and C1 manifest.
This module never opens configs/.env, never reads credential values, never
touches the network, and never writes to a Store. The live trust root is
teacher_batch.run_batch; this module only predicts which guards will pass,
so it mirrors the same field checks and the same manifest digest.
"""
import argparse
from pathlib import Path

from .common.schema import ROOT, canonical, digest, parse
from .teacher_tools import public

MANIFEST_VERSION = 'c1-batch-v1'
MANIFEST_TOP_KEYS = ('version', 'jobs')
EXPECTED_JOB_COUNT = 10
CALLS_PER_JOB = 1
# teacher_client.py::ExplorationClient.__init__ 将 config['max_retries'] 强制置 0，
# 教师客户端不发生传输层重试；预算上界只按有效传输重试 0 计。
EFFECTIVE_TRANSPORT_RETRIES = 0
ROW_KEYS = ('id', 'task', 'base_revision', 'evaluator_ref')
RESULT_KEYS = ('verdict', 'items', 'manifest_digest', 'job_count', 'training_eligible')


def _item(item_id, status, detail):
    return dict(id=item_id, status=status, detail=detail)


def _config_path_value(config, *keys):
    node = config
    for key in keys:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _check_manifest_valid(manifest):
    if not isinstance(manifest, dict):
        return _item('manifest-valid', 'BLOCKED', 'manifest 须为 JSON 对象（dict）')
    if set(manifest) != set(MANIFEST_TOP_KEYS):
        return _item('manifest-valid', 'BLOCKED',
                     f"manifest 顶层键须精确为 {{'version', 'jobs'}}（run_batch 校验 "
                     f"set(manifest) != {{'version', 'jobs'}} 即拒绝），实际 {sorted(str(key) for key in manifest)}")
    if manifest['version'] != MANIFEST_VERSION:
        return _item('manifest-valid', 'BLOCKED',
                     f"manifest 版本须为 {MANIFEST_VERSION}（run_batch 校验 "
                     f"manifest['version'] != 'c1-batch-v1' 即拒绝）")
    jobs = manifest['jobs']
    if not isinstance(jobs, list) or not jobs:
        return _item('manifest-valid', 'BLOCKED', 'manifest.jobs 须为非空列表')
    ids = [row.get('id') if isinstance(row, dict) else None for row in jobs]
    problems = []
    if len({value for value in ids}) != len(ids):
        problems.append('task ID 重复')
    for row in jobs:
        if (not isinstance(row, dict) or set(row) != set(ROW_KEYS)
                or not all(isinstance(row.get(key), str) and row.get(key)
                           for key in ('id', 'base_revision', 'evaluator_ref'))):
            problems.append('存在不符合 {id, task, base_revision, evaluator_ref} 结构的条目')
            break
        if not isinstance(row['task'], dict):
            problems.append('存在 task 非对象（dict）的条目')
            break
        try:
            public(row['task'])
        except (ValueError, TypeError):
            problems.append('存在未通过 public(task) 校验的条目（run_batch 同口径，拒绝 oracle/密钥类字段）')
            break
    if len(jobs) != EXPECTED_JOB_COUNT:
        problems.append(f'题目数 {len(jobs)} 与计划 {EXPECTED_JOB_COUNT} 不符')
    if problems:
        return _item('manifest-valid', 'BLOCKED', '；'.join(problems))
    return _item('manifest-valid', 'PASS',
                 f"版本 {MANIFEST_VERSION}，{len(jobs)} 题 ID 唯一，顶层键与每行结构精确匹配、"
                 f"task 均为对象且通过 public(task)（run_batch 同口径校验）")


def _check_manifest_approved(manifest_digest, approved_manifests):
    if manifest_digest in tuple(approved_manifests):
        return _item('manifest-approved', 'PASS', 'manifest digest 在启动时注入的 approved_manifests 中')
    return _item('manifest-approved', 'PENDING_USER',
                 'manifest digest 未批准：须由用户在启动时显式批准并注入 approved_manifests；'
                 '同时须注入 mode=real 的 ExplorationClient 且与运行 Store 同根。本包不自批')


def _check_network(config):
    if config.get('network_enabled') is True:
        return _item('network-enabled', 'PASS', 'network_enabled=true，live 守卫可过')
    return _item('network-enabled', 'BLOCKED',
                 'network_enabled=false：run_batch live 守卫要求 network_enabled is True；'
                 '改 configs/ 须用户拍板，本包不修改')


def _check_paid_closed(config):
    if config.get('paid_provider_enabled') is False and config.get('max_paid_budget') == 0:
        return _item('paid-closed', 'PASS', 'paid_provider_enabled=false 且 max_paid_budget=0，付费通道关闭')
    return _item('paid-closed', 'BLOCKED',
                 f"paid_provider_enabled={config.get('paid_provider_enabled')!r}、"
                 f"max_paid_budget={config.get('max_paid_budget')!r}：须保持 false/0（付费关闭）")


def _check_routing_free(config):
    target = _config_path_value(config, 'routing', 'high_level_decomposition')
    providers = config.get('providers')
    providers = providers if isinstance(providers, dict) else {}
    paid_names = sorted(name for name, spec in providers.items()
                        if isinstance(spec, dict) and spec.get('paid') is True)
    if not isinstance(target, str) or not target:
        return _item('routing-free', 'BLOCKED', 'routing.high_level_decomposition 未配置')
    provider = providers.get(target)
    if not isinstance(provider, dict):
        return _item('routing-free', 'BLOCKED', f'路由目标 provider “{target}” 不存在于 providers')
    if provider.get('paid') is not False:
        return _item('routing-free', 'BLOCKED',
                     f"路由目标 “{target}” paid 非 false：付费 provider 不得被路由（付费 provider：{paid_names or '无'}）")
    note = f'；付费 provider {paid_names} 未被路由' if paid_names else ''
    return _item('routing-free', 'PASS',
                 f"routing.high_level_decomposition → “{target}” 存在且 paid=false{note}")


def _non_negative_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _check_batch_budget(config, job_count):
    calls = config.get('max_total_calls')
    retries = config.get('max_retries')
    timeout = config.get('timeout_seconds')
    if not (_positive_int(calls) and _non_negative_int(retries) and _positive_int(timeout)):
        return _item('batch-budget', 'BLOCKED',
                     f"max_total_calls={calls!r} 须正整数、max_retries={retries!r} 须非负整数、"
                     f"timeout_seconds={timeout!r} 须正整数")
    upper = job_count * CALLS_PER_JOB * (EFFECTIVE_TRANSPORT_RETRIES + 1)
    formula = (f"调用上界 = 题数 {job_count} × 每题 call 上限 {CALLS_PER_JOB} "
               f"× (有效传输重试 {EFFECTIVE_TRANSPORT_RETRIES} + 1) = {upper}，"
               f"对照 max_total_calls={calls}")
    if upper > calls:
        return _item('batch-budget', 'BLOCKED',
                     formula + f"：上界 {upper} 超过 max_total_calls={calls}，须用户拍板上调后重检")
    return _item('batch-budget', 'PASS',
                 f"{formula}，余量 {calls - upper}：不超限，与“每题一次+失败隔离”计划相容（失败题记 BLOCKED、不盲目重发）；"
                 f"config 的 max_retries={retries} 被 ExplorationClient.__init__ 强制覆盖为 0，不计入上界")


def _check_search_money(config):
    search = config.get('search')
    money = search.get('max_money', 0) if isinstance(search, dict) else 0
    if money != 0:
        return _item('search-money', 'BLOCKED',
                     f"search.max_money={money!r} != 0：批次通道禁止支出"
                     "（run_batch 守卫 search.get('max_money', 0) != 0 即拒绝）")
    return _item('search-money', 'PASS',
                 "search.max_money 口径：批次通道禁止支出；config 未配置 search 块时按守卫默认 0 计，"
                 "启动时 --limits 文件的 search 段也须保持 max_money=0")


def assess_readiness(config, manifest, *, approved_manifests=()):
    """Assess C1 trial-production readiness from a config and manifest only.

    The result is a pure function of its inputs: no .env, no credential
    values, no network, no Store writes. verdict is GO only when every
    item is PASS; anything BLOCKED or PENDING_USER yields NO_GO.
    """
    config = config if isinstance(config, dict) else {}
    manifest_digest = digest(manifest)
    jobs = manifest.get('jobs') if isinstance(manifest, dict) else None
    job_count = len(jobs) if isinstance(jobs, list) else 0
    items = [
        _check_manifest_valid(manifest),
        _check_manifest_approved(manifest_digest, approved_manifests),
        _check_network(config),
        _check_paid_closed(config),
        _check_routing_free(config),
        _check_batch_budget(config, job_count),
        _check_search_money(config),
    ]
    verdict = 'GO' if all(item['status'] == 'PASS' for item in items) else 'NO_GO'
    return dict(verdict=verdict, items=items, manifest_digest=manifest_digest,
                job_count=job_count, training_eligible=False)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='C1 试生产就绪检查（纯离线：不读 .env、不读密钥值、不发网络、不写 Store）')
    parser.add_argument('--config', default='configs/data_factory.json',
                        help='数据工厂配置 JSON（仓库根相对路径或绝对路径）')
    parser.add_argument('--manifest', default='configs/c1_first_batch_manifest.json',
                        help='C1 批次 manifest JSON（仓库根相对路径或绝对路径）')
    parser.add_argument('--approved-digest', action='append', default=[],
                        help='已批准的 manifest digest，可重复指定；默认空（批准由用户在启动时显式注入）')
    args = parser.parse_args(argv)
    config = parse(Path(args.config).read_text())
    manifest = parse(Path(args.manifest).read_text())
    result = assess_readiness(config, manifest, approved_manifests=tuple(args.approved_digest))
    print(canonical(result))
    return 0 if result['verdict'] == 'GO' else 1


if __name__ == '__main__':
    raise SystemExit(main())
