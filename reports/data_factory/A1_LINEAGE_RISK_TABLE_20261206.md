# A1 lineage 剩余风险表：一页核验版（2026-12-06）

**结论：表述校正后，两路仍 HOLD；A1 不勾选、不扩量、不进入 A2，验收判由用户按既有口径拍板。** 本轮仅复核既有报告、只读 Store 与 artifact 哈希，没有外采、重跑比对/执行、新增审核事件或改变验收口径。基线 `882f98b`；已更正 [overview 的风险表](../../docs/overview.md)。

| 来源 | 已核实到哪 | 仍缺什么 / 残留风险 |
|---|---|---|
| BackendForge [E1] | 56 归属地址、55 稳定身份；1 地址 404；9 个原新增候选对已核实身份/已声明 fork 命中 0 | 56 原始 revision 未证实，1 身份不可核实；不能从上述身份零命中推导所有候选无上游关系或代码污染 |
| CoderEval [E2] | 43 Python + 10 Java 身份字段核对；原始 revision 证实 0；gopad 仅历史旁证；镜像扫描 96 Range / 12 MiB / 1175 头，仅遇 atmosphere、git refs 0；Python 230 函数有限 AST 比对已做、命中 0 | 完整上游/Java/克隆族及语义克隆排除未完成；不能写“比对全未做”，也不能说 53 项 git refs 都查过 |
| LiveCodeBench [E3] | v6 六文件哈希核验、1055 唯一题目版本成员固定 | 模型身份/有效截止日依据、日期精度/时区及最终时间窗名单待定；无法判断题目处于截止日前后，版本清单不等于最终名单；完整解答/语义克隆排除未完成 |
| 10 候选对指定标杆/公开输入 [E4] | 4 标杆精确 blob：1538 对 143，命中 0；另对 5 公开数据输入：15791 函数节点对 2017 节点（未去重），命中 0；1659 解析文件版本一致 | 别名门禁未修；5 解析失败、1 超 AST 上限；小文件、其他版本、改写/语义克隆等不在完整清除范围，不能写“直接复制已排除” |
| 许可证 [E5] | 4 项特殊许可范围已有审查；tqdm 复合许可保留，gitsome 自有文件正面证据，boltons 原文本/UNKNOWN 保留；Llama 3 当前范围硬阻断 | 文本/身份识别不等于具体训练用途批准；具体使用/修改/分发与必要依赖义务仍随来源审核；Llama 3 不经抽取、换名或重划范围绕过 |
| 目标区域 [E6] | 8 目标 121/121，0 fail/skip；57 加载项目源码文件匹配固定 blob | 只证明声明范围的隔离执行，模块直载与函数闭包包装应区分；不构成全输入/平台支持、正式独立 Oracle、来源清除或准入 |

**逐行依据（文件 / 符号 / 原字段或引用）：**

- **E1**：[恢复报告 §2](A1_REVISION_RECOVERY_REGION_VALIDATION_20261206.md)、[身份比对](a1-recovery-region-20261206/backend-source-identity-comparison.json) / `candidate_identity_count`=9、`verified_current_identities`=55、`unknown_identity_count`=1，原字段 `stable_identity_or_declared_fork_hits` 为 `[]`；[恢复验收](a1-recovery-region-20261206/validation.json) / `BackendForge.unproven_source_revisions`=56。
- **E2**：[恢复报告 §3](A1_REVISION_RECOVERY_REGION_VALIDATION_20261206.md)、[作者回复存档](a1-recovery-region-20261206/codereval-issue-7-comments.json) / `quotes` 原文 `Sorry, I did not store the commit hash for each repo.`；[已有 Python 指纹](a1-lineage-license-20261206/codereval-function-clone-comparison.json) / `benchmark_functions_parsed`=230、各 `candidate_rows[].hits` 为 `[]`。镜像不是全项目 git ref 覆盖。
- **E3**：[v6 报告 §1–2](A1_LIVECODEBENCH_V6_FREEZE_20261206.md)、[v6 验收](a1-lcb-v6-freeze-20261206/validation.json) / `verified_files`=6、`native_rows`=1055；[最终名单状态](a1-lcb-v6-freeze-20261206/evaluation-whitelist-pending.json) 原文 `BLOCKED_PENDING_MODEL_TRAINING_CUTOFF_BASIS`，`model_training_cutoff`、`question_ids` 为 null，`usable_for_evaluation` 为 false。
- **E4**：[lineage 报告 §2](A1_LINEAGE_LICENSE_REVIEW_20261206.md)、[其验收](a1-lineage-license-20261206/validation.json) / `exact_clone_hits`=0、`structural_clone_hits`=0、`candidate_parse_failure_count`=5、`candidate_AST_size_exclusion_count`=1；函数输入来源见 [CoderEval](a1-lineage-license-20261206/codereval-function-clone-comparison.json) 与[另四份公开输入](a1-lineage-license-20261206/extended-public-function-comparison.json)，不是把 2017 节点都归于 4 标杆。
- **E5**：[许可报告 §3](A1_LINEAGE_LICENSE_REVIEW_20261206.md)、[许可事实](a1-lineage-license-20261206/license-scope-review.json) / `formal_approval` 为 false、`no_machine_UNKNOWN_changes` 为 true；Llama 3 原引用 `to improve any other large language model (excluding Meta Llama 3 or derivative works thereof)`；[区域依赖许可账本](a1-recovery-region-20261206/region-dependency-license-ledger.json) 保留具体依赖及其边界。
- **E6**：[恢复报告 §5](A1_REVISION_RECOVERY_REGION_VALIDATION_20261206.md)、[恢复验收](a1-recovery-region-20261206/validation.json) / `regions.count`=8、`passed`=121、`failed`=0、`skipped`=0、`loaded_project_blobs_verified`=57、`formal_oracle_certification` 为 false。

**既有产物复核：**只读 Store 实数为 projects **11** / review **94**；全部记录 payload 哈希一致，11 个项目与[最近审核基线](a1-lcb-v6-freeze-20261206/review-store-audit.json) 一致。三轮分路索引（[许可](a1-dual-track/lineage-license-20261206/index.json)、[区域](a1-dual-track/recovery-region-20261206/index.json)、[v6](a1-dual-track/lcb-v6-freeze-20261206/index.json)）的 **30/30** artifact 内容摘要及 **60/60** 历史事件与 Store 对上；三份既有 manifest 的 **65+134+11=210 条哈希检查全部匹配**（检查条目数，不宣称互异文件数；旧 manifest 按仓库根、后两份按证据目录解析）。原九条 Task **4 pending / 5 rejected**、Primitive **8 pending / 1 当前范围 rejected**，两路批准均 0；boltons 另列，不算新项目。本轮 Store 写入及新增批准均 **0**。

**校正与后续：**校正了身份排除过度、有限比对被写成未做、截止日前后无依据判断、固定输入零命中被扩大、许可剩余义务空白，以及“有界证据即可通过”的未授权替代口径；所有修订仅收准表述，不改变 HOLD。后续仅按既定待办处理截止日依据和未闭环门禁/来源审核；不自动重启已收束调查。无 BIR/BCS、配置、生产代码或测试改动；本轮不重跑全量双模/D1/D2/冻结套件，沿用历史结果而不宣称新通过。仅此核验子项可勾选，父项 A1 保持未勾选。
