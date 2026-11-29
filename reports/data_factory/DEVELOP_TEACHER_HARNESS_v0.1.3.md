# 教师 Harness v0.1.3 增量开发交付

日期：2026-11-29。范围是当前工作区 Task 1–10 的累计增量；此报告记录源码实现和验收方法，**不是测试通过报告**。

本轮只读取源码、协议及既有报告，修改代码、配置、文档与测试代码，查看 Git diff 并检查空白。没有执行测试、项目 import/编译检查、Validator、业务 worker、逆向转译、冷启动生成器、教师/付费 API、正式数据导出或训练。既有测试报告中的 PASS 均属于旧版本，不能外推到此增量。工作区修改未提交、未推送；原有试产报告和用户提示词文件保留。

参考 [协议方向](DEVELOP_PROTOCOL_DIRECTION_v0.1.2.md)、[既有测试报告](TEST_REPORT.md)、[失败归因](FAILURE_ATTRIBUTION_v0.1.2.md)、[Runtime 修复说明](RUNTIME_FIX_REPORT_v0.1.2.md)、[最近 CLOSE 修复验收](acceptance-2026-11-28-fix-close-escape-hatch/REPORT.md)、[延时复测](acceptance-2026-11-28-close-timeout-360/REPORT.md)和 [Schema 修复验收](acceptance-2026-11-28-fix-teacher-json-schema/REPORT.md)。后者中真实教师超时、CLOSE 缺乏证据及 Mock/真实执行的区别继续作为边界。

## Task 1–10 完成状态

这里“已实现”仅表示增量代码和测试已编写。**十项均未运行验收，不能标记 PASS。**

