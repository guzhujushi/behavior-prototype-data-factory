# SUPERVISOR M4 — AI Primitive 审核（实现报告）

## 结论

M4 已按工单落地：新建 `data_factory/supervisor_review.py`（确定性核查 + 可选 Supervisor 分析 + 逐候选结构化建议）、`tests/test_supervisor_review.py`（24 项，定向全绿）、本报告。12 候选审核包接入完成：离线汇总（仅确定性核查，无 diagnose_fn 真实调用）为 **12/12 NEEDS_USER_DECISION**——四项核查（证据摘要 digest / 测试证据 / 版本父 ID / 污染）全部 PASS，唯一卡点是 12 候选许可义务均为 `REVIEW_REQUIRED`，属人工许可判断，AI 不越权代判。全程 **0 真实晋升、0 模型真实调用、0 Store 写入、0 网络请求**；`requires_human_signoff` 恒 True，`training_eligible` 恒 False。受托自动晋升本单不做，另行设计（见 §7）。

## 1. 12 候选接入方式（审核包路径 / 结构）

- 审核包：`reports/data_factory/GATE1_REVIEW_PACKET_20261213.json`（配套说明 `GATE1_REVIEW_PACKET_20261213.md`）。
- 顶层结构：`version=1`、`inputs`（18 个原归档文件 path+sha256 绑定）、`base`、`items`（12 条，按 symbol 索引）。
- 每条 item 固定字段：`symbol`、`candidate_id`、`candidate_sha256`、`source`（repo/path/line/commit/sha256）、`original_contract`（BIR 契约：revision=0、expandable=false、obligations）、`restricted_domain`、`behavior`（有界检查 total/failed）、`review_focus`、`license_evidence`（status/许可原件摘要/obligations/intended_use）、`provider_digest`、`reuse_evidence`（status=research-consumer-PASS）、`mutation`（负对照 detected）、`execution_row_digest`、`bounded_objects`（内容寻址键，含 kind=contamination 的污染判定与 SATISFIED_BOUNDED_STANDARD 有界标准）、`review_decision`（state=PENDING_MUSE_REVIEW、scope=本地研究与研究复用）。
- 现状（与 TODO.md 一致）：12/12 全 Candidate，Verified/Reusable/正式准入/安装均为 0。
- 接入方式：`review_packet(packet)` 逐条调 `review_candidate(item)`；M4 只读审核包，不改审核包、不改候选状态、不重跑候选实验。

## 2. 确定性核查项（`deterministic_checks`，纯函数，不读 Store、不调模型）

| 核查 ID | 核查内容 | PASS | UNVERIFIED | BLOCKED（hard_blocked） |
|---|---|---|---|---|
| `digest_evidence` | 证据摘要 digest 形态（64-hex，同 `common.schema.digest` 口径）与齐备性：顶层固定字段 candidate_id（非空 str）、symbol / restricted_domain（非空 str）、review_decision（dict）齐备；candidate_sha256 / execution_row_digest / provider_digest 齐备；license_evidence / reuse_evidence 两块均存在且为 dict（license_sha256 / source_sha256 与两块 candidate_id、candidate_record_sha256 绑定字段齐备，且两块 candidate_id 与顶层 candidate_id 相等）；source 存在且每行带 sha256 digest，source[0].sha256 与 reuse_evidence.source_sha256 交叉绑定（两者均为合法 digest 时必须相等）；bounded_objects 键形态 | 全部齐备、形态合法、互洽（含顶层固定字段与 source[0] 交叉绑定） | 缺块/缺字段（如实列名，不猜测补齐） | 形态非法（malformed）或与 candidate 不一致（证据链断裂，含 source[0].sha256 != reuse_evidence.source_sha256） |
| `test_evidence` | 测试证据存在性：behavior.total/failed 非负整数、failed=0、total>0；mutation 负对照存在且 detected=true | 有界检查通过且负对照检出 | behavior 缺失、total=0、mutation 缺失/detected 非布尔 | failed>0；负对照未检出（测试无法区分候选） |
| `version_parent` | 版本/父 ID：revision 非负整数；revision=0 无需父 ID（登记了则必须合法）；revision>0 必须登记父 ID（D2）且 64-hex、≠candidate_id | 见左 | revision/original_contract 缺失 | revision 非法；>0 无父 ID；父 ID 非法或等于自身 |
| `contamination` | 污染状态：只认 bounded_objects 中 kind=contamination 的证据分支，**仅接受 clean（CLEAN/CLEARED）或有界证据（SATISFIED_BOUNDED_STANDARD）** | clean 或全部有界标准（如实注明：披露缺口保留、不声称全历史干净） | 无污染判定证据；判定在但 status 缺失 | 出现其他状态（门禁不认 = 未清） |
| `license` | 许可状态三分：`REVIEW_REQUIRED`（待人工判断）/ 硬阻断（HARD_BLOCK/HARD_BLOCKED/BLOCKED/REJECTED）/ 已清（CLEARED/CLEAN/APPROVED） | 已清 | REVIEW_REQUIRED（附 obligations 原文）；status 缺失；未识别状态如实上报 | 硬阻断（按阻断类型走 NEEDS_USER_DECISION，许可决定归人工） |

