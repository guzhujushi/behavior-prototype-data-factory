# Supervisor M2 — 免费高级模型诊断接口（实现报告）

- 报告文件名按工单列名（SUPERVISOR_M2_DIAGNOSIS_20261214.md）；本单实际执行与自检日期 2026-12-15。
- 前置：`df-sup-m1-events` 已 PASS（本单 2026-12-15 复核：`tests.test_supervisor_events` → Ran 36, OK）。

## 结论（先行）

- M2 交付 3 个新文件：`data_factory/supervisor_diagnosis.py`（路由只读核对 /
  独立上限 / 确定性升级判定 / 结构化诊断 / 轨迹来源标注）、
  `tests/test_supervisor_diagnosis.py`（37 项：初版 34 项 + 修复轮新增 3 项回归，
  模拟模型 + 隔离临时 Store，双模全绿）、本报告。
  未改动任何既有文件，`configs/` 零改动，未读 `configs/` 下 env 文件、未打印任何密钥值。
  初版报告的 F1（human 处置优先）与 F2（tuple 内嵌私有字段）缺陷已就地修复，详见
  文末「更正记录」。
- 免费通道只读核对：诊断路由 `routing.high_level_decomposition → reasoning`（university，
  `paid=false`）存在且免费；付费 provider `precision`（deepseek，`paid=true`）未被任何
  routing 条目引用；`paid_provider_enabled=false`、`max_paid_budget=0`。
  即 `check_supervisor_route(现行 config) → status=PASS`。
- **模型身份 = unverified**：配置无字面 `model` 字段，模型值来自环境变量
  `UNIVERSITY_MODEL`（值在 env 文件内，本单不读）；本单读取范围（工单列明文件 +
  已引用报告文档）内未找到 B8 探针（学校 deepseek-chat 直接调用）的执行结果记录，
  仓库其他位置是否存在探针记录未核实（无探针结果只能说明未核实，不得推断仓库
  历史报告无任何模型调用记录）。未核实项如实列明（§1），不编造、不猜。
- 本单**未发生任何真实模型/网络调用**；`diagnose_fn` 由测试注入模拟模型
  （`simulated=true` 如实标注）。真实通道（学校免费 reasoning provider）待用户批准后
  才注入。**未自动启用付费 precision fallback；无隐藏重试；无无限升级（独立上限）；
  不自动切付费。** `training_eligible` 恒 `False`，训练准入与正式导出保持关闭。
- 接管执行归 M3：本单只产出诊断与建议结构（`takeover_recommended` 字段），不执行接管。
- 全量双模 / D1/D2 / 冻结审计由验收窗口执行（本单受“不跑全量”约束未跑）。

## 1. 免费通道核实结果（只读核对：配置 / 文档 / 既有探针记录）

| 项 | 结论 | 证据（文件 + 符号/位置） |
|---|---|---|
| 诊断路由目标 | `high_level_decomposition → reasoning`（university 免费通道） | `configs/data_factory.json` `routing`（L40–45）+ `providers.reasoning`（L25–31，`"paid": false`） |
| 付费 provider 未被路由 | `precision`（deepseek，`"paid": true`）未被任何 routing 条目引用 | `configs/data_factory.json` `providers.precision`（L32–38）对照 `routing`（L40–45） |
| 付费开关关闭 | `paid_provider_enabled=false`、`max_paid_budget=0` | `configs/data_factory.json` L3–4 |
| 模型身份（DeepSeek V4.1 Flash） | **unverified**：配置无字面 `model`，值来自 env 变量 `UNIVERSITY_MODEL`（变量名在配置结构中存在，值未读） | `configs/data_factory.json` `providers.reasoning.model_env`（L27）；`docs/decisions.md` 12-11 B8 行只记录了探针**决定**（“走一次学校 deepseek-chat 直接调用，实测取证”，用户委托 Muse 决定），**未找到探针执行结果报告** |
| 既有探针记录 | 本单读取范围内未找到 B8 探针执行记录（仓库其他位置是否存在未核实，不作推断）；M0 报告“本单未开 network、未发真实教师/网络调用”是 M0 单自身的表述，不代表全仓库历史记录 | `reports/data_factory/SUPERVISOR_M0_TRIAL_ENTRY_20261214.md` 结论段；`reports/data_factory/P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md` 的 “DeepSeek” 指撰写模型，非通道探针（勿混） |
| 接口兼容性（native tools / structured 信封实际行为） | **unverified**：本单读取范围内未找到 B8 探针执行记录 | 同上（仓库其他位置是否存在真实调用记录未核实） |
| 免费通道限流阈值 / 额度值 | **unverified**：不编造数字 | `reports/data_factory/SUPERVISOR_M0_TRIAL_ENTRY_20261214.md`：“学校免费通道具体限流阈值与额度值未证实，不编造数字” |

