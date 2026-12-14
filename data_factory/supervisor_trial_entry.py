"""Supervisor M0: trial-production entry gate and budget verification (ticket 09, M0 milestone).

Builds on trial_readiness.assess_readiness: the mechanical verdict is reused
verbatim (no second copy of the check logic), then budget verification over a
caller-supplied snapshot, the run_batch live-guard checklist (each guard
labeled config / launch-injection / user-decision) and the three pending user
decisions are layered on top.

Pure, offline: never opens configs/.env, never reads credential values, never
touches the network, never writes to a Store, never mutates its inputs.
This module never enables network, never injects an approval, never issues a
real call, and never modifies configs/. training_eligible is always False.
"""
import argparse
from pathlib import Path

from .common.schema import canonical, parse
from .trial_readiness import CALLS_PER_JOB, EFFECTIVE_TRANSPORT_RETRIES, assess_readiness

# Budget snapshot lanes: (name, used key, limit key). Keys and semantics match
# teacher_budget.ModelBudget.reserve return; limits come from the snapshot
# itself, no threshold is hardcoded here. model and http are independent
# guards and are never summed (see ModelBudget.remaining).
BUDGET_LANES = (
    ('model', 'model_reserved', 'model_limit'),
    ('http', 'http_consumed', 'http_limit'),
)

# The 7 assess_readiness items mapped to their entry-guard basis. Guard
# conditions are quoted from data_factory/teacher_batch.py run_batch.
GUARD_BASIS_AND_DETAIL = {
    'manifest-valid': (
        'config',
        '对应 run_batch manifest 校验（teacher_batch.py L85-94：顶层键精确 {version, jobs}、'
        '版本 c1-batch-v1、每行键与 ID 唯一、public(task)）；依赖 manifest 文件本身，须维持'),
    'manifest-approved': (
        'user_decision',
        '对应 run_batch live 守卫 digest(manifest) in approved_manifests（teacher_batch.py L96-97）；'
        '靠用户拍板（显式批准）+ 启动注入（approved_manifests），本模块不自批'),
    'network-enabled': (
        'user_decision',
        '对应 run_batch live 守卫 cfg.get("network_enabled") is not True 即拒绝（teacher_batch.py L100-103）；'
        '靠用户拍板（改 configs/ 是用户权限，本模块不修改）'),
    'paid-closed': (
        'config',
        '对应 run_batch live 守卫 paid_provider_enabled is False 且 max_paid_budget == 0（teacher_batch.py L100-103）；'
        '靠配置，须维持付费关闭'),
    'routing-free': (
        'config',
        '对应 run_batch live 守卫路由目标 provider paid is False（teacher_batch.py L99-103）；'
        '靠配置，须维持免费路由'),
    'batch-budget': (
        'config',
        '对应调用预算口径：common/client.py ledger 检查（calls >= max_total_calls 即抛 '
        'ClientError call budget exhausted，L152-156）与就绪包调用上界校验；靠配置，超限时由用户拍板上调'),
    'search-money': (
        'config',
        '对应 run_batch 守卫 search.get("max_money", 0) != 0 即拒绝（teacher_batch.py L107-108）；'
        '靠配置（config search 段）与启动 limits 文件，须维持 max_money=0'),
}

# Guards that only exist at launch: they cannot be verified offline and are
# always reported UNVERIFIED until the operator's injection is checked in place.
LAUNCH_GUARDS = (
    ('client-type-mode',
     '启动注入：启动时 teacher 类型须恰为 ExplorationClient 且 mode=="real"（run_batch live 守卫 '
     'type(teacher) is not ExplorationClient or teacher.mode != "real" 即拒绝，teacher_batch.py L96-97）；'
     '离线不可核，标 UNVERIFIED，启动时现场确认'),
    ('no-transcripts',
     '启动注入：live 启动不得传 fixture transcripts（run_batch live 守卫 transcripts is not None 即拒绝，'
     'teacher_batch.py L96-97）；离线不可核，标 UNVERIFIED，启动时现场确认'),
    ('same-store-client',
     '启动注入：注入客户端须为 client.store.root 与运行 Store 根相同的学校免费客户端（run_batch live 守卫 '
     'teacher.client.store.root != store.root 即拒绝，teacher_batch.py L97）；依赖用户拍板②，'
     '离线不可核，标 UNVERIFIED，启动时现场确认'),
    ('run-id-separate-store',
     '启动注入：run_id 须非空，私有 evaluator Store 根须与运行 Store 根不同（run_batch 守卫 '
     'if not run_id or store.root.resolve() == vault.root.resolve(): raise，teacher_batch.py L83-84）；'
     '离线不可核，标 UNVERIFIED，启动时现场确认'),
)

