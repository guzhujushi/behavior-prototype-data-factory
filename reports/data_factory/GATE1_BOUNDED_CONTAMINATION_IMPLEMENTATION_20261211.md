# 门1有界污染门禁最小实现（2026-12-11）

## 结论

实现独立的 `SATISFIED_BOUNDED_STANDARD` 分支，原 clean 分支及其他晋升门槛不变。无实际候选晋升、准入或安装，无历史证据/晋升记录改写。验收结果见后文。

## 改动与证据

- [primitive_ingest.py](../../data_factory/primitive_ingest.py) `_verified_evidence_problem`：原文 `payload.get("status") == "clean"` 与 `payload.get("matches", []) == []` 保留；新增调用 `_bounded_contamination_ok`。test独立PASS、license allowed、逐级晋升、当前排除表实际匹配拒绝及snapshot检查保留。
- 同文件 `_bounded_contamination_ok` 原文 `payload.get("matches") == []`，缺失字段不会默认空列表；非空字符串缺口列表、非空 scope/method、当前candidate记录摘要、当前排除表摘要均必需。
- 同文件 `BoundedContaminationApproval` 原文 `_authority_record(self.authority)`，只接受既有 HumanReviewer/TrustedProgram；受信入口审核完整payload后构造对象，传入 `promote(..., bounded_approvals=...)`。payload/decision中的布尔值、authority字典或decision_ref不具授权效力。此对象与既有authority一样属于可信应用代码边界，不能由模型JSON反序列化创建。没有新增CLI自动批准入口。
- 同文件 `_bounded_contamination_ok` 原文 `a.evidence_sha256 == digest(payload)`：审批绑定完整证据，其中包括candidate、scope、gaps、method、result_ref及decision_ref。decision artifact须与上述候选/范围/缺口等字段逐一相等，不能把一个候选或范围的决定挪给另一个。
- [storage.py](../../data_factory/common/storage.py) `Store.artifact` 原文 `safe(value)`、`content = canonical(value)`；`Store.read` 原文 `if digest(result) != ref:`。artifact为通用JSON，不通过污染状态枚举Schema。无需修改任何Schema。

## 证据接口与受信审核边界

有界payload需包含：kind=contamination、status=SATISFIED_BOUNDED_STANDARD、candidate_id、candidate_sha256（整个当前Candidate记录摘要）、exclusion_table_sha256、显式matches=[]、非空gaps列表、scope、method、result_ref、decision_ref。

result_ref、decision_ref均是Store内容寻址artifact ID（即内容SHA256），且须随evidence一起加载；不是裸路径。decision内容须绑定candidate_id、candidate_sha256、exclusion_table_sha256、scope、gaps、method、result_ref。受信审核者核验检查结果、方法和决定的真实性/适用性后，构造绑定完整payload摘要的审批对象；校验器不从自称批准的文本自动推导授权。其他引用内容变化导致Store读摘要错误，或新artifact ID使审批摘要失配。Reusable必须再次提供受信审批，且仍重新检查当前排除表及全部Verified门槛。

适用范围是已审核scope的精确绑定，不扩展为任意生产用途；本接口不授予训练、正式安装或调用资格。不针对任何试点符号、12个候选ID或缺口文本硬编码。

## 测试改动清单

新增 [test_bounded_contamination.py](../../tests/test_bounded_contamination.py)，6个测试方法：

1. `test_positive_and_reusable_requires_reapproval`：完整有界正例及Reusable无重新审批拒绝/有审批通过。
2. `test_missing_or_forged_authority`：无审批、布尔值、authority字典伪造拒绝。
3. `test_missing_and_mutated_fields_fail_even_with_new_hash_approval`：遍历删除全部payload字段；非空matches、空/变化缺口、错candidate/摘要、旧排除表、不同scope、失效引用等负例。
4. `test_rehashed_evidence_does_not_reuse_approval`：修改证据并重新存artifact不得沿用原审批。
5. `test_artifact_tampering_detected`：篡改磁盘artifact触发摘要拒绝。
6. `test_current_real_matches_override_approval_and_no_skipping`：当前表实际命中拒绝、不可Candidate直接Reusable。

原 [test_chain_promotion_export.py](../../tests/test_chain_promotion_export.py) 测试完全未修改，clean路径和原晋升回归沿用。无删除、跳过新增或断言放宽；全量DF_T21预期环境跳过另记。测试仅使用TemporaryDirectory Store与fixture，不计正式晋升或生产证据。

## 对 BIR/BCS 机制的改动

无。冻结wire、primitive promotion记录结构、Schema、Validator、coverage及准入安装机制均未改。生产代码试点名自查仅命中原有错误文本“history is not a valid chain”，无新增试点名或硬编码。

## 验收数据

|检查|结果|耗时|
|---|---|---|
|定向新用例+原晋升回归|22项，OK，退出0|30.656秒|
|恢复后完整常模|564项，OK (skipped=1)，退出0|1446.665秒|
|恢复后完整-O|564项，OK (skipped=1)，退出0|1453.117秒|
|D1+D2独立模块|D1 10/10、D2 6/6，OK，退出0|52.252秒|
|d1-d2目录套件|6/6，OK，退出0|1.450秒|

完整双模包含冻结检查，0违规；唯一跳过沿用DF_T21环境缺失，未调整测试。原558项增加本次6项=564。未使用过期verify_release。

初次常模564项、1444.562秒及-O564项、1466.058秒均完整结束、退出1，errors=2、skipped=1；错误均在 `test_p4_primitive_admission.AdmissionEvidence.test_other_independent_oracles` / `test_take_locked_target_and_source_doctests`，原因是既有外部测试夹具 `/tmp/mi-pilot` 缺失。恢复more-itertools源码并固定到测试指定 `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179` 后，从头完整重跑双模得到上表通过结果。无跳过/断言放宽，不将初次失败视为实现通过，也不拼接部分运行结果。测试源码与正式证据未改。

[本轮日志目录](gate1-bounded-contamination-20261211/)含初次失败、恢复后双模、定向与D1/D2完整日志。
