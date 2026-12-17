"""M6 supervisor_analysis 定向测试：隔离临时 Store，只读与纯函数校验。"""

import copy
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout

from data_factory import supervisor_analysis
from data_factory.common.schema import canonical, digest
from data_factory.common.storage import Store
from data_factory.supervisor_analysis import (
    analyze_trial,
    collect_trial_evidence,
    main,
    optimization_backlog,
)
from data_factory.supervisor_events import make_event, record_event


def _add_real_batch(store, batch_id="b1", signature="sig-real-1"):
    store.append(
        "raw",
        f"{batch_id}-input",
        {
            "kind": "teacher-batch-input",
            "signature": signature,
            "mode": "school-live",
            "extra_secret": "do-not-leak",
        },
    )
    store.append(
        "raw",
        f"{batch_id}-job",
        {
            "job": batch_id,
            "mode": "school-live",
            "training_eligible": False,
            "status": "completed",
            "checkpoint_ref": "ckpt-1",
            "business_verified": True,
        },
    )


def _record_m1_events(store, batch_id="b1"):
    """M1 场景：t1 teacher 失败→diagnosis→takeover→handback→resumed；
    t2 teacher 独立 completed。"""
    events = [
        make_event(
            batch_id=batch_id, task_id="t1", attempt_id="a1",
            stage="attempt.failed", failure_category="VALIDATOR_REJECT",
            source="teacher", timestamp="2026-12-18T00:00:01+08:00",
        ),
        make_event(
            batch_id=batch_id, task_id="t1", attempt_id="a2",
            stage="diagnosis", source="supervisor_diagnosis",
            timestamp="2026-12-18T00:00:02+08:00",
        ),
        make_event(
            batch_id=batch_id, task_id="t1", attempt_id="a3",
            stage="takeover.started", source="supervisor_takeover",
            timestamp="2026-12-18T00:00:03+08:00",
        ),
        make_event(
            batch_id=batch_id, task_id="t1", attempt_id="a4",
            stage="handback", source="supervisor_takeover",
            timestamp="2026-12-18T00:00:04+08:00",
        ),
        make_event(
            batch_id=batch_id, task_id="t1", attempt_id="a5",
            stage="attempt.resumed", source="teacher",
            timestamp="2026-12-18T00:00:05+08:00",
        ),
        make_event(
            batch_id=batch_id, task_id="t2", attempt_id="a6",
            stage="attempt.completed", source="teacher",
            timestamp="2026-12-18T00:00:06+08:00",
        ),
    ]
    for event in events:
        record_event(store, event)
    return events


class SupervisorAnalysisTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="df-m6-test-")
        self.addCleanup(self._tmp.cleanup)
        self.store_path = os.path.join(self._tmp.name, "store")
        self.store = Store(self.store_path)

    def _db_path(self):
        return os.path.join(self.store_path, "index.sqlite")

    def _flush(self):
        conn = sqlite3.connect(self._db_path())
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()

    def _run_main(self, store_arg):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            rc = main(["--store", store_arg])
        return rc, buffer.getvalue()

    def test_empty_store_insufficient_real_data(self):
        evidence = collect_trial_evidence(self.store)
        self.assertFalse(evidence["has_real_run"])
        self.assertEqual(evidence["real_batches"], [])
        self.assertTrue(any("school-live" in gap for gap in evidence["gaps"]))
        self.assertTrue(any("真实试生产尚未运行" in gap for gap in evidence["gaps"]))
        result = analyze_trial(evidence)
        self.assertEqual(result["verdict"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(result["metrics"])
        self.assertFalse(result["training_eligible"])
        self.assertTrue(result["gaps"])
        self.assertIsNot(result["gaps"], evidence["gaps"])
        self.assertIsInstance(result["framework"], dict)

    def test_offline_fixture_never_counts_as_real(self):
        self.store.append(
            "raw", "fx-input",
            {"kind": "teacher-batch-input", "signature": "sig-fx", "mode": "offline-fixture"},
        )
        self.store.append(
            "raw", "fx-job",
            {"job": "fx", "mode": "offline-fixture", "training_eligible": False, "status": "completed"},
        )
        evidence = collect_trial_evidence(self.store)
        self.assertFalse(evidence["has_real_run"])
        self.assertEqual(evidence["real_batches"], [])
        self.assertEqual(len(evidence["fixture_batches"]), 2)
        result = analyze_trial(evidence)
        self.assertEqual(result["verdict"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(result["metrics"])

    def test_real_run_analyzed_metrics(self):
        _add_real_batch(self.store)
        _record_m1_events(self.store)
        evidence = collect_trial_evidence(self.store)
        self.assertTrue(evidence["has_real_run"])
        self.assertEqual(len(evidence["real_batches"]), 2)
        for record in evidence["real_batches"]:
            self.assertNotIn("extra_secret", record)
        result = analyze_trial(evidence)
        self.assertEqual(result["verdict"], "ANALYZED")
        self.assertFalse(result["training_eligible"])
        metrics = result["metrics"]
        teacher = metrics["by_source"]["teacher"]
        self.assertEqual(teacher["attempts"], 3)
        self.assertEqual(teacher["failures"], 1)
        self.assertEqual(teacher["failure_categories"], {"VALIDATOR_REJECT": 1})
        self.assertEqual(metrics["by_source"]["supervisor_diagnosis"]["attempts"], 1)
        self.assertEqual(metrics["by_source"]["supervisor_takeover"]["attempts"], 2)
        self.assertEqual(metrics["by_source"]["deterministic_tool"]["attempts"], 0)
        self.assertEqual(metrics["by_source"]["human"]["attempts"], 0)
        self.assertEqual(metrics["escalations"], 3)
        self.assertEqual(metrics["takeovers"], 2)
        self.assertEqual(metrics["handbacks"], 1)
        self.assertEqual(metrics["diagnosis_recovery_rate"], 1.0)
        self.assertEqual(metrics["mechanical_share"], 0.0)
        self.assertEqual(metrics["teacher_independent_completions"], 1)
        self.assertIsNone(metrics["actual_cost"])
        self.assertEqual(metrics["evidence_refs"], ["a1", "a2", "a3", "a4", "a5", "a6"])

    def test_unknown_source_separate_bucket(self):
        _add_real_batch(self.store)
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t9", attempt_id="a9",
                stage="mystery.step", source="mystery-source",
            ),
        )
        metrics = analyze_trial(collect_trial_evidence(self.store))["metrics"]
        self.assertEqual(metrics["by_source"]["unknown"]["attempts"], 1)
        self.assertNotIn("mystery-source", metrics["by_source"])

    def test_takeover_not_counted_as_teacher_independent(self):
        _add_real_batch(self.store)
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="takeover.started", source="supervisor_takeover",
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a2",
                stage="attempt.completed", source="teacher",
            ),
        )
        metrics = analyze_trial(collect_trial_evidence(self.store))["metrics"]
        self.assertEqual(metrics["teacher_independent_completions"], 0)

    def test_actual_cost_summed(self):
        _add_real_batch(self.store)
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="attempt.completed", source="teacher", budget={"cost": 1.5},
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a2",
                stage="diagnosis", source="supervisor_diagnosis", budget={"cost": 0.25},
            ),
        )
        metrics = analyze_trial(collect_trial_evidence(self.store))["metrics"]
        self.assertEqual(metrics["actual_cost"], 1.75)

    def test_actual_cost_none_without_numeric_cost_and_mechanical_share_full(self):
        _add_real_batch(self.store)
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="attempt.failed", failure_category="NETWORK",
                source="teacher", budget={"used": 3},
            ),
        )
        metrics = analyze_trial(collect_trial_evidence(self.store))["metrics"]
        self.assertIsNone(metrics["actual_cost"])
        self.assertEqual(metrics["mechanical_share"], 1.0)

    def test_mechanical_share_ratio(self):
        _add_real_batch(self.store)
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="attempt.failed", failure_category="RATE_LIMIT", source="teacher",
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a2",
                stage="attempt.failed", failure_category="VALIDATOR_REJECT", source="teacher",
            ),
        )
        metrics = analyze_trial(collect_trial_evidence(self.store))["metrics"]
        self.assertEqual(metrics["mechanical_share"], 0.5)

    def test_backlog_insufficient_only_pending_entry(self):
        result = analyze_trial(collect_trial_evidence(self.store))
        backlog = optimization_backlog(result)
        self.assertTrue(backlog)
        for entry in backlog:
            self.assertFalse(entry["requires_user_decision"])
            self.assertEqual(entry["evidence_refs"], [])
        self.assertTrue(any("重跑分析评估" in entry["title"] for entry in backlog))

    def test_backlog_analyzed_includes_decision_entries(self):
        _add_real_batch(self.store)
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="attempt.failed", failure_category="RATE_LIMIT",
                source="teacher", budget={"cost": 0.5},
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a2",
                stage="attempt.failed", failure_category="NETWORK", source="teacher",
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a3",
                stage="takeover.started", source="supervisor_takeover",
            ),
        )
        result = analyze_trial(collect_trial_evidence(self.store))
        backlog = optimization_backlog(result)
        ids = {entry["id"] for entry in backlog}
        self.assertIn("M6-MECHANICAL-FAILURE-GOVERNANCE", ids)
        self.assertIn("M6-TEACHER-PROMPT-TOOL-IMPROVEMENT", ids)
        self.assertIn("M6-COST-AND-PAID-CHANNEL-DECISION", ids)
        self.assertIn("M6-FORMAL-ADMISSION-DECISION", ids)
        decision_entries = [entry for entry in backlog if entry["requires_user_decision"]]
        self.assertTrue(decision_entries)
        for entry in decision_entries:
            self.assertIn("用户决定", entry["title"])

    def test_analyze_and_backlog_pure_no_mutation(self):
        _add_real_batch(self.store)
        _record_m1_events(self.store)
        evidence = collect_trial_evidence(self.store)
        snapshot = copy.deepcopy(evidence)
        result = analyze_trial(evidence)
        self.assertEqual(evidence, snapshot)
        analysis_snapshot = copy.deepcopy(result)
        optimization_backlog(result)
        self.assertEqual(result, analysis_snapshot)

    def test_main_readonly_bytes_unchanged_and_rc0(self):
        _add_real_batch(self.store)
        _record_m1_events(self.store)
        self._flush()
        db = self._db_path()
        with open(db, "rb") as handle:
            before = handle.read()
        rc, output = self._run_main(self.store_path)
        self.assertEqual(rc, 0)
        with open(db, "rb") as handle:
            after = handle.read()
        self.assertEqual(before, after)
        payload = json.loads(output)
        self.assertEqual(payload["verdict"], "ANALYZED")
        self.assertFalse(payload["training_eligible"])
        self.assertEqual(payload["metrics"]["takeovers"], 2)

    def test_main_missing_store_returns_1(self):
        rc, output = self._run_main(os.path.join(self._tmp.name, "no-such-store"))
        self.assertEqual(rc, 1)
        payload = json.loads(output)
        self.assertEqual(payload["verdict"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(payload["metrics"])

    def test_main_fixture_only_returns_1(self):
        self.store.append(
            "raw", "fx-input",
            {"kind": "teacher-batch-input", "signature": "sig-fx", "mode": "offline-fixture"},
        )
        self._flush()
        rc, output = self._run_main(self.store_path)
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(output)["verdict"], "INSUFFICIENT_REAL_DATA")

    def test_fixture_events_excluded_from_real_metrics(self):
        """fixture 批次（job=fx1）事件不进入真实批次指标（第四轮 fix1 回归）。"""
        _add_real_batch(self.store, batch_id="b1")
        self.store.append(
            "raw", "fx1-job",
            {"job": "fx1", "mode": "offline-fixture", "training_eligible": False, "status": "completed"},
        )
        record_event(
            self.store,
            make_event(
                batch_id="fx1", task_id="t9", attempt_id="af1",
                stage="attempt.failed", failure_category="RATE_LIMIT",
                source="teacher", timestamp="2026-12-18T00:00:01+08:00",
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="attempt.completed", source="teacher",
                timestamp="2026-12-18T00:00:02+08:00",
            ),
        )
        evidence = collect_trial_evidence(self.store)
        self.assertTrue(evidence["has_real_run"])
        self.assertEqual(len(evidence["fixture_batches"]), 1)
        self.assertNotIn(
            "af1", [event.get("attempt_id") for event in evidence["events"]]
        )
        result = analyze_trial(evidence)
        self.assertEqual(result["verdict"], "ANALYZED")
        metrics = result["metrics"]
        self.assertNotIn("af1", metrics["evidence_refs"])
        for bucket in metrics["by_source"].values():
            self.assertNotIn("RATE_LIMIT", bucket["failure_categories"])
        # 无 school-live（真实批次集合为空）时事件同样 fail-closed 为空
        fixture_only = Store(os.path.join(self._tmp.name, "store-fixture-only"))
        fixture_only.append(
            "raw", "fx1-job",
            {"job": "fx1", "mode": "offline-fixture", "training_eligible": False, "status": "completed"},
        )
        record_event(
            fixture_only,
            make_event(
                batch_id="fx1", task_id="t9", attempt_id="af2",
                stage="attempt.failed", failure_category="RATE_LIMIT", source="teacher",
            ),
        )
        fixture_evidence = collect_trial_evidence(fixture_only)
        self.assertFalse(fixture_evidence["has_real_run"])
        self.assertEqual(fixture_evidence["events"], [])
        self.assertEqual(
            analyze_trial(fixture_evidence)["verdict"], "INSUFFICIENT_REAL_DATA"
        )

    def test_explicit_batch_id_fail_closed_outside_real_ids(self):
        """显式 batch_id 不在真实批次集合内 → events=[] fail-closed（第四轮 fix1 回归）。"""
        _add_real_batch(self.store, batch_id="b1")
        self.store.append(
            "raw", "fx1-job",
            {"job": "fx1", "mode": "offline-fixture", "training_eligible": False, "status": "completed"},
        )
        record_event(
            self.store,
            make_event(
                batch_id="fx1", task_id="t9", attempt_id="af1",
                stage="attempt.completed", source="teacher",
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="attempt.completed", source="teacher",
            ),
        )
        closed = collect_trial_evidence(self.store, batch_id="fx1")
        self.assertTrue(closed["has_real_run"])
        self.assertEqual(closed["events"], [])
        self.assertTrue(any("无监督事件" in gap for gap in closed["gaps"]))
        scoped = collect_trial_evidence(self.store, batch_id="b1")
        self.assertEqual(
            [event.get("attempt_id") for event in scoped["events"]], ["a1"]
        )

    def test_recovery_requires_timestamped_events(self):
        """diagnosis/恢复判定要求两侧均有 timestamp，无 timestamp 不计恢复
        （第四轮 fix2 回归；diagnosis_tasks 分母口径不变）。"""
        _add_real_batch(self.store, batch_id="b1")
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a1",
                stage="diagnosis", source="supervisor_diagnosis",
                timestamp="2026-12-18T00:00:01+08:00",
            ),
        )
        record_event(
            self.store,
            make_event(
                batch_id="b1", task_id="t1", attempt_id="a2",
                stage="attempt.resumed", source="teacher",
            ),
        )
        metrics = analyze_trial(collect_trial_evidence(self.store))["metrics"]
        self.assertEqual(metrics["diagnosis_recovery_rate"], 0.0)

    def test_shim_read_order_matches_store_and_canonical_output(self):
        """CLI shim 读取顺序与 Store 一致（ORDER BY id）、main 输出为
        canonical（第四轮 fix3 回归）。"""
        _add_real_batch(self.store, batch_id="b1")
        events = [
            make_event(
                batch_id="b1", task_id=f"t{i}", attempt_id=f"ord-{i}",
                stage="attempt.completed", source="teacher",
            )
            for i in (1, 2, 3)
        ]
        for event in events:
            record_event(self.store, event)
        inserted_ids = [digest(event) for event in events]
        self.assertNotEqual(
            inserted_ids, sorted(inserted_ids),
            "测试内容失效：digest 顺序与插入顺序恰好一致",
        )
        self._flush()
        rc, output = self._run_main(self.store_path)
        self.assertEqual(rc, 0)
        expected = canonical(analyze_trial(collect_trial_evidence(self.store)))
        self.assertEqual(output, expected + "\n")


if __name__ == "__main__":
    unittest.main()
