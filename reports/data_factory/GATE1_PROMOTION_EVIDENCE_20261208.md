# 门1：A2 候选晋升证据整理与复核（2026-12-08）

结论：12 个候选完成来源与不可变记录一致性复核，隔离重跑既有独立固定用例 **72/72 通过**。按现行决议，12 个候选的污染项按“有界证据 + 缺口明确披露”标准计为已满足；不声称无界污染清洁。**Verified=0、Reusable=0，门1未完成。** 晋升标准定稿文件缺失，许可用途审核、完整契约/异常/效果、独立复用及 Provider 证据仍未全部具备。未调用 promote、未写正式 Store、未准入或安装任何候选。

## 结论总表

| 项 | 结果与证据 |
|---|---|
| 候选原始身份、源码 SHA256、Git blob、正式 Store payload | 12/12 一致，[inventory.json](gate1-evidence-20261208/inventory.json) |
| 许可用途 | 4 份原许可逐候选绑定、摘要及保留义务已整理；具体用途审核仍待按定稿核对，[license-use.json](gate1-evidence-20261208/license-use.json) |
| 污染 | 12/12 未命中当前排除表；按现行有界标准满足，缺口逐项披露，[contamination.json](gate1-evidence-20261208/contamination.json) |
| 完整契约、异常、效果 | 已整理原契约、原 errors/effects 与具体风险；未证实完整，[contract-errors-effects.json](gate1-evidence-20261208/contract-errors-effects.json) |
| 独立复用 | 本批现有材料未提供独立业务复用验收，不把原用例改名充数，[independent-reuse.json](gate1-evidence-20261208/independent-reuse.json) |
| Provider | 原提案 provider_proposal=null；依赖和抽取摘要已关联，尚无完整受信 Provider 证据，[provider.json](gate1-evidence-20261208/provider.json) |
| 当前新增行为复核 | 12 函数、72 用例通过，零失败，[behavior-recheck.json](gate1-evidence-20261208/behavior-recheck.json) |
| 正式频道库存 | primitives=12、projects=11、review=94；无 primitive_promotions 记录 |
| 本批正式 Admission / Installation / 新任务 / 教师轨迹 / 正式导出 | 均未执行；不由行为测试推导正式资格 |

以上五类证据分别成文，均绑定完整 candidate_id、不可变候选记录摘要、source_refs、源码文件/符号/原文签名，不是可直接喂给晋升器的 PASS/allowed artifact。历史 Candidate 中的 unknowns/obligations 原样保留，未因污染决定改写历史记录。

## 逐项证据与机械边界

1. [TODO.md](../../TODO.md) A2 晋升项要求“每项证据独立成文”“晋升逐级计数”；门1原文“该项按此标准计为已满足”仅指污染项。[decisions.md](../../docs/decisions.md) 2026-12-08 决议原文“用户接受‘有界证据 + 缺口明确披露’作为污染清除的验收标准”。本次逐候选保存排除表摘要与空 matches，同时保留 BackendForge 56、CoderEval 53 个原始 revision 无法证实，以及训练截止日/最终时间窗依据待定。许可义务不随污染决定解除。
2. [primitive_ingest.py](../../data_factory/primitive_ingest.py) `_verified_evidence_problem` 原文 `payload.get("status") == "clean"`，且钉住 candidate 和排除表摘要。本轮没有把有界决定偷偷编码成无条件 clean，更没有改生产检查；待核对定稿后明确怎样真实表达该决定及缺口，再执行必要工程与验收。
3. 同文件 `_reuse_evidence_problem` 原文 `payload.get("independent") is True`、`payload.get("candidate_id") == candidate_id`；`promote` 原文 `cannot promote Primitive from {current} to {target_state}`。现有单函数用例与独立复用是两类证据；本次没有晋升事件。
4. [旧 A2 batch.json](a2-candidate-production-20261206/batch.json) `candidates[].proposal.provider_proposal` 原文 `null`；`semantic_record.errors` 原文 `ValueError/TypeError outside restricted domain; complete errors unverified`。这不是完整异常契约。[03-dateu.py](a2-candidate-production-20261206/sources/03-dateu.py) `get_q_date` 原文 `dt[str(quarter)]`，季度域外还有 KeyError 风险；没有执行危险域外调用或将该风险写成实测结果。[04-acrobot.py](a2-candidate-production-20261206/sources/04-acrobot.py) `wrap` 原文 `diff = M - m`、`while x > M:`，非法边界终止性没有被既有自然语言前置域机械保护。[05-url.py](a2-candidate-production-20261206/sources/05-url.py) `url_concat` 原文 `def url_concat(base, *parts, **kwargs):`，受限二参数契约仍需明确适配和门禁。
5. [原 runner](a2-candidate-production-20261206/run_acceptance.py) `main` 原文 `'bwrap', '--unshare-all'`、`'--clearenv'`。本次复用原 runner，仅在宿主内将 `dump` 的目标换成本轮新证据路径：未改 runner 文件或被测源码；用全新临时 Store，未覆盖历史 acceptance.json。每个切片在无网络、未挂载主仓库与凭证的隔离进程执行，结果详见新 behavior-recheck.json 的逐候选 command、tests 与 returncode。原四模块未整体执行，项目级历史验证未重跑；不能把函数切片通过说成项目/模块通过。

