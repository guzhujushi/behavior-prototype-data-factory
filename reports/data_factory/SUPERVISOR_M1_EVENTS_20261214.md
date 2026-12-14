# Supervisor M1 — 事件视图、失败分类与确定性异常检测（实现报告）

> 结论先行：M1 交付 `data_factory/supervisor_events.py`（事件 schema + 失败分类 + 确定性
> 异常检测）与 `tests/test_supervisor_events.py`（36 项，隔离临时 Store，双模全绿）。
> 2026-12-14 验收窗口判定 FAIL（功能契约 F1–F5），本单已**就地修复 F1–F5 及
> 排列稳定性附带项**，targets 双模实测 36/36 OK（见 §9、§10）。
> 本模块**严格确定性**（无模型调用、无网络、不读墙钟），**完全复用**既有
> Store / raw / workspace events / HTTP ledger / checkpoint，**不另建存储**。
> 全部数据为**模拟/fixture（simulated）**，`training_eligible` 恒为 `false`，
> 不计正式生产；本单未发生任何真实网络或教师调用。
> 前置 `df-sup-m0-trial-entry` 已 PASS（按工单给定，本单未重复核对）。

## 1. 改动清单

| 文件 | 说明 |
|---|---|
| `data_factory/supervisor_events.py` | 新增。事件视图 / 失败分类 / 确定性异常检测，纯确定性，无并行存储；含 F1–F5 修复 |
| `tests/test_supervisor_events.py` | 新增。36 项 unittest（既有 27 项未改 + 修复新增 9 项），隔离临时 Store（mock/simulated） |
| `reports/data_factory/SUPERVISOR_M1_EVENTS_20261214.md` | 本报告 |

仅上述 3 个文件（`git status` 仅这 3 个未跟踪项），未改动任何既有文件。
本修复轮只动这 3 个文件；未跑全量测试（按工单约束只做 py_compile + targets 自检，
全量双模 / D1/D2 由验收窗口执行）。

## 2. 事件 schema（`make_event`，`EVENT_VERSION = 'supervisor-event-v1'`）

| 字段 | 类型 | 说明 |
|---|---|---|
| `version` | str | 恒 `supervisor-event-v1`；用于在共享 `events` channel 中区分本模块事件 |
| `batch_id` / `task_id` / `attempt_id` | str | 必填，空值抛 `ValueError` |
| `workspace_revision` | str \| None | 绑定 `workspace_v012.Workspace` 的 revision（调用方传入的普通值） |
| `stage` | str | 生产阶段名 |
| `failure_category` | str \| None | 归一到 `FAILURE_CATEGORIES`；非规范值抛 `ValueError`（分类走 `classify_failure`） |
| `evidence_refs` | list | 证据引用列表（`list(evidence_refs)` 归一） |
| `model` / `provider` | str \| None | 模型 / provider（复用 `configs/data_factory.json` routing/providers 口径，值由调用方传入） |
| `budget` | any \| None | 预算快照（复用 `teacher_budget.ModelBudget` 口径，值由调用方传入） |
| `timestamp` | any \| None | **缺失记 `None`，函数不读墙钟造假时间**；检测时如实处理（缺失排后） |
| `source` | str | 默认 `deterministic`；模拟事件可标 `simulated`/`mock` |
| `detail` | any | **经 `common/feedback.public_feedback` 投影**（剥离 `oracle_ref`/`oracle_cases`/`hidden_tests`/`reference_implementation`/`expected_results`），**再经 `_strip_credentials` 递归剥离凭证字段**（F4，见 §4.1） |
| `training_eligible` | bool | **恒 `False`**，非正式训练输入 |

## 3. 与既有模块的复用关系（文件 + 符号）

