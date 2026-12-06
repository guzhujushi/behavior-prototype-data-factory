# A1/A2 双路来源筛选调整（2026-12-06）

## 0. 结论与权限

本次仅提出设计调整：Task Source 与 Primitive Source 分别评价、分别验收；
A2 增加候选挖掘阶段。**不批准**修改冻结协议（Schema）、正式 Primitive 安装、
扩大付费预算或放宽数据准入标准。挖掘实现本身尚未开始，是下一工单；
本轮只交付调整方案与 TODO 同步。

依据：用户 2026-12-06 转述的 ChatGPT 意见（双路筛选、按目标粒度验收、
挖掘阶段、扩展追溯），经 Muse 按现有 Schema、Store、审核记录及消费方核查后落地。

## 1. 核查结论

### 1.1 Schema：双路字段已存在，但形状被钉死

- `schemas/project_candidate.schema.json` 与
  `schemas/tools/save_project_candidate.schema.json` 内容相同（两份副本须同步改，
  本轮不动）。顶层、各子对象（`repo`、`quality`、`task_candidates` 项）均为
  `"additionalProperties": false`——**不得新增顶层或子对象字段**，否则须另提协议变更审批。
- `primitive_candidates`：字符串数组（`{"type": "string", "minLength": 1}`），
  现始终为空数组——**可填字符串引用，无需改 Schema**。
- `task_candidates`：对象数组，项只有 `description` / `implicit_inputs` /
  `spec_level`（0–4），不可加字段。`tests/test_screening.py:33` 钉住首条
  `description` 以 `"Suggestion"` 开头。
- `review_status`：枚举只有 `"pending"`；`test_screening.py` 钉住保存非 pending
  即报错——**分路审核结论不能写进候选记录的 `review_status`**。
- `schemas/primitive_proposal.schema.json`：`source_refs` 已是完整来源区域结构，
  每项必填 `repo` / `commit` / `path` / `sha256`（64 位 hex）/ `line` / `end_line`，
  `additionalProperties: false`——**Repository → Commit → File → Source Region
  的追溯已存在，无需新字段**。

### 1.2 Store：不可变记录决定了评估落点

- `data_factory/common/storage.py:81`：通道白名单固定
  （`raw` / `projects` / `review` / `primitives` / `primitive_promotions` /
  `reverse` / `events` / `tasks` / `quarantine` / `d2_runs` / `m3_runs` /
  `workspace_runs` / `workspace_events`）；新增通道须改代码，本轮不新增。
- `Store.append`：同一 `(channel, id)` 内容不同即报
  `conflicting immutable record ID`（boltons 已实证），相同内容返回 `duplicate`。
  **已入库的 9 条项目记录无法原地补充双路评估**——评估结论只能放在记录之外。
- `save_project_candidate`（`storage.py:133`）：任一 risk 以
  `"screening: excluded"` 开头即整条不保存返回 `excluded`——**用途不匹配的
  软拒绝不得用此前缀**，否则项目连 Primitive 路线一起丢。
- `review()`（`storage.py:141`）：接受任意 `record_id` 字符串，
  `decision` 限 `approved` / `rejected` / `pending`；事件只追加进 `review` 通道，
  **不回写项目记录**（已知缺口，本轮不修）。
- `publish_projects`：只把 `projects` 通道 payload 原样拼成
  `data/review/projects.jsonl`，不 join 审核事件。

### 1.3 审核记录现状

- `review` 通道 2 条事件，均为 `reviewer: muse`、`decision: approved`
  （more-itertools、boltons 的 DF2 批准）；`primitives` /
  `primitive_promotions` / `tasks` 通道均为 0。
- `data/review/projects.jsonl` 11 行，`review_status` 全为 `pending`
  （含已批准的 2 个，属上述不回写缺口）；A1 新存 9 条候选的
  `primitive_candidates` 全为空数组。

### 1.4 消费方：没有程序在读候选记录的两路字段

- `projects` 通道唯一消费方是 `publish_projects`（写 JSONL 供人工审核）；
  `projects.jsonl` 没有代码消费方；`task_candidates` /
  `primitive_candidates` 没有生产消费方（只有测试固件引用）。
- `review` 通道没有程序消费方——分路审核事件是给人看的证据，不自动改变任何门禁。
- `data_factory/dataset_export.py:118` 的 `q["review"] != "approved"` 读的是
  **任务记录自身的 `quality` 字段**，不是 Store `review` 通道——
  正式导出只认任务记录与准入策略，项目候选的分路结论不直接影响导出。

### 1.5 可复用的挖掘机制（均已存在）

- `data_factory/reverse_translate.py:242` `analyze_slices(source, filename)`：
  入参源文件文本，出函数级 units（含行范围）与依赖记录——即挖掘阶段的粒度原语。
- `data_factory/primitive_ingest.py:78` `ingest(proposal, store)`：
  校验 `primitive_proposal`、检查语义类型、跑冻结 `ExclusionTable`
  （`_proposal_identities` 已把 `source_refs` 纳入检查）、
  暂存进 `primitives` 通道为 `Candidate`；晋升只认
  `TrustedProgram` / `HumanReviewer`。
- `data_factory/discover_projects.py:95` `github_search`：已取回整树 path→blob SHA，
  但 `read()` 只取根目录 README / LICENSE——按路径取源文件 blob 是唯一新增的
  网络行为，仍在免费官方 GitHub API 内，复用同一预算、200KB 上限与 base64 校验。

## 2. 最小兼容修改方案

