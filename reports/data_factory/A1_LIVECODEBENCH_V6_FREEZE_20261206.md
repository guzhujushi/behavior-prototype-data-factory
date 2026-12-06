# A1 LiveCodeBench v6 固定字节与版本题目清单（2026-12-06）

结论：按最新 [TODO.md](../../TODO.md) 的 release_v6 决断，**六个托管文件的原始内容哈希和 1055 题版本成员清单已固定**。累计流式核验 **4,485,994,821 字节**，六份 SHA256 均与固定 revision 的 Git LFS 指针一致；1055 个 `(platform, question_id)` 无重复。

**模型截止日筛选后的最终评测名单尚未完成**：模型身份、训练截止日及其依据仍待定，不能拿“寒假开始训练”代替基座有效知识截止日。本轮将其明确保存为 BLOCKED，题目集合为 null；没有将全量版本清单冒充时间窗已审核的最终名单。Task / Primitive 两路继续 HOLD，A1 不勾选，Llama 3 当前范围硬阻断、原 UNKNOWN、别名匹配器均不改。

## 结论总表

| 事项 | 结果 | 边界 |
|---|---|---|
| release | release_v6 | 按 TODO 已选定，不再重新代选 |
| runner | `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24` | 沿用已固定版本，不执行 runner |
| 官方托管 revision | `0fe84c3912ea0c4d4a78037083943e8f0c4dd505` | 全部请求显式使用该 SHA，不用 main/latest |
| 文件内容 | 6/6 流式 SHA256 与 LFS 匹配 | 不仅抄服务器的哈希，也核验实际响应全字节 |
| 版本成员 | 1055 行、1055 个唯一平台/题目键 | 原文件行号、字节偏移和行哈希可追溯 |
| 平台分布 | AtCoder 602 / LeetCode 444 / Codeforces 9 | 指定 snapshot 的实数，不用网站介绍推算 |
| 原数据日期范围 | 2023-05-07T00:00:00 ～ 2025-04-06T00:00:00 | 原字段无时区，未替它添加 UTC；未逐站复核竞赛发布日期 |
| 最终时间窗名单 | BLOCKED，selected_count=null | 截止日依据未定，不默认放行全部，也不把空名单算 PASS |
| Store | projects 11→11；review 74→94 | 只追加 20 个分路事件，新增批准 0 |
| 正式产出 | 合格任务 / Primitive 候选 / 安装 / 导出增量均 0 | 元数据冻结不是来源准入或评测执行 |

## 1. 决断与固定文件证据

基线 main `e7360b1`。本轮只执行其 A1 的 LiveCodeBench 冻结后续，不重启已按停止条件收束的 BackendForge/CoderEval revision 调查。

[基线决断原文](a1-lcb-v6-freeze-20261206/decision-source.json) / `e7360b1:TODO.md` / A1 LiveCodeBench 冻结原文 `release_v6（1055 题`，并列出 runner/托管 SHA；同时原文 `截止日依据待定（训练在寒假）`、`冻结选择不改变两路 HOLD`。本轮据此固定版本成员，保留最终时间筛选的待定状态。

