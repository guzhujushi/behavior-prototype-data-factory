# M6 试生产监督分析（supervisor_analysis）实现与分析报告

> 2026-12-18（第四轮四阻断修复已落地、定向 18 项双模 OK 协调者实测；本轮只对齐报告）。结论先行；
> 本报告只覆盖 allowed 三文件，未跑全量双模（待验收窗口）。

## 结论

- 截至本单写作时**真实试生产尚未运行**：按 `collect_trial_evidence`
  （data_factory/supervisor_analysis.py）口径，真实运行只认
  `mode='school-live'` 的 teacher-batch raw 记录；当前无任何
  `mode=school-live` 证据，`has_real_run=False`。
- 因此 `analyze_trial` 输出 **verdict=INSUFFICIENT_REAL_DATA**、
  `metrics=None`，**无真实分析结论**；下文的指标口径表是框架定义，
  不是实测数字。
- **模拟不冒充真实**：`offline-fixture` 记录单列、绝不计入真实；
  **training_eligible 恒为 false**（本模块只读分析，不改变正式数据
  准入）；**正式导出保持关闭**。

## 改动清单

- data_factory/supervisor_analysis.py:60 — FRAMEWORK 中
  `diagnosis_recovery_rate` 口径同步为「按 timestamp 排序后判定其后」。
- data_factory/supervisor_analysis.py:93 — 新增
  `_order_by_timestamp()`：有 timestamp 事件按字符串值升序在前、
  无 timestamp 事件保持原相对顺序在后（稳定排序，与 load_events 口径一致）。
- data_factory/supervisor_analysis.py:185 — `analyze_trial` 扫描前先对
  events 调用 `_order_by_timestamp` 排序。
- tests/test_supervisor_analysis.py:55-80 — `_record_m1_events` 的 6 个
  `make_event` 传递递增 timestamp（2026-12-18T00:00:01+08:00 起每条 +1 秒），
  其余断言一字未改、不放宽。
- reports/data_factory/SUPERVISOR_M6_ANALYSIS_20261214.md — 新建本报告。
- supervisor_analysis.py:154-171 collect_trial_evidence 从 real_batches 的 job/batch_id 收集 real_ids 精确集合，events 只保留 batch_id 在 real_ids 内；显式 batch_id 不在 real_ids 内或 real_ids 为空时 events=[]（fail-closed，精确相等无子串匹配），fixture 事件不再污染真实指标。
- supervisor_analysis.py:271-287 恢复扫描只在带 timestamp 事件之间判定（diagnosis 与 later 恢复事件 timestamp 为 None 均跳过 :274/:280），diagnosis_tasks 分母口径不变。
- supervisor_analysis.py:398-402 _ReadOnlyStoreShim.records 改 ORDER BY id 与 Store.records 一致；:22 引入 canonical，main :440/:444 改 canonical(result) 紧凑输出。
- tests/test_supervisor_analysis.py 新增 4 项回归（14→18）：:346 test_fixture_events_excluded_from_real_metrics、:401 test_explicit_batch_id_fail_closed_outside_real_ids、:431 test_recovery_requires_timestamped_events、:453 test_shim_read_order_matches_store_and_canonical_output。

## 分析框架与指标口径表

与模块 `FRAMEWORK`（data_factory/supervisor_analysis.py:51）一致：

| 指标 | 口径 |
|---|---|
| by_source | 按轨迹来源（teacher/supervisor_diagnosis/supervisor_takeover/deterministic_tool/human）统计 attempts/failures/失败类别计数；失败 = failure_category 非空的事件；evidence_refs 引事件 attempt_id，attempt_id 缺失时退回该事件的 evidence_refs。未知 source 单列 'unknown' 计数（不计入五个正式来源）。 |
| escalations | source=supervisor_diagnosis 事件数 + source=supervisor_takeover 事件数。 |
| takeovers | source=supervisor_takeover 事件数。 |
| handbacks | stage 字符串含 'handback' 或 'return' 的事件数。 |
| diagnosis_recovery_rate | 存在 supervisor_diagnosis 事件的 task 中，**按 timestamp 排序后判定其后**：同 task 出现 stage 含 'recover'/'resumed'/'success' 事件的 task 占比（有 timestamp 事件按字符串值升序在前、无 timestamp 事件保持原相对顺序在后，不参与时序判定）；无 diagnosis 事件时为 None。 |
| mechanical_share | failure_category 属 RATE_LIMIT/NETWORK/BUDGET_EXHAUSTED/ENVIRONMENT 的失败占全部失败（failure_category 非空）的比例；无失败时为 None。 |
| teacher_independent_completions | 存在 source=teacher 且 stage 含 'success'/'completed' 事件、且同 task 无 supervisor_takeover 事件的 task 数；接管修复不计入教师独立完成。 |
| actual_cost | 各事件 budget dict 中数值 cost 之和（布尔值不算数值）；无任何数值 cost 时为 None，不编造。 |
| evidence_refs | 全部事件的 attempt_id 列表（attempt_id 为空则跳过）。 |
| training_eligible | 恒为 False：本模块只读分析，不改变正式数据准入，正式导出保持关闭。 |