### M0 不改清单

Schema 两文件、Store 通道集合、`review()` 语义、`publish_projects`、
`ingest` / 晋升 / 安装 / 准入门禁、正式导出、冻结污染策略——全部不动。

### M1 双路评估落点（不改 Schema）

- `primitive_candidates` 填字符串引用：挖掘前
  `primitive-pending:<repo>@<commit>:<path>:<line>-<end_line>`，
  挖掘并 `ingest` 后改为 `primitive:<candidate_id>`
  （即 `primitives` 通道记录的 `digest(proposal)`）。
- `task_candidates` 保留首条通用建议（测试钉住）；任务路线评估不进该数组。
- 双路评估结论（公共检查 + Task 适用性 + Primitive 适用性 + 各自范围 /
  拒绝原因 / 证据）以结构化字符串写进 `quality.evidence`（结论）与
  `quality.risks`（拒绝原因），前缀约定 `common:` / `task-source:` /
  `primitive-source:`。新发现直接在 `discover()` 时写；已入库的 9 条因不可变，
  评估写进产物文件 `reports/data_factory/a1-dual-track/`（按 `record_id` 索引）
  加 review 通道分路事件，不动原记录。
- 分路审核事件：`review()` 的 `record_id` 约定为
  `project:<digest>:task` 与 `project:<digest>:primitive`
  （`review()` 接受任意字符串，无需改代码）。事件只作审核证据；
  不改 `projects.jsonl` 的 `review_status`，不影响导出。
- 用途不匹配是软拒绝，只写进 `task-source:` 风险串；许可禁止、冻结污染排除、
  来源安全是硬门禁，仍走现有 `exclusion` 与 `screening: excluded`，
  不得经局部抽取绕过。
- 结构化评估对象（如每路各一个含 scope / reason / evidence 字段的子对象）
  需要改两份 Schema 文件，属协议变更，**本轮不做**；如后续需要另提提案审批。

### M2 挖掘阶段（A2 前置，新增最小模块）

- 新增 `data_factory/primitive_mining.py`：复用 `github_search` 的传输与树，
  按 blob SHA 取源文件（200KB 上限、base64 校验、计入同一 API 预算）；
  对源文本跑 `analyze_slices` 得函数级候选；逐个评价依赖、效果、输入输出、
  通用性、复用价值与独立验证成本；生成 `primitive_proposal` 后走现有
  `ingest()`（排除表、类型检查、Candidate 暂存全复用）。
- 提案的 `source_refs` 必须原样携带原始来源（repo / commit / path / sha256 /
  line / end_line），禁止只写抽象名——同一污染源的 Primitive 不得经抽象或
  重命名洗成干净来源（`ingest` 的排除检查以此为准）。
- 首期只做模块与独立函数；代码块级行为抽象是后续扩展，**不阻塞 A1 与首轮 A2 验收**。
- 复杂算法可作契约封装型 Primitive 候选，但接口简单不能跳过证据、Provider
  与认证门禁。

### M3 独立执行按目标粒度验收

- 项目级、模块级、函数级、代码区域级独立执行证据分别记录，不混为一个“通过”。
- Primitive 来源不强制要求无关上游全量测试通过；但具体候选及其完整必要依赖
  必须具备真实、独立、可复现的验证证据。
- 项目测试通过不自动证明抽取后的 Primitive 正确——抽取后须单独验证。

### M4 追溯链（只写全，不新增通道）

Repository → Commit → File → Source Region 由 `source_refs` 承载（已存在）；
Primitive Candidate → Primitive Version 由 `primitives` 通道的 `candidate_id`
与 `primitive_promotions` 记录承载（已存在）；
Task / Trajectory 由任务记录的 `lineage` 承载（导出已有）。
新增工作只是把各跳引用写全、写一致。

### M5 验收与排期

- A1 仍须完成原有真实发现、保存、去重、独立执行及 lineage 验收；
  但 Task Source 与 Primitive Source **分别验收、分别计数**
  （候选数、审核数、拒绝原因、实际产出各一张表）。
- A2 不再等 A1 的任务路线通过；前置改为“有经独立审核的 Primitive Source 可挖”；
  A2 验收 = 挖掘阶段 + `ingest` 暂存 + Candidate / Verified / Reusable /
  正式 Admission / 正式 Installation 五层区分不变。
- 先完成最小双路筛选机制及函数级候选挖掘，不扩张为完整通用代码抽象系统。

## 3. TODO 同步调整

- A1：改为双路验收；收窄筛选只排除“两路都不适用”，不因任务路线不适用
  整体丢弃项目；已入库 9 条候选按双路补评估（产物文件 + 分路审核事件）。
- A2：增加挖掘阶段前置（取源文件 → `analyze_slices` → 评价 →
  `primitive_proposal` → `ingest` 暂存）；前置条件改为 A1-Primitive 路线
  有已审核来源；保留“逆向转译器自动建议缺口单独排期”。
- 执行顺序：第 4 步改为 A1 双路验收，第 6 步改为 A2（挖掘 + 暂存）；
  B2、C1 各按自身依赖推进，不新增全局等待。
- TODO 状态行 `main = b61da0f` 已过期，同步修正。

## 4. 未决与不批准事项

- 结构化双路评估对象（改 Schema）未批准，需另提提案。
- 正式 Primitive 安装、准入、付费预算扩大、准入标准放宽均未批准。
- `review()` 不回写项目记录的缺口仍在，本轮不修；分路审核事件不自动改变导出资格。