状态词汇均为模块顶部显式常量（`_CLEAN_CONTAMINATION` 等），不是散落阈值；真实包当前只出现有界分支。

## 3. Supervisor 分析维度（`review_candidate` 的可选模型层）

- 输入投影：条目先过 `common/feedback.public_feedback`（剔除 oracle_ref/oracle_cases/hidden_tests/reference_implementation/expected_results，verification 只留白名单字段），再叠加 M2 `supervisor_diagnosis._strip_credentials` / `_strip_oracle_private`（复用同词表，非平行实现）。测试断言私有字段（含 api_key）不进 diagnose_fn 输入。
- 四维度（diagnose_fn 返回，归一化失败即 fail-closed，不隐藏重试）：
  - `contract_consistency`：consistent / inconsistent / unknown
  - `reuse_value`：independent / doubtful / unknown
  - `evidence_sufficiency`：sufficient / insufficient / unknown
  - `residual_risks`：字符串列表（+ 结构化 `fatal_risk` 布尔、可选 `recommendation` 建议标签、`evidence_refs` 引用）
- 证据引用防伪：只有与 `_collect_available_refs` 实际收集到的证据引用（条目中真实存在的 digest 与证据文件路径）**精确相等**的 `evidence_refs` 才算有效引用；子串匹配、`candidate_id`、`symbol`、digest 真子串一律剔除，不虚构；剔除后为空则 RECOMMEND_PROMOTE 与 RESTRICTED_DOMAIN_NEW_VERSION 均不得成立，一并降级 REQUEST_EVIDENCE。
- 诊断函数出错/结果非法：`analysis=None`、`analysis_status='error'|'invalid_result'`，按“无分析”口径保守定标；`simulated` 如实反映调用方声明（模拟必须声明 `simulated: True`）。
- 本里程碑真实通道未接线：diagnose_fn 由调用方注入（测试用模拟；真实通道须经用户批准，届时经 M2 `diagnose` 注入，自带 ModelBudget 预算、SupervisorLimits 限额与 configs routing，M4 不另建预算/路由/checkpoint 平行实现，M4 自身永不发网络/教师调用）。

## 4. 五类建议口径（RECOMMENDATIONS）

| 建议 | 口径 | 触发路径 |
|---|---|---|
| `RECOMMEND_PROMOTE` | 推荐按 Candidate→Verified→Reusable 逐级晋升（逐级护栏不变，不自动批准 Admission/Installation/训练） | 无 hard block + 分析一致/独立/充分 + 无 fatal/unknown + 引用到真实证据 |
| `RESTRICTED_DOMAIN_NEW_VERSION` | 历史契约与目标适用域不相容时，按 D2 登记父 ID 建受限域新版并重核摘要（不继承旧授权） | 分析显式提出，引用到真实证据，且无更保守触发条件命中 |
| `REQUEST_EVIDENCE` | 请求补证（缺测试/负对照/digest/污染判定等，或复用价值 doubtful、证据 insufficient，或晋升/受限域新版建议无真实证据引用） | UNVERIFIED（非许可类）；分析 doubtful/insufficient；无引用降级 |
| `RECOMMEND_REJECT` | 建议拒绝（证据链断裂、测试失败、负对照未检出、污染未清——确定性可判） | hard block 且 BLOCKED 检查 ∈ {digest_evidence, test_evidence, contamination}；契约 inconsistent |
| `NEEDS_USER_DECISION` | 需要用户/人工决定（许可义务、版本谱系、fatal 风险、AI 无法判定的 unknown、分析缺失） | hard block 且 BLOCKED 检查 ∈ {license, version_parent}；许可 REVIEW_REQUIRED 封顶；分析 fatal/unknown；确定性全 PASS 但无分析 |

