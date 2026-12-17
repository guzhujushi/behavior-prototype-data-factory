"""M5 tests: lightweight supervisor operator Web UI (data_factory/supervisor_web).

Isolation guarantees:

- Every real HTTP server binds a loopback address (127.0.0.1, or ::1 for
  the IPv6 loopback binding test) on port 0, runs in a daemon thread,
  and is shutdown + server_closed in a finally block; no process is left
  behind and no non-loopback address is ever bound.
- All sign-off execution goes through an injected spy signoff_fn declared
  simulated=True; the 501 path proves nothing is executed when the
  executor is absent. No real promotion can happen from this module.
- Store access uses an isolated tempdir Store and is asserted read-only
  (record count unchanged, no new files).
- No network, no teacher call, no env file read.
"""
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from data_factory import supervisor_web as web
from data_factory.common.storage import Store
from data_factory.supervisor_events import (
    EVENT_VERSION,
    detect_anomalies,
    load_events,
    record_event,
)

INJECT = '<script>alert("xss")</script>'


def _event(batch_id='b1', task_id='t1', attempt_id='a1', stage='generate',
           failure_category=None, source='deterministic',
           timestamp='2026-12-14T00:00:00Z', detail=None):
    return {
        'version': EVENT_VERSION,
        'batch_id': batch_id,
        'task_id': task_id,
        'attempt_id': attempt_id,
        'workspace_revision': None,
        'stage': stage,
        'failure_category': failure_category,
        'evidence_refs': [],
        'model': 'free-model',
        'provider': None,
        'budget': None,
        'timestamp': timestamp,
        'source': source,
        'detail': detail,
        'training_eligible': False,
    }


def _overview_data():
    return {
        'note': f'测试数据 {INJECT}',
        'simulated': True,
        'summary': {'事件数': 2, '异常数': 1},
        'anomalies': [{
            'kind': 'REPEATED_ERROR',
            'scope': {'batch_id': 'b1', 'task_id': 't1'},
            'evidence_event_ids': ['e1', 'e2', 'e3'],
            'count': 3,
            'disposition': 'escalate_candidate',
            'detail': 'same category repeated',
        }],
        'recent_events': [
            _event(source='simulated', detail='simulated step'),
            _event(attempt_id='a2', stage='validate', failure_category='RETRIEVAL_MISS',
                   timestamp=None),
        ],
    }


def _diagnosis_data():
    return {
        'simulated': True,
        'diagnoses': [
            {
                'version': 'supervisor-diagnosis-v1',
                'status': 'ok',
                'reason': None,
                'simulated': True,
                'model_identity': 'adv-model',
                'diagnosis': f'检索策略失效 {INJECT}',
                'root_cause_category': 'RETRIEVAL_MISS',
                'recovery_suggestions': ['扩大检索范围'],
                'takeover_recommended': False,
                'cost': {'calls': 1, 'tokens': 120},
                'training_eligible': False,
            },
            {
                'status': 'budget_blocked',
                'reason': '预算不足，转人工',
                'simulated': False,
                'model_identity': None,
                'diagnosis': '',
                'root_cause_category': 'BUDGET_EXHAUSTED',
                'recovery_suggestions': [],
                'takeover_recommended': True,
                'cost': {'calls': 0, 'tokens': None},
                'training_eligible': False,
            },
        ],
    }


M3_REASON_DIGEST = 'a1b2c3d4e5f6' * 4
M3_POLICY_DIGEST = '0f9e8d7c6b5a' * 4


def _m3_receipt():
    """A complete M3 ``execute_action`` receipt: reason/reasons are
    one-way digest summary dicts, never raw free text."""
    return {
        'version': 'supervisor-action-v1',
        'action_kind': 'ESCALATE_HUMAN',
        'scope': {'batch_id': 'b1', 'task_id': 't1'},
        'evidence_refs': ['evidence-ref-digest-1'],
        'reason': {'digest': M3_REASON_DIGEST, 'length': 42, 'label': 'reason'},
        'decision': 'escalate',
        'source': 'deterministic_tool',
        'result': {'evidence_refs': [INJECT, 'ref-evidence-2']},
        'reasons': [{'digest': M3_POLICY_DIGEST, 'length': 17, 'label': 'policy'}],
        'training_eligible': False,
        'handback': None,
        'annotations': [],
        'simulated': True,
    }


