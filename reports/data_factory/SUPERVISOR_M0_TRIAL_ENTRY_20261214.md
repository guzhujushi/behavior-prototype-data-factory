# M0 试生产入口与预算核实报告（工单 09，M0 里程碑）

- 日期：2026-12-14
- 范围：只做“真实试生产入口与预算核实、启动前准备与机械判定复核”。
  **本单未开 network、未注入批准、未发真实教师/网络调用、未改 `configs/`**；
  真实调用等用户三项拍板后另行启动（见“待用户三项拍板清单”）。
- 入口：`data_factory/supervisor_trial_entry.py::assess_trial_entry` /
  `build_launch_plan` / `main`；机械判定复用
  `data_factory/trial_readiness.py::assess_readiness`（b7f99b4 已落地），不另写检查逻辑。
- allowed.txt 说明：开工核对时仓库根目录及其上两级均无 `allowed.txt`（未找到）；
  本单正文逐项列明了 3 个文件，本单严格按列明的 3 个文件新建，未新建/改动其他任何文件。

## 结论（先行）

- 入口判定 **verdict = NO_GO**（现行 `configs/data_factory.json` +
  `configs/c1_first_batch_manifest.json`，`approved_manifests` 空，无 budget_snapshot）：
  - network-enabled = BLOCKED（`network_enabled=false`，须用户拍板开启）
  - manifest-approved = PENDING_USER（digest `2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc` 未批准，须用户批准并在启动时注入）
  - budget = UNVERIFIED（本单不读 Store，额度数字不编造；须用户拍板③后由调用方提供快照）
  - 其余 4 项 readiness PASS（manifest 有效、付费关闭、免费路由、批次预算相容、search 支出 0）
- 入口判定与 `trial_readiness.assess_readiness` **完全一致**：`readiness` 字段是
  `assess_readiness` 原样结果（同一函数调用，非复制检查逻辑），测试以同输入深度相等断言钉死。
- 预算核实：model 与 http 两条独立守卫均 UNVERIFIED（无快照）；口径同
  `teacher_budget.ModelBudget.reserve` 返回（model_reserved/model_limit/http_consumed/http_limit），
  两守卫独立、不双计。可核事实：`max_total_calls=20`，调用上界 = 10 题 × 1 × (0+1) = **10**，余量 10。
  学校免费通道具体限流阈值与额度值**未证实**，不编造数字。
- `training_eligible` 恒 False；付费、训练准入、正式导出全部保持关闭。
- 机械判定复核新发现（429 口径）：`common/client.py` 的 429 分支在重试预算耗尽时抛
  `ClientError`（RuntimeError，`common/client.py` L22），**不在** `run_batch` 每题 except 子句
  （KeyError/ValueError/TypeError/OSError，`teacher_batch.py` L144）内，故 429 失败题不记该题
  BLOCKED 行、异常上抛暂停本批次（批次级暂停）；同 run_id 恢复时未登记题续跑、已登记题跳过。
  上游层（teacher_harness 等）是否转换该错误类型：未证实（本单未读 teacher_harness.py）。

## 入口与预算核实表

判定规则：readiness 全项 PASS 且 budget 核实 PASS 且无待拍板项，才 GO。
现状实录：`.venv-df/bin/python -m data_factory.supervisor_trial_entry --config
configs/data_factory.json --manifest configs/c1_first_batch_manifest.json`，退出码 1，
verdict=NO_GO（输出为 canonical JSON，含 11 条入口守卫与 3 条待拍板项）。