封顶规则（确定性优先）：任一检查 UNVERIFIED 时，`RECOMMEND_PROMOTE` / `RESTRICTED_DOMAIN_NEW_VERSION` 一律降级——许可类 UNVERIFIED 降为 NEEDS_USER_DECISION，其余降为 REQUEST_EVIDENCE。任何建议都保留 `requires_human_signoff=True`。

## 5. 离线汇总结果（真实审核包，仅确定性核查）

运行方式：`review_packet(json.load(GATE1_REVIEW_PACKET_20261213.json))`，**不注入 diagnose_fn（无任何真实或模拟模型调用）**；审核包只读，未改一字。

- 汇总：total=12；by_recommendation = {RECOMMEND_PROMOTE: 0, RESTRICTED_DOMAIN_NEW_VERSION: 0, REQUEST_EVIDENCE: 0, RECOMMEND_REJECT: 0, NEEDS_USER_DECISION: 12}；auto_promoted=0；requires_human_signoff=True。
- 逐候选（d/t/v/c/l = digest/test/version/contamination/license）：

| symbol | candidate_id（前 12 位） | d t v c l | 建议 |
|---|---|---|---|
| strip_syntax | dcf34f65a4e5… | P P P P U | NEEDS_USER_DECISION |
| normalize_from_import_string | 4d20c80014b9… | P P P P U | NEEDS_USER_DECISION |
| bound | b42e1bb6d0a4… | P P P P U | NEEDS_USER_DECISION |
| wrap | a09638095176… | P P P P U | NEEDS_USER_DECISION |
| absolute_url | 0a033b465f36… | P P P P U | NEEDS_USER_DECISION |
| prepend_www | a5e1ee5513b8… | P P P P U | NEEDS_USER_DECISION |
| is_insecure_scheme | f6226d1be1f7… | P P P P U | NEEDS_USER_DECISION |
| update_scheme | ee6f6306c376… | P P P P U | NEEDS_USER_DECISION |
| url_equal | 05c0f7cc336d… | P P P P U | NEEDS_USER_DECISION |
| url_concat | ee875899bdae… | P P P P U | NEEDS_USER_DECISION |
| diff_day | 4d786bcbad90… | P P P P U | NEEDS_USER_DECISION |
| get_q_date | d9b227b8f9fb… | P P P P U | NEEDS_USER_DECISION |

每条 evidence_refs=10（条目内实际存在的 digest 与证据文件路径），scope=本地研究与研究复用。
**如实标注**：本汇总是确定性程序的离线核查结果，不是真实生产/真实审核裁决；不含任何模型分析维度；12 候选的真实许可判断仍待人工（Muse）完成，之后才可能产生晋升建议。

## 6. 明确声明：AI 审核不自动真实晋升、不冒充独立测试与形式化证明

- 本模块**不 import `primitive_ingest`**，从结构上不可能调用 `promote`、构造 `HumanReviewer`/`TrustedProgram` 或写晋升记录；`review_packet` 的 `auto_promoted` 恒 0。真实晋升仍只走 `primitive_ingest.promote` 的受信权威通道（`_authority_record`：“model input cannot promote”）。
- AI 输出只是**建议**：不冒充独立测试（行为/负对照证据是既有有界检查，AI 不重跑、不改断言）、不冒充独立 Oracle（Oracle 私有面被投影剔除）、不构成形式化等价证明（D4 口径不变：随机测试/有限样本不解释为一般性等价证明）。
- 晋升护栏不变：达标逐级 Candidate→Verified→Reusable，不自动批准 Admission/Installation/训练用途；污染门禁只认 clean/有界证据分支；许可义务（含 Llama 3 类硬阻断、复合许可）仍是约束。
- 模拟/模拟标注：测试中所有模型行为均为注入的模拟 diagnose_fn（声明 `simulated: True`，结果 `simulated=True`）；离线汇总无任何模型调用（`analysis_status='not_requested'`）。