| 复用点 | 文件 : 符号 | 复用方式 |
|---|---|---|
| 事件持久化 | `data_factory/common/storage.py` : `Store.append` / `Store.records` / `Store.get` | `record_event` 以 `digest(event)` 派生 record_id，append 到既有 `events` channel；幂等（同 ID 同内容 `duplicate` 不报错）；只读回 `records('events')`，不写其他 channel、不改历史 |
| 内容寻址 | `data_factory/common/schema.py` : `digest` / `canonical` | record_id 与证据 event_id 均 `digest(event)` 派生，确定性 |
| 公共面投影 | `data_factory/common/feedback.py` : `public_feedback` | `make_event` 的 `detail` 经其投影，私有 Oracle 字段不得入事件 |
| 凭证剥离 | `data_factory/supervisor_events.py` : `_CREDENTIAL_KEYS` / `_strip_credentials`（本模块私有，F4 新增） | `public_feedback` 投影后再递归剥离凭证字段（大小写不敏感，嵌套 dict/list） |
| 失败信封口径 | `data_factory/common/feedback.py` : `failure`（默认 `category='PROTOCOL_ERROR'`） | `classify_failure` 的输入信封口径与既有 category 兼容；`_DEFAULT_CATEGORY` 即该默认类 |
| 预算 / HTTP ledger | `data_factory/teacher_budget.py` : `ModelBudget.reserve` / `ModelBudget.remaining`（HTTP ledger 以 `COUNT(*)` 计 `http_used`） | `budget` 字段由调用方传入既有预算快照，本模块不另建预算账本 |
| checkpoint / snapshot | `data_factory/workspace_v012.py` : `Workspace.checkpoint` / `Workspace.snapshot` | `workspace_revision` 绑定既有 workspace revision，本模块不另存 checkpoint |
| 审计口径 | `data_factory/runner_v012.py` : `audit_checkpoint` / `workspace_events` append | 事件视图与既有 `workspace_events` 并存，`version` 区分；不改动其审计逻辑 |
| 模型路由 | `configs/data_factory.json` : `providers` / `routing` | `model`/`provider` 取值沿用既有路由口径（bulk/reasoning 免费、precision 付费且 `paid_provider_enabled=false`），本模块只记录不触发 |

**共享 channel 说明**：`events` 为固定 channel 集之一，`runner.py`（L588）、
`reasoning_teacher.py`（L52）、`d2_pilot.py`（L73）已写入以 `event["event_id"]` 为键、
`schema_version:'df-0.1'` 的记录。本模块以 `version == EVENT_VERSION` 过滤，
`load_events` 不会返回这些外部记录（见测试 `test_shared_channel_isolated_by_version`），
`record_event` 的内容寻址 record_id 与外部 `event_id` 不冲突。

## 4. 失败分类映射（`classify_failure`，纯函数，未知归 `UNKNOWN` 不抛错不丢事件）

优先级从高到低（F1 修复后口径）：

| # | 信号 | 映射 |
|---|---|---|
| 1 | HTTP 429 / rate-limit 文本（`429`、`rate limit`、`too many requests`…） | `RATE_LIMIT`（覆盖一切，保持原行为） |
| 2 | **显式非默认精确 category**（`FAILURE_CATEGORIES` 中除 `_DEFAULT_CATEGORY` 外的值） | 其本身（**文本信号不覆盖**） |
| 3 | **默认类 `_DEFAULT_CATEGORY='PROTOCOL_ERROR'`**（`common/feedback.failure` 默认值，本身无具体信息）且含明确文本信号：预算（budget + exhaust/limit/…） | `BUDGET_EXHAUSTED` |
| 3 | 同上且含检索无果信号（retriev + miss/not found/…） | `RETRIEVAL_MISS` |
| 3 | 同上且含连接超时/网络信号（timeout/connection/network/…） | `NETWORK` |
| 3 | 默认类且无上述文本信号 | `PROTOCOL_ERROR`（维持默认） |
| 4 | 预算文本信号（非规范 category 路径） | `BUDGET_EXHAUSTED` |
| 5 | 检索无果文本信号（非规范 category 路径） | `RETRIEVAL_MISS` |
| 6 | 已知 legacy category | 其规范形 |
| 7 | 网络/超时文本信号 | `NETWORK` |
| 8 | 配置/权限提示词（permission/denied/blocked/…） | `CONFIGURATION_BLOCKED` |
| 9 | 兜底 | `UNKNOWN` |

既有 legacy category 映射（来源：`common/feedback`、`teacher_harness`、
`teacher_client`、`teacher_batch`、`workspace_v012`）：