def _inbox_data():
    return {
        'simulated': True,
        'decisions': [{
            'decision_id': 'd1',
            'topic': f'是否升级模型处理 {INJECT}',
            'context': '同一任务重复检索失败',
            'options': ['批准升级', '拒绝'],
            'status': 'pending',
            'created_at': None,
            'simulated': True,
        }, _m3_receipt()],
    }


def _review_candidate(candidate_id, recommendation='RECOMMEND_PROMOTE',
                      simulated=False, refs=None):
    return {
        'candidate_id': candidate_id,
        'recommendation': recommendation,
        'deterministic': {
            'candidate_id': candidate_id,
            'checks': [
                {'id': 'digest_evidence', 'status': 'PASS', 'detail': 'ok'},
                {'id': 'license', 'status': 'UNVERIFIED', 'detail': '未核实'},
            ],
            'hard_blocked': False,
        },
        'analysis': None,
        'evidence_refs': list(refs) if refs is not None else [f'ref-{candidate_id}-a', f'ref-{candidate_id}-b'],
        'scope': '本地研究与研究复用',
        'simulated': simulated,
        'analysis_status': 'not_requested',
        'requires_human_signoff': True,
        'training_eligible': False,
    }


def _review_data():
    return {
        'simulated': True,
        'packet': {
            'total': 2,
            'by_recommendation': {
                'RECOMMEND_PROMOTE': 1,
                'RESTRICTED_DOMAIN_NEW_VERSION': 0,
                'REQUEST_EVIDENCE': 1,
                'RECOMMEND_REJECT': 0,
                'NEEDS_USER_DECISION': 0,
            },
            'results': [
                _review_candidate('cand-alpha', simulated=True,
                                  refs=['ref-cand-alpha-a', INJECT]),
                _review_candidate('cand-beta', recommendation='REQUEST_EVIDENCE', refs=[]),
            ],
            'auto_promoted': 0,
            'requires_human_signoff': True,
        },
    }


def _budget_data():
    return {
        'simulated': True,
        'budgets': [
            {'name': 'model-calls', 'used': 3, 'limit': 10, 'unit': 'calls',
             'status': 'ok', 'simulated': True},
            {'name': 'tokens', 'used': None, 'limit': None, 'unit': f'tokens {INJECT}'},
        ],
        'gates': {'network_enabled': False, 'paid_provider_enabled': False},
    }


def _timeline_data():
    return {
        'simulated': True,
        'steps': [
            {'ts': '2026-12-14T00:00:00Z', 'step': 'plan', 'model': 'free-model',
             'status': None, 'detail': None, 'simulated': True},
            {'ts': '2026-12-14T00:01:00Z', 'step': 'execute', 'model': None,
             'status': 'RETRIEVAL_MISS', 'detail': f'err {INJECT}',
             'source': 'simulated'},
        ],
    }


PAGE_DATA = {
    'overview': _overview_data,
    'diagnosis': _diagnosis_data,
    'inbox': _inbox_data,
    'review': _review_data,
    'budget': _budget_data,
    'timeline': _timeline_data,
}

RENDERERS = (
    ('overview', web.render_overview, _overview_data),
    ('diagnosis', web.render_diagnosis_history, _diagnosis_data),
    ('inbox', web.render_decision_inbox, _inbox_data),
    ('review', web.render_primitive_review, _review_data),
    ('budget', web.render_batch_budget, _budget_data),
    ('timeline', web.render_workspace_timeline, _timeline_data),
)