[hosting-tree.json](a1-lcb-v6-freeze-20261206/hosting-tree.json) 来自[官方固定 revision 文件树](https://huggingface.co/api/datasets/livecodebench/code_generation_lite/tree/0fe84c3912ea0c4d4a78037083943e8f0c4dd505?recursive=false&expand=false)。[file-manifest.json](a1-lcb-v6-freeze-20261206/file-manifest.json) 的每条记录保留 source_url、size、git_pointer_blob、verified_pointer_text、LFS SHA256、实际 stream SHA256 和行数。例如 `test.jsonl` / `verified_pointer_text` 原文 `oid sha256:2bd02b38beb48e8c46b5b9987095d999ff38cd8efc255ea5d58974317c48f63f`，实际响应全字节校验为同一值。

每个 `/raw/<SHA>/<file>` 小型 LFS 指针先核对 Git blob SHA1，再核对其 size 和 SHA256；随后 `/resolve/<SHA>/<file>` 流式读取实际内容，独立计算 SHA256。没有把 Git 指针 blob SHA1 当成大文件内容 SHA256，也没有以托管 snapshot SHA 代替文件内容哈希。

| 文件 | 字节数 | 行数 | 实际核验的 SHA256 |
|---|---:|---:|---|
| test.jsonl | 1,252,609,773 | 400 | `2bd02b38beb48e8c46b5b9987095d999ff38cd8efc255ea5d58974317c48f63f` |
| test2.jsonl | 713,377,060 | 111 | `095df7c5daf15f882c51a9deb84085cff1e073495a5dbcf95015a564d485f3a3` |
| test3.jsonl | 623,360,766 | 101 | `28ed26cc83363ce3f1fe2d5fad9f8393077beb1907b167a31bd3b32f80801b79` |
| test4.jsonl | 1,204,644,685 | 101 | `d711138ddaebfcf5f8ec6a4283ee677298c0f5c5d374a235af92aaf0584510da` |
| test5.jsonl | 557,699,297 | 167 | `7f77571c2a6df0c2a72a3277650309f67e01e0008e18117e624633df53f81214` |
| test6.jsonl | 134,303,240 | 175 | `bb4c364f71921c4495a6ad15abe1a927350b720009f4933e2e71f8af0f6fd1f5` |

累计行数 400+111+101+101+167+175=1055，对应 release_v6 累计 test.jsonl～test6.jsonl，未误用仅 test6.jsonl 的增量 v6。全部文件实际原始字节只经过内存缓冲，没有存入仓库、Store 或训练来源。

## 2. 版本白名单、题目来源与最终时间窗

[release-v6-membership.json](a1-lcb-v6-freeze-20261206/release-v6-membership.json) / `rows` 保存原生 platform、question_id、contest_id、contest_date、difficulty，以及 file、row_number、row_start_byte、row_byte_count、row_sha256。行哈希包括该行实际换行字节，最后一行若没有换行则不补造；各文件行字节数之和与实际文件大小逐项相等。

[release-v6-whitelist.json](a1-lcb-v6-freeze-20261206/release-v6-whitelist.json) / `status` 原文 `FROZEN_RELEASE_MEMBERSHIP_ONLY`，`model_cutoff_filtered=false`，固定这 1055 个版本成员。例如首条原生身份引用 `"platform": "codeforces"`、`"question_id": "1873_A"`、`"contest_id": "1873"`，定位到 `test.jsonl` 第 1 行。来源映射按原始字段保留，不按题名猜第三方仓库或当前 HEAD，也不凭数字 ID 拼造未核实的原题 URL。

[实际汇总](a1-lcb-v6-freeze-20261206/freeze-summary.json) / `platform_counts` 给出平台分布。原字段日期最早 2023-05-07T00:00:00、最晚 2025-04-06T00:00:00；这些是指定内容内的日期，不是本轮逐个访问竞赛网站核实的发布日期。原字段未带时区，后续日期精度/边界策略也须明确，不能默默推定。

[evaluation-whitelist-pending.json](a1-lcb-v6-freeze-20261206/evaluation-whitelist-pending.json) 单列最终时间窗：

- `status` 原文 `BLOCKED_PENDING_MODEL_TRAINING_CUTOFF_BASIS`；
- `model_identity`、`model_training_cutoff`、`cutoff_evidence`、`time_zone_or_precision_policy` 均为 null；
- `question_ids=null`、`selected_count=null`、`usable_for_evaluation=false`；
- 明确 `winter_training_start_is_not_model_knowledge_cutoff=true`，不默认把 1055 题全部选中。

因此版本成员白名单这一步可交付，**最终时间窗白名单仍待截止日依据**。以后只能从该固定版本成员中按有依据的有效模型截止日选择更晚的题目，并记录时间精度/时区和最终列表哈希。如果有效截止日晚于当前版本最后题目日期，就不能用本版本造出满足要求的后截止日题目；本轮不替用户假定这些条件。

## 3. 采集与校验方法、隔离边界

[acquisition-policy.json](a1-lcb-v6-freeze-20261206/acquisition-policy.json) 保存实际参数与算法：1 MiB 读取块、每行最多保留 256 KiB 前缀、60 秒请求超时、有限重试及 6 GiB 字节预算；实际传输 4,485,994,821 字节，用时 333.116 秒。[acquisition-requests.json](a1-lcb-v6-freeze-20261206/acquisition-requests.json) 留固定 URL、偏移、HTTP 状态及可能的重试，未保存重定向签名 URL 或凭证。

流式内容只作全文件和行哈希。每行前缀通过标准库 JSONDecoder 读取顶层元数据，收齐白名单字段即停止，不访问 public/private test、解答或 Oracle 的值；未保存 question_content、starter_code、题解、测试输入/输出。完整基准文件未落盘；没有使用数据集 loader/trust_remote_code，没有安装 datasets/pyarrow，没有执行基准或教师，没有接触本地 H1–H20 作为映射输入。

[validation.json](a1-lcb-v6-freeze-20261206/validation.json) 校验六份文件身份/内容哈希一致、分片计数、1055 唯一键、日期可解析、行偏移/字节求和、版本白名单与成员表一一对应、最终名单保留 BLOCKED、Store 原项目不变及 artifact 摘要；[证据清单](a1-lcb-v6-freeze-20261206/evidence-manifest.json) 固定交付证据文件字节与 SHA256。审计方法和参数长期留在证据中；采集是本轮一次性操作，没有新增生产或长期运行脚本。

## 4. 分路追加与保持项

[本轮分路索引](a1-dual-track/lcb-v6-freeze-20261206/index.json) 与 [Store 审计](a1-lcb-v6-freeze-20261206/review-store-audit.json) 为原九条候选加既有 boltons 的两路追加 20 个 pending/rejected 事件、10 份内容寻址 artifact，原项目 payload 哈希全相同。旧的“release 尚未选”历史产物保留，新补充产物记录所选 v6 与最终时间窗待定，不重写历史文件。

原九条候选 Task 仍为 4 pending / 5 rejected，Primitive 为 8 pending / 1 当前范围 rejected，新增 approved 均 0；boltons 两路 pending 单列，不计新项目。当前 Llama 3 文件范围仍两路 rejected，不抽取、不执行、不换名规避。原机器 UNKNOWN 和 boltons 不可变冲突不改；cosmicpython/code 匹配器不改。

恢复完整的 LiveCodeBench 版本身份表，不代表 benchmark 解答/语义克隆比对已完成，也不解决 BackendForge 56 个、CoderEval 53 个原始 revision 缺口。因此两路继续 HOLD，A1 不勾选、不扩量、不启动 A2，不把元数据白名单当作正式数据准入。

## 5. 尚缺事项与下一步

1. 待基座/模型身份、有效训练截止日及其证据确定，再固定日期精度/时区策略，并生成最终时间筛选名单及其哈希；当前状态文件保持 BLOCKED。
2. 本轮没有重启其他来源调查；既有 revision/语义克隆和来源准入缺口继续按原报告保持 HOLD。

## 对 BIR/BCS 机制的改动

无。未改生产代码、BIR/BCS、Schema、Validator、认证/安装、coverage、正式 wire、冻结排除表、正式导出或付费/网络配置。只有审计元数据、报告、TODO 引用、内容寻址 artifact 和追加审核事件。

## 测试改动清单与验收口径

现有测试文件未改，无新增 skip、无断言放宽。本轮没有新增仓库代码，故不重复执行全量双模、D1/D2 或区域测试，不宣称它们本轮重新通过；本轮验收是原始内容哈希与元数据/不可变性校验。上一轮 121/121 区域检查、双模各 460 项（各 skipped=1）、D1 相关 10/10、D2 6/6、指定 d1-d2 目录 6/6 和冻结 0 违规的历史结果见 [上一轮报告](A1_REVISION_RECOVERY_REGION_VALIDATION_20261206.md)，只引用，不改写。