| 既有 category | 规范 category |
|---|---|
| `HARNESS_BUDGET` | `BUDGET_EXHAUSTED` |
| `INFRASTRUCTURE_ERROR` | `NETWORK` |
| `PERMISSION` | `CONFIGURATION_BLOCKED` |
| `BUSINESS_ERROR` | `VALIDATOR_REJECT` |
| `REASONABLE_UNKNOWN` | `UNKNOWN` |

`FAILURE_CATEGORIES`（固定元组，12 项）：`PROTOCOL_ERROR` / `VALIDATOR_REJECT` /
`ORACLE_REJECT` / `RETRIEVAL_MISS` / `REPEATED_OUTPUT` / `STAGNATION` /
`RATE_LIMIT` / `NETWORK` / `BUDGET_EXHAUSTED` / `ENVIRONMENT` /
`CONFIGURATION_BLOCKED` / `UNKNOWN`。

### 4.1 F4：凭证字段递归剥离（`make_event.detail`）

`detail` 在 `public_feedback` 投影之外，再经 `_strip_credentials`（`data_factory/supervisor_events.py:214`）
**递归剥离凭证字段**：大小写不敏感匹配 `_CREDENTIAL_KEYS`（`data_factory/supervisor_events.py:208`）：
`api_key` / `apikey` / `password` / `authorization` / `access_token` /
`refresh_token` / `private_key` / `secret` / `credential` / `credentials`，
覆盖嵌套 dict 与 list/tuple；非凭证字段原样保留；Oracle 私有字段剥离保持
（`public_feedback` 原逻辑不变）。

## 5. 检测规则与默认阈值（`detect_anomalies`，`DEFAULT_RULES`）

确定性触发，纯函数（不调模型、不发网络、不改入参）。阈值走参数，
缺失或非正整数静默回退默认。**对输入排列稳定**：同一事件集任意排列，输出异常
列表完全相同（`evidence_event_ids` 按 event_id 固定排序；异常列表按 kind 序 +
scope + 最小证据 id 全序排序；STAGNATION 的 attempt 序列按 attempt_id 确定性排序，
不依赖输入排列）。

| kind | 触发规则 | 默认阈值 | disposition |
|---|---|---|---|
| `REPEATED_ERROR` | 同 task 同 category 达阈值（retrieval/oracle 由专门检测器处理；**四类机械 category 亦排除**，F2） | `repeat_threshold=3` | `escalate_candidate` |
| `STAGNATION` | 同 task **按不同 attempt_id 去重**（同一 attempt 多 stage 只算一次）；`workspace_revision=None` 为未知，不计数、不触发、并打断当前连续段；仅连续不同 attempt 的**非空** revision 相同且达窗口才触发；`count` = 不同 attempt 数（F3） | `stagnation_window=3` | `escalate_candidate` |
| `RETRIEVAL_REPEATED_FAILURE` | 同 task `RETRIEVAL_MISS` 达阈值 | `retrieval_threshold=3` | `deterministic` |
| `ORACLE_REPEATED_REJECT` | 同 task `ORACLE_REJECT` 达阈值 | `oracle_reject_threshold=3` | `escalate_candidate` |
| `CROSS_TASK_SYSTEMIC` | 同 category 跨 ≥ 阈值的**不同** task（**四类机械 category 排除**，F2） | `cross_task_threshold=3` | `human` |
| `RATE_LIMIT` / `NETWORK` / `BUDGET` / `ENVIRONMENT` | 出现对应机械 category 事件即聚合；机械异常**只产生各自 kind**，恒 `deterministic`（F2） | 计数 ≥1 | `deterministic`（恒） |

每条异常：`{kind, scope{batch_id/task_id/attempt_id 可空}, evidence_event_ids[],
count, disposition, detail}`；`evidence_event_ids` 为 `digest(event)`（与 `record_event`
的 record_id 一致，可直接回查 Store），**固定按 event_id 排序**；输出按上述全序排序。

## 6. disposition 口径

- **`deterministic`（确定性程序可处理，不升级高级模型、不转人工）**：`RATE_LIMIT`、
  `NETWORK`、`BUDGET`、`ENVIRONMENT`（机械异常，退避/重试/挂起/复位即可；重复与跨
  任务均不升级为 `REPEATED_ERROR` / `CROSS_TASK_SYSTEMIC`，F2）以及
  `RETRIEVAL_REPEATED_FAILURE`（检索是确定性程序，失败走确定性回退）。