## 7. 人工签批保留与受托自动晋升另行设计

- 每个建议结果 `requires_human_signoff=True`：AI 审核只产出结构化建议单，真实晋升必须人工签批后经受信通道执行（含 BoundedContaminationApproval 按原机制由审核端在调用时提供）。
- **受托自动晋升（AI 在人工预授权范围内自动执行逐级晋升）本单不做**，其授权边界、限额、可撤销性与审计要求需另行设计并单独审批；本模块不预留、不暗示任何自动晋升能力。

## 8. 对 BIR/BCS 机制的改动（单列）

无。未改 BIR v0.2 / BCS v0.1 / Primitive v0.2 冻结协议、coverage 口径、Validator/Oracle 标准、污染排除表与任何历史证据；`data_factory/primitive_ingest.py`、`supervisor_diagnosis.py`、`supervisor_actions.py`、`common/*` 均未改动（仅被复用）。

## 9. 改动清单

新建（共 3 个文件，未改任何既有文件）：

- `data_factory/supervisor_review.py`（599 行，含第二轮/第三轮定点修复；行号 2026-12-17 实测）：:47 RECOMMENDATIONS 五值枚举；:65 默认 scope 常量；:101/:204/:232/:267/:295 五个确定性核查；:321 `deterministic_checks`；:361 实际存在证据引用收集（不虚构、精确相等匹配）；:396 分析归一化（fail-closed）；:456 建议决策与确定性封顶（PROMOTE/RESTRICTED 须非空引用）；:486 `review_candidate`；:566 `review_packet`。
- `tests/test_supervisor_review.py`（452 行，24 项）：:106 DeterministicChecksTest（全 PASS / 硬阻断 / 缺失不猜测 / 非 dict 报错）；:149 ReviewCandidateTest（硬阻断不调 diagnose_fn 且按类型定标、齐备+支持→RECOMMEND_PROMOTE 且引用证据、无引用/伪造引用降级、受限域、许可 UNVERIFIED 封顶、无 fn 不晋升、分析错误/非法 fail-closed、simulated 如实标注、私有字段不进模型输入）；:270 ReviewPacketTest（计数/auto_promoted=0/隔离临时 Store 候选状态不变 + mock promote 计数 0、非法结构 ValueError 不部分冒充、枚举固定）；:338 EvidenceCitationAndCompletenessTest（第二轮 ds verify 回归：子串/名称冒充剔除、删 reuse_evidence / source / 两块绑定字段 → UNVERIFIED 不晋升、RESTRICTED 须非空引用）；:406 TopLevelCompletenessAndSourceBindingTest（第三轮 ds verify 回归：顶层 candidate_id 缺失 → UNVERIFIED / 非字符串 123 → BLOCKED、source[0].sha256 ≠ reuse_evidence.source_sha256 → BLOCKED、删 symbol/restricted_domain/review_decision → UNVERIFIED，均不得 RECOMMEND_PROMOTE）。
- `reports/data_factory/SUPERVISOR_M4_REVIEW_20261214.md`：本报告。

## 10. 测试改动清单

- 新增：`tests/test_supervisor_review.py`（24 项，全部新写；其中 5 项为第二轮 ds verify 回归，见 §12，3 项为第三轮 ds verify 回归，见 §13）。
- 跳过：无。放宽断言：无。未改任何既有测试；未动冻结测试。
- 定向自检结果（本单执行，仓库根目录）：
  - `.venv-df/bin/python -m py_compile data_factory/supervisor_review.py tests/test_supervisor_review.py` → 通过
  - `.venv-df/bin/python -m unittest discover -s tests -p 'test_supervisor_review.py' -v` → **Ran 24 tests … OK**（常模与 -O 双模，见 §12/§13）
  - 离线汇总（只读审核包）：12/12 NEEDS_USER_DECISION、auto_promoted=0（见 §5）
- **全量双模（常模 916 项 / -O 916 项 + D1/D2 + 冻结审计）按工单留给验收窗口执行，本单未跑**。