`check_supervisor_route` 对现行 config 的返回（测试钉死）：
`status=PASS`、`provider=reasoning`、`model_identity=unverified`，
`unverified_items` 如实列明（无字面 model 字段 / 模型值来自 `UNIVERSITY_MODEL` 只核变量名 /
接口兼容性未经真实调用核实）。付费 provider 被路由、`max_paid_budget>0`、
`paid_provider_enabled=true`、目标 provider 缺失 → `BLOCKED`。
函数不读 env 文件、不读 env 值（测试用哨兵环境变量值断言其不出现在返回中）。

## 2. 独立路由与共享预算账本口径

- **独立逻辑路由**：诊断复用既有 `routing.high_level_decomposition`（高级模型角色，
  与教师高层分解同一 provider 角色，不新增 provider）；`check_supervisor_route`
  只做只读核对，不改路由、不切路由、不启用付费。
- **共享真实预算**：`diagnose` 调用前经 `teacher_budget.ModelBudget.reserve`
  （attempt_id = `supervisor-diagnosis:` + `digest(投影后 context)`）预留；
  预留与 HTTP ledger 共享 `max_total_calls`（`ModelBudget.reserve` L12–35、
  ledger `COUNT(*)`），与普通教师共用同一真实账本、不双计、不另建账本；
  预留被拒（含“同一 context 已预留、不自动重采样”）则**不调用** diagnose_fn，
  返回转人工建议。
- **Supervisor 独立上限（第二层）**：`SupervisorLimits` 的次数/Token/秒/冷却/失败
  上限是纯状态、独立于共享账本（不写 Store、不占 `max_total_calls` 计数），
  只约束“高级诊断”这一行为，超限一律拒绝并给转人工建议。

## 3. 升级流程（文字流程图）

```
生产失败事件（M1 make_event / classify_failure，disposition 已分三类）
        │
        ▼
M1 detect_anomalies（确定性检测，本单复用不改）
        │
   ┌────┴──────────────────────────────────┐
   ▼                                       ▼
disposition=deterministic               disposition=escalate_candidate
（429/RATE_LIMIT、NETWORK、BUDGET、        （REPEATED_ERROR / STAGNATION /
 ENVIRONMENT）                              ORACLE_REPEATED_REJECT）
   │                                       │
   │ 确定性程序处理                        ▼
   │ （退避/延迟/复位，不花 AI 调用）   should_escalate（纯函数；模型不决定自己是否被调用）
   ▼                                       │
   回生产                              ┌────┴─────────────────┐
                                       ▼                     ▼
                          未超 SupervisorLimits      超限 / 冷却中
                                       │             不升级，标转人工
                                       ▼
                          diagnose：public_feedback 投影（剥 Oracle/凭证）
                          → ModelBudget.reserve（共享真实账本）
                          → 注入诊断模型（本单=模拟，simulated=true）
                                       │
                        ┌──────────────┼──────────────────────┐
                        ▼              ▼                      ▼
                 结构化诊断         调用抛错/结构非法      预算或上限预留被拒
                 root_cause / 建议 /  无隐藏重试 →          diagnose_fn 未调用
                 takeover_recommended  失败诊断 + 转人工    → 转人工
                        │
                        ▼
                 原教师继续生产（轨迹 source 标注 teacher / supervisor_diagnosis）
                        │ 仍失败
                        ▼
                 有限接管（须独立授权 + 剩余预算内；执行归 M3，
                 本单只产出诊断与建议结构）
                        │ 无法恢复
                        ▼
                 隔离 / 暂停 / 转人工（CROSS_TASK_SYSTEMIC 直接转人工，不经 AI 升级）
```