| Task | 实现状态 | 实现边界与未解决问题 | 后续验收方法 |
|---|---|---|---|
| 1 Store 与记录一致性 | 已实现，未测试 | run/arm/model/task/candidate/request/event 命名空间、幂等恢复、断点事件恢复和原冲突检查；补正恢复读取 features.cost、实际时间结算及 VERIFY 占用计数。未迁移或覆盖旧不可变历史，跨版本恢复需新 namespace | [P0 用例](../../tests/test_p0_engineering_repairs.py)：多 run/模型/arm、重复 append、崩溃后重启及缓存隔离；再核验旧 Store 只读重放 |
| 2 完整错误反馈 | 已实现，未测试 | Client→Assembly→Shape→Validator→SearchRunner→Context Slice 保留阶段/类别/字段/约束/候选/诊断。明确区分配置/基础设施/合理 UNKNOWN；无法取得的信息不填充。本增量补上执行逐例观测与 Oracle 引用的公开投影隔离，完整结果仍留审计存储 | P0/P1 用例及 [P2 投影用例](../../tests/test_teacher_preparation_v013.py)：悬空符号、arity、超时、配置缺失、私有逐例观测不得出现在教师输入；比较 raw 审计与公开摘要 |
| 3 冷启动生成器 | 已实现，未测试 | 修复样本改用可支持的 order_total；要求独立静态验证存在结构改善，单条失败隔离、resume/fingerprint、真实 GENERATED/FAILED/SKIPPED 数量。仍需人工审核/独立验证/训练准入 | P0 用例及原 [协议方向用例](../../tests/test_protocol_direction_v012.py)；核验坏样本 REF.SCOPE FAIL、修复 enter_behavior PASS，业务语义不得因静态结果自动通过 |
| 4 Schema 分离 | 已实现，未测试 | 五类输出独立闭合对象；结果由工具生成；递归 BIR 由核心 STATEMENTS/OPS/Profile 和已有 Workspace DAG 定义提取。动态 loader 是权威入口，不维护另一套手写 BIR 语法。没有扩展核心类型或语义 | [P1 用例](../../tests/test_teacher_exploration_v012.py)：Schema 合法性、discriminator、工具结果不可由教师伪造、arity/符号引用与核心一致 |
| 5 教师工具集 | 已实现，未测试 | 11 项只读/预校验工具，复用检索/Assembler/Resolver/Validator/Primitive/Store。权限、2/5 秒期限、1/3 成本、完整诊断分页；无任意路径读取。POSIX 主线程信号期限不适用于任意线程/平台，会明确阻塞 | P1 用例：全库搜索、权限隔离、假设绑定与实际 BIND 分离、事实观察与正式 REQUIRE 分离、Python 静态转译不执行 |
| 6 探索循环 | 已实现，未测试 | Data Factory TeacherHarness，原生工具与独立 JSON 协议；模型/工具/Token/时间/候选/建议/转录预算、预留、检查点和输入/输出留痕。Provider 兼容性未实测；中断预留不退款、不盲目重复调用 | P1 用例：查询→候选→诊断→修复→正式动作、预算耗尽、崩溃恢复；未来单独验证 Provider，不从 Mock 推导真实教师能力 |
| 7 Primitive 建议 | 已实现，未测试 | 独立 Suggestion→去重→既有 Ingest/审核流程；未知 prospective type 保留建议，不伪装 BIR 类型。没有晋升、修改冻结 Catalog 或授予绑定权 | P1 用例：重复建议同候选、相关任务/失败范围、未知类型、审批字段拒绝、Catalog 未变 |
| 8 失败归因/分级教师 | 已实现，未测试 | 独立追加修复队列、正式和内部失败索引、修复候选/观察/正式验证关联；配置/基础设施/UNKNOWN 不送付费。DeepSeek Flash 适配器默认禁用、零预算、无 Key 可构造；中断不自动重采样。旧入口需显式调用队列索引；未迁移旧历史、未测试付费路由/计费 | [P2 用例](../../tests/test_teacher_preparation_v013.py)：归因、重启幂等、不可变冲突、私有快照不外泄、静态 PASS 不解决队列、无 Key/零预算零 Client；未来核验相关分支独立执行才能 RESOLVED |
| 9 可执行任务构造 | 已实现准备清单，未执行 | 复用 6 个独立语义任务，9 个可执行路线场景 + 1 个能力边界案例。没有声称十个独立新问题；50 题准入计划仍缺 44 个问题的可信接口/独立 Oracle/审核，未编造占位题或证据 | P2 构造/字面量 Oracle 一致性用例；获准后独立运行 R01–R09 worker，R08 固定事实版本，R09 真实错误/回滚，R10 不进入执行分母 |
| 10 实验/统计 | 已实现，未测试 | 工具组/单项开关与返回 Schema 同步，实际可见与 wire 输入留痕；Shape/Validator/Execution/Business/Recovery、工具/查询/重复/Token/耗时/费用接口。独立于 Scorer，空分母 null；未执行无统计结论，无自动负标签 | P1 原生/全关闭输入用例、P2 空统计/隔离 provenance/双重执行门禁用例，未来受控回放比对事件与指标分子分母 |

详细实现分别见 [P0 报告](P0_ENGINEERING_REPAIRS_v0.1.2.md)、[P1 报告](P1_TEACHER_EXPLORATION_v0.1.2.md)、[P1 工具说明](../../docs/teacher-exploration-v012.md)及 [P2 接入/指标说明](../../docs/teacher-preparation-v013.md)。

## 主要增量入口