# Pre-launch preparation plan steps: data only. No executable command line is
# ever generated, and no approval is hardcoded into the plan.
LAUNCH_STEPS = (
    dict(id='config-change', title='配置变更：开启 network',
         action='用户拍板将 configs/data_factory.json 的 network_enabled 由 false 改为 true'
                '（改 configs/ 是用户权限，本计划不修改、不自动生成该变更）',
         who='用户',
         evidence='configs/data_factory.json（network_enabled 字段）'),
    dict(id='approval-injection', title='批准注入：approved_manifests',
         action='用户批准本批 manifest digest 后（见 manifest_digest 字段；本计划不自批、不把任何批准写死），'
                '操作者于启动时把该 digest 注入 approved_manifests（run_batch 参数或 CLI --approved-digest 参数）',
         who='用户拍板 + 操作者注入',
         evidence='data_factory/teacher_batch.py run_batch live 守卫（digest(manifest) not in approved_manifests 即拒绝，L96-97）'),
    dict(id='same-store-client-injection', title='同 Store 免费客户端注入',
         action='操作者构造类型恰为 ExplorationClient、mode=real 的学校免费通道客户端，'
                '其内部 client.store.root 与运行 Store 根相同，作为 teacher 参数传入；live 启动不得传 '
                'transcripts（保持 None）；教师客户端强制 max_retries=0（无传输层重试）',
         who='操作者',
         evidence='data_factory/teacher_batch.py run_batch live 守卫（type/mode/store.root 匹配，L96-97）；'
                  'data_factory/teacher_client.py ExplorationClient.__init__（max_retries 强制 0，'
                  '据 trial_readiness.py L26-28 注释与 12-13 报告只读核对）'),
    dict(id='budget-reserve', title='预算预留',
         action='启动时经 teacher_budget.ModelBudget.reserve 按 producer 调用逐次预留（含失败请求，'
                '一次调用一次预留，不自动重采样）；HTTP 侧以 common/client ledger 为最终守卫，'
                '两个上限共享 max_total_calls，独立双守卫、不双计',
         who='机械',
         evidence='data_factory/teacher_budget.py ModelBudget.reserve / '
                  'data_factory/common/client.py（ledger 表与 max_total_calls 检查，L152-156）'),
    dict(id='checkpoint-reconcile', title='checkpoint 对账',
         action='同 run_id 恢复前对账：已登记 job 不重跑；带 checkpoint_ref 的行先经 '
                'runner_v012.audit_checkpoint 审计再计入；已完成题不重做；新 run_id 不复用旧 checkpoint',
         who='机械',
         evidence='data_factory/runner_v012.py audit_checkpoint / data_factory/workspace_v012.py '
                  'Workspace.checkpoint / data_factory/teacher_batch.py run_batch（恢复复用已存在行，L121-127）'),
    dict(id='failure-isolation', title='失败隔离',
         action='每题独立 try/except：失败题记 BLOCKED（含 error_type + category），同批次内不盲目重发；'
                '异常值不入 Store（防 Oracle/密钥泄露）；不阻塞其他题',
         who='机械',
         evidence='data_factory/teacher_batch.py run_batch 每题 except 分支（L144-149）'),
    dict(id='429-pause-resume', title='429 暂停与同 run_id 恢复',
         action='遇 429/额度不足：教师客户端有效传输重试 0（ExplorationClient 强制 max_retries=0），'
                'common/client 重试预算耗尽即抛 ClientError（retry budget exhausted，L221-223）；'
                'ClientError 是 RuntimeError（L22），不在 run_batch 每题 except 子句 '
                '(KeyError/ValueError/TypeError/OSError，L144) 内，故失败题不记入该题 BLOCKED 行、'
                '异常上抛暂停本批次（批次级暂停）；额度恢复后以同一 run_id、同一 Store 续跑：'
                '已完成题（有行、带 checkpoint）经 audit_checkpoint 审计后跳过，先前 429 题（无行）'
                '与其他未开始题继续；Store 级预算账本（common/client ledger 表、ModelBudget）不重置。'
                '上游层（teacher_harness 等）是否会把该错误转成其他类型：未证实（本单未读 teacher_harness.py）',
         who='操作者 + 机械',
         evidence='data_factory/common/client.py（429 分支 L221-223、ClientError 定义 L22）/ '
                  'data_factory/teacher_batch.py run_batch 每题 except 子句（L144）'),
)


