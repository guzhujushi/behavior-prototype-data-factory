# M2 晋升、污染索引与 M3 导出准入交付报告

## 分支与范围

- 分支：`codex/chain-promotion-export`
- 基线：`main` @ `2f993f6`（任务 2 通用 M3 Runner 已合入）
- 未修改 `main`，未 force-push，未执行合并；合并与最终验收由验收方完成。
- 新增 `data_factory/contamination.py`、`schemas/primitive_promotion.schema.json`、`schemas/m3_admission.schema.json` 和 `tests/test_chain_promotion_export.py`；扩展 `primitive_ingest.py`、`training_admission.py`、`dataset_export.py`，并在固定 Store 通道中加入 `primitive_promotions`。
- `data_factory/d2_pilot.py`、D1/D2 试点与准入、DF2、任务 1 切片/检索、任务 2 Runner 均未修改。

## 分项完成

### M2 晋升

`ingest()` 对模型输入始终只保存 Candidate；proposal Schema 不接受可自报的晋升状态。晋升只能由 `TrustedProgram` 或 `HumanReviewer` 调用 `promote()`，并强制经过 `Candidate -> Verified -> Reusable`，不能跳级。Verified 要求独立 PASS 测试、允许的许可，以及绑定同 candidate ID、当前排除表哈希且无命中的污染证据；Reusable 要求独立 PASS 复用证据，同时复核前置 Verified 证据。`primitive_status()` 返回当前状态和不可变历史，其中记录 authority、时间、理由、证据引用、catalog/排除表哈希及前置晋升 ID。

### 污染排除与 lineage/clone 索引

`ExclusionTable` 直接解析冻结的 `reports/data_factory/EXCLUSION_v0.1.md`，匹配项目名与固定 commit，只检查结构化来源身份，不扫描自由文本 rationale。Primitive 入库命中时只写 `quarantine`，返回 `state=Excluded` 且不写 `primitives`；晋升前再次检查当前表。M3 导出准入同样阻断命中来源及其连通组。

`dataset_export.lineage_index()` 对候选记录按仓库别名、lineage、clone hash、任务族、任务和轨迹建立确定性连通分组，输出记录级/组级索引并自校验 `sha256`。M3 正式导出写出 `lineage_index.json` 并把文件哈希加入 manifest；D2 输出不增加该文件，保持原行为。索引使用调用方提供的 clone 身份，不声称已经实现近似克隆发现。

### M3 导出准入

`M3Admission` 要求操作者按记录 digest 审核为 approved、许可 allowed、污染 clean，同时要求记录与轨迹均为 `real` 且 `terminal=PASS`。轨迹必须存在于固定 `m3_runs` 通道，resume 签名可重放，`verify_run()` 返回 PASS，目标记录与轨迹中的 reasoning_action 逐字段一致。准入证据记录 record/trajectory/review/policy/exclusion 哈希，并保留 Runner 的 `training_eligible` 与 `review_required` 标记。Mock/fixture、未审核、不可重放或非 PASS 记录均不能进入正式导出。

`dataset_export` 保持正式导出默认关闭；没有显式 admission 时继续以 `exclusions_unverified` 拒绝。CLI 新增显式 `--admission-kind {d2,m3}`，未指定时仍按旧 D2 policy 走 D2，M3 policy 仅在自身 `m3-admission-0.1` Schema 下启用。

## Mock 端到端演练

演练完全使用临时 Store、本地源码夹具、`ScriptedTeacher`、本地 Mock Oracle/verifier 和冻结排除表，不访问任何教师或网络端点，不消耗 API 额度。

| 环节 | 实际结果 |
| --- | --- |
| 候选 | `int.increment` reuse proposal 保存为 `Candidate`，candidate ID `6ae7ac7ccbbe1af451e6766b4ce6e75fee4fc8dedf1ea33d28ff08f8ebd43955` |
| 晋升 | `Candidate -> Verified`（trusted-program `local-drill-tests`）再 `Verified -> Reusable`（human-reviewer `local-drill-operator`）；回查状态 `Reusable`，历史 2 条 |
| Mock 轨迹 | `mode=mock`、`terminal=PASS`、`training_eligible=false`；即使有本地审核，正式导出 0 行，过滤原因 `mock_or_fixture=1` |
| 本地 real-mode 夹具 | `mode=real`、`terminal=PASS`、重放 `verify_run status=PASS/terminal=PASS`；operator review + replay 后正式导出 1 行，过滤原因为空 |
| lineage 索引 | 放行导出包含 `lineage_index.json`，索引自哈希 `cdf84c3d6440b4eb3fc993a7d1db9868a401fa130a78d6f91052030f917ea2a3` |
| 污染排除 | `psf/requests` 来源记录与其安全 lineage 关联记录被整组阻断，导出 0 行，`evaluation_lineage=2` |
| 默认关闭 | 不提供 admission 时导出 0 行，过滤原因 `exclusions_unverified=1` |

## 测试结果

```bash
.venv-df/bin/python -B -m unittest discover -s tests -v
# Ran 132 tests in 74.104s
# OK (skipped=1)
```

全量结果为 131 项通过、1 项按原设计因可选 Dataset 依赖缺失跳过。既有 116 项基线全部保持通过；新增 `test_chain_promotion_export` 16 项全部通过。D1/D2 相关回归 16 项全部通过，其中 D2 通道 6 项全部通过。

## 边界

- 本次没有真实教师试跑或业务验收；未调用学校 API、付费 DeepSeek、FreeLLM 或其他外部模型，未产生 API 费用。
- `mode=real` 的放行演练是本地 real-mode-shaped fixture，不是真实教师业务轨迹，不能作为模型质量或泛化证据。
- 冻结排除表 markdown 本身未修改，其内容哈希保持不变；文档中“索引尚未建立”的历史表述仍保留在冻结文本里，当前实现状态以本报告和 README 为准。
- 正式导出仍默认关闭；真实污染审查、许可、Provider 证据、自动近似克隆发现和公共项目安全执行仍是后续验收门槛。
- 未修改 `configs/.env`、`.venv-df`，未新增依赖，未记录任何密钥或端点凭据。
