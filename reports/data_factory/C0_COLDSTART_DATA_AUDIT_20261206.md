# C0 现有冷启动数据审计（2026-12-06）

结论：当前可计入“新建 50 个独立合格任务”的数量为 **0**，距离首阶段 10 个还差 10 个、20 个还差 20 个、50 个还差 50 个。正式 Store 的 4 行是 2 个项目 + 2 个审核事件，不是任务。找到历史冷启动原始输出：11 行 = 8 GENERATED + 3 SKIPPED；此前 5/5/1 是包含 SKIPPED 的类别计数，实际生成是 **2/5/1**。8 个生成样本也不是 8 个独立任务，不能用“50−8”计算缺口。

## 结论总表

| 口径 | 数量 | 含义 |
|---|---:|---|
| 正式 data Store records | 4 | projects=2、review=2 |
| 正式 tasks / workspace_runs / m3_runs / events | 0 | 没有任务定义或执行证据入库 |
| 历史冷启动输出总行 | 11 | python_bir 5、primitive_composition 5、error_repair 1 |
| 历史生成 / 跳过 / 失败 | 8 / 3 / 0 | 实际生成类别为 2 / 5 / 1 |
| 历史生成样本所涉冻结任务 | 5 | T1/T8/T11/T19/T20；T1、T11 有重复表现形式 |
| 新增 query / recovery 合格任务 | 0 / 0 | 结构修复样本不能代替完整恢复轨迹 |
| 本范围可计入 50 个的新独立合格任务 | 0 | 冻结开发集不得复制计数；业务验证/独立 Oracle 验收证据不足 |

这里的 0 是本次实际 Store 与可追溯冷启动材料中“有证据通过全部条件且允许计数”的数量，不宣称仓库外不存在其他任务。未把配置阻塞或缺少验收证据标为模型负例。

## 逐项证据

### 正式 Store：4 行的真实内容

对 [data/index.sqlite](../../data/index.sqlite) 使用 sqlite3 URI `mode=ro` 并设置 `PRAGMA query_only=ON`，未实例化会建表的 Store。查询：

```sql
SELECT channel, count(*) FROM records GROUP BY channel;
SELECT count(*) FROM heads;
SELECT count(*) FROM ledger;
```

结果为 projects=2、review=2，heads=0、ledger=0；其余 channel 不存在记录。两项目为 boltons / more-itertools 的固定 commit 候选；两 review payload 的 `decision` 原文均为 `approved`，`reviewer` 为 `muse`。仅描述数据库事件，不等于用户确认，也不等于任务验收。

[storage.py](../../data_factory/common/storage.py) `Store.append` 原文 `PRIMARY KEY(channel,id)`（建表位于 `Store.__init__`），说明 records 是多种频道共用记录表，不能直接当任务计数。`Store.save_project_candidate` 原文 `self.append("projects", identity, row)`，`Store.review` 原文 `self.append("review", digest(event), event)`，与本次实测吻合。

### 原始冷启动输出：解开 8 与 11 的冲突

原始文件位于本机 `/tmp/acceptance-v013/coldstart-out`，只读解析 11 个 JSON 行；SHA256：`d8262b1b6b7c2fb7c1af624a48bc91f422ffcf18de3ddafa98ccf943137b1f01`。本表保留必要审计摘要，不复制独立 Oracle 或业务答案。

| unit（原文字段） | status（原文） | 结构/准备状态（原文字段） |
|---|---|---|
| python_bir:T1 | GENERATED | enter_behavior=PASS，final_acceptance=UNKNOWN |
| primitive_composition:T1 | GENERATED | preparation.status=PASS |
| python_bir:T8 | SKIPPED | reason=no configured material |
| primitive_composition:T8 | GENERATED | preparation.status=PASS |
| python_bir:T11 | GENERATED | enter_behavior=UNKNOWN，final_acceptance=UNKNOWN |
| primitive_composition:T11 | GENERATED | preparation.status=PASS |
| python_bir:T19 | SKIPPED | reason=no configured material |
| primitive_composition:T19 | GENERATED | preparation.status=PASS |
| python_bir:T20 | SKIPPED | reason=no configured material |
| primitive_composition:T20 | GENERATED | preparation.status=PASS |
| error_repair:0 | GENERATED | scope=undeclared integer-list symbol repair; independent business verification still required |

全部 11 行都有原文 `semantic: NOT_RUN`、`training_eligible: false`、`review: pending`。同目录 coldstart-store/index.sqlite 的 records 和 heads 均为 0；生成器产物是 JSONL 和 artifact，不能假定每行已写 tasks channel。

