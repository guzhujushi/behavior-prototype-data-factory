"""M5 — lightweight operator Web UI for the supervisor pipeline.

The front-end is an observation / review / control surface only. It is
NOT a production dependency:

- Six server-rendered pages (Jinja2 templates, autoescape on for all
  dynamic text): factory overview, AI diagnosis & handling history,
  human decision inbox, primitive review sign-off, batch & budget
  monitor, workspace action timeline.
- Every page renders from a plain data dict supplied by the injected
  ``data_fn(page)``. The data is meant to come from the existing M1–M4
  surfaces (``supervisor_events.load_events`` / ``detect_anomalies``,
  M2 diagnosis records, M3 receipts, M4 ``review_packet``) plus a
  budget snapshot. Missing values are shown as 无数据/未核实 — nothing
  is ever invented, and simulated records carry a visible
  ``simulated`` badge.
- The sign-off page is the human review entry point: one explicit
  checkbox per candidate (never pre-checked, no select-all shortcut),
  a reviewer identity field, and the POST handler only calls the
  injected ``signoff_fn(candidate_id, reviewer)``. When no signoff_fn
  is injected the POST returns a 501 pending-wiring page. This module
  never imports any candidate-promotion entry point, never constructs
  reviewer objects, never reads env files or credentials, and never
  issues network or teacher calls.
- ``serve`` binds loopback only (127.0.0.1 / ::1 / localhost); any
  other host raises ValueError unless the caller explicitly passes
  ``allow_remote=True``. ``::1`` is bound through an AF_INET6 server.
- ``main`` supports ``--port`` (default 8765) and an optional
  read-only ``--store`` that feeds the existing ``events`` channel
  into the overview and timeline pages; without a Store the pages
  render empty data with a note.

Page data contract (all keys optional; absence renders 无数据):

- overview: ``summary`` {label: value}, ``anomalies`` [M1 anomaly],
  ``recent_events`` [M1 event], ``note`` str
- diagnosis: ``diagnoses`` [M2 diagnose() result], ``note``
- inbox: ``decisions`` [M3 ``execute_action`` receipt: action_kind,
  decision, source, result, reasons (list of digest summary dicts),
  reason (digest summary dict), annotations, training_eligible; the
  legacy decision shape (decision_id/topic/context/options/status/
  created_at) is normalized into the same columns — decision_id/id is
  shown as a prefix of the kind column, created_at in its own column
  and left blank when the key is absent —], ``note``
- review: ``packet`` (M4 review_packet() output), ``note``
- budget: ``budgets`` [{name, used, limit, unit, status, simulated or
  source}], or a single dict, ``gates`` {label: value}, ``note``
- timeline: ``steps`` [{ts, step, model, status, detail, simulated or
  source}], ``note``
"""
import argparse
import json
import sqlite3
import socket
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import jinja2

from .supervisor_events import detect_anomalies, load_events

__all__ = (
    'render_overview',
    'render_diagnosis_history',
    'render_decision_inbox',
    'render_primitive_review',
    'render_batch_budget',
    'render_workspace_timeline',
    'make_handler',
    'serve',
    'main',
)

_MISSING = '未核实'
_EMPTY = '无数据'
_NONE_LABEL = '无'

_MAX_POST_BODY = 65536
_LOOPBACK_HOSTS = frozenset({'127.0.0.1', '::1', 'localhost'})
_DEFAULT_PORT = 8765
_DEFAULT_RECENT_LIMIT = 50

_TITLES = {
    'overview': '工厂总览',
    'diagnosis': 'AI 诊断与处理历史',
    'inbox': '人工决策 Inbox',
    'review': 'Primitive 审核签批',
    'budget': '批次与预算',
    'timeline': 'Workspace 时间线',
    'signoff': '签批回执',
}

