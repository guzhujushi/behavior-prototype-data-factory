# 数据工厂整体结构

> 状态快照：2026-12-06。 live 状态以 `TODO.md` 与最近提交为准，
> 本文件不记快照数字，只记结构与冻结口径。

## 这是什么

数据工厂（`data_factory/`）为行为模型生产训练数据：从真实项目发现素材，
生产 Primitive 候选，建设可信任务，跑教师轨迹试生产。正式训练导出保持关闭，
直到独立的数据准入与真实生产验收完成。

总原则（用户定）：数据工厂可以发现行为、生产证据、提出契约和准入候选，
但不能为提高数据生产效率，自行降低正式语义系统的正确性标准。

## 三条路线（2026-12-06 调整，见 `reports/data_factory/TODO_ADJUSTMENT_20261206.md`）

三条路线逻辑独立，仅保留真实技术依赖，不设全局等待；某条路线阻塞时，
继续安排其他不受影响的任务。不再把整个生产工作依赖于逆向转译器和
P4.2 的全部完成，改走“已有能力先生产、缺失能力继续开发、
正式准入标准保持不变”。

- **A 路线：素材发现与 Primitive 候选生产**——A1 项目发现小规模验收、
  A2 候选生产验收、A3 持续积累。
- **B 路线：语义能力与逆向转译开发**——B1 协议变更提案、B2 独立工程机制、
  B3 具体实施工单、B4 W5、B5 G4/M7 与 flatten 闭环、B6 收率重扫、B7 工程缺口、B8 待决定。
- **C 路线：可信任务建设与教师轨迹试生产**——C0 冷启动审计、C1 50 任务计划、
  C2 教师入口审计、C2a 批量入口接线、C3 首轮试生产、C4 冷启动扩量。

## Store 与 Schema

- Store 通道：`projects`（项目候选）、`review`（审核事件，只追加）、
  `primitives`、`promotions`、`tasks`。记录不可变；`Store.append` 只追加，
  `Store.review` 只追加事件，不回写候选。
- 两份 Schema（`schemas/project_candidate.schema.json` 与
  `schemas/tools/save_project_candidate.schema.json`）均
  `additionalProperties: false`。改结构化字段 = 协议变更，须另批。
- `review_status` 枚举只有 `pending`（测试钉住）；`primitive_candidates`
  是字符串数组；`primitive_proposal.source_refs` 已含
  repo/commit/path/sha256/line/end_line。
- 导出（`dataset_export.py`）只读任务记录自身 quality；review 通道与
  `projects.jsonl` 无程序消费方，不改变导出资格。

## 双路规则（2026-12-06，见 `reports/data_factory/A1A2_DUAL_TRACK_ADJUSTMENT_20261206.md`）

Task Source 与 Primitive Source 分别评价、分别验收、分别计数。
收窄筛选只排除“两路都不适用”，不因任务路线不适用整体丢弃项目
（大型算法库、专业领域库、复杂框架可保留为 Primitive 挖掘来源）。
用途不匹配是软拒绝；许可禁止、冻结污染排除、来源安全是硬门禁，
不得经局部抽取绕过。已入库候选因记录不可变，按双路补评估，
结论写分路产物文件 + review 通道分路审核事件
（`project:<digest>:task` / `project:<digest>:primitive`），不动原记录。
A2 前置是“有经独立审核的 Primitive Source 可挖”，不再等 A1 任务路线。

## 四个脚本（见 `DATA_FACTORY_README.md`“四个脚本”一节）

`discover_projects`（发现）、`reverse_translate`（逆向转译）、
`primitive_ingest`（入库）、`reasoning_teacher`（教师）。
另有 `dataset_export`（导出，不属于四脚本）。
各脚本口径见 `scripts-decisions.md`。

## 冻结口径

- 全量双模 460 项（459 过 + DF_T21 跳过）；D1 10/10、D2 6/6；
  冻结审计 0 违规。`verify_release.py` 已过期（硬编码 335/350），不得用作验收门。
- coverage 口径冻结（函数级全有或全无）：flatten 0/7、chunked 0/56、first 0/16；
  收率 fully_lowerable 2/361。不许改口径提指标。
