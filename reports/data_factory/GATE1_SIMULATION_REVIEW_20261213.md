# Data Factory 工单 01 模拟审核干跑报告（2026-12-13）

## 结论

- 12 个候选在**临时 Store 副本**中模拟 `Candidate → Verified`：**12/12 通过**。
- 随后模拟 `Verified → Reusable`：**12/12 如实失败**。包内复用证据为 `research-consumer-PASS`，研究消费者与上游调用方及 A2 测试相互独立，但包内同时明确写道“独立复用定稿的验收条件未能核对；自编有限研究流程不冒充外部部署或独立人工审计”。因此本次没有把 reuse artifact 凑成 `independent=True`，而是铸造 `status=PASS, independent=False` 并保留缺口；`promote()` 对 12 项均返回：`ValueError: Reusable promotion requires independent PASS reuse evidence for this candidate`。
- 这只是前端真实审核前的模拟演练，**没有任何候选被真实晋升**。

## 模拟边界声明

- 真实 Store 路径为天逸仓库内 `data/`；干跑前复制到 `/tmp/gate1-simulation-20261213-*/store`，全部 artifact 铸造与 `promote()` 调用只发生在临时副本。
- 模拟 authority 为 `TrustedProgram("SIMULATION-ONLY gate1-review-dry-run 20261213")`；每次晋升 reason 均写明 `SIMULATION ONLY dry-run; no real promotion or issuance`。
- 没有构造或冒充用户的 `HumanReviewer`，没有模型自授权签发。
- 临时 Store 已在干跑结束时删除，复核输出为 `temp_store_absent`。
- 没有修改仓库工作区、没有 `git add/commit/push`；Astra 未提交的 `data_factory/teacher_batch.py` 未被触碰，干跑前后 `git status --short` 均只有该未跟踪文件。
- 许可 `allowed` 是 **Muse 审核意见、非签发**，且只限“本地研究与研究复用”；不包含训练导出、再分发或权重发布。义务为保留版权/许可/免责声明；BSD-3-Clause 另禁止未经许可使用项目或贡献者名义背书。

## 铸造与判定口径

- `test`：源自包内 `behavior` 与 `mutation`。12 项均为 `failed=0`、不可变参数未变、常量 `None` 变异负对照被检出；包内义务将其称为有限独立行为测试，因此模拟 artifact 为 `kind=test,status=PASS,independent=True`，同时保留“不证明全输入域”的限制。
- `license`：源自包内 `license_evidence` 的许可标签、文件、SHA-256、引文、用途与义务；按上述 Muse 审核意见铸造 `kind=license,status=allowed`，明确排除训练导出/再分发/权重发布。
- `contamination`：直接铸造包内 `bounded_objects` 的 bounded-result、decision、contamination 三个内容寻址对象。包内 contamination 的 `decision_ref` 已是 decision artifact 的 SHA-256，`result_ref` 已是 bounded-result artifact 的 SHA-256；三者均作为 evidence 一并加载。模拟批准为 `BoundedContaminationApproval(simulation_authority, digest(contamination_payload))`。污染状态为 `SATISFIED_BOUNDED_STANDARD`、`matches=[]`，缺口为 BackendForge 56 个与 CoderEval 53 个原始 revision 无法证实、模型训练截止日及最终题目时间窗依据待定。
- `reuse`：源自包内 `reuse_evidence`。虽有 `research-consumer-PASS` 与 dependency-removal 检出，但独立复用定稿验收条件未核对，故 `independent=False`；这是 Reusable 全部失败的唯一确切原因。

## 逐候选结果

| 候选 | 许可（Muse 意见） | 行为证据 | 复用证据 | 污染证据 | 模拟晋升结果 | 缺口 |
|---|---|---|---|---|---|---|
| `strip_syntax` | MIT，本地研究/研究复用 allowed | 15 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `normalize_from_import_string` | MIT，本地研究/研究复用 allowed | 14 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `bound` | MIT，本地研究/研究复用 allowed | 1,356 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `wrap` | MIT，本地研究/研究复用 allowed | 2,244 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `absolute_url` | BSD-2-Clause，本地研究/研究复用 allowed | 12 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `prepend_www` | BSD-2-Clause，本地研究/研究复用 allowed | 8 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `is_insecure_scheme` | BSD-2-Clause，本地研究/研究复用 allowed | 53 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `update_scheme` | BSD-2-Clause，本地研究/研究复用 allowed | 26 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `url_equal` | BSD-2-Clause，本地研究/研究复用 allowed | 386 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `url_concat` | BSD-2-Clause，本地研究/研究复用 allowed | 20 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `diff_day` | BSD-3-Clause，本地研究/研究复用 allowed | 1,605 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |
| `get_q_date` | BSD-3-Clause，本地研究/研究复用 allowed | 39 项，0 失败，变异检出 | research-consumer-PASS；独立性未定稿 | bounded，matches=[] | Verified PASS；Reusable FAIL | 独立复用验收条件未核对 |

## 真实 Store 核验

干跑后以 SQLite 只读模式核验真实 `data/index.sqlite`，输出为：

```text
channel_counts {'primitives': 12, 'projects': 11, 'review': 94}
primitive_promotions 0
primitive_states {'Candidate': 12}
```

即真实 `primitive_promotions=0`，12 个候选仍全部为 `Candidate`；包内 12 个 candidate ID 均在真实 Store 中。临时 Store 已删除。

## 真实签发时前端需提供

1. **可信操作者入口**：前端必须绑定用户本人已认证会话；`HumanReviewer` 只能在用户逐项审完并明确确认后，由受信后端/operator-review interface 构造。浏览器提交的 JSON、模型输出或普通布尔值都不能直接变成 authority。
2. **完整 payload 审阅界面**：逐候选展示 candidate ID/SHA-256、来源、受限域、test/license/contamination/reuse 完整 payload、所有 artifact SHA-256、许可范围与义务、污染 scope/method/gaps、复用限制；不能只显示摘要或 PASS 徽标。
3. **分级、分项确认**：Verified 与 Reusable 分开批准，不可跳级；每项记录 reviewer、时间、reason、evidence refs。Reusable 时须再次提供有界污染批准。
4. **带外批准构造**：用户确认后，后端以其 `HumanReviewer` 身份构造 `BoundedContaminationApproval(authority, evidence_sha256=digest(contamination_payload))`，并把 test/license/bounded-result/decision/contamination（以及 Reusable 的新 reuse）artifact 一并传给 `promote()`。
5. **先解决 reuse 独立性口径**：前端需让用户明确判定现有自编有限研究消费者是否满足 Reusable 的 independent 标准；若不满足，须补独立复用证据。不能由前端默认勾选 `independent=True`。
6. **防陈旧与防重放**：签发前重新核对 candidate digest、catalog/provider snapshot、exclusion table SHA-256 与当前状态；payload 任一变化都应使旧批准失效并要求重审。
7. **边界提示**：界面须明确 Verified/Reusable 不等于 Admission、Installation、Binding、正式训练导出或再分发许可；许可批准仅限本地研究与研究复用。
8. **失败原样呈现**：`promote()` 的确切 problem 必须展示并保留审计记录，不得自动改证据、放宽门禁或把失败包装成通过。