- [teacher_schema.py](../../data_factory/teacher_schema.py)、[common/schema.py](../../data_factory/common/schema.py)：TeacherToolCall、TeacherToolResult、PrimitiveSuggestion、BIRBody、WorkspaceAction、探索 oneOf；`exploration_schema(tool_names, allow_suggestions=...)` 按实际菜单裁剪。工具结果不是教师输出。BIR 未改变 prototype-0.2 语义。
- [teacher_tools.py](../../data_factory/teacher_tools.py)、[teacher_harness.py](../../data_factory/teacher_harness.py)、[teacher_client.py](../../data_factory/teacher_client.py)、[提示词](../../prompts/teacher_exploration_v012.md)、[探索配置](../../configs/teacher_exploration_v012.json)：工具查询/预校验不推进 Workspace，不产生正式验证证据。
- [repair_queue.py](../../data_factory/repair_queue.py)、[队列 Schema](../../schemas/repair_item_v013.schema.json)：原始失败与后续修复证据链；[repair_teacher.py](../../data_factory/repair_teacher.py)、[付费配置](../../configs/repair_teacher_v013.json)、[配置 Schema](../../schemas/repair_teacher_v013.schema.json)：显式许可、独立及共享预算、默认关闭的 Flash 适配器。
- [representative_tasks_v013.py](../../data_factory/representative_tasks_v013.py)、[任务配置](../../configs/representative_tasks_v013.json)、[任务 Schema](../../schemas/representative_tasks_v013.schema.json)：纯构造路径，任务/场景数分开统计。
- [teacher_ablation.py](../../data_factory/teacher_ablation.py)、[teacher_experiment_v013.py](../../data_factory/teacher_experiment_v013.py)、[experiment_metrics_v013.py](../../data_factory/experiment_metrics_v013.py)、[实验配置](../../configs/teacher_experiment_v013.json)、[实验 Schema](../../schemas/teacher_experiment_v013.schema.json)：独立实验适配，不重写 Runtime/Validator/Scorer。
- [common/feedback.py](../../data_factory/common/feedback.py)：详细诊断与公开执行摘要；私有案例不进入教师输入。费用、有效查询的限定口径见 P2 文档。

## 复现与未来验收命令（本轮均未执行）

以下命令供后续明确获准验收时使用，在源码根目录、既有 CPython 3.12 环境执行。测试包含本地 HTTP fixture 与纯 worker，不应携带真实 Provider Key。不能把命令清单当作执行日志。

```bash
# 只查看任务准备清单；仍为 NOT_RUN，无 API/业务执行/数据导出。
.venv-df/bin/python -B -m data_factory.representative_tasks_v013

# 运行新验收用例；P2 最后一项会在 CPython 3.12 显式启用本地 worker。
.venv-df/bin/python -B -m unittest tests.test_p0_engineering_repairs tests.test_teacher_exploration_v012 tests.test_teacher_preparation_v013 -v
.venv-df/bin/python -B -O -m unittest tests.test_p0_engineering_repairs tests.test_teacher_exploration_v012 tests.test_teacher_preparation_v013 -v

# 后续全量回归（含既有测试），先审阅其本地副作用与可选依赖。
.venv-df/bin/python -B -m unittest discover -s tests -v
.venv-df/bin/python -B -O -m unittest discover -s tests -v
```

Schema 以公共 Python loader `schema(name)` 读取；BIR/工具 Schema 是从当前核心生成的结构，并非已导出的训练数据。入口名称为 `teacher_tool_call_v012`、`teacher_tool_result_v012`、`primitive_suggestion_v012`、`bir_body_v012`、`teacher_workspace_action_v012`、`teacher_exploration_v012`，以及新增四项静态 v013 Schema。未来可将 loader 返回的 JSON 作为客户端响应协议，但不得用修改本地 Schema 放宽核心验收。

实验本地执行 API（未来获准后）：读取默认配置副本，设置 execution_enabled=true，用新的 Store 和 run_id 调用 `run_experiment(..., operator_run=True, allow_execution=True)`。工具消融修改配置 ablation，必须形成不同实验身份。教师调用没有自动 CLI；需另行明确授权后注入 producer。付费适配器不自动路由、不要求现在提供 Key。

## 验收未完成事项

当前没有运行产物、生成数据、执行数量、真实教师成功率或成本结论。需后续完成上述回归、并发/崩溃与断点审查、Core 语法 Schema 一致性、Provider 原生工具兼容性、真实失败修复与公开投影泄漏检查。DeepSeek Flash 模型标识、endpoint、计费单位/保守上界由运营者配置并另行验收；预算占用不能等同真实账单。

核心 BIR/BCS 语义、Runtime 动作及 Validator/Scorer 的通过标准保持冻结。此次核心触点限已有工程问题的命名空间、恢复、诊断及公开信息投影；没有因教师能力不足而添加算子、伪造契约、覆盖不可变历史、跳过冲突检查或弱化执行证据。人工审核、独立验证、Primitive 晋升与训练准入继续有效。