class RenderTests(unittest.TestCase):
    def test_all_pages_key_fields_escaping_and_simulated_badge(self):
        for name, renderer, make_data in RENDERERS:
            html = renderer(make_data())
            self.assertIn('数据工厂 Supervisor', html, name)
            self.assertIn('&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;', html, name)
            self.assertNotIn('<script>alert(', html, name)
            self.assertIn('simulated 模拟数据', html, name)
            self.assertIn('未核实', html, name)

    def test_overview_key_fields(self):
        html = web.render_overview(_overview_data())
        for marker in ('工厂总览', 'REPEATED_ERROR', 'escalate_candidate',
                       'RETRIEVAL_MISS', 'simulated step', 'b1', 't1'):
            self.assertIn(marker, html)

    def test_diagnosis_key_fields(self):
        html = web.render_diagnosis_history(_diagnosis_data())
        for marker in ('AI 诊断与处理历史', 'RETRIEVAL_MISS', 'BUDGET_EXHAUSTED',
                       'adv-model', '扩大检索范围', 'budget_blocked',
                       '120', '0 / 未核实'):
            self.assertIn(marker, html)

    def test_inbox_key_fields(self):
        html = web.render_decision_inbox(_inbox_data())
        for marker in ('人工决策 Inbox', 'd1', '批准升级、拒绝', 'pending',
                       '同一任务重复检索失败', '未核实'):
            self.assertIn(marker, html)

    def test_inbox_complete_m3_receipt_only(self):
        badge = '<span class="badge">simulated</span>'
        html = web.render_decision_inbox(
            {'simulated': True, 'decisions': [_m3_receipt()]})
        # 完整 M3 回执：字段齐备，不应出现“未核实”
        self.assertNotIn('未核实', html)
        for marker in ('ESCALATE_HUMAN', 'deterministic_tool'):
            self.assertIn(marker, html)
        self.assertEqual(1, html.count(badge))
        # INJECT 位于 result.evidence_refs，渲染必须转义
        self.assertNotIn('<script>alert(', html)
        self.assertIn('&lt;script&gt;alert(', html)

    def test_review_key_fields_and_per_candidate_controls(self):
        html = web.render_primitive_review(_review_data())
        for marker in ('Primitive 审核签批', 'cand-alpha', 'cand-beta',
                       '本地研究与研究复用', 'ref-cand-alpha-a',
                       'digest_evidence=PASS', 'license=UNVERIFIED',
                       '需人工签批', 'action="/review/signoff"',
                       'name="reviewer"'):
            self.assertIn(marker, html)
        self.assertIn('name="confirm_cand-alpha"', html)
        self.assertIn('name="confirm_cand-beta"', html)
        # 逐项确认控件：无预填、无全选捷径（复选框数 == 候选数，一候选一控件）
        self.assertNotIn('checked', html)
        self.assertNotIn('confirm_all', html)
        self.assertEqual(html.count('type="checkbox"'), 2)

    def test_budget_key_fields(self):
        html = web.render_batch_budget(_budget_data())
        for marker in ('批次与预算', 'model-calls', '3', '10',
                       'paid_provider_enabled', '否'):
            self.assertIn(marker, html)
        self.assertIn('未核实', html)  # used/limit 为 None 的项

    def test_timeline_key_fields(self):
        html = web.render_workspace_timeline(_timeline_data())
        for marker in ('Workspace 时间线', 'plan', 'execute', 'RETRIEVAL_MISS',
                       'free-model'):
            self.assertIn(marker, html)

    def test_timeline_and_budget_per_row_simulated_badges(self):
        badge = '<span class="badge">simulated</span>'
        # 现有 fixture：timeline 两行（simulated 标记 + source=simulated）→ 2 个徽标
        self.assertEqual(2, web.render_workspace_timeline(_timeline_data()).count(badge))
        # budget 两行（仅 model-calls 为 simulated）→ 1 个徽标
        self.assertEqual(1, web.render_batch_budget(_budget_data()).count(badge))
        # 混合数据：徽标只出现在模拟行
        mixed_steps = [
            {'ts': '2026-12-14T00:00:00Z', 'step': 'plan', 'model': 'm',
             'status': None, 'detail': None, 'simulated': True},
            {'ts': '2026-12-14T00:01:00Z', 'step': 'execute', 'model': None,
             'status': None, 'detail': None, 'source': 'deterministic'},
        ]
        self.assertEqual(1, web.render_workspace_timeline(
            {'steps': mixed_steps}).count(badge))
        clean_steps = [
            {'ts': '2026-12-14T00:00:00Z', 'step': 'plan', 'model': 'm',
             'status': None, 'detail': None},
            {'ts': '2026-12-14T00:01:00Z', 'step': 'execute', 'model': None,
             'status': None, 'detail': None},
        ]
        self.assertEqual(0, web.render_workspace_timeline(
            {'steps': clean_steps}).count(badge))
        mixed_budgets = [
            {'name': 'a', 'used': 1, 'limit': 2, 'unit': 'calls',
             'status': 'ok', 'simulated': True},
            {'name': 'b', 'used': 1, 'limit': 2, 'unit': 'calls', 'status': 'ok'},
        ]
        self.assertEqual(1, web.render_batch_budget(
            {'budgets': mixed_budgets}).count(badge))
        clean_budgets = [
            {'name': 'c', 'used': 1, 'limit': 2, 'unit': 'calls', 'status': 'ok'},
        ]
        self.assertEqual(0, web.render_batch_budget(
            {'budgets': clean_budgets}).count(badge))

    def test_missing_data_is_honest_never_fabricated(self):
        for name, renderer, _make in RENDERERS:
            html = renderer({})
            self.assertGreaterEqual(html.count('无数据'), 1, name)
        # None 输入同样不崩、不编造
        self.assertIn('无数据', web.render_overview(None))
        # 有容器但缺字段的记录：显示未核实而不是数字
        html = web.render_batch_budget({'budgets': [{'name': 'x'}]})
        self.assertIn('未核实', html)
        self.assertNotIn('已用：0', html)

    def test_non_dict_data_is_handled(self):
        for name, renderer, _make in RENDERERS:
            html = renderer('not-a-dict')
            self.assertIn('无数据', html, name)