## 4. Supervisor 独立上限（SupervisorLimits）

- 五独立上限：`max_calls` / `max_tokens` / `max_seconds` / `cooldown_seconds` /
  `max_failures`；配置优先（显式构造参数 > config dict 平铺键或 `supervisor` 段 >
  `DEFAULT_LIMITS`），缺失静默走默认，不憋流程（`_resolve_cap` L197）。
- 现行默认（`DEFAULT_LIMITS` L59）：3 次 / 32000 token / 1800 秒总时长 /
  600 秒冷却 / 2 次失败；均可配置覆盖，未写死进流程。
- `check(state, *, now)` 纯读（L249）；`record(state, outcome)` 纯状态变换、
  不修改入参（L259 → `_record_state` L319）；**不读墙钟**，`now` 与所有时间戳
  由调用方注入（注入值缺失时时间类检查如实不启用，计数器类检查始终生效）。
- 上限嵌入 `initial_state()`（L234），`should_escalate` / `diagnose` 凭 state
  单独即可门禁；判定单一真源 `_gate`（L281）。
- 超限/冷却拒绝一律带转人工建议（reason 文案含 "handoff to human"）。

## 5. 轨迹来源标注口径（label_trajectory，L586）

- 五种 source：`teacher` / `supervisor_diagnosis` / `supervisor_takeover` /
  `deterministic_tool` / `human`；逐段标注，缺 source 或 source 非法 → `ValueError`
  （不猜、不给默认值）。
- 接管段（`takeover: true` 或 `takeover_by: 'supervisor'`）必须标
  `supervisor_takeover`；误标 `teacher`（或其他任何 source）→ `ValueError`
  ——高级模型修复不冒充原教师独立完成。
- 原始字段（原始失败、原教师动作、Validator 反馈、Supervisor 诊断、修正动作、
  独立验证、模型身份与实际成本、接管交还边界）原样保留在返回副本中；
  输入不被修改。`training_eligible` 恒 `False`。

## 6. 对 BIR/BCS 机制的改动

- **无**。本单只新增一个只读/结构化判定模块与测试：不改 BIR v0.2 / BCS v0.1 /
  Primitive v0.2 冻结协议；不改 validator / Oracle / wire / coverage 口径；
  不改 `configs/` 任何字段；不动 M1 `supervisor_events`（只调用复用）。

## 7. 改动清单

| 文件:行号 | 一句话 |
|---|---|
| `data_factory/supervisor_diagnosis.py:43` | `DIAGNOSIS_VERSION`（诊断结构版本 `supervisor-diagnosis-v1`） |
| `data_factory/supervisor_diagnosis.py:46` | `TRAJECTORY_SOURCES`（五种轨迹来源） |
| `data_factory/supervisor_diagnosis.py:59` | `DEFAULT_LIMITS`（独立上限默认值，可配置覆盖） |
| `data_factory/supervisor_diagnosis.py:76` | `_strip_credentials`（诊断 context 的凭证字段递归剥离，大小写不敏感，覆盖 dict/list/tuple） |
| `data_factory/supervisor_diagnosis.py:95` | `_ORACLE_PRIVATE_KEYS` + `_strip_oracle_private`（修 F2：私有 Oracle 字段递归剥离，补齐 `public_feedback` 不递归 tuple 的缺口，键集合与 common/feedback 一致；不修改 common/feedback.py） |
| `data_factory/supervisor_diagnosis.py:115` | `check_supervisor_route`（诊断路由只读核对；PASS/BLOCKED + 模型身份 + 未核实项） |
| `data_factory/supervisor_diagnosis.py:212` | `SupervisorLimits`（独立上限；config-first；check/record 纯状态；不读墙钟） |
| `data_factory/supervisor_diagnosis.py:281` | `_gate`（次数/Token/秒/冷却/失败门禁单一真源，超限带转人工建议） |
| `data_factory/supervisor_diagnosis.py:350` | `should_escalate`（确定性升级判定；修 F1：human 处置最高优先、在 SupervisorLimits 门禁之前判定，与候选异常并存仍不升级；机械异常不升级、超限/冷却转人工） |
| `data_factory/supervisor_diagnosis.py:502` | `diagnose`（投影 → 预留 → 注入诊断 → 结构化诊断；被拒不调用；抛错/非法不隐藏重试；投影递归覆盖 tuple 内嵌私有/凭证字段） |
| `data_factory/supervisor_diagnosis.py:586` | `label_trajectory`（逐段来源标注；接管段误标 teacher 抛 ValueError） |
| `tests/test_supervisor_diagnosis.py` | 34 项 unittest（模拟模型 + 隔离临时 Store；新增，未改既有测试） |
| `reports/data_factory/SUPERVISOR_M2_DIAGNOSIS_20261214.md` | 本报告 |

