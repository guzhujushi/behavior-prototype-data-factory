"""M6 试生产监督分析：只读证据采集 + 纯函数指标分析。

用法（只读，绝不写文件）::

    .venv-df/bin/python -m data_factory.supervisor_analysis --store <store 根目录>

硬约束：
- 真实运行只认 ``mode='school-live'`` 的 teacher-batch raw 记录；
  ``offline-fixture`` 记录只作 fixture 副本，绝不计入真实。
- ``training_eligible`` 恒为 False；正式导出保持关闭；模拟不冒充真实。
- main 用 sqlite3 ``mode=ro`` URI 连接构造只读 shim，绝不实例化
  ``common.storage.Store``（其构造有 mkdir/建表写操作）。
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3

from data_factory.common.schema import canonical
from data_factory.supervisor_events import load_events

# 轨迹来源词表；事件 source='deterministic' 归一为 deterministic_tool。
SOURCE_VOCABULARY = (
    "teacher",
    "supervisor_diagnosis",
    "supervisor_takeover",
    "deterministic_tool",
    "human",
)
UNKNOWN_SOURCE = "unknown"
# 机械类失败（退避/限流可治理），FAILURE_CATEGORIES 的子集。
MECHANICAL_CATEGORIES = ("RATE_LIMIT", "NETWORK", "BUDGET_EXHAUSTED", "ENVIRONMENT")
# raw 记录只保留这些公开字段，不透传未知字段。
PUBLIC_RECORD_FIELDS = (
    "kind",
    "job",
    "batch_id",
    "mode",
    "status",
    "signature",
    "checkpoint_ref",
    "business_verified",
    "training_eligible",
)
RECOVERY_STAGE_MARKERS = ("recover", "resumed", "success")
HANDBACK_STAGE_MARKERS = ("handback", "return")
TEACHER_SUCCESS_STAGE_MARKERS = ("success", "completed")
DEFAULT_MECHANICAL_THRESHOLD = 0.3

FRAMEWORK = {
    "by_source": "按轨迹来源（teacher/supervisor_diagnosis/supervisor_takeover/"
                 "deterministic_tool/human）统计 attempts/failures/失败类别计数；"
                 "失败 = failure_category 非空的事件；evidence_refs 引事件 attempt_id，"
                 "attempt_id 缺失时退回该事件的 evidence_refs。未知 source 单列 "
                 "'unknown' 计数（不计入五个正式来源）。",
    "escalations": "source=supervisor_diagnosis 事件数 + source=supervisor_takeover 事件数。",
    "takeovers": "source=supervisor_takeover 事件数。",
    "handbacks": "stage 字符串含 'handback' 或 'return' 的事件数。",
    "diagnosis_recovery_rate": "存在 supervisor_diagnosis 事件的 task 中，按 timestamp 排序"
                               "后判定其后：同 task 出现 stage 含 'recover'/'resumed'/'success' "
                               "事件的 task 占比（有 timestamp 事件按字符串值升序在前、无 "
                               "timestamp 事件保持原相对顺序在后，不参与时序判定）；"
                               "无 diagnosis 事件时为 None。",
    "mechanical_share": "failure_category 属 RATE_LIMIT/NETWORK/BUDGET_EXHAUSTED/ENVIRONMENT "
                        "的失败占全部失败（failure_category 非空）的比例；无失败时为 None。",
    "teacher_independent_completions": "存在 source=teacher 且 stage 含 'success'/'completed' "
                                       "事件、且同 task 无 supervisor_takeover 事件的 task 数；"
                                       "接管修复不计入教师独立完成。",
    "actual_cost": "各事件 budget dict 中数值 cost 之和（布尔值不算数值）；无任何数值 cost "
                   "时为 None，不编造。",
    "evidence_refs": "全部事件的 attempt_id 列表（attempt_id 为空则跳过）。",
    "training_eligible": "恒为 False：本模块只读分析，不改变正式数据准入，正式导出保持关闭。",
}


def _public_copy(record):
    return {field: record[field] for field in PUBLIC_RECORD_FIELDS if field in record}


def _normalize_source(source):
    if source == "deterministic":
        return "deterministic_tool"
    if source in SOURCE_VOCABULARY:
        return source
    return UNKNOWN_SOURCE


def _new_bucket():
    return {"attempts": 0, "failures": 0, "failure_categories": {}, "evidence_refs": []}


def _order_by_timestamp(events):
    """稳定时序排序（与 load_events 口径一致）：有 timestamp 的事件按字符串值升序在前，
    无 timestamp 的事件保持原相对顺序在后。"""
    with_timestamp = sorted(
        (event for event in events if event.get("timestamp") is not None),
        key=lambda event: str(event["timestamp"]),
    )
    without_timestamp = [
        event for event in events if event.get("timestamp") is None
    ]
    return with_timestamp + without_timestamp


def _read_budget_ledger(store, gaps):
    """store 有 connect 时只读查 ledger 表 count/sum(cost)；异常/无表记 None 并入 gaps。"""
    connect = getattr(store, "connect", None)
    if not callable(connect):
        gaps.append("store 未暴露 connect()，budget ledger（ledger 表）未统计")
        return None
    try:
        conn = connect()
    except Exception:
        gaps.append("budget ledger 不可用（connect 异常），成本未统计")
        return None
    try:
        row = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(cost), 0) FROM ledger"
        ).fetchone()
    except Exception:
        gaps.append("budget ledger 不可用（ledger 表缺失或查询异常），成本未统计")
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return {"count": int(row[0]), "total_cost": row[1]}


def collect_trial_evidence(store, *, batch_id=None):
    """只读采集试生产证据：raw 批次记录 + 监督事件 + budget ledger。

    真实批次只认 mode='school-live'；offline-fixture 单列，绝不计入真实。
    事件只保留 batch_id 落在真实批次集合（real_batches 记录的 job / batch_id
    字段收集，精确相等，不做子串/前缀匹配）内的事件；调用方显式传入的
    batch_id 不在真实批次集合内时 events=[]（fail-closed），在内则只取
    该批次；真实批次集合为空时 events=[]。
    """
    raw = store.records("raw") or []
    real_batches = [
        _public_copy(record)
        for record in raw
        if isinstance(record, dict) and record.get("mode") == "school-live"
    ]
    fixture_batches = [
        _public_copy(record)
        for record in raw
        if isinstance(record, dict) and record.get("mode") == "offline-fixture"
    ]
    real_ids = set()
    for record in real_batches:
        for field in ("job", "batch_id"):
            value = record.get(field)
            if isinstance(value, str) and value:
                real_ids.add(value)
    all_events = load_events(store, batch_id=batch_id) or []
    if batch_id is not None:
        if batch_id not in real_ids:
            events = []
        else:
            events = [
                event for event in all_events if event.get("batch_id") == batch_id
            ]
    elif not real_ids:
        events = []
    else:
        events = [event for event in all_events if event.get("batch_id") in real_ids]
    gaps = []
    if not real_batches:
        gaps.append("无 mode=school-live 的 teacher-batch 记录")
        gaps.append("真实试生产尚未运行，指标不可计算")
    if not events:
        gaps.append("无监督事件（load_events 返回空），监督过程指标不可计算")
    budget_ledger = _read_budget_ledger(store, gaps)
    return {
        "has_real_run": bool(real_batches),
        "real_batches": real_batches,
        "fixture_batches": fixture_batches,
        "events": events,
        "budget_ledger": budget_ledger,
        "gaps": gaps,
    }


def analyze_trial(evidence):
    """纯函数：不修改入参，不调模型，不发网络。

    has_real_run 为 False 时返回 INSUFFICIENT_REAL_DATA（metrics=None，
    不用模拟数据填指标）；有真实数据时返回 ANALYZED 与 metrics。
    events 先按 timestamp 稳定排序（有 timestamp 者按字符串值升序在前、
    无 timestamp 者保持原相对顺序在后）再扫描判定。
    """
    gaps = list(evidence.get("gaps") or [])
    if not evidence.get("has_real_run"):
        return {
            "verdict": "INSUFFICIENT_REAL_DATA",
            "framework": dict(FRAMEWORK),
            "gaps": gaps,
            "metrics": None,
            "training_eligible": False,
        }

    events = [event for event in (evidence.get("events") or []) if isinstance(event, dict)]
    events = _order_by_timestamp(events)
    by_source = {name: _new_bucket() for name in SOURCE_VOCABULARY}
    unknown_bucket = None
    total_failures = 0
    mechanical_failures = 0
    diagnosis_events = 0
    takeovers = 0
    handbacks = 0
    diagnosis_tasks = set()
    recovered_tasks = set()
    takeover_tasks = set()
    teacher_completed_tasks = set()
    cost_sum = 0.0
    cost_seen = False
    evidence_refs = []

    for event in events:
        source = _normalize_source(event.get("source"))
        bucket = by_source.get(source)
        if bucket is None:
            if unknown_bucket is None:
                unknown_bucket = _new_bucket()
            bucket = unknown_bucket
        stage = str(event.get("stage") or "")
        failure_category = event.get("failure_category")
        task_id = event.get("task_id")
        attempt_id = event.get("attempt_id")
        if attempt_id is not None:
            evidence_refs.append(attempt_id)
            bucket["evidence_refs"].append(attempt_id)
        elif isinstance(event.get("evidence_refs"), (list, tuple)):
            bucket["evidence_refs"].extend(str(ref) for ref in event["evidence_refs"])
        bucket["attempts"] += 1
        if failure_category:
            total_failures += 1
            bucket["failures"] += 1
            categories = bucket["failure_categories"]
            categories[failure_category] = categories.get(failure_category, 0) + 1
            if failure_category in MECHANICAL_CATEGORIES:
                mechanical_failures += 1
        if source == "supervisor_diagnosis":
            diagnosis_events += 1
            if task_id is not None:
                diagnosis_tasks.add(task_id)
        elif source == "supervisor_takeover":
            takeovers += 1
            if task_id is not None:
                takeover_tasks.add(task_id)
        if any(marker in stage for marker in HANDBACK_STAGE_MARKERS):
            handbacks += 1
        if (
            source == "teacher"
            and task_id is not None
            and any(marker in stage for marker in TEACHER_SUCCESS_STAGE_MARKERS)
        ):
            teacher_completed_tasks.add(task_id)
        budget = event.get("budget")
        if isinstance(budget, dict):
            cost = budget.get("cost")
            if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                cost_sum += cost
                cost_seen = True

    for index, event in enumerate(events):
        if _normalize_source(event.get("source")) != "supervisor_diagnosis":
            continue
        if event.get("timestamp") is None:
            continue
        task_id = event.get("task_id")
        if task_id is None:
            continue
        for later in events[index + 1:]:
            if later.get("timestamp") is None:
                continue
            if later.get("task_id") != task_id:
                continue
            stage = str(later.get("stage") or "")
            if any(marker in stage for marker in RECOVERY_STAGE_MARKERS):
                recovered_tasks.add(task_id)
                break

    if diagnosis_tasks:
        diagnosis_recovery_rate = len(recovered_tasks & diagnosis_tasks) / len(diagnosis_tasks)
    else:
        diagnosis_recovery_rate = None
    mechanical_share = (mechanical_failures / total_failures) if total_failures else None
    if unknown_bucket is not None:
        by_source[UNKNOWN_SOURCE] = unknown_bucket

    metrics = {
        "by_source": by_source,
        "escalations": diagnosis_events + takeovers,
        "takeovers": takeovers,
        "handbacks": handbacks,
        "diagnosis_recovery_rate": diagnosis_recovery_rate,
        "mechanical_share": mechanical_share,
        "teacher_independent_completions": len(teacher_completed_tasks - takeover_tasks),
        "actual_cost": cost_sum if cost_seen else None,
        "evidence_refs": evidence_refs,
    }
    return {
        "verdict": "ANALYZED",
        "framework": dict(FRAMEWORK),
        "gaps": gaps,
        "metrics": metrics,
        "training_eligible": False,
    }


def optimization_backlog(analysis, *, mechanical_threshold=DEFAULT_MECHANICAL_THRESHOLD):
    """由分析结果产优化建议清单；涉及契约/架构/验收口径/正式准入/付费的条目
    requires_user_decision=True 且标题明示。"""
    if analysis.get("verdict") != "ANALYZED":
        return [
            {
                "id": "M6-REANALYZE-AFTER-REAL-TRIAL",
                "title": "待真实试生产（mode=school-live）完成后重跑分析评估",
                "evidence_refs": [],
                "expected_effect": "产出真实监督过程指标与可执行的优化条目",
                "risk": "无：仅登记待评估动作，只读",
                "requires_user_decision": False,
            }
        ]
    metrics = analysis.get("metrics") or {}
    refs = list(metrics.get("evidence_refs") or [])
    entries = []
    mechanical_share = metrics.get("mechanical_share")
    if mechanical_share is not None and mechanical_share >= mechanical_threshold:
        entries.append({
            "id": "M6-MECHANICAL-FAILURE-GOVERNANCE",
            "title": "治理机械类失败（限流/网络/预算/环境）：退避重试与限流策略",
            "evidence_refs": refs,
            "expected_effect": "降低机械异常占比，减少有效 attempt 浪费",
            "risk": "重试等待时间增加；参数需基于真实数据调定",
            "requires_user_decision": False,
        })
    if (metrics.get("takeovers") or 0) > 0:
        entries.append({
            "id": "M6-TEACHER-PROMPT-TOOL-IMPROVEMENT",
            "title": "基于接管样本改进教师提示与工具描述",
            "evidence_refs": refs,
            "expected_effect": "降低 supervisor_takeover 次数，提升教师独立完成数",
            "risk": "提示改动需定向测试复核",
            "requires_user_decision": False,
        })
    if (metrics.get("teacher_independent_completions") or 0) == 0 and (
        metrics.get("takeovers") or 0
    ) == 0:
        entries.append({
            "id": "M6-NO-INDEPENDENT-COMPLETION",
            "title": "排查教师独立完成为零的原因（任务难度或工具链缺项）",
            "evidence_refs": refs,
            "expected_effect": "明确瓶颈在教师能力还是任务配置",
            "risk": "可能引出试生产任务集调整",
            "requires_user_decision": False,
        })
    if metrics.get("actual_cost") is not None:
        entries.append({
            "id": "M6-COST-AND-PAID-CHANNEL-DECISION",
            "title": "【需用户决定】基于实际成本评估付费渠道与预算策略"
                    "（当前 paid_provider_enabled=false、max_paid_budget=0，未动）",
            "evidence_refs": refs,
            "expected_effect": "为是否开放付费渠道/调整预算提供依据",
            "risk": "涉及付费支出，须用户拍板，不擅自启用",
            "requires_user_decision": True,
        })
    entries.append({
        "id": "M6-FORMAL-ADMISSION-DECISION",
        "title": "【需用户决定】试生产数据正式准入标准与正式导出策略"
                "（本模块 training_eligible 恒 False，正式导出保持关闭）",
        "evidence_refs": refs,
        "expected_effect": "明确试生产数据的准入路径、口径与审批流程",
        "risk": "涉及契约与正式准入，须用户决定",
        "requires_user_decision": True,
    })
    return entries


class _ReadOnlyStoreShim:
    """只读 Store 替身：sqlite3 mode=ro 连接，records(channel) 解析 payload JSON。

    绝不实例化 Store、绝不写文件。
    """

    def __init__(self, db_path):
        self._db_path = str(db_path)

    def connect(self):
        return sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True)

    def records(self, channel):
        conn = self.connect()
        try:
            rows = conn.execute(
                "SELECT payload FROM records WHERE channel = ? ORDER BY id",
                (channel,),
            ).fetchall()
        finally:
            conn.close()
        out = []
        for (raw_payload,) in rows:
            if raw_payload is None:
                continue
            if isinstance(raw_payload, (bytes, bytearray)):
                raw_payload = raw_payload.decode("utf-8")
            try:
                out.append(json.loads(raw_payload))
            except (ValueError, TypeError):
                continue
        return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="M6 试生产监督分析（只读）")
    parser.add_argument("--store", required=True, help="试生产 store 根目录（含 index.sqlite）")
    args = parser.parse_args(argv)
    db_path = os.path.join(args.store, "index.sqlite")
    if not os.path.isdir(args.store) or not os.path.isfile(db_path):
        evidence = {
            "has_real_run": False,
            "real_batches": [],
            "fixture_batches": [],
            "events": [],
            "budget_ledger": None,
            "gaps": [
                "store 路径不存在或缺少 index.sqlite",
                "无 mode=school-live 的 teacher-batch 记录",
                "真实试生产尚未运行，指标不可计算",
                "无监督事件（load_events 返回空），监督过程指标不可计算",
            ],
        }
        result = analyze_trial(evidence)
        print(canonical(result))
        return 1
    evidence = collect_trial_evidence(_ReadOnlyStoreShim(db_path))
    result = analyze_trial(evidence)
    print(canonical(result))
    return 0 if result["verdict"] == "ANALYZED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