_BASE_TEMPLATE = """<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} · 数据工厂 Supervisor</title>
<style>
 body { font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f6f7f9; color: #1a1d23; }
 header { background: #101418; color: #fff; padding: 10px 16px; }
 header h1 { font-size: 16px; margin: 0 0 6px; }
 nav a { color: #cfd8e3; margin-right: 12px; text-decoration: none; font-size: 13px; }
 nav a.active { color: #fff; font-weight: 600; }
 main { padding: 16px; max-width: 1080px; margin: 0 auto; }
 h2 { font-size: 15px; margin: 18px 0 6px; }
 table { border-collapse: collapse; width: 100%; background: #fff; font-size: 13px; }
 th, td { border: 1px solid #d9dee5; padding: 6px 8px; text-align: left; vertical-align: top; word-break: break-word; }
 th { background: #eef1f5; }
 .badge { display: inline-block; background: #b45309; color: #fff; border-radius: 3px; padding: 0 6px; font-size: 11px; margin-left: 4px; }
 .badge.dim { background: #4b5563; }
 .empty { color: #6b7280; }
 .note { background: #fff8e1; border: 1px solid #e6d9a8; padding: 6px 10px; border-radius: 4px; font-size: 13px; }
 .err { color: #b91c1c; }
 button { font-size: 13px; padding: 3px 10px; cursor: pointer; }
 footer { color: #6b7280; font-size: 12px; padding: 8px 16px 24px; }
</style>
</head>
<body>
<header>
  <h1>数据工厂 Supervisor · 轻量操作员界面
    <span class="badge dim">仅观察 / 审核 / 控制 · 非生产依赖</span>{% if simulated %}<span class="badge">simulated 模拟数据</span>{% endif %}
    <button type="button" onclick="dfRefresh()" style="float:right">刷新本页</button>
  </h1>
  <nav>
    <a href="/" class="{{ 'active' if page == 'overview' else '' }}">工厂总览</a>
    <a href="/diagnosis" class="{{ 'active' if page == 'diagnosis' else '' }}">AI 诊断与处理历史</a>
    <a href="/inbox" class="{{ 'active' if page == 'inbox' else '' }}">人工决策 Inbox</a>
    <a href="/review" class="{{ 'active' if page == 'review' else '' }}">Primitive 审核签批</a>
    <a href="/budget" class="{{ 'active' if page == 'budget' else '' }}">批次与预算</a>
    <a href="/timeline" class="{{ 'active' if page == 'timeline' else '' }}">Workspace 时间线</a>
  </nav>
</header>
<main id="page">
{{ content | safe }}
</main>
<footer>默认仅绑定 localhost；授权判定归后端 / policy engine，前端不承担认证授权；候选晋升与正式训练导出保持关闭（training_eligible 恒 False）。</footer>
<script>
function dfRefresh() {
  fetch(window.location.pathname, { headers: { 'X-Partial': '1' } })
    .then(function (r) { return r.text(); })
    .then(function (t) {
      var d = document.createElement('div');
      d.innerHTML = t;
      var p = d.querySelector('#page');
      if (p) { document.getElementById('page').outerHTML = p.outerHTML; }
    })
    .catch(function () {});
}
</script>
</body>
</html>
"""