| # | 项（id） | 状态 | 依据（config/启动注入/用户拍板） | 证据（文件 + 符号） | 谁来解 |
|---|---|---|---|---|---|
| 1 | manifest-valid | PASS | config（manifest 文件） | `configs/c1_first_batch_manifest.json`（version=c1-batch-v1、10 题 ID 唯一、行键 {id, task, base_revision, evaluator_ref}、task 过 public）；`trial_readiness.py::_check_manifest_valid` 镜像 `teacher_batch.py::run_batch` L85-94 | 无需动作（运行时守卫复核） |
| 2 | manifest-approved | **PENDING_USER** | 用户拍板 + 启动注入 | digest=2b33f9da…（`common/schema.py::digest`，sha256 over canonical）；live 守卫 `digest(manifest) not in approved_manifests` 即拒绝（`teacher_batch.py::run_batch` L96-97） | **用户**：显式批准 + 启动时注入 approved_manifests（本单不自批） |
| 3 | network-enabled | **BLOCKED**（入口守卫显示 PENDING_USER） | 用户拍板 | `configs/data_factory.json` `"network_enabled": false`；守卫 `cfg.get("network_enabled") is not True` 即拒绝（`teacher_batch.py::run_batch` L100-103） | **用户**：拍板开启（本单不改 configs/） |
| 4 | paid-closed | PASS | config | `paid_provider_enabled=false`、`max_paid_budget=0`（`configs/data_factory.json`）；守卫同句（`teacher_batch.py` L100-103） | 无需动作（维持付费关闭） |
| 5 | routing-free | PASS | config | `routing.high_level_decomposition="reasoning"`、`providers.reasoning.paid=false`（university，免费）；付费 provider `precision` 未被路由；守卫 `provider.get("paid") is not False` 即拒绝（`teacher_batch.py` L99-103） | 无需动作（维持免费路由） |
| 6 | batch-budget | PASS | config | `max_total_calls=20`、`timeout_seconds=360`；上界 = 10 × 1 × (0+1) = 10 ≤ 20，余量 10（`trial_readiness.py::_check_batch_budget`，有效传输重试 0 据 `ExplorationClient.__init__` 强制 `max_retries=0`，`trial_readiness.py` L26-28 注释）；HTTP 侧最终守卫 `common/client.py` L152-156（calls >= max_total_calls 抛 ClientError call budget exhausted） | 无需动作；若某题需 >1 call 由**用户**拍板上调 |
| 7 | search-money | PASS | config + 启动 limits | `configs/data_factory.json` 无 search 段，按守卫默认 0 计；守卫 `search.get("max_money", 0) != 0` 即拒绝（`teacher_batch.py` L107-108） | 无需动作；启动 limits 文件 search 段须维持 max_money=0 |
| 8 | budget model | **UNVERIFIED** | 启动前核实（调用方传快照） | `teacher_budget.py::ModelBudget.reserve` 返回口径（model_reserved/model_limit）；ModelBudget 是 Store 级机制，本单不读 Store，快照须由调用方提供 | **用户**拍板③ + 操作者提供快照 |
| 9 | budget http | **UNVERIFIED** | 启动前核实（调用方传快照） | `common/client.py` ledger 表（L152-156，与 ModelBudget 共享 max_total_calls，独立双守卫不双计，见 `ModelBudget.remaining` 注释） | 同上 |
| 10 | client-type-mode | UNVERIFIED（启动注入） | 启动注入 | live 守卫 `type(teacher) is not ExplorationClient or teacher.mode != "real"` 即拒绝（`teacher_batch.py` L96-97） | 操作者启动注入，现场确认 |
| 11 | no-transcripts | UNVERIFIED（启动注入） | 启动注入 | live 守卫 `transcripts is not None` 即拒绝（`teacher_batch.py` L96-97） | 操作者启动注入，现场确认 |
| 12 | same-store-client | UNVERIFIED（启动注入） | 启动注入（依赖拍板②） | live 守卫 `teacher.client.store.root != store.root` 即拒绝（`teacher_batch.py` L97） | 操作者启动注入，现场确认 |
| 13 | run-id-separate-store | UNVERIFIED（启动注入） | 启动注入 | `if not run_id or store.root.resolve() == vault.root.resolve(): raise`（`teacher_batch.py` L83-84） | 操作者启动注入，现场确认 |

## 与 trial_readiness 判定的一致性说明