[TEST_TEACHER_HARNESS_v0.1.3.md](TEST_TEACHER_HARNESS_v0.1.3.md) §A3 原文 `Generated: 8 rows, Failed: 0, Skipped: 3` 与原始状态一致，但 `Categories: python_bir 5, primitive_composition 5, error_repair 1` 混用了全部输出行分类。本次仅追加更正记录，不重写历史正文。[PLAN_50_TASKS_20261129.md](PLAN_50_TASKS_20261129.md) 现状原文 `还差约 42 个` 不适用于本轮确认的独立合格口径。

### 可信接口、Oracle、Runtime 与重复性

[protocol_coldstart.py](../../data_factory/protocol_coldstart.py) `sample` 原文 `semantic='NOT_RUN', training_eligible=False`；`_candidates` 的组合分支原文 `allow_execution=False`，只调用 bind/prepare；BIR 分支只调用 Validator.check。修复分支检查结构门槛，未进行独立业务运行。[execution_v012.py](../../data_factory/adapters/execution_v012.py) `PureExecution.prepare` 原文 `pure composition linked; not independently verified`，`verify` 原文 `execution disabled by operator configuration`。因此 preparation PASS、enter_behavior PASS 都不能代替 Oracle 正反例及 Runtime smoke。

[protocol_suite.py](../../data_factory/protocol_suite.py) `contract_for` 原文 `interface_summary=spec['summary']`、`bir_bcs_sha256=digest(bcs)`，接口有操作者来源与摘要，不是全无接口；`build_jobs` 原文 `cases = {target: copy.deepcopy(catalog['oracles'][entry['oracle']])}`，Oracle 配置存在，但本轮未执行、未证明每个候选的独立性与正反例质量，更没有把 Oracle 放入报告或教师输入。

[protocol_tasks_v012.json](../../configs/protocol_tasks_v012.json) `source_manifest` 原文 `reports/data_factory/trial-20-units/inputs.json`；20 项中仅 T1/T8/T11/T19/T20 五项配置可执行 profile，其余 15 项有 blocked 原因。`build_jobs` 原文 `frozen = definitions[entry['source_unit']]`、`task = copy.deepcopy(frozen['task'])`，证明这是冻结开发任务的 profile 复用，不能成为新增 50 任务计数。T1 的 BIR/组合/修复表现形式不能按三道独立业务题计数；T11 双路也不增加独立任务数。其余试验 Store 的 tasks 是轨迹步骤记录，未纳为新增任务库；本轮只做频道盘点，不重新评审整个历史试验。

[repair-cases.json](../../examples/protocol-v012/repair-cases.json) 根 `kind` 原文 `operator-authored structural repair fixture, not teacher evidence`，repair 接口为 order_total。没有证明该修复样本具备完整错误→反馈→恢复→独立验证的业务轨迹。

[protocol_direction_v012.json](../../configs/protocol_direction_v012.json) 原文 `coldstart_generation_enabled: false`、`execution_enabled: false`、`local_replay_enabled: false`、`formal_export_enabled: false`。[representative_tasks_v013.json](../../configs/representative_tasks_v013.json) `expansion.status` 原文 `blocked-pending-independent-task-evidence`，`existing_semantic_tasks:6` 是配置声明，未提供六道新独立任务的完整验收证据，不可覆盖本轮实测结论。

## 缺口清单与下一步

- C1 从新任务建设开始，首批至少 10 个；不要复制 T1–T20 或 H1–H20，也不要把多种样本形态当独立题。
- 每题建立唯一任务 ID、类别、可信接口/BCS、独立 Oracle 来源与正反例验收、Runtime smoke 和来源/重复性审计的关联记录，全部通过才计数。
- 独立保存任务清单与执行轨迹；补 query/recovery 分布。结构修复、UNKNOWN 和配置阻塞单列。
- 后续冷启动材料与审计证据应存持久目录；本轮只保存统计摘要和原始文件摘要值，不搬运临时 Oracle 内容。

## 验证范围

本项全程静态/只读文件解析及 SQLite mode=ro 查询；没有生成候选、Store 写入、执行 worker、调用网络/模型、改配置或放宽校验。没有运行测试或全量双模/D1/D2；测试源码及断言没有修改。BIR/BCS、认证、coverage、正式导出状态均未改变。A0 临时 fixture Store 的边界偏差详见 [A0 报告](A0_PRODUCTION_ENTRY_AUDIT_20261206.md)，本项没有重复该操作。