_OVERVIEW_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>汇总</h2>
{% if summary %}
<table>{% for k, v in summary %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table>
{% else %}<p class="empty">{{ '无数据' }}</p>{% endif %}
<h2>异常（M1 确定性检测）</h2>
{% if anomalies %}
<table>
<tr><th>类型</th><th>范围</th><th>数量</th><th>处置</th><th>说明</th></tr>
{% for r in anomalies %}<tr><td>{{ r.kind }}</td><td>{{ r.scope }}</td><td>{{ r.count }}</td><td>{{ r.disposition }}</td><td>{{ r.detail }}</td></tr>{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
<h2>最近事件（events channel）</h2>
{% if events %}
<table>
<tr><th>时间</th><th>批次</th><th>任务</th><th>阶段</th><th>失败类别</th><th>来源</th><th>详情</th></tr>
{% for r in events %}<tr><td>{{ r.ts }}</td><td>{{ r.batch }}</td><td>{{ r.task }}</td><td>{{ r.stage }}</td><td>{{ r.category }}</td><td>{{ r.source }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td><td>{{ r.detail }}</td></tr>{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
"""

_DIAGNOSIS_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>诊断记录（M2）</h2>
{% if rows %}
<table>
<tr><th>状态</th><th>根因类别</th><th>模型</th><th>诊断</th><th>恢复建议</th><th>接管建议</th><th>成本（调用 / 令牌）</th><th>原因</th></tr>
{% for r in rows %}
<tr>
<td>{{ r.status }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td>
<td>{{ r.category }}</td>
<td>{{ r.model }}</td>
<td>{{ r.diagnosis }}</td>
<td>{{ r.suggestions }}</td>
<td>{{ r.takeover }}</td>
<td>{{ r.cost }}</td>
<td>{{ r.reason }}</td>
</tr>
{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
"""

_INBOX_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>人工决策 Inbox（M3 execute_action 回执 / 决策汇总）</h2>
{% if rows %}
<table>
<tr><th>动作/主题</th><th>决策/状态</th><th>来源</th><th>结果/上下文</th><th>原因/选项</th><th>reason 摘要</th><th>标注</th><th>training_eligible</th><th>时间</th></tr>
{% for r in rows %}
<tr><td>{{ r.kind }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td><td>{{ r.decision }}</td><td>{{ r.source }}</td><td>{{ r.detail }}</td><td>{{ r.reasons }}</td><td>{{ r.reason }}</td><td>{{ r.annotations }}</td><td>{{ r.training_eligible }}</td><td>{{ r.created }}</td></tr>
{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
"""

_REVIEW_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>Gate-1 审核包（M4 review_packet）</h2>
{% if packet_rows %}
<table>{% for k, v in packet_rows %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table>
{% else %}<p class="empty">无数据</p>{% endif %}
<form method="post" action="/review/signoff">
<p><label>审阅人标识（reviewer）：<input type="text" name="reviewer"></label></p>
{% if rows %}
<table>
<tr><th>候选</th><th>建议</th><th>适用范围</th><th>证据引用</th><th>确定性检查</th><th>需人工签批</th><th>逐项确认</th></tr>
{% for r in rows %}
<tr>
<td>{{ r.candidate_id }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td>
<td>{{ r.recommendation }}</td>
<td>{{ r.scope }}</td>
<td>{{ r.evidence }}</td>
<td>{{ r.checks }}</td>
<td>{{ r.requires_human_signoff }}</td>
<td><input type="checkbox" name="confirm_{{ r.candidate_id }}" value="confirm"></td>
</tr>
{% endfor %}
</table>
<p class="note">签批为人工审阅入口：每候选独立勾选、逐项确认，无全选捷径；提交仅调用注入的 signoff_fn，未注入时返回 501 待接线，不产生任何真实晋升。真实晋升仅由后端正式流程执行。</p>
<button type="submit">提交逐项签批</button>
{% else %}
<p class="empty">无数据：无待签批候选</p>
{% endif %}
</form>
"""

_BUDGET_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>批次预算（ModelBudget / HTTP ledger 快照）</h2>
{% if rows %}
<table>
<tr><th>名称</th><th>已用</th><th>上限</th><th>单位</th><th>状态</th></tr>
{% for r in rows %}<tr><td>{{ r.name }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td><td>{{ r.used }}</td><td>{{ r.limit }}</td><td>{{ r.unit }}</td><td>{{ r.status }}</td></tr>{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
<h2>准入开关（只读呈现，数值来自注入数据）</h2>
{% if gates %}
<table>{% for k, v in gates %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table>
{% else %}<p class="empty">无数据</p>{% endif %}
"""

_TIMELINE_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>Workspace 推理动作时间线（events channel）</h2>
{% if rows %}
<table>
<tr><th>时间</th><th>步骤</th><th>模型</th><th>状态</th><th>详情</th></tr>
{% for r in rows %}<tr><td>{{ r.ts }}</td><td>{{ r.step }}</td><td>{{ r.model }}</td><td>{{ r.status }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td><td>{{ r.detail }}</td></tr>{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
"""

_SIGNOFF_TEMPLATE = """{% if note %}<p class="note">{{ note }}</p>{% endif %}
<h2>签批回执</h2>
{% if pending %}<p class="err">signoff_fn 未注入（501 待接线）：本请求未产生任何签批或晋升副作用。</p>{% endif %}
{% if rows %}
<table>
<tr><th>候选</th><th>回执（signoff_fn 原样回显）</th></tr>
{% for r in rows %}<tr><td>{{ r.candidate_id }}{% if r.simulated %}<span class="badge">simulated</span>{% endif %}</td><td>{{ r.receipt }}</td></tr>{% endfor %}
</table>
{% else %}<p class="empty">无数据</p>{% endif %}
"""

_ERROR_TEMPLATE = """<h2>{{ title }}</h2>
<p class="err">{{ message }}</p>
"""


def _fmt(value, missing=_MISSING):
    """Render any value as an honest display string (later HTML-escaped)."""
    if value is None:
        return missing
    if isinstance(value, bool):
        return '是' if value else '否'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value if value.strip() else missing
    if isinstance(value, (list, tuple)):
        parts = [part for part in (_fmt(item, '') for item in value) if part]
        return '、'.join(parts) if parts else missing
    if isinstance(value, dict):
        if not value:
            return missing
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _is_simulated(item):
    """Uniform per-record simulated judgement used by all six preps:
    an explicit ``simulated`` flag or ``source == 'simulated'``."""
    return bool(item.get('simulated')) or item.get('source') == 'simulated'


def _prep_overview(data):
    data = data if isinstance(data, dict) else {}
    summary_in = data.get('summary')
    summary = ([(str(key), _fmt(val)) for key, val in summary_in.items()]
               if isinstance(summary_in, dict) else [])
    anomalies = []
    for item in data.get('anomalies') or []:
        if not isinstance(item, dict):
            continue
        anomalies.append({
            'kind': _fmt(item.get('kind')),
            'scope': _fmt(item.get('scope')),
            'count': _fmt(item.get('count')),
            'disposition': _fmt(item.get('disposition')),
            'detail': _fmt(item.get('detail')),
        })
    events = []
    for item in data.get('recent_events') or []:
        if not isinstance(item, dict):
            continue
        events.append({
            'ts': _fmt(item.get('timestamp')),
            'batch': _fmt(item.get('batch_id')),
            'task': _fmt(item.get('task_id')),
            'stage': _fmt(item.get('stage')),
            'category': _fmt(item.get('failure_category')),
            'source': _fmt(item.get('source')),
            'simulated': _is_simulated(item),
            'detail': _fmt(item.get('detail')),
        })
    note = data.get('note')
    return {
        'note': note if isinstance(note, str) else '',
        'summary': summary,
        'anomalies': anomalies,
        'events': events,
    }


def _prep_diagnosis(data):
    data = data if isinstance(data, dict) else {}
    rows = []
    for item in data.get('diagnoses') or []:
        if not isinstance(item, dict):
            continue
        cost = item.get('cost') if isinstance(item.get('cost'), dict) else {}
        rows.append({
            'status': _fmt(item.get('status')),
            'simulated': _is_simulated(item),
            'category': _fmt(item.get('root_cause_category')),
            'model': _fmt(item.get('model_identity')),
            'diagnosis': _fmt(item.get('diagnosis')),
            'suggestions': _fmt(item.get('recovery_suggestions')),
            'takeover': _fmt(item.get('takeover_recommended')),
            'cost': f"{_fmt(cost.get('calls'))} / {_fmt(cost.get('tokens'))}",
            'reason': _fmt(item.get('reason')),
        })
    note = data.get('note')
    return {'note': note if isinstance(note, str) else '', 'rows': rows}


def _inbox_field(item, *keys):
    """Return ``(present, value)`` for the first of ``keys`` in ``item``."""
    for key in keys:
        if key in item:
            return True, item[key]
    return False, None


def _fmt_plain_item(value):
    """Format one list item; None/empty yield '' so joins can drop it."""
    if value is None:
        return ''
    if isinstance(value, bool):
        return '是' if value else '否'
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return _fmt(value) if value else ''
    return _fmt(value)


def _is_digest_summary(value):
    return (isinstance(value, dict) and bool(value)
            and ('digest' in value or 'length' in value or 'label' in value))


def _fmt_digest_summary(value):
    """Render a digest summary dict as 「label 摘要（长度 N，digest 前 12 位…）」.

    The digest is one-way: the original free text is never reconstructed.
    """
    label = value.get('label')
    label_text = label if isinstance(label, str) and label.strip() else '字段'
    length = value.get('length')
    length_text = ''
    if isinstance(length, (int, float)) and not isinstance(length, bool):
        length_text = f'长度 {length}，'
    digest = value.get('digest')
    if isinstance(digest, str) and digest:
        digest_text = f'{digest[:12]}…'
    else:
        digest_text = 'digest 缺失'
    return f'{label_text} 摘要（{length_text}{digest_text}）'


def _fmt_reason_item(value):
    if _is_digest_summary(value):
        return _fmt_digest_summary(value)
    return _fmt_plain_item(value)


def _fmt_inbox_scalar(present, value):
    """Present-but-None/empty renders 无; a missing key renders 未核实."""
    if not present:
        return _MISSING
    if value is None:
        return _NONE_LABEL
    if isinstance(value, str):
        return value if value.strip() else _NONE_LABEL
    return _fmt(value)


def _fmt_inbox_cell(present, value, item_fmt=_fmt_plain_item):
    """Render one normalized inbox cell with the missing-value rule."""
    if not present:
        return _MISSING
    if value is None:
        return _NONE_LABEL
    if isinstance(value, (list, tuple)):
        parts = [item_fmt(part) for part in value]
        parts = [part for part in parts if part]
        return '、'.join(parts) if parts else _NONE_LABEL
    if isinstance(value, str):
        return value if value.strip() else _NONE_LABEL
    if isinstance(value, dict):
        return item_fmt(value) if value else _NONE_LABEL
    return _fmt(value)


def _prep_inbox(data):
    data = data if isinstance(data, dict) else {}
    rows = []
    for item in data.get('decisions') or []:
        if not isinstance(item, dict):
            continue
        kind_present, kind_value = _inbox_field(item, 'action_kind', 'topic', 'title')
        id_present, id_value = _inbox_field(item, 'decision_id', 'id')
        id_text = _fmt_plain_item(id_value) if id_present else ''
        kind_base = _fmt_inbox_scalar(kind_present, kind_value)
        if id_text and kind_base not in (_MISSING, _NONE_LABEL):
            kind = f'{id_text} · {kind_base}'
        else:
            kind = id_text or kind_base
        decision_present, decision_value = _inbox_field(item, 'decision', 'status')
        source_present, source_value = _inbox_field(item, 'source')
        detail_present, detail_value = _inbox_field(item, 'result', 'context')
        reasons_present, reasons_value = _inbox_field(item, 'reasons', 'options')
        reason_present, reason_value = _inbox_field(item, 'reason')
        annotations_present, annotations_value = _inbox_field(item, 'annotations')
        training_present, training_value = _inbox_field(item, 'training_eligible')
        created_present, created_value = _inbox_field(item, 'created_at')
        rows.append({
            'kind': kind,
            'decision': _fmt_inbox_scalar(decision_present, decision_value),
            'source': _fmt_inbox_scalar(source_present, source_value),
            'detail': _fmt_inbox_cell(detail_present, detail_value),
            'reasons': _fmt_inbox_cell(reasons_present, reasons_value,
                                       item_fmt=_fmt_reason_item),
            'reason': _fmt_inbox_cell(reason_present, reason_value,
                                      item_fmt=_fmt_reason_item),
            'annotations': _fmt_inbox_cell(annotations_present, annotations_value),
            'training_eligible': _fmt_inbox_scalar(training_present, training_value),
            'created': (_fmt_inbox_scalar(created_present, created_value)
                        if created_present else ''),
            'simulated': _is_simulated(item),
        })
    note = data.get('note')
    return {'note': note if isinstance(note, str) else '', 'rows': rows}


def _prep_review(data):
    data = data if isinstance(data, dict) else {}
    packet = data.get('packet') if isinstance(data.get('packet'), dict) else {}
    packet_rows = []
    if packet:
        packet_rows.append(('候选总数', _fmt(packet.get('total'))))
        by_rec = packet.get('by_recommendation')
        if isinstance(by_rec, dict):
            for key, val in by_rec.items():
                packet_rows.append((str(key), _fmt(val)))
        packet_rows.append(('自动晋升', _fmt(packet.get('auto_promoted'))))
        packet_rows.append(('需人工签批', _fmt(packet.get('requires_human_signoff'))))
    rows = []
    for item in packet.get('results') or []:
        if not isinstance(item, dict):
            continue
        det = item.get('deterministic') if isinstance(item.get('deterministic'), dict) else {}
        checks = det.get('checks')
        if isinstance(checks, list) and checks:
            parts = []
            for check in checks:
                if isinstance(check, dict):
                    parts.append(f"{_fmt(check.get('id'))}={_fmt(check.get('status'))}")
            checks_text = '、'.join(parts) or _MISSING
        else:
            checks_text = _fmt(checks)
        rows.append({
            'candidate_id': _fmt(item.get('candidate_id')),
            'recommendation': _fmt(item.get('recommendation')),
            'scope': _fmt(item.get('scope')),
            'evidence': _fmt(item.get('evidence_refs')),
            'checks': checks_text,
            'requires_human_signoff': _fmt(item.get('requires_human_signoff')),
            'simulated': _is_simulated(item),
        })
    note = data.get('note')
    return {
        'note': note if isinstance(note, str) else '',
        'packet_rows': packet_rows,
        'rows': rows,
    }


def _prep_budget(data):
    data = data if isinstance(data, dict) else {}
    budgets = data.get('budgets')
    if isinstance(budgets, dict):
        budgets = [budgets]
    rows = []
    for item in budgets or []:
        if not isinstance(item, dict):
            continue
        rows.append({
            'name': _fmt(item.get('name') if item.get('name') is not None else item.get('label')),
            'used': _fmt(item.get('used')),
            'limit': _fmt(item.get('limit')),
            'unit': _fmt(item.get('unit')),
            'status': _fmt(item.get('status')),
            'simulated': _is_simulated(item),
        })
    gates = data.get('gates')
    gate_rows = ([(str(key), _fmt(val)) for key, val in gates.items()]
                 if isinstance(gates, dict) else [])
    note = data.get('note')
    return {
        'note': note if isinstance(note, str) else '',
        'rows': rows,
        'gates': gate_rows,
    }


def _prep_timeline(data):
    data = data if isinstance(data, dict) else {}
    rows = []
    for item in data.get('steps') or []:
        if not isinstance(item, dict):
            continue
        rows.append({
            'ts': _fmt(item.get('ts') if item.get('ts') is not None else item.get('timestamp')),
            'step': _fmt(item.get('step') if item.get('step') is not None else item.get('stage')),
            'model': _fmt(item.get('model')),
            'status': _fmt(item.get('status') if item.get('status') is not None
                           else item.get('failure_category')),
            'detail': _fmt(item.get('detail')),
            'simulated': _is_simulated(item),
        })
    note = data.get('note')
    return {'note': note if isinstance(note, str) else '', 'rows': rows}


_ENV = jinja2.Environment(autoescape=True)
_BASE = _ENV.from_string(_BASE_TEMPLATE)
_T_OVERVIEW = _ENV.from_string(_OVERVIEW_TEMPLATE)
_T_DIAGNOSIS = _ENV.from_string(_DIAGNOSIS_TEMPLATE)
_T_INBOX = _ENV.from_string(_INBOX_TEMPLATE)
_T_REVIEW = _ENV.from_string(_REVIEW_TEMPLATE)
_T_BUDGET = _ENV.from_string(_BUDGET_TEMPLATE)
_T_TIMELINE = _ENV.from_string(_TIMELINE_TEMPLATE)
_T_SIGNOFF = _ENV.from_string(_SIGNOFF_TEMPLATE)
_T_ERROR = _ENV.from_string(_ERROR_TEMPLATE)


def _page_simulated(data):
    return isinstance(data, dict) and bool(data.get('simulated'))


def _render_page(page, content, simulated=False):
    return _BASE.render(title=_TITLES.get(page, '数据工厂 Supervisor'), page=page,
                        content=content, simulated=simulated)


def _error_html(title, message):
    return _BASE.render(
        title=title, page='', content=_T_ERROR.render(title=title, message=message),
        simulated=False)


def render_overview(data: dict) -> str:
    return _render_page('overview', _T_OVERVIEW.render(**_prep_overview(data)),
                        _page_simulated(data))


def render_diagnosis_history(data: dict) -> str:
    return _render_page('diagnosis', _T_DIAGNOSIS.render(**_prep_diagnosis(data)),
                        _page_simulated(data))


def render_decision_inbox(data: dict) -> str:
    return _render_page('inbox', _T_INBOX.render(**_prep_inbox(data)),
                        _page_simulated(data))


def render_primitive_review(data: dict) -> str:
    return _render_page('review', _T_REVIEW.render(**_prep_review(data)),
                        _page_simulated(data))


def render_batch_budget(data: dict) -> str:
    return _render_page('budget', _T_BUDGET.render(**_prep_budget(data)),
                        _page_simulated(data))


def render_workspace_timeline(data: dict) -> str:
    return _render_page('timeline', _T_TIMELINE.render(**_prep_timeline(data)),
                        _page_simulated(data))


_ROUTES = {
    '/': ('overview', render_overview),
    '/diagnosis': ('diagnosis', render_diagnosis_history),
    '/inbox': ('inbox', render_decision_inbox),
    '/review': ('review', render_primitive_review),
    '/budget': ('budget', render_batch_budget),
    '/timeline': ('timeline', render_workspace_timeline),
}

_CONFIRM_PREFIX = 'confirm_'


def make_handler(*, data_fn, signoff_fn=None):
    """Build the request handler class (http.server.BaseHTTPRequestHandler).

    ``data_fn(page) -> dict`` supplies page data for page keys
    overview/diagnosis/inbox/review/budget/timeline. ``signoff_fn(candidate_id,
    reviewer)`` is the optional human sign-off executor; when it is None the
    POST /review/signoff endpoint returns a 501 pending-wiring page and no
    side effect happens.
    """
    if not callable(data_fn):
        raise ValueError('data_fn must be callable')
    if signoff_fn is not None and not callable(signoff_fn):
        raise ValueError('signoff_fn must be callable')

    class _Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        server_version = 'DFSupervisorWeb/0.1'
        timeout = 30

        def log_message(self, *args):
            # Quiet operator UI; request logging is not part of this ticket.
            pass

        def _send_html(self, status, html):
            payload = html.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = urlsplit(self.path).path
            route = _ROUTES.get(path)
            if route is None:
                self._send_html(404, _error_html('404 · 未找到', f'未知路由：{path}'))
                return
            page, renderer = route
            try:
                data = data_fn(page)
            except Exception as exc:
                print(f'supervisor_web: data_fn({page!r}) failed: {type(exc).__name__}: {exc}',
                      file=sys.stderr)
                self._send_html(500, _error_html('500 · 数据源错误',
                                                 f'数据获取失败（{type(exc).__name__}）'))
                return
            if data is None:
                data = {}
            if not isinstance(data, dict):
                data = {'note': '数据源返回了非 dict 数据，已按无数据处理'}
            try:
                self._send_html(200, renderer(data))
            except Exception as exc:
                print(f'supervisor_web: render({page!r}) failed: {type(exc).__name__}: {exc}',
                      file=sys.stderr)
                self._send_html(500, _error_html('500 · 渲染错误', '页面渲染失败'))

        def do_POST(self):
            path = urlsplit(self.path).path
            if path != '/review/signoff':
                self._send_html(404, _error_html('404 · 未找到', f'未知路由：{path}'))
                return
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                length = 0
            if length < 0 or length > _MAX_POST_BODY:
                self._send_html(413, _error_html('413 · 请求体过大', 'POST body too large'))
                return
            body = self.rfile.read(length).decode('utf-8', 'replace') if length else ''
            fields = parse_qs(body, keep_blank_values=True)
            reviewer = (fields.get('reviewer') or [''])[0].strip()
            confirmed = []
            for key in fields:
                if not key.startswith(_CONFIRM_PREFIX):
                    continue
                candidate_id = key[len(_CONFIRM_PREFIX):]
                if not candidate_id or candidate_id in confirmed:
                    continue
                if any(value.strip() == 'confirm' for value in fields[key]):
                    confirmed.append(candidate_id)
            if not reviewer:
                self._send_html(400, _error_html('400 · 缺少字段',
                                                 '缺少 reviewer（审阅人标识），未提交任何签批。'))
                return
            if not confirmed:
                self._send_html(400, _error_html('400 · 缺少字段',
                                                 '缺少逐项确认标记（confirm_<candidate_id>），未提交任何签批。'))
                return
            if signoff_fn is None:
                rows = [{'candidate_id': _fmt(candidate_id), 'receipt': '未提交（501 待接线）',
                         'simulated': False} for candidate_id in confirmed]
                self._send_html(
                    501, _render_page('signoff', _T_SIGNOFF.render(
                        note='signoff_fn 未注入：签批待接线。', pending=True, rows=rows)))
                return
            rows = []
            for candidate_id in confirmed:
                try:
                    receipt = signoff_fn(candidate_id, reviewer)
                except Exception as exc:
                    receipt = {'status': 'error',
                               'reason': f'{type(exc).__name__}: {exc}',
                               'simulated': False}
                if isinstance(receipt, dict):
                    rows.append({'candidate_id': _fmt(candidate_id),
                                 'receipt': _fmt(receipt),
                                 'simulated': bool(receipt.get('simulated'))})
                else:
                    rows.append({'candidate_id': _fmt(candidate_id),
                                 'receipt': _fmt(receipt),
                                 'simulated': False})
            self._send_html(
                200, _render_page('signoff', _T_SIGNOFF.render(
                    note=f'审阅人：{reviewer}（逐项确认 {len(rows)} 项）',
                    pending=False, rows=rows)))

    return _Handler


class _Loopback6HTTPServer(HTTPServer):
    """IPv6 loopback (``::1``) binding; plain ``HTTPServer`` is IPv4."""
    address_family = socket.AF_INET6


def serve(*, host='127.0.0.1', port=0, data_fn, signoff_fn=None, allow_remote=False):
    """Bind the handler to (host, port) and return the HTTPServer instance.

    Loopback-only by default: a non-loopback host raises ValueError unless
    the caller explicitly passes ``allow_remote=True``. ``host='::1'`` is
    bound through an AF_INET6 server; IPv4 loopback hosts use the plain
    IPv4 server. The server is not started; the caller decides when to
    serve_forever (tests can read the actual port from
    ``server.server_address[1]`` and close it).
    """
    if not callable(data_fn):
        raise ValueError('data_fn must be callable')
    if host not in _LOOPBACK_HOSTS and not allow_remote:
        raise ValueError(
            f'host {host!r} 非 loopback：默认仅绑定 localhost；'
            '如确需对外，请显式传 allow_remote=True')
    handler = make_handler(data_fn=data_fn, signoff_fn=signoff_fn)
    if host == '::1':
        return _Loopback6HTTPServer((host, port), handler)
    return HTTPServer((host, port), handler)


class _ReadOnlyStore:
    """Minimal read-only stand-in for ``Store`` over ``index.sqlite``.

    Opens the index with a sqlite3 read-only connection (``mode=ro``);
    never mkdirs, never creates tables, never obtains a writable
    connection. If the index is unreadable (empty file, missing
    ``records`` table, corrupt file) ``records`` raises
    ``sqlite3.Error`` and the caller degrades to a note.
    """

    def __init__(self, index_path):
        self._index_path = Path(index_path).expanduser().resolve()

    def records(self, channel):
        connection = sqlite3.connect(
            f'{self._index_path.as_uri()}?mode=ro', uri=True)
        try:
            rows = connection.execute(
                'SELECT payload FROM records WHERE channel=? ORDER BY id',
                (channel,)).fetchall()
        finally:
            connection.close()
        return [json.loads(row[0]) for row in rows]


def _make_store_data_fn(store_path, recent_limit=_DEFAULT_RECENT_LIMIT):
    """Read-only data_fn over an existing Store's events channel.

    Only reads: ``load_events`` + ``detect_anomalies`` (M1) through a
    sqlite3 read-only connection (``mode=ro``); the index file is never
    created and no table or directory is made. If the Store directory or
    its index file is absent, no file is created and every page renders
    empty data with a note; an unreadable index (empty file / missing
    ``records`` table / corrupt file) degrades to a note instead.
    """
    if store_path and (Path(store_path) / 'index.sqlite').is_file():
        store = _ReadOnlyStore(Path(store_path) / 'index.sqlite')
        note = f'Store（只读）：{store_path}'

        def data_fn(page):
            try:
                if page == 'overview':
                    events = load_events(store)
                    anomalies = detect_anomalies(events)
                    batches = {event.get('batch_id') for event in events
                               if event.get('batch_id')}
                    tasks = {(event.get('batch_id'), event.get('task_id')) for event in events
                             if event.get('task_id')}
                    recent = (events[-recent_limit:] if recent_limit and recent_limit > 0
                              else list(events))
                    return {
                        'note': note,
                        'summary': {'事件数': len(events), '异常数': len(anomalies),
                                    '批次数': len(batches), '任务数': len(tasks)},
                        'anomalies': anomalies,
                        'recent_events': recent,
                    }
                if page == 'timeline':
                    steps = [{'ts': event.get('timestamp'),
                              'step': event.get('stage'),
                              'model': event.get('model'),
                              'status': event.get('failure_category'),
                              'detail': event.get('detail'),
                              'source': event.get('source')}
                             for event in load_events(store)]
                    return {'note': note, 'steps': steps}
            except (sqlite3.Error, ValueError) as exc:
                return {'note': f'Store index 不可读（只读）：{exc}'}
            return {'note': '本页无持久化数据源；数据经注入的 data_fn 提供'}

        return data_fn

    note = ('未提供 Store（--store）' if not store_path
            else f'Store 不存在或无 index.sqlite：{store_path}')

    def data_fn(page):
        return {'note': note}

    return data_fn


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog='supervisor_web',
        description='Data Factory supervisor operator UI (observation/review/control; '
                    'not a production dependency).')
    parser.add_argument('--port', type=int, default=_DEFAULT_PORT,
                        help=f'TCP port to bind on 127.0.0.1 (default {_DEFAULT_PORT})')
    parser.add_argument('--store', default=None,
                        help='existing Store directory to open read-only (events channel)')
    args = parser.parse_args(argv)
    data_fn = _make_store_data_fn(args.store)
    try:
        server = serve(host='127.0.0.1', port=args.port, data_fn=data_fn)
    except OSError as exc:
        print(f'supervisor_web: cannot bind 127.0.0.1:{args.port}: {exc}', file=sys.stderr)
        return 1
    actual_port = server.server_address[1]
    print(f'supervisor web listening on http://127.0.0.1:{actual_port}/ (localhost only)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