def _non_negative_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _verify_budget(budget_snapshot):
    """Verify a caller-supplied budget snapshot (M0 budget verification).

    Keys and semantics match teacher_budget.ModelBudget.reserve return.
    Missing or non-integer values are reported UNVERIFIED as-is: no numbers
    are fabricated and no Store is opened here. used >= limit means that
    lane is exhausted (EXCEEDED). The snapshot must come from the live Store
    side; this module only checks the numbers it is given.
    """
    snapshot = budget_snapshot if isinstance(budget_snapshot, dict) else {}
    lanes = {}
    for name, used_key, limit_key in BUDGET_LANES:
        used = snapshot.get(used_key)
        limit = snapshot.get(limit_key)
        if _non_negative_int(used) and _positive_int(limit):
            status = 'PASS' if used < limit else 'EXCEEDED'
        else:
            status = 'UNVERIFIED'
            used, limit = None, None
        lanes[name] = dict(used=used, limit=limit, status=status,
                           keys=[used_key, limit_key])
    statuses = [lane['status'] for lane in lanes.values()]
    if 'EXCEEDED' in statuses:
        overall = 'EXCEEDED'
    elif all(status == 'PASS' for status in statuses):
        overall = 'PASS'
    else:
        overall = 'UNVERIFIED'
    return dict(
        status=overall,
        model=lanes['model'],
        http=lanes['http'],
        source=('调用方传入的 budget_snapshot' if isinstance(budget_snapshot, dict)
                else 'budget_snapshot 缺失（None 或非 dict）：如实标 UNVERIFIED，不编造数字，不读 Store'),
        criterion='used >= limit 视为耗尽（model_reserved>=model_limit 或 http_consumed>=http_limit）；'
                  '口径同 teacher_budget.ModelBudget.reserve 返回；model 与 http 独立守卫，不求和、不双计'
                  '（见 ModelBudget.remaining 注释）')


def _entry_guards(readiness):
    """Map the 7 assess_readiness items onto entry guards, then append the
    launch-injection guards. Config-side statuses are inherited one-to-one
    from assess_readiness (no duplicated check logic); user-decision items
    show BLOCKED as PENDING_USER. Launch guards are always UNVERIFIED."""
    guards = []
    for item in readiness['items']:
        basis, basis_note = GUARD_BASIS_AND_DETAIL[item['id']]
        status = item['status']
        if basis == 'user_decision' and status == 'BLOCKED':
            status = 'PENDING_USER'
        guards.append(dict(id=item['id'], status=status, basis=basis,
                           detail=basis_note + '；现行 assess_readiness 判定 ' + item['status']
                           + '：' + item['detail']))
    for guard_id, detail in LAUNCH_GUARDS:
        guards.append(dict(id=guard_id, status='UNVERIFIED', basis='launch_injection', detail=detail))
    return guards


def _pending_user_decisions(readiness, budget, manifest_digest):
    """The three user decisions that gate a live launch; each item appears
    only while its condition is unmet. All three clear, the list is empty."""
    items = {item['id']: item for item in readiness['items']}
    pending = []
    if items['network-enabled']['status'] != 'PASS':
        pending.append(dict(
            id='network-enabled-true',
            title='开启 network_enabled=true',
            what_user_must_do='用户拍板将 configs/data_factory.json 的 network_enabled 由 false 改为 true'
                              '（改 configs/ 是用户权限，M0 不修改）',
            blocks_what='readiness network-enabled 项（BLOCKED）；run_batch live 守卫 '
                        'cfg.get("network_enabled") is not True 即拒绝（teacher_batch.py L100-103）'))
    if items['manifest-approved']['status'] != 'PASS':
        pending.append(dict(
            id='manifest-approval-and-same-store-client',
            title='批准 C1 manifest digest 并注入同 Store 免费客户端',
            what_user_must_do='用户显式批准 manifest digest ' + manifest_digest + '，并在启动时注入 '
                              'approved_manifests；同时确认注入 mode=real、client.store.root 与运行 Store 根相同'
                              '的学校免费客户端（本模块不自批、不注入）',
            blocks_what='readiness manifest-approved 项（PENDING_USER）；run_batch live 守卫 '
                        'digest(manifest) not in approved_manifests、type(teacher) is not ExplorationClient / '
                        'teacher.mode != "real"、teacher.client.store.root != store.root 即拒绝'
                        '（teacher_batch.py L96-97）'))
    if budget['status'] != 'PASS':
        upper = readiness['job_count'] * CALLS_PER_JOB * (EFFECTIVE_TRANSPORT_RETRIES + 1)
        if budget['status'] == 'EXCEEDED':
            what = ('现行 budget_snapshot 已超限（详见 budget 字段）：用户拍板上调预算上限或缩减批次，'
                    '然后提供新的 budget_snapshot 复核')
        else:
            what = ('用户确认学校免费通道可用、额度足以覆盖本批调用上界'
                    '（题数 {0} × 每题 call 上限 {1} × (有效传输重试 {2} + 1) = {3} 次；'
                    '学校免费通道具体限流阈值与额度值未证实，须用户自行核实）；'
                    '并提供当前 Store 的 budget_snapshot（键 model_reserved/model_limit/'
                    'http_consumed/http_limit，口径同 ModelBudget.reserve 返回）供复核'.format(
                        readiness['job_count'], CALLS_PER_JOB, EFFECTIVE_TRANSPORT_RETRIES, upper))
        pending.append(dict(
            id='school-free-quota',
            title='确认学校免费通道额度',
            what_user_must_do=what,
            blocks_what='M0 预算核实项：budget 未 PASS（现行 {0}）时 verdict 不能 GO；'
                        '额度不足启动将触发 429 或预算耗尽'
                        '（common/client.py ledger 与 ModelBudget 双守卫）'.format(budget['status'])))
    return pending