## 11. 交接验收

- 验收命令（验收窗口）：
  - `.venv-df/bin/python -m unittest discover -s tests`（期望 OK，skipped=1 即 DF_T21）
  - `.venv-df/bin/python -O -m unittest discover -s tests`（同样 916 项）
  - `.venv-df/bin/python -B -m unittest discover -s d1-d2 -v`（D1 10/10、D2 6/6）
- 需人工确认点：
  1. 12 候选许可义务（REVIEW_REQUIRED，MIT/BSD-2/BSD-3 原件摘要在包内）是唯一卡点，许可判断属人工，AI 不代判；
  2. 本批无真实模型调用；未来接真实诊断通道须用户批准后经 M2 `diagnose` 注入（预算/限额/路由复用）；
  3. 受托自动晋升另行设计，未包含在本单；
  4. 流程差异更正：本单要求“只新建 allowed.txt 中 3 个文件”，验收侧已确认 allowed.txt 与本单三文件范围一致（`data_factory/supervisor_review.py`、`tests/test_supervisor_review.py`、本报告），未扩大范围。


## 12. 第二轮 ds verify FAIL 修复记录（2026-12-17）

ds verify（2026-12-17 01:44）3 项阻断，当日定点修复，仍仅限 allowed 三文件、未扩大范围：

1. **evidence_refs 子串冒充**：`review_candidate` 尾部原用 `ref in canonical(entry)` 子串匹配，`'a'`、`'candidate_id'`、symbol 值、digest 真子串均可冒充证据引用拿到 RECOMMEND_PROMOTE。修复：删除 canonical 子串匹配，cited 只保留与 `_collect_available_refs` 已收集的 available_refs **精确相等**的引用（去重、保序），available_refs 之外一律剔除；`canonical` 导入随之删除（模块内无其他用途）。
2. **证据缺字段未标 UNVERIFIED**（`_check_digest_evidence`）：原删 `reuse_evidence`、`source` 或两块 `candidate_id` / `candidate_record_sha256` 后仍全 PASS + RECOMMEND_PROMOTE。修复：`license_evidence` / `reuse_evidence` 两块必须存在且为 dict（缺块/非 dict → missing 记块级与绑定字段，license 原有 license_sha256 记录保留）；两块 `candidate_id`（非空 str）、`candidate_record_sha256`（64-hex）与 `reuse_evidence.source_sha256`（64-hex）必须存在——缺失/None → missing（UNVERIFIED），存在但形态非法 → malformed（BLOCKED）；`source` 缺失/None → missing，存在但非非空 list/tuple 或行缺 sha256 digest → malformed；一致性检查（mismatched）保留不变；PASS detail 按新齐备集更新。真实审核包与测试 fixture 均含全部字段，12/12 与既有用例不受影响。
3. **RESTRICTED_DOMAIN_NEW_VERSION 无引用透传**（`_analysis_recommendation`）：analysis 建议 RESTRICTED 且 `evidence_refs=[]` 时原样透传。修复：RECOMMEND_PROMOTE 与 RESTRICTED_DOMAIN_NEW_VERSION 均须非空 cited_refs，否则降级 REQUEST_EVIDENCE；RECOMMEND_REJECT / NEEDS_USER_DECISION / REQUEST_EVIDENCE 为保守标签，保持现有透传不变。

回归测试与实测数字：`tests/test_supervisor_review.py` 追加 `EvidenceCitationAndCompletenessTest`（5 项：子串/名称/digest 子串冒充剔除并降级、删 reuse_evidence 与 source、删两块 4 个绑定字段 → digest_evidence UNVERIFIED 且不 PROMOTE、RESTRICTED 无引用 → REQUEST_EVIDENCE / 有引用 → RESTRICTED_DOMAIN_NEW_VERSION）。定向双模（常模与 `-O` 同命令）均 **Ran 21 tests … OK**（旧 16 项 + 新 5 项）。真实审核包离线汇总复核：12/12 NEEDS_USER_DECISION、digest_evidence 全 PASS、auto_promoted=0（与 §5 一致）。§9 行号/项数、§10/§11 数字已同步为 21 项与 913 项（892+21，skipped=1 即 DF_T21）；全量双模留验收窗口执行。