## 8. 测试改动清单

- **新增** `tests/test_supervisor_diagnosis.py`，37 项（6 个 TestCase；初版 34 项
  + 修复轮新增 3 项回归）：
  - `CheckRouteCase`（7）：现行 config PASS + unverified 项如实列明（哨兵 env 值
    断言不泄漏）；付费 provider 被路由 / 其他路由指向付费 / `max_paid_budget>0` /
    `paid_provider_enabled=true` / 目标 provider 缺失 → BLOCKED；配置含字面
    `model` → verified。
  - `ShouldEscalateCase`（9）：单次普通失败不升级；429/预算机械异常不升级
    （disposition=deterministic）；REPEATED_ERROR 升级；STAGNATION 升级；
    超限不升级转人工；冷却中不升级转人工；CROSS_TASK_SYSTEMIC 直接转人工不经 AI；
    【修复新增】混合异常 REPEATED_ERROR（escalate_candidate）+ CROSS_TASK_SYSTEMIC
    （human）两种输入顺序各一，断言 escalate=False、reason 含转人工语义、
    anomaly_kinds 完整列出全部 kind；
    【修复新增】混合异常与超限状态并存，断言 human 判定先于独立上限门禁
    （reason 不是门禁拒绝文案）。
  - `SupervisorLimitsCase`（6）：次数/失败/Token 上限生效；冷却窗口边界；
    config-first 与默认回退；record 纯（不改入参）。
  - `DiagnoseCase`（8）：模拟诊断成功返回结构化结果且 `simulated=True`；
    context 私有字段（oracle_ref/hidden_tests/expected_results/
    reference_implementation/api_key/Authorization）被剥离后才传入（模拟函数内
    捕获断言）；【修复新增】tuple 内嵌私有字段（hidden_tests/oracle_ref/
    api_key/expected_results/password/secret/credentials，含多层嵌套 tuple）
    不传给 diagnose_fn、公开字段保留、tuple 仍为 tuple、原 context 未被修改；
    `ModelBudget.reserve` 被拒时不调用 diagnose_fn；抛错不重试
    （恰好 1 次调用）且转人工；结构非法不重试；独立上限门禁拦在调用前；
    纯字符串返回按 UNKNOWN 如实处理。
  - `LabelTrajectoryCase`（6）：五类来源标注与原始字段保留（含交还边界字段）；
    接管段误标 teacher / 误标其他来源 → ValueError；缺 source / 非法 source /
    非 dict 段 → ValueError；输入不被修改。
  - `ModuleGuardCase`（1）：生产模块源码无 `import os` / `os.environ` / 网络库 /
    env 文件读取串 / 试点函数名（flatten、chain、from_iterable）命中。
- **跳过**：无。**放宽**：无。未改动、未删除任何既有测试与既有断言。
- 全部用例离线：无网络、无真实模型调用、无真实 Store（隔离临时 Store）、
  不读 env 文件。

## 9. 验收（本单 targets 自检，2026-12-15 实测）

- 语法：`.venv-df/bin/python -m py_compile data_factory/supervisor_diagnosis.py
  tests/test_supervisor_diagnosis.py` → 通过。
- 常模：`.venv-df/bin/python -m unittest tests.test_supervisor_diagnosis` →
  **Ran 34, OK**（skipped=0）。
- `-O` 模：`.venv-df/bin/python -O -m unittest tests.test_supervisor_diagnosis` →
  **Ran 34, OK**（skipped=0）。