## 标准文件缺失与范围边界

[TODO.md](../../TODO.md) 门1写“按晋升标准（B7 已定稿）”，B7 引用 `semantic-kernel-promotion-criteria-20261202.md`。本次在仓库 reports、docs 和隐藏文件列表中搜索均未找到该文件；现有 [primitive-decisions.md](../../docs/primitive-decisions.md)“晋升阶梯”及生产 promote 实现只提供基本门槛，不能推定缺失定稿的全部研究要求。已向用户请求天逸上的定稿路径；在获得之前不伪造其标准、不宣称已按定稿验收。

门3的独立批准边界和具体 B2 实施工单另见 [门3具体范围](GATE3_B2_IMPLEMENTATION_SCOPE_20261208.md)。门2准入由用户另判；本轮不从“先做门1和门3”推导任何 Primitive 的正式准入或实际安装。

## 下一步

1. 取得晋升标准定稿，逐项对齐五类候选证据；明确有界污染决定与晋升器 artifact 的真实映射，不丢缺口。
2. 补受限契约、异常/效果的独立验证及 Provider 身份/依赖/环境证据，补真实独立复用；通过的逐级晋升，失败或未知保留原级。
3. 门3范围确认后执行 B2，再按已确认范围顺序执行 B3 子工单；每项完成必要测试与报告后提交，不能用本次文档替代机制实现。

## 对 BIR/BCS 机制的改动

无。未改生产/测试代码、冻结 wire、Schema、catalog/provider/pins、历史卷宗、正式配置、准入及安装数据。正式 Store 采用 SQLite `mode=ro` 和 `PRAGMA query_only=ON` 查询；新 Candidate 重放只在独立临时 Store 中发生。

## 测试改动清单与验证边界

未新增/修改/删除测试，未跳过或放宽断言。72 个固定用例是本轮真实重跑结果，不是新独立复用证据，不计合格任务或真实教师轨迹。未跑全量常模/-O、D1/D2 或本轮冻结审计；本轮仅新增文档和 JSON 审核证据，不宣称机制代码或全量验收通过。获工具权限后 bwrap 隔离运行完整结束退出 0，12 个候选均 returncode=0，临时 Store 去重重放 12/12；未调用网络、教师或付费 API。

## 补证索引（2026-12-08，门3完成后继续门1）

本轮新增12候选5778项有界检查、4个自编研究消费流程与12个依赖替换负对照，详见
[门1补证报告](GATE1_QUALIFICATION_SUPPLEMENT_20261208.md)。该补证不重写以上历史结果；
晋升定稿仍未定位，正式Store只读复核无晋升，Verified/Reusable仍为0。
门3批准范围已完成的结果见[门3最终报告](GATE3_B34_INSTALLED_PROTOCOL_20261208.md)，
更新本报告当时“下一步执行B2/B3”的时间性安排，不由此解除门1和门2门禁。