- `assess_trial_entry` 的 `readiness` 字段是 `assess_readiness(config, manifest,
  approved_manifests=...)` 的**原样结果**：同一函数调用直接嵌入，检查逻辑零复制
  （本单新增代码中没有第二份 manifest/network/paid/routing/budget/search 判定）。
- 入口守卫清单中 7 条 config 侧守卫的状态**逐条继承**自 readiness 7 项
  （`supervisor_trial_entry.py::_entry_guards`）；唯一映射是 user_decision 项的
  BLOCKED 显示为 PENDING_USER（语义相同：须用户动作），其余状态原样。
- 入口 verdict 是 readiness verdict 的**更严超集**：readiness GO + budget PASS +
  无待拍板项 → GO；否则 NO_GO。现行 readiness NO_GO（network BLOCKED +
  manifest PENDING_USER）⇒ 入口必 NO_GO，二者一致。
- 一致性由测试钉死：`tests/test_supervisor_trial_entry.py::AssessCurrent.test_readiness_embedded_verbatim`
  断言 `entry['readiness'] == assess_readiness(同输入)`（深度相等）。

## 启动前准备清单（build_launch_plan 输出，verdict=NO_GO ⇒ executable=False）

计划为纯数据步骤，**不含任何可直接执行的 live 命令，不含任何写死的批准**
（测试断言计划文本不含 run_batch( / ExplorationClient( / python -m 等可执行串）。

| # | 步骤（id） | 谁 | 要点 |
|---|---|---|---|
| 1 | 配置变更：开启 network（config-change） | 用户 | `network_enabled` false→true，configs/ 变更是用户权限 |
| 2 | 批准注入：approved_manifests（approval-injection） | 用户拍板 + 操作者注入 | 用户批准 digest 后由操作者启动时注入（run_batch 参数或 CLI --approved-digest）；计划不自批 |
| 3 | 同 Store 免费客户端注入（same-store-client-injection） | 操作者 | ExplorationClient、mode=real、client.store.root 与运行 Store 同根、不传 transcripts；教师客户端强制 max_retries=0 |
| 4 | 预算预留（budget-reserve） | 机械 | `ModelBudget.reserve` 逐次预留（含失败请求）；HTTP 侧 ledger 最终守卫；共享 max_total_calls，独立双守卫不双计 |
| 5 | checkpoint 对账（checkpoint-reconcile） | 机械 | 同 run_id 恢复：已登记 job 不重跑，带 checkpoint_ref 的行先经 `runner_v012.audit_checkpoint` 审计；新 run_id 不复用旧 checkpoint |
| 6 | 失败隔离（failure-isolation） | 机械 | 每题独立 try/except：失败题记 BLOCKED（error_type+category），不盲目重发，异常值不入 Store |
| 7 | 429 暂停与同 run_id 恢复（429-pause-resume） | 操作者 + 机械 | 429 重试预算耗尽抛 ClientError（RuntimeError）→ 批次级暂停（失败题无行）；额度恢复后同 run_id 同 Store 续跑，未登记题继续、已登记题跳过；预算账本不重置；上游层是否转换错误类型：未证实 |

## 待用户三项拍板清单

1. **开启 network_enabled=true**
   - 要批什么：`configs/data_factory.json` 的 `network_enabled` 由 false 改为 true。
   - 批了之后谁注入什么：用户（或用户授权的执行者）修改 `configs/data_factory.json`；
     无需其他注入，readiness network-enabled 项即转 PASS。
   - 不批则停在哪：入口停在 NO_GO（network-enabled BLOCKED），任何 live 启动都会被
     `run_batch` live 守卫拒绝；离线 fixture 通道不受影响。
2. **批准 C1 manifest digest 并注入同 Store 免费客户端**
   - 要批什么：显式批准现行 C1 manifest digest
     `2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc`
     （10 题，version=c1-batch-v1）。
   - 批了之后谁注入什么：操作者于启动时把该 digest 注入 `approved_manifests`
     （run_batch 参数或 CLI --approved-digest），并同时注入 mode=real、
     client.store.root 与运行 Store 根相同的学校免费客户端（不传 transcripts）。
   - 不批则停在哪：manifest-approved 保持 PENDING_USER，live 守卫
     `digest(manifest) not in approved_manifests` 拒绝；本单及后续 M0 工作只做离线核实。
3. **确认学校免费通道额度**
   - 要批什么：确认学校免费通道（routing 目标 `reasoning`/university）可用，且额度足以
     覆盖本批调用上界（10 次调用，每题一次；具体额度值未证实，须用户核实）。
   - 批了之后谁注入什么：用户提供确认依据；操作者/调用方提供当前 Store 的
     budget_snapshot（键 model_reserved/model_limit/http_consumed/http_limit，口径同
     `ModelBudget.reserve` 返回），入口预算项由 UNVERIFIED 转 PASS。
   - 不批则停在哪：budget 保持 UNVERIFIED（若快照超限则 EXCEEDED），M0 verdict 停在
     NO_GO；额度不足仍启动将触发 429 或预算耗尽（common/client ledger 与 ModelBudget 双守卫）。

## 额度与预算：可核事实与风险口径

- 可核事实：`max_total_calls=20`（`configs/data_factory.json`）；调用上界 = 10 × 1 × (0+1) = 10，
  余量 10（`trial_readiness.py` 上界公式，有效传输重试 0）；`timeout_seconds=360`。
- 双守卫不双计：`ModelBudget.reserve` 在 Store 内做 model 侧预留（`teacher_budget.py`），
  HTTP 侧以 `common/client.py` ledger 为最终守卫（L152-156）；
  `ModelBudget.remaining` 注释“Independent guards: never sum model and HTTP reservations”。
- 风险口径（沿用 12-13 就绪报告）：集中 10 题、量级 10 次调用存在触发限流（429）或
  耗尽当日额度的风险；学校免费通道的具体限流阈值与额度值**未证实**，不编造数字。
- 429 行为（本单新核）：见“结论”第 5 条；恢复口径为同 run_id、同 Store 续跑。

## 声明

- **本单未开 network、未注入批准、未发真实教师/网络调用、未改 `configs/`**；
  `training_eligible=false` 恒定；**正式导出保持关闭**；付费通道保持关闭。
- 未动冻结 wire/coverage 口径/Validator-Oracle 标准/历史证据/H1–H20 保留集；
  生产代码无试点函数硬编码（本模块无 flatten/chain/from_iterable 等试点名，已 grep 自查）。
- 模拟/fixture 口径：本模块与测试均为纯离线判定，不发真实调用；测试 GO 用例基于
  内存构造的全绿 config（mock 输入），不代表真实生产或真实轨迹。
- 未证实事项一律标注“未证实”：学校免费通道额度/限流阈值、teacher_harness 上游
  错误转换行为（本单未读 teacher_harness.py）。

## 对 BIR/BCS 机制的改动

- **无**。本单只新增一个只读判定/计划模块与测试：不改 teacher_batch / teacher_budget /
  trial_readiness / TeacherHarness / AssemblyPolicy / SearchRunner / scorer / validator /
  wire / coverage / 冻结协议；不改 `configs/` 任何字段。

## 改动清单

- 新增 `data_factory/supervisor_trial_entry.py`（328 行）：
  - `assess_trial_entry`（L248）：复用 `assess_readiness` 原样结果，叠加 budget 核实、
    11 条入口守卫（7 条 config 侧状态逐条继承 readiness + 4 条启动注入 UNVERIFIED）、
    3 条待拍板项；verdict GO 需 readiness GO + budget PASS + 无待拍板项；纯函数
    （不读 .env/密钥、不发网络、不写 Store、不修改入参）。
  - `_verify_budget`（L144）：budget_snapshot 口径同 `ModelBudget.reserve` 返回；
    used>=limit 判 EXCEEDED；缺失/非整数如实 UNVERIFIED，不编造数字；上限取自快照，无硬编码阈值。
  - `build_launch_plan`（L274）：7 步启动前准备（纯数据）；verdict!=GO 时 executable=False
    并列 unmet；run_id 为空抛 ValueError；不生成可执行 live 命令、不写死批准。
  - `main`（L309）：--config/--manifest/--approved-digest（默认空，不自批）；
    打印 canonical JSON；GO 返回 0 否则 1。
  - 常量：`BUDGET_LANES`（L24）、`GUARD_BASIS_AND_DETAIL`（L31）、`LAUNCH_GUARDS`（L64）、
    `LAUNCH_STEPS`（L84）。
- 新增 `tests/test_supervisor_trial_entry.py`（262 行，18 用例，见测试改动清单）。
- 新增本报告。
- 未改任何既有文件；`configs/` 零改动。

## 测试改动清单

- **新增** `tests/test_supervisor_trial_entry.py`，18 用例全绿：
  `.venv-df/bin/python -m unittest tests.test_supervisor_trial_entry -v` →
  `Ran 18 tests ... OK`（2026-12-14 本机实测）。覆盖：
  - 现行 config+manifest → verdict=NO_GO，entry 顶层 6 键，training_eligible=False；
  - `entry['readiness']` 与同输入 `assess_readiness` 深度相等（一致性钉死），
    digest=2b33f9da…；
  - pending_user_decisions 恰含三项（network/manifest 批准+同 Store 客户端/免费额度），
    结构恰 {id, title, what_user_must_do, blocks_what}，批准项含现行 digest；
  - budget 缺失 → UNVERIFIED 且不编造数字（used/limit 均为 None）；部分键缺失 →
    对应 lane UNVERIFIED、整体 NO_GO；model 超限（model_reserved>=model_limit）与
    http 超限（http_consumed>=http_limit）→ EXCEEDED → NO_GO；
  - 全绿 config（内存构造，mock 输入）+ 已批准 digest + 充足 budget_snapshot →
    GO 且 pending 为空；未批准 digest 保持 NO_GO；
  - 入口守卫 11 条：user_decision 项 PENDING_USER、config 项 PASS/BLOCKED 继承、
    4 条启动注入恒 UNVERIFIED，键集 {id, status, basis, detail}；
  - build_launch_plan：NO_GO 时 executable=False 且 unmet 含
    readiness/budget/user_decision 三类条目、GO 时 executable=True 且 unmet 空、
    计划文本不含 run_batch( / ExplorationClient( / python -m 可执行串、7 步齐全、
    run_id 为空抛 ValueError；
  - 函数不修改入参（config/manifest/snapshot/entry 深拷贝前后相等）；
  - main 对现行配置返回 1，输出为 6 键 canonical JSON、不含 `"network_enabled":true`
    自批痕迹、不含 api_key/token/secret/password 键；探针值（api_key_env/model_env
    注入 PROBE_*）不出现在输出；main 不读 Store ⇒ 预算恒 UNVERIFIED ⇒ 现行任何输入
    经 CLI 均为 1（GO 的 0 路径由 assess_trial_entry 测试覆盖）。
- **跳过**：无。**放宽**：无（本单未改任何既有测试）。
- 按本单约束未跑全量双模/D1/D2（验收窗口执行）；仅跑 py_compile + 本单 targets。

## 需人工确认点

1. 三项拍板（network 开启 / manifest digest 批准+同 Store 客户端注入 / 免费额度确认）
   ——在用户明确批准前，不启动任何真实调用。
2. allowed.txt 未在工作区找到：本单按工单正文列明的 3 个文件执行；请确认该 3 文件
   与 allowed.txt 意图一致（如不一致，请指出需回收/补建的文件）。
3. 429 批次级暂停口径（ClientError 不在每题 except 子句内）为本单新核结论，
   如与预期恢复口径不符，需另行决策是否调整 run_batch 每题 except 子句（本单未改）。