> 注：本节“21 项 / 913 项（892+21）”为第二轮当时数字，仅作历史保留；现行数字为 24 项 / 916 项（892+24，skipped=1 即 DF_T21，常模与 -O），见 §13。

## 13. 第三轮 ds verify FAIL 修复记录（2026-12-17）

ds verify（2026-12-17 03:06）2 项阻断 + 1 项附加观察，当日定点修复，仍仅限 allowed 三文件、范围未扩大：

1. **顶层 candidate_id 缺失/非字符串仍全 PASS + RECOMMEND_PROMOTE**（`_check_digest_evidence`）：原两块绑定比较用 `isinstance(candidate_id, str)` 静默跳过，candidate_id 本身无缺失/形态检查；candidate_id 缺失或为 123 时，review_packet 虽拒绝，但公开入口 `deterministic_checks` / `review_candidate` 未挡。修复：顶层 candidate_id 缺失/None → missing 记 `candidate_id`（UNVERIFIED）；非非空 str → malformed 记 `candidate_id`（BLOCKED）；绑定比较逻辑保留（candidate_id 合法时两块 candidate_id 必须与顶层相等，不等 → mismatched），candidate_id 缺失/非法时不再做绑定比较，避免重复记名。
2. **source 摘要未与 reuse_evidence.source_sha256 交叉校验**（同函数）：原只校验 source[].sha256 为 64-hex 形态；把 source[0].sha256 改成 'a'*64 仍 PASS + RECOMMEND_PROMOTE。修复：当 reuse_evidence.source_sha256 与 source[0].sha256 均为合法 digest 且不相等 → mismatched 记 `source[0].sha256 != reuse_evidence.source_sha256`（BLOCKED）；任一缺失/形态非法时走既有 missing/malformed，不重复记 mismatched；只比 source[0]，不做成员匹配。
3. **附加观察：顶层固定字段缺失仍全 PASS**（同函数）：原删 symbol / restricted_domain / review_decision 仍全 PASS + RECOMMEND_PROMOTE，review_decision 缺失时 `_entry_scope` 回退 DEFAULT_REVIEW_SCOPE。修复：symbol / restricted_domain 缺失/None → missing、非非空 str → malformed；review_decision 缺失/None → missing、非 dict → malformed（不校验其内部 state/scope 取值，`_entry_scope` 回退逻辑保留不动——缺失已被 UNVERIFIED 封顶挡住 PROMOTE）。以上字段并入 digest_evidence 完整性集（5 项 check id 不变、不新增 check id，detail 如实列名）；PASS detail 文案同步更新，声称的齐备/绑定集与实际校验一致（含 candidate_id、symbol、restricted_domain、review_decision、source[0]↔reuse_evidence.source_sha256 交叉绑定）。

回归测试：`tests/test_supervisor_review.py` 追加 `TopLevelCompletenessAndSourceBindingTest`（3 项：顶层 candidate_id 缺失 → UNVERIFIED / 非字符串 123 → BLOCKED；source[0].sha256='a'*64 与 reuse 不一致 → BLOCKED 且 detail 如实记 `source[0].sha256 != reuse_evidence.source_sha256`；删 symbol / restricted_domain / review_decision → UNVERIFIED；均断言 != RECOMMEND_PROMOTE；复用 `_full_entry` + `copy.deepcopy` 改字段，引用取精确 projected license_sha256，非 PASS 封顶路径均被验证）。定向双模（常模与 `-O` 同命令）均 **Ran 24 tests … OK**（21 项 + 新 3 项）。真实审核包离线汇总复核（只读 `GATE1_REVIEW_PACKET_20261213.json`、不注入 diagnose_fn）：total=12、12/12 NEEDS_USER_DECISION、digest_evidence 全 PASS、auto_promoted=0、analysis_status 全 not_requested（与 §5 一致，12 候选不受影响）。

数字同步：§2 digest_evidence 行、§9 行号/项数、§10/§11 数字已同步为 24 项与 916 项（892+24，skipped=1 即 DF_T21，常模与 -O 两处）；全量双模留验收窗口执行。本报告其余结论（签批 / training / 不自动晋升口径）不变。