def assess_trial_entry(config: dict, manifest: dict, *, approved_manifests=(), budget_snapshot=None) -> dict:
    """Trial-production entry verification: mechanical readiness (reused
    verbatim from trial_readiness.assess_readiness) plus budget verification,
    the run_batch live-guard checklist and the pending user decisions.

    Pure function: no .env, no credential values, no network, no Store
    writes, no input mutation. verdict is GO only when the readiness verdict
    is GO, the budget verification is PASS, and no user decision is pending;
    a missing budget snapshot (UNVERIFIED) never yields GO (M0 is a
    verification ticket: unverified budget is not verified)."""
    readiness = assess_readiness(config, manifest, approved_manifests=approved_manifests)
    budget = _verify_budget(budget_snapshot)
    entry = dict(
        verdict='NO_GO',
        readiness=readiness,
        budget=budget,
        entry_guards=_entry_guards(readiness),
        pending_user_decisions=_pending_user_decisions(readiness, budget, readiness['manifest_digest']),
        training_eligible=False,
    )
    if (readiness['verdict'] == 'GO' and budget['status'] == 'PASS'
            and not entry['pending_user_decisions']):
        entry['verdict'] = 'GO'
    return entry


def build_launch_plan(entry: dict, *, run_id: str) -> dict:
    """Build the pre-launch preparation plan from an assess_trial_entry result.

    Steps are data only: no directly executable live command is ever
    generated, and no approval is hardcoded into the plan (approvals are
    injected by the operator at launch on user authority). verdict != GO
    yields executable=False with the unmet items listed."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError('run_id must be a non-empty string')
    entry = entry if isinstance(entry, dict) else {}
    readiness = entry.get('readiness')
    readiness = readiness if isinstance(readiness, dict) else {}
    budget = entry.get('budget')
    budget = budget if isinstance(budget, dict) else {}
    unmet = []
    for item in readiness.get('items', []):
        if isinstance(item, dict) and item.get('status') != 'PASS':
            unmet.append('readiness: ' + str(item.get('id')) + ' (' + str(item.get('status')) + ')')
    if budget.get('status') != 'PASS':
        unmet.append('budget: ' + str(budget.get('status')))
    for decision in entry.get('pending_user_decisions', []):
        if isinstance(decision, dict):
            unmet.append('user_decision: ' + str(decision.get('id')))
    return dict(
        run_id=run_id,
        verdict=entry.get('verdict'),
        executable=bool(entry.get('verdict') == 'GO'),
        unmet=unmet,
        manifest_digest=readiness.get('manifest_digest'),
        approval_source='approved_manifests 由操作者于启动时按用户批准注入；本计划不自批、不把批准写死',
        steps=[dict(step) for step in LAUNCH_STEPS],
        training_eligible=False,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description='试生产入口与预算核实（M0；纯离线：不读 .env、不读密钥值、不发网络、不写 Store；'
                    'approved 默认空，不自批）')
    parser.add_argument('--config', default='configs/data_factory.json',
                        help='数据工厂配置 JSON（仓库根相对路径或绝对路径）')
    parser.add_argument('--manifest', default='configs/c1_first_batch_manifest.json',
                        help='C1 批次 manifest JSON（仓库根相对路径或绝对路径）')
    parser.add_argument('--approved-digest', action='append', default=[],
                        help='已批准的 manifest digest，可重复指定；默认空（批准由用户在启动时显式注入）')
    args = parser.parse_args(argv)
    config = parse(Path(args.config).read_text())
    manifest = parse(Path(args.manifest).read_text())
    entry = assess_trial_entry(config, manifest, approved_manifests=tuple(args.approved_digest))
    print(canonical(entry))
    return 0 if entry['verdict'] == 'GO' else 1


if __name__ == '__main__':
    raise SystemExit(main())