- 前置复核：`.venv-df/bin/python -m unittest tests.test_supervisor_events` →
  **Ran 36, OK**（df-sup-m1-events PASS）。
- 硬编码自查：`rg -n 'flatten|chain|from_iterable' data_factory/supervisor_diagnosis.py`
  → 生产模块 0 命中（测试文件中的命中是守卫断言串本身，非生产代码）。
- 范围自查：`git status --porcelain` 仅本单 3 个新文件（本报告 + 2 个代码/测试文件）。
- 全量双模 + D1/D2 + 冻结审计由验收窗口统一执行（本单受“不跑全量”约束未执行）。

### 9b. 修复轮自检（2026-12-15 验收 FAIL 就地修后实测）

- 语法：`.venv-df/bin/python -m py_compile data_factory/supervisor_diagnosis.py
  tests/test_supervisor_diagnosis.py` → 通过。
- 常模：`.venv-df/bin/python -m unittest tests.test_supervisor_diagnosis` →
  **Ran 37, OK**（skipped=0）。
- `-O` 模：`.venv-df/bin/python -O -m unittest tests.test_supervisor_diagnosis` →
  **Ran 37, OK**（skipped=0）。
- 爆炸半径自查：`rg -l 'supervisor_diagnosis'`（排除本单 3 文件 / reports / tmp）
  → 0 命中，无其他文件引用本模块。
- 全量双模 + D1/D2 + 冻结审计由验收窗口复跑确认（本单受“不跑全量”约束未复跑）。

## 10. 需人工确认点

1. **真实调用等用户批准**：本单全部诊断均为模拟完成（`simulated=true` 如实标注）。
   批准前请用户决定：a) 批准 B8 探针（学校 deepseek-chat 一次直接调用，实测取证
   模型身份与接口兼容）；或 b) 暂维持模拟口径，未核实项保持 unverified。
2. 未核实项清单（模型身份 DeepSeek V4.1 Flash / 免费通道限流与额度 /
   接口兼容性）在真实探针或用户确证前维持 unverified，不编造。
3. `SupervisorLimits` 默认值（3 次 / 32000 token / 1800 秒 / 600 秒冷却 / 2 次失败）
   若与预期不符，经 `config['supervisor']` 覆盖或另行拍板（本单未改 `configs/`）。
4. 全量双模 / D1/D2 / 冻结审计由验收窗口复跑确认（本单未跑全量、未提交）。
5. 更正：allowed.txt 实际位于 `tmp/data-factory-dev/df-sup-m2-diagnosis/allowed.txt`
   （3 行，恰为本单 3 个文件路径）。初版报告“在工作区未找到”的表述不实
   （当时未做该查找），本轮更正；本单执行的 3 文件范围与 allowed.txt 一致。
6. M3 接管执行（独立授权 + 剩余预算内有限接管）不在本单范围，待 M3 工单。

## 11. 更正记录（2026-12-15，验收 FAIL 就地修）

本节按“历史报告只追加、不重写”约定追加；正文（结论 / §1 / §4 / §5 / §7 / §8 / §9 /
§10）已在本轮同步修正为与证据一致的表述，被更正的原表述逐条列于 §11.3 备查。

### 11.1 F1（阻断缺陷）：should_escalate 中 human 处置必须优先于 escalate_candidate

- 缺陷：初版实现只在 `if not candidate_kinds:` 分支内检查 human，导致
  CROSS_TASK_SYSTEMIC（disposition=human）与 REPEATED_ERROR
  （disposition=escalate_candidate）等候选异常并存时仍返回 escalate=True，
  违反模块自身 docstring「human disposition never escalates to the AI」
  与本报告 §3「CROSS_TASK_SYSTEMIC 直接转人工，不经 AI 升级」。
- 修复口径（`data_factory/supervisor_diagnosis.py` `should_escalate` L350）：
  只要 anomalies 中存在 disposition=human 的异常，无论同时存在
  escalate_candidate / deterministic / 普通失败，一律返回 escalate=False，
  reason 明确转人工（handoff to human），anomaly_kinds 仍完整列出全部 kind；
  该优先判定位于 SupervisorLimits gate（`_gate` L281）之前——human 转人工
  既不消耗也不依赖 AI 额度判定。
