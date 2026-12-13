# Data Factory 工单 01 模拟审核复跑 · Reusable 段（2026-12-13）

## 结论

- 按用户 2026-12-13 新定口径（按 D2，独立消费流程即算独立复用，不要求外部部署/独立人工审计；逐项确认留待前端审核，已记 `docs/decisions.md`，提交 `20614b8`），在**临时 Store 副本**中复跑全链：12 个候选模拟 `Candidate → Verified` **12/12 通过**，模拟 `Verified → Reusable` **12/12 通过**。
- 上一轮（`GATE1_SIMULATION_REVIEW_20261213.md`，提交 `d636256`）Reusable 的唯一阻断是 reuse artifact 如实铸为 `independent=False`。本轮唯一变化是 reuse artifact 按 D2 口径铸 `independent=True`（依据包内 `research-consumer-PASS` 独立消费流程，payload 内标注口径来源为用户 12-13 决定、逐项确认待前端）；其余铸造口径与上一轮完全一致。改完后**没有出现其他阻断**，全链通。
- 这仍只是前端真实审核前的模拟演练，**没有任何候选被真实晋升**。真实签发时每项的独立复用判定仍须用户在前端逐项确认，不能由模拟结果替代。

## 逐候选结果（临时 Store 内）

| 候选 | 模拟 Verified | 模拟 Reusable | 临时 Store 终态 |
|---|---|---|---|
| `strip_syntax` | PASS | PASS | Reusable |
| `normalize_from_import_string` | PASS | PASS | Reusable |
| `bound` | PASS | PASS | Reusable |
| `wrap` | PASS | PASS | Reusable |
| `absolute_url` | PASS | PASS | Reusable |
| `prepend_www` | PASS | PASS | Reusable |
| `is_insecure_scheme` | PASS | PASS | Reusable |
| `update_scheme` | PASS | PASS | Reusable |
| `url_equal` | PASS | PASS | Reusable |
| `url_concat` | PASS | PASS | Reusable |
| `diff_day` | PASS | PASS | Reusable |
| `get_q_date` | PASS | PASS | Reusable |

无失败项，无确切报错需要记录；有界污染批准在 Verified 与 Reusable 两次均已提供并被接受。

## 铸造口径（与上一轮相同，仅 reuse 独立性变化）

- `test`：包内 `behavior`（failed=0、不可变参数未变）与 `mutation` 负对照检出，铸 `kind=test,status=PASS,independent=True`，保留“不证明全输入域”限制。
- `license`：Muse 审核意见、非签发，`kind=license,status=allowed`，仅限本地研究与研究复用，不含训练导出/再分发/权重发布。
- `contamination`：直接铸包内 `bounded_objects` 的 bounded-result、decision、contamination 三个内容寻址对象（铸造 ref 与包内 key 逐项一致，已断言）；模拟批准为 `BoundedContaminationApproval(simulation_authority, digest(contamination_payload))`，两次晋升均提供。污染仍为有界标准，缺口保留：BackendForge 56 与 CoderEval 53 个原始 revision 无法证实、训练截止日/时间窗依据待定。
- `reuse`：包内 `reuse_evidence` 原样附入 payload，`kind=reuse,status=PASS,independent=True`；独立性依据标注为用户 2026-12-13 的 D2 口径决定，逐项确认待前端。

## 隔离与真实 Store 核验

- 真实 Store（仓库 `data/`）复制到 `/tmp/gate1-sim-reusable-20261213-*/store`，全部铸造与 `promote()` 只在临时副本；跑完已删除，复核输出 `temp_store_absent True`。
- 模拟 authority 为 `TrustedProgram("SIMULATION-ONLY gate1-review-dry-run 20261213")`，每次晋升 reason 均写明 `SIMULATION ONLY dry-run; no real promotion or issuance`；未构造或冒充用户的 `HumanReviewer`。
- 未修改仓库工作区、未做任何 git 操作；Astra 未提交的 `data_factory/teacher_batch.py` 未被触碰，干跑前后 `git status --short` 均只有该未跟踪文件。模拟脚本已从天逸 `/tmp` 删除。
- 干跑后以 SQLite 只读模式核验真实 `data/index.sqlite`：

```text
channel_counts {'primitives': 12, 'projects': 11, 'review': 94}
primitive_promotions 0
packet_ids_in_store 12 / 12
primitive_states {'Candidate': 12}
```

即真实 `primitive_promotions=0`，12 个候选仍全部为 `Candidate`。