- **`escalate_candidate`（复杂异常，可升级高级模型诊断）**：`REPEATED_ERROR`、
  `STAGNATION`、`ORACLE_REPEATED_REJECT`。
- **`human`（需人工研究/权限决策）**：`CROSS_TASK_SYSTEMIC`（跨任务系统性问题；
  机械异常不入此类，F2）。

口径遵循工单原则：确定性程序优先、普通模型常规生产、高级模型处理复杂异常、
人工负责研究与权限决策；**确定性可处理异常不升级高级模型**（在 `disposition` 标注）。

## 7. 模拟数据标注与准入

- 全部测试与示例数据为 **模拟/fixture（simulated）**，运行于隔离临时 Store
  （`tempfile.TemporaryDirectory`），**不污染真实 Store**，不发真实网络/教师调用。
- `training_eligible` 恒 `False`：本模块产物**不计正式生产**、非正式训练输入；
  正式导出/训练准入保持关闭。
- 本单未改动 coverage 口径、冻结 wire、Validator/Oracle 标准、历史证据或保留集；
  未读 `configs/.env`、未打印任何密钥值。
- **flatten 红线（F5，修正后如实记录）**：初版模块私有函数名为 `_flatten_str`，
  初版报告“已 grep 自查零命中”的表述与当时实际不符（见 §10 更正记录）。
  本修复轮已改名 `_collect_text`；复验 `rg -n 'flatten|chain|from_iterable'
  data_factory/supervisor_events.py` **0 命中**（实测，exit=1）。生产代码无其他
  试点函数硬编码；未擅自批准任何 Primitive。

## 8. 测试改动清单

- **既有（27 项，全部保留，未改动任何断言）**：`make_event` 必填校验与 detail
  私有字段剥离；record/load 往返、幂等 duplicate、不污染其他 channel、共享 channel
  按 version 隔离、缺失 timestamp 排后；`classify_failure` 各映射（含
  429→`RATE_LIMIT`、未知→`UNKNOWN`）；`detect_anomalies` 单次失败无异常、重复同类
  触发 `REPEATED_ERROR`、停滞触发 `STAGNATION`、检索反复失败、多次 Oracle 拒绝、
  跨任务 `CROSS_TASK_SYSTEMIC`、机械异常 disposition=`deterministic`、阈值可配置、
  纯函数不改入参、同输入同输出。
- **新增（9 项，F1–F5 修复配套）**：
  1. `MakeEventCase.test_detail_credential_fields_stripped_recursively`（F4：嵌套 dict/list 凭证字段、大小写变体不出现在 `make_event` 返回对象，非凭证字段保留，Oracle 字段仍剥离）
  2. `ClassifyFailureCase.test_default_envelope_text_overrides_default_category`（F1：用真实 `common/feedback.failure()` 默认信封构造预算/检索/超时三例，断言 `BUDGET_EXHAUSTED` / `RETRIEVAL_MISS` / `NETWORK`）
  3. `ClassifyFailureCase.test_explicit_non_default_category_not_overridden_by_text`（F1：显式非默认精确 category 不被文本覆盖）
  4. `DetectAnomaliesCase.test_mechanical_repeats_do_not_repeat_or_escalate`（F2：RATE_LIMIT/NETWORK/BUDGET_EXHAUSTED/ENVIRONMENT 四类同 task 连 3 次，无 `REPEATED_ERROR`/`CROSS_TASK_SYSTEMIC`，全部 disposition=`deterministic`）
  5. `DetectAnomaliesCase.test_mechanical_cross_task_not_systemic`（F2：四类跨 3 个 task，无 `CROSS_TASK_SYSTEMIC`/`human`）
  6. `DetectAnomaliesCase.test_stagnation_single_attempt_multiple_stages_not_triggered`（F3：单 attempt 三 stage 不触发）
  7. `DetectAnomaliesCase.test_stagnation_unknown_revision_not_counted`（F3：3 个不同 attempt 且 revision 全 `None` 不触发）
  8. `DetectAnomaliesCase.test_stagnation_count_is_distinct_attempts`（F3：3 个不同 attempt 同 revision 触发，`count`=3）
  9. `DetectAnomaliesCase.test_result_stable_under_permutation`（附带项：同一 13 事件集 3 种排列（反转/轮转/隔位重排）输出异常列表完全相同，含 REPEATED_ERROR/STAGNATION/ORACLE_REPEATED_REJECT/RATE_LIMIT 混合）