- 回归测试（新增 2 项，`tests/test_supervisor_diagnosis.py`
  `ShouldEscalateCase`）：`test_human_precedence_over_escalate_candidate`
  （混合异常两种输入顺序各一，断言 escalate=False、reason 含
  handoff to human、anomaly_kinds 完整列出两种 kind）；
  `test_human_precedence_before_limits_gate`（混合异常与超 max_calls 状态并存，
  断言 human 判定不被上限门禁拦截，reason 非门禁拒绝文案）。
  原有单 human、单候选、机械异常、超限/冷却用例全部原样通过，未改弱。

### 11.2 F2（附加边界缺陷）：diagnose 的 context 投影必须剥离 tuple 内嵌私有字段

- 缺陷：`common/feedback.public_feedback` 只递归 dict/list、对 tuple 整体
  透传；`_strip_credentials` 只剥凭证键。`{'tuple': ({'hidden_tests': [...]},)}`
  这类 context 传给 diagnose_fn 时私有字段仍在。
- 修复口径（`data_factory/supervisor_diagnosis.py` `_ORACLE_PRIVATE_KEYS` L95 /
  `_strip_oracle_private` L101 / `diagnose` L502）：在 supervisor_diagnosis.py
  内补递归投影（**不修改 common/feedback.py**），覆盖 dict/list/tuple，在任意
  嵌套层级、tuple 内嵌 dict 均剥离：私有 Oracle 字段（oracle_ref / oracle_cases /
  hidden_tests / reference_implementation / expected_results，与
  common/feedback 的键集合一致）与凭证字段（大小写不敏感：api_key / apikey /
  password / authorization / access_token / refresh_token / private_key /
  secret / credential / credentials）；非私有字段与结构（tuple 仍为 tuple）
  保持不变；输入 context 不被修改。set/frozenset 不处理（原样透传）：Python
  set 只能含可哈希元素，dict/list 不可哈希，私有/凭证 dict 字段无法藏于
  set 内，原样透传是确定的。
- 回归测试（新增 1 项，`DiagnoseCase`）：
  `test_context_projection_strips_private_fields_inside_tuples`
  （tuple 内嵌 hidden_tests/oracle_ref/api_key/expected_results，多层嵌套
  tuple 内嵌 password/secret，list 内嵌 credentials；在模拟 diagnose_fn 内
  捕获断言投影无上述键、公开字段保留、tuple 类型保持、原 context 未被修改）。

### 11.3 报告表述更正（逐处核对证据）

1. 初版结论称「仓库内未找到 B8 探针（学校 deepseek-chat 直接调用）的执行
   结果记录」、§1「既有探针记录」行称「仓库内无 B8 探针执行记录」。更正为：
   「本单读取范围（工单列明文件 + 已引用报告文档）内未找到 B8 探针执行记录；
   仓库其他位置是否存在未核实」。理由：本单受“不全仓搜索”约束，无专项探针
   结果只能说明未核实，不得推断仓库历史报告无任何模型调用记录；M0 报告
   「本单未开 network、未发真实教师/网络调用」是 M0 单自身的表述，不作为
   全仓库历史依据。`model_identity=unverified` 与未核实项清单保持如实。
2. 初版 §10 第 5 项称「allowed.txt 在工作区未找到（与 M0 单同一情况）」。
   更正：allowed.txt 实际位于 `tmp/data-factory-dev/df-sup-m2-diagnosis/allowed.txt`
   （3 行，恰为本单 3 个文件路径）；初版表述不实（当时未做该查找），本轮更正。
3. §7 改动清单与 §4/§5 的行号引用已同步更新为修复后的实际行号
   （`_resolve_cap` L197、`initial_state` L234、`check` L249、`record` L259、
   `_gate` L281、`_record_state` L319、`should_escalate` L350、`diagnose` L502、
   `label_trajectory` L586 等，均按修复后文件实测）。
4. 测试项数 34 → 37（新增 3 项回归，见 §11.1 / §11.2）；targets 实测数字
   见 §9b（常模与 -O 模各 Ran 37, OK, skipped=0，2026-12-15 实测）。