## 缺项清单

空 Store 实测 gaps 恰三条，与 `collect_trial_evidence` 函数实际输出逐条一致：

1. 无 mode=school-live 的 teacher-batch 记录
2. 真实试生产尚未运行，指标不可计算
3. 无监督事件（load_events 返回空），监督过程指标不可计算

其余口径说明（非 gaps 条目）：budget_ledger={'count':0,'total_cost':0}
是 ledger 表可读、已统计为 0；actual_cost 无样本为 None；
by_source 无样本标注为框架说明，不是 gaps 条目。

试生产运行后重跑时还需确认：事件均携带 ISO-8601 timestamp（时序判定
依赖）；raw 批次输入/job 摘要记录完整（含 signature/checkpoint_ref/
business_verified）。

## 试生产状态与下一步

- **试生产三项已获用户批准（2026-12-15），待 M6 完成后启动试生产，
  运行后重跑本单分析**（`.venv-df/bin/python -m
  data_factory.supervisor_analysis --store <试生产 store 根目录>`，
  ANALYZED 返回 0、INSUFFICIENT_REAL_DATA 返回 1）。
- 本单 M6 模块/测试已就绪（定向 18 项双模全绿）；全量双模待验收窗口跑。

## 优化建议清单（待评估类）

1. M6-REANALYZE-AFTER-REAL-TRIAL（optimization_backlog 对
   INSUFFICIENT_REAL_DATA 的自动条目，requires_user_decision=False）：
   待真实试生产（mode=school-live）完成后重跑分析评估，产出真实监督
   过程指标与可执行的优化条目。
2. 待评估：事件时序依赖——Store.records 按 id（内容 digest）排序读回、
   不是插入顺序；事件不带 timestamp 时 diagnosis_recovery_rate 的
   「其后」判定不可靠。本轮已在 analyze_trial 侧按 timestamp 稳定排序
   修复口径；建议试生产运行侧写事件时一律携带 timestamp。
3. 待评估：机械类失败治理（退避/限流）、教师提示/工具改进（基于接管
   样本）——均须待真实数据出现相应指标后评估；涉及付费渠道与正式准入
   的条目（M6-COST-AND-PAID-CHANNEL-DECISION、M6-FORMAL-ADMISSION-DECISION）
   requires_user_decision=True，本模块不擅自启用付费、不擅自准入。

## 验收数据（实测，不谎报）

- 定向测试（本单实测）：`tests.test_supervisor_analysis` **18 项**——
  - 常模：`.venv-df/bin/python -m unittest tests.test_supervisor_analysis -v`
    → Ran 18 tests, OK（0 FAIL）。
  - -O 模：`.venv-df/bin/python -O -m unittest tests.test_supervisor_analysis`
    → Ran 18 tests, OK（0 FAIL）。
- **全量双模未跑，待验收窗口**：预期基线 945 + 新增 18 = **963 项**
  （常模与 -O 模各含 18 项新测试）；D1/D2 与冻结审计同待验收窗口。
  本报告不宣称已跑全量。
- 文件行数为实测值：data_factory/supervisor_analysis.py **449 行**、
  tests/test_supervisor_analysis.py **479 行**、本报告 **133 行**。

## 测试改动清单

- 改过：`tests/test_supervisor_analysis.py` 中共享辅助
  `_record_m1_events`——6 个 `make_event` 调用各增一个递增 timestamp
  关键字参数（:55、:60、:65、:70、:75、:80）。受影响用例为
  test_real_run_analyzed_metrics、test_analyze_and_backlog_pure_no_mutation、
  test_main_readonly_bytes_unchanged_and_rc0。
- 断言改动：**无**（一字未改、零放宽、零删除）；未跳过任何测试。
- 改前实测失败项（协调者复核一致）：test_real_run_analyzed_metrics 期望
  diagnosis_recovery_rate=1.0 实得 0.0（根因：Store.records 按内容
  digest 顺序读回、事件无 timestamp 时时序不可恢复）。
- 改后（第三轮）：上述 14 项常模与 -O 模均 14 OK。
- 改后（第四轮）：18 项常模与 -O 模均 18 OK（定向 18 项双模 OK 协调者实测）。
- 第四轮新增 4 项回归（14→18，行号已核实照抄）：:346
  test_fixture_events_excluded_from_real_metrics、:401
  test_explicit_batch_id_fail_closed_outside_real_ids、:431
  test_recovery_requires_timestamped_events、:453
  test_shim_read_order_matches_store_and_canonical_output。
- 新增 4 项断言改动：既有断言零放宽零删除；未跳过任何测试。
- 本轮（第六轮报告对齐）：测试文件零改动（与第四轮版本逐字节一致）。

## 对 BIR/BCS 机制的改动：无

本单只改 data_factory/supervisor_analysis.py（新增只读分析口径内的
事件时序排序）与其定向测试；本轮（第六轮）只改本报告文件，
模块改动限于只读分析口径内第四轮四项修复。不改 BIR v0.2 / BCS v0.1 / Primitive v0.2
任何冻结协议与实现，不碰 coverage 口径，不自动批准 Primitive，
不启动正式训练导出。