- BIR v0.2 / BCS v0.1 / Primitive v0.2 冻结（2026-11-27，企划基线 v0.8.5）。
- 污染排除表 `reports/data_factory/EXCLUSION_v0.1.md`（2026-11-28）冻结：
  4 个标杆项目（cosmic-python、click、requests、voluptuous）与公开评测集来源
  （CoderEval、BaxBench、BackendForge、HumanEval+/MBPP+/LiveCodeBench）。
  采候选前先查本表 + lineage/clone 分组。
- chain 仍 `admitted=false`；M7 正例 BLOCKED。

## 当前状态（2026-12-06，已核实）

- A1 两路 HOLD，不勾选、不扩量、不进 A2：Task 4 待审 / 5 拒绝，
  Primitive 8 待审 / 1 拒绝（Llama 3 当前范围硬阻断）；Store projects 11、review 94。
- BackendForge 56 个与 CoderEval 53 个原始上游 revision 均无法证实；
  区域验证 8 目标 121/121 通过；LiveCodeBench 冻 v6（1055 题）。
- B1 架构方向及范围约束获原则同意，具体实施范围待独立审批；B3 工单规划已形成，未启动。
- C0 审计：可计入的新独立合格任务数为 0，首阶段目标 ≥10 个。
- 细目与出处见 `decisions.md`；验收证据见各轮报告。

### A1 lineage 剩余风险表（2026-12-06，供验收）

每来源一行：已清到哪、缺什么、残留风险。验收判由用户拍板——
认「有界证据 + 缺口明确披露」即过关，或继续 HOLD。

| 来源 | 已清到哪 | 缺什么 | 残留风险 |
|---|---|---|---|
| BackendForge 56 上游 | 归属地址恢复（55 个稳定仓库身份核实，1 个 404 TomBurworthy/kitchenowl）；发布方 PKU-ASE-RISE/BackendForge（snapshot 9be64fd1）已找到 | 56 个原始上游 revision 全部无法证实（目录无逐仓 source commit） | 无法证明候选与 BackendForge 任务来源无代码级污染；仅排除“候选即上游”（URL/名字无重合，Muse 已核） |
| CoderEval 53 项 | 逐项查过（Python 43 + Java 10）；作者亲口说没存各仓库 commit hash；gopad 历史 commit 3c0460de 只算旁证；7.4GB 镜像有界扫描在预算处停止（96 Range / 12 MiB / 1175 个 tar 头，git refs 0） | 原始 checkout revision 0 个已证实 | 同上：无法证明清除；克隆族比对未做 |
| LiveCodeBench | v6 冻结：六文件哈希固定（流式 SHA256 与 LFS 一致），1055 题白名单（8505651，Muse 已核验） | 最终时间窗白名单 BLOCKED（模型训练截止日依据待定） | 白名单含截止日之后的题，不能直接当最终评测名单 |
| 10 候选自身 vs 4 标杆 | 1,538 个 ≥200B blob 对 143 个标杆 blob 命中 0；15,791 函数节点对 2,017 基准节点命中 0；1,659 文件与原 commit blob 一致 | 别名缺口：cosmicpython/code 纯 URL 名称匹配识别不了（只记录，未改匹配器）；5 解析失败 + isort 1 超限已披露 | 标杆级直接复制已排除；别名/改写类污染未覆盖 |
| 许可证 | tqdm 复合 MPL-2.0 AND MIT（不能改 MIT-only）；gitsome 自有文件有 Apache-2.0 头；boltons 三条件 BSD 风格（UNKNOWN 不改）；llama-models Llama 3 硬阻断（8cdd833 已逐项审完适用范围） | —（本轮审查已完成） | tqdm 复合许可限制使用方式；Llama 3 当前范围硬阻断，不能换名/重划范围绕过 |
| 目标区域证据 | 区域验证 8 目标 121/121 通过（tqdm 12、cookiecutter 11、tushare 16、gymnasium 37、streamlink 19、gitsome 7、watchdog 9、isort 10）；57 加载文件与固定 blob 一致 | 完整评测来源/commit 映射与可审计克隆族比对 | 只证明明确范围内的执行行为，不构成 Oracle 认证或来源清除 |