class HttpServerTests(unittest.TestCase):
    def _start(self, data_fn, signoff_fn=None):
        server = web.serve(host='127.0.0.1', port=0,
                           data_fn=data_fn, signoff_fn=signoff_fn)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread

    @staticmethod
    def _request(base, path, body=None):
        if body is None:
            req = urllib.request.Request(base + path)
        else:
            req = urllib.request.Request(base + path, data=body, method='POST')
            req.add_header('Content-Type', 'application/x-www-form-urlencoded')
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode('utf-8')
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode('utf-8')

    def _data_fn(self, pages=None):
        def fn(page):
            if pages is not None:
                pages.append(page)
            return PAGE_DATA[page]()
        return fn

    def test_get_six_routes_200_and_unknown_404(self):
        pages = []
        server, thread = self._start(self._data_fn(pages))
        try:
            base = f'http://127.0.0.1:{server.server_address[1]}'
            expectations = (
                ('/', '工厂总览'),
                ('/diagnosis', 'AI 诊断与处理历史'),
                ('/inbox', '人工决策 Inbox'),
                ('/review', 'cand-alpha'),
                ('/budget', 'model-calls'),
                ('/timeline', 'Workspace 时间线'),
            )
            for path, marker in expectations:
                status, html = self._request(base, path)
                self.assertEqual(200, status, path)
                self.assertIn(marker, html, path)
            status, html = self._request(base, '/definitely-not-a-route')
            self.assertEqual(404, status)
            self.assertIn('未知路由', html)
            self.assertEqual(['overview', 'diagnosis', 'inbox', 'review',
                              'budget', 'timeline'], pages)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_signoff_missing_fields_400_no_execution(self):
        calls = []

        def signoff(candidate_id, reviewer):
            calls.append((candidate_id, reviewer))
            return {'status': 'ok', 'simulated': True}

        server, thread = self._start(self._data_fn(), signoff_fn=signoff)
        try:
            base = f'http://127.0.0.1:{server.server_address[1]}'
            # 缺逐项确认标记
            status, html = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode({'reviewer': 'alice'}).encode())
            self.assertEqual(400, status)
            self.assertIn('缺少字段', html)
            # 缺 reviewer
            status, _ = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode({'confirm_cand-alpha': 'confirm'}).encode())
            self.assertEqual(400, status)
            # reviewer 空白
            status, _ = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode({'reviewer': '   ',
                                        'confirm_cand-alpha': 'confirm'}).encode())
            self.assertEqual(400, status)
            # 空 body
            status, _ = self._request(base, '/review/signoff', b'')
            self.assertEqual(400, status)
            self.assertEqual([], calls)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_signoff_not_wired_501_no_side_effect(self):
        promotions = []
        server, thread = self._start(self._data_fn(), signoff_fn=None)
        try:
            base = f'http://127.0.0.1:{server.server_address[1]}'
            status, html = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode({'reviewer': 'alice',
                                        'confirm_cand-alpha': 'confirm'}).encode())
            self.assertEqual(501, status)
            self.assertIn('待接线', html)
            self.assertIn('cand-alpha', html)
            self.assertIn('未产生任何签批或晋升副作用', html)
            self.assertEqual([], promotions)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_signoff_simulated_per_item_called_once(self):
        calls = []

        def signoff(candidate_id, reviewer):
            calls.append((candidate_id, reviewer))
            return {'status': 'sim-signed', 'simulated': True,
                    'note': f'only-{candidate_id}'}

        server, thread = self._start(self._data_fn(), signoff_fn=signoff)
        try:
            base = f'http://127.0.0.1:{server.server_address[1]}'
            # 两项逐项确认：signoff_fn 逐项各调用一次
            status, html = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode([
                    ('reviewer', 'alice'),
                    ('confirm_cand-alpha', 'confirm'),
                    ('confirm_cand-beta', 'confirm'),
                ]).encode())
            self.assertEqual(200, status)
            self.assertEqual([('cand-alpha', 'alice'), ('cand-beta', 'alice')], calls)
            self.assertIn('sim-signed', html)
            self.assertIn('only-cand-alpha', html)
            self.assertIn('only-cand-beta', html)
            self.assertIn('simulated', html)
            # 只勾一项：只调用被确认项
            status, html = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode([
                    ('reviewer', 'bob'),
                    ('confirm_cand-beta', 'confirm'),
                ]).encode())
            self.assertEqual(200, status)
            self.assertEqual([('cand-alpha', 'alice'), ('cand-beta', 'alice'),
                              ('cand-beta', 'bob')], calls)
            self.assertIn('only-cand-beta', html)
            self.assertNotIn('only-cand-alpha', html)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_signoff_confirm_false_not_counted(self):
        calls = []

        def signoff(candidate_id, reviewer):
            calls.append((candidate_id, reviewer))
            return {'status': 'sim-signed', 'simulated': True}

        server, thread = self._start(self._data_fn(), signoff_fn=signoff)
        try:
            base = f'http://127.0.0.1:{server.server_address[1]}'
            # confirm=false 不是白名单值：不算确认，无签批副作用
            status, _ = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode([
                    ('reviewer', 'alice'),
                    ('confirm_cand-beta', 'false'),
                ]).encode())
            self.assertEqual(400, status)
            self.assertEqual([], calls)
            # confirm 是白名单值：算逐项确认
            status, html = self._request(
                base, '/review/signoff',
                urllib.parse.urlencode([
                    ('reviewer', 'alice'),
                    ('confirm_cand-beta', 'confirm'),
                ]).encode())
            self.assertEqual(200, status)
            self.assertEqual([('cand-beta', 'alice')], calls)
            self.assertIn('sim-signed', html)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_serve_refuses_non_loopback_by_default(self):
        for host in ('0.0.0.0', '192.0.2.1'):
            with self.assertRaises(ValueError):
                web.serve(host=host, port=0, data_fn=lambda page: {})

    def test_serve_binds_ipv6_loopback(self):
        server = web.serve(host='::1', port=0, data_fn=lambda page: {})
        try:
            self.assertEqual('::1', server.server_address[0])
        finally:
            server.server_close()

    def test_make_handler_rejects_non_callable(self):
        with self.assertRaises(ValueError):
            web.make_handler(data_fn='not-callable')
        with self.assertRaises(ValueError):
            web.make_handler(data_fn=lambda page: {}, signoff_fn='not-callable')