- **跳过 / 放宽**：无。未改动任何既有测试；未放宽、未删除任何既有断言；无既有用例与修复口径冲突。

## 9. 验收（本单 targets 自检，2026-12-14 修复轮实测）

- 常模：`.venv-df/bin/python -m unittest tests.test_supervisor_events` → **Ran 36, OK**（skipped=0）。
- `-O` 模：`.venv-df/bin/python -O -m unittest tests.test_supervisor_events` → **Ran 36, OK**（skipped=0）。
- 语法：`.venv-df/bin/python -m py_compile` 两个改动 Python 文件均通过。
- F5 自查：`rg -n 'flatten|chain|from_iterable' data_factory/supervisor_events.py` → **0 命中**（实测）。
- 范围自查：`git status --porcelain` 仅本单 3 个未跟踪文件；无其他改动。
- 全量双模 + D1/D2 + 冻结审计由验收窗口统一执行（本单不跑全量、不提交）。
- 验收窗口基线（工单给定，本单未复跑）：修复前 targets 27 OK（常模与 -O）；
  双模全量各 Ran 654 OK skipped=1（DF_T21 预期跳过）；D1/D2 6 OK；
  范围/网络/密钥门禁通过；失败仅功能契约 F1–F5。

### 需人工确认点
- 全量双模 / D1/D2 / 冻结审计在验收窗口复跑确认（本单受“不跑全量”约束未执行）。
- M2 及后续 Supervisor 单（前端观察/审核/控制、异常诊断闭环、自动恢复、质量审核）
  是否按本事件 schema 与 disposition 口径继续推进，待用户在后续工单拍板。
- 本单未写入 TODO.md 打勾/提交号（提交由验收窗口统一完成）。

## 10. 更正记录（2026-12-14 验收修复轮追加）

1. **F5 自查不实更正**：初版报告 §7 称“生产代码无 `flatten`/`chain`/`from_iterable`
   等试点名，已 grep 自查”。当时模块实际存在私有函数 `_flatten_str`（`classify_failure`
   的文本展开辅助），该自查结论与事实不符。已在本次修复中改名 `_collect_text`
   （现位于 `data_factory/supervisor_events.py:228`），并复验 grep 0 命中；
   本条以更正记录形式保留原结论的修正，不删改历史表述位置，§7 已同步为与实测一致的表述。
2. **F1 修复口径**：`classify_failure` 对真实 `common/feedback.failure` 默认信封
   （默认 `category='PROTOCOL_ERROR'`）原先直接回默认类，漏掉明确文本信号。
   现默认类的预算/检索/超时文本信号分别覆盖为 `BUDGET_EXHAUSTED` /
   `RETRIEVAL_MISS` / `NETWORK`；显式非默认精确 category 不被文本覆盖；
   429/rate-limit 保持最高优先级。
3. **F2 修复口径**：`RATE_LIMIT` / `NETWORK` / `BUDGET_EXHAUSTED` / `ENVIRONMENT`
   四类机械异常同时排除于 `REPEATED_ERROR` 与 `CROSS_TASK_SYSTEMIC` 分组之外，
   只产生各自 kind 且 disposition 恒 `deterministic`。
4. **F3 修复口径**：`STAGNATION` 改按不同 `attempt_id` 去重计算（同一 attempt 多
   stage 只算一次）；`workspace_revision=None` 视为未知（不计数、不触发、打断
   连续段）；`count` 为不同 attempt 数。
5. **F4 修复口径**：`make_event` 的 `detail` 在 `public_feedback` 投影之外增加
   `_strip_credentials` 递归剥离（大小写不敏感，含嵌套 dict/list，字段集见 §4.1）。
6. **附带稳定性修复**：`detect_anomalies` 输出对输入排列稳定——`evidence_event_ids`
   按 event_id 排序、异常列表全序排序、STAGNATION 的 attempt 序列按 attempt_id
   确定性排序。