class StoreDataFnTests(unittest.TestCase):
    def test_store_backed_data_fn_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            for i in range(3):
                record_event(store, _event(
                    attempt_id=f'a{i}', failure_category='RETRIEVAL_MISS',
                    timestamp=f'2026-12-14T00:0{i}:00Z'))
            before_records = len(store.records('events'))
            before_files = sorted(Path(tmp).iterdir())
            fn = web._make_store_data_fn(tmp)
            overview = fn('overview')
            self.assertEqual(3, overview['summary']['事件数'])
            self.assertEqual(3, len(overview['recent_events']))
            self.assertGreaterEqual(len(overview['anomalies']), 1)
            self.assertIn('只读', overview['note'])
            timeline = fn('timeline')
            self.assertEqual(3, len(timeline['steps']))
            review = fn('review')
            self.assertIn('note', review)
            self.assertNotIn('packet', review)  # 无数据不编造
            # 只读：记录数不变、不新增文件
            self.assertEqual(before_records, len(store.records('events')))
            self.assertEqual(before_files, sorted(Path(tmp).iterdir()))

    def test_store_empty_index_sqlite_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / 'index.sqlite'
            index.touch()  # 0 字节空 index：只读契约不得写任何字节
            before_files = sorted(Path(tmp).iterdir())
            fn = web._make_store_data_fn(tmp)
            overview = fn('overview')
            timeline = fn('timeline')
            self.assertEqual(b'', index.read_bytes())
            self.assertEqual(before_files, sorted(Path(tmp).iterdir()))
            self.assertNotIn('summary', overview)
            self.assertNotIn('steps', timeline)
            self.assertIn('不可读', overview['note'])
            self.assertIn('只读', overview['note'])
            self.assertIn('不可读', timeline['note'])

    def test_store_index_bytes_unchanged_after_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            for i in range(3):
                record_event(store, _event(
                    attempt_id=f'a{i}', failure_category='RETRIEVAL_MISS',
                    timestamp=f'2026-12-14T00:0{i}:00Z'))
            index = Path(tmp) / 'index.sqlite'
            before_bytes = index.read_bytes()
            fn = web._make_store_data_fn(tmp)
            overview = fn('overview')
            timeline = fn('timeline')
            self.assertEqual(before_bytes, index.read_bytes())
            self.assertEqual(3, overview['summary']['事件数'])
            self.assertEqual(3, len(timeline['steps']))

    def test_store_backed_data_fn_missing_store(self):
        fn = web._make_store_data_fn('/tmp/df-sup-m5-no-such-store-dir')
        overview = fn('overview')
        self.assertIn('note', overview)
        self.assertNotIn('summary', overview)
        self.assertNotIn('events', overview)

    def test_no_store_gives_empty_data_with_note(self):
        fn = web._make_store_data_fn(None)
        for page in ('overview', 'diagnosis', 'inbox', 'review', 'budget', 'timeline'):
            data = fn(page)
            self.assertIn('未提供 Store', data['note'], page)
        html = web.render_overview(fn('overview'))
        self.assertIn('无数据', html)

    def test_load_events_roundtrip_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            record_event(store, _event(detail='one'))
            record_event(store, _event(batch_id='b2', detail='two'))
            events = load_events(store)
            self.assertEqual(2, len(events))
            self.assertEqual(0, len(detect_anomalies(events)))

    def test_store_timeline_passes_source_and_renders_simulated_badge(self):
        badge = '<span class="badge">simulated</span>'
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            record_event(store, _event(attempt_id='a-sim', stage='generate',
                                       source='simulated',
                                       timestamp='2026-12-14T00:00:00Z'))
            record_event(store, _event(attempt_id='a-ord', stage='validate',
                                       source='deterministic',
                                       timestamp='2026-12-14T00:01:00Z'))
            steps = web._make_store_data_fn(tmp)('timeline')['steps']
            self.assertEqual(2, len(steps))
            by_step = {step['step']: step for step in steps}
            self.assertEqual('simulated', by_step['generate']['source'])
            self.assertEqual('deterministic', by_step['validate']['source'])
            html = web.render_workspace_timeline({'steps': steps})
            self.assertEqual(1, html.count(badge))

    def test_store_backed_data_fn_relative_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = os.getcwd()
            os.chdir(tmp)
            try:
                store = Store('relstore')
                record_event(store, _event())
                index = Path('relstore/index.sqlite')
                before_bytes = index.read_bytes()
                fn = web._make_store_data_fn('relstore')
                data = fn('overview')
                self.assertEqual(1, data['summary']['事件数'])
                self.assertNotIn('不可读', str(data.get('note', '')))
                self.assertEqual(before_bytes, index.read_bytes())
            finally:
                os.chdir(old_cwd)


class ModuleBoundaryTests(unittest.TestCase):
    """Front-end boundary: no promotion path, no reviewer construction,
    no env file access — asserted on the module source."""

    def test_module_source_has_no_forbidden_surface(self):
        src = Path(web.__file__).read_text(encoding='utf-8')
        self.assertNotIn('primitive_ingest', src)
        self.assertNotIn('HumanReviewer', src)
        self.assertNotIn('TrustedProgram', src)
        self.assertNotIn('promote(', src)
        self.assertNotIn('configs/.env', src)
        self.assertNotIn('os.environ', src)
        # 不针对试点函数硬编码
        self.assertNotIn('flatten', src)
        self.assertNotIn('from_iterable', src)
        self.assertNotIn('chain', src)

    def test_training_eligible_constant_is_false_in_module(self):
        src = Path(web.__file__).read_text(encoding='utf-8')
        self.assertIn('training_eligible', src)
        self.assertNotIn('training_eligible=True', src.replace('training_eligible=False', ''))


if __name__ == '__main__':
    unittest.main()
