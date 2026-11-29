# 教师探索适配层 v0.1.2

本轮交付为未执行实现，没有运行测试、转译、候选生成或模型 API。默认仍禁网络、业务执行和正式导出。

## 输出协议

权威入口是 `data_factory.common.schema.schema(name)`；[生成器](../data_factory/teacher_schema.py) 动态读取核心 STATEMENTS、OPS、EXPRESSION_OPS、BUILTINS、Profile，并复用 Workspace DAG 的 `$defs.value`。不维护第二份算子/语句名单。

| 类别 | Schema 名 | 根字段 | 权限含义 |
| --- | --- | --- | --- |
| TeacherToolCall | teacher_tool_call_v012 | kind=tool_call、call_id、tool、arguments | 每个工具有独立参数分支；不是 BIR/正式动作 |
| TeacherToolResult | teacher_tool_result_v012 | kind=tool_result、call_id、tool、status、data、error、sources、versions、evidence_refs、authority、cost | 只能由工具生成；authority 固定 observation-only；data 按 tool 区分 |
| PrimitiveSuggestion | primitive_suggestion_v012 | kind=primitive_suggestion、功能、名称、签名、契约、effects、范围、缺口依据、provider 建议、验证方案、关联任务/失败 | 未经审核的建议，不是 BIND 或 Reusable Primitive |
| BIRBody | bir_body_v012 | kind=bir_body、candidate_id、target、function、body，可选 repair_of | 真实 prototype-0.2 行为结构；仅暂存候选 |
| WorkspaceAction | teacher_workspace_action_v012 | kind=workspace_action、action | action 复用原 WorkspaceAction 或 protocol-body IMPLEMENT；这是唯一正式提交出口 |

`teacher_exploration_v012` 的 oneOf 只允许教师提交 ToolCall、Suggestion、BIRBody、WorkspaceAction；**不允许 TeacherToolResult**。各类别和工具参数是关闭对象，不能混入 approval、可信事实、验证结果或权限字段。

原 `protocol_body_v012` 与 `protocol_action_v012` 经公共 schema loader 加载时，body 也接入同一递归定义。历史 JSON 文件保留 envelope 兼容声明；不能把直接读取旧静态 body placeholder 当成新的完整 BIR 校验。供调用方发送的完整 schema 应从上述 loader 获取。

BIR schema 覆盖 const/ref/unsupported、表达式及递归 args、全部 STATEMENTS 及递归分支/循环、OPS 的精确 arity、Profile 类型。validate_body 还会按当前可信 BCS 将符号 ref/target 限制到实际 ID 集合，再调用原 Assembler、Shape Checker、Resolver 和 Validator。声明槽位不等于已初始化；类型、绑定、效果和业务语义不由 JSON Schema 证明。

Shape 对未知表达式名称的诊断保留规则仍被保留，但不将这些名称列为可执行能力。变长 args、body 数量和大小还受适配层资源限制。特殊表达式集合变化会要求更新字段适配，避免静默漂移。Primitive 建议中的未来类型可用 `{proposed_type: "说明"}` 表达；它不是新增 BIR 类型，原 Ingest 不支持时仅保留待审核建议。

## 工具 API

权限和期限来自工具端 [TOOL_POLICY](../data_factory/teacher_tools.py)，不是模型参数。以下所有调用都只产生观察，调用成本计入独立工具预算。

| 工具 | arguments | 主要 data 字段 | 超时/成本单位 |
| --- | --- | --- | --- |
| list_bir_capabilities | {} | capabilities：语句、arity、类型、Profile、grammar、执行边界 | 2 秒 / 1 |
| get_bir_reference | topic | reference_entry：语法、字段、规则、独立语法示例 | 2 秒 / 1 |
| inspect_interface | target | interface：可信 BCS、符号、公共接口和可用子接口 | 2 秒 / 1 |
| search_primitives | target、query、offset、limit（1–50） | matches、total、offset、binding_authorized=false | 2 秒 / 1 |
| inspect_primitive | target、primitive | primitive、providers、compatibility、binding_authorized=false | 2 秒 / 1 |
| validate_body | candidate 或 candidate_id，二选一 | candidate_id、validation、submitted=false、independent_evidence=false | 5 秒 / 3 |
| validate_primitive_plan | target、candidate_id、原 primitives plan | candidate_id、preparation（含 binding_checks）、submitted=false、independent_evidence=false | 5 秒 / 3 |
| get_diagnostics | call_id、candidate_id 或 action_index，三选一；可选 offset/limit 分页 | diagnostics：当前探索的完整观察，或当前可见正式动作反馈 | 2 秒 / 1 |
| get_task_context | target、section=all/requirements/source/facts/frontier | context：已经获准的公共投影 | 2 秒 / 1 |
| get_task_fact | target、query | observation、merged=false、merge_action=REQUIRE_OR_CLARIFY | 2 秒 / 1 |
| translate_python_candidate | target、candidate_id、source（≤32768 字符） | candidate、validation、executed=false、submitted=false | 5 秒 / 3 |

每项权限名是 `explore:<工具名>`。默认允许这些受限读取接口；操作者可传入更小的 tool_permissions 集合。target 必须在当前决策可见节点/契约内，业务来源还须匹配 Workspace permissions。输入 Schema 拒绝 path、文件读取、审批或代码执行选项。

查询搜索会遍历完整可见的冻结核心/标准扩展目录，再分页，不复用初始 top-k 作为搜索全集。兼容性结果不是授权凭据；Runtime 的 BIND 必须再次检查。候选池中的建议不会加入该目录。

工具状态：OK 表示读取/静态预检在自身范围内成功；FAIL 表示协议、权限或确定静态失败；UNKNOWN 表示超时、缺信息、支持域不足等未确定状态。validation/preparation/observation 保留具体阶段、原因及可得约束；未知不冒充业务反例。`evidence_refs` 是追踪产物引用，不能替代独立 VERIFY 的证据。

只有当前 scope 的候选和观察可用 ID 查询。get_diagnostics 不接受任意 Store artifact hash；action_index 是输入 recent_feedback 中的索引（最多三条），不是读取其他运行历史的权限。较长诊断按 canonical JSON 字符片分页，next_offset=null 表示读完；完整错误保留在当前 scope 的追踪产物中，不只留下被截短的摘要。原始失败候选保留在自己的 trace 中，可用新 ID 和 repair_of 表达修复关联。

get_task_context 仅返回已获准投影，不打开模型指定路径。source_target 标明当前源码片所属活动节点；不会伪称其他节点已经取得独立源码。get_task_fact 复用 QueryRegistry，仅返回带来源/版本的 Observation；正式 REQUIRE/CLARIFY 会重新读取并经 Workspace 合并，工具结果不会直接写入 facts，也不能满足尚未合并的 DAG fact 参数。

Python 工具复用现有 reverse/translated_body，复制 body，不接受其推导 BCS 替换可信契约。AST 编译是静态检查，不执行模块或函数；不调用业务 worker，不导入候选指定第三方模块。

期限使用 POSIX 主线程信号实现，不能在不可终止的后台线程中假装超时成功。非 POSIX/非主线程或已有进程 alarm 时返回配置/基础设施诊断，保持未执行。注入的业务来源仍须是操作者注册的只读来源。

## Harness 接入

[TeacherHarness](../data_factory/teacher_harness.py) 实现已有 producer.propose 接口，放在 AssemblyPolicy 内侧。旧协议、旧 CLI 和旧教师 producer 不会自动切换到探索协议。

以下仅为未来获准后的接入示例，本轮未执行：

```python
# fixture_or_authorized_producer 必须输出 teacher_exploration_v012。
harness = TeacherHarness(
    store, fixture_or_authorized_producer, job["trusted_contracts"],
    queries=registered_queries, limits=exploration_config["limits"],
    exact_fixture_domain=operator_fixture_flag,
)
# run_arm 原入口会套 AssemblyPolicy，之后才到 SearchRunner/Workspace。
result = run_arm(store, job, "teacher_without_example", runtime_config,
                 producer=harness, run_id="new-operator-run")
```

如果直接构造 SearchRunner，则显式将 harness 包入 AssemblyPolicy。实际 Client producer 是 [ExplorationClient](../data_factory/teacher_client.py)，默认构造拒绝网络；未来另获授权后仍需 allow_network 和 Client network_enabled 双重许可，不允许付费 fallback。该适配器单请求不重试，不隐藏扩大调用数量。

原生 Tool Calling 使用真实工具 function definitions、逐个 call_id 与 role=tool 消息配对；每次只允许一个工具调用。仅当原生格式返回 HTTP 400/404/422 且允许 structured_fallback 时，记录失败，下一次已预算模型轮次改用独立 tool_call JSON envelope。不是同一次请求内部重试。选定格式随 checkpoint 恢复。

[默认配置](../configs/teacher_exploration_v012.json) 禁网络、执行与导出。模型轮次、工具调用/成本、Token、总时间/单模型期限、候选、建议和 transcript 大小各有独立预算。调用前持久化预留，返回后结算实际时间和已知 Token；缺失 usage 保留预留并单列 missing_usage。输出有单请求 Token cap，实际总 usage 超过预算时停止并返回未完成，不再继续探索或提交动作；不声称能够事先精确预测各 Provider 的输入 Token/计费。

正式 SearchRunner 的 calls 仍表示正式决策调用；新增 exploration_model_calls、exploration_tool_calls、exploration_candidates 分别统计内部探索，避免把多轮探索当成一次模型请求。model_calls 按已预留的 producer 轮次计数，包含 Mock、配置失败和中断尝试；实际 HTTP 证据以 Client ledger/raw 记录为准，不将该计数冒充已计费调用。AssemblyPolicy receipt 可回查完整探索计数及 checkpoint。

## 持久化与恢复

运行 namespace 包含外部 sample_id、策略/代码/Schema/配置 fingerprint 和公共 Context hash。每个模型 attempt 使用独立 ID，保存解析前公开输出、公开 response metadata 和 wire receipt；Client 原有 raw 通道保留公开 HTTP 输出，不保存私有 reasoning。

工具 request/result、候选、建议 occurrence 和失败均追加保存。checkpoint 使用 Store CAS，并在 scope 锁内更新。相同 call_id 的相同参数复用原观察；更改参数仍拒绝冲突。已完成探索恢复不再调用模型；中断模型请求保留预算，不重复抽样；已落盘工具观察可恢复入历史而不再次执行工具。

本层不会推进 Workspace、生成正式 VERIFY 证据或训练准入；最后仍只返回一个正式 action，由原 AssemblyPolicy/Runtime 做提交检查。

## Primitive 建议

[建议适配器](../data_factory/teacher_suggestions.py) 将功能、签名、契约、effects、适用范围、缺口原因、可能 provider 和验证计划保存在建议候选记录。关联任务必须可见，related_failures 只能引用本 scope 已观察到的失败，不能伪造历史证据。

按规范化内容摘要去重（不宣称一般语义等价），任务/失败关联另存 occurrence。支持域内建议转换为原 primitive_proposal，调用 Ingest 进入 Candidate，继续复用排除表、人工审核及 Candidate → Verified → Reusable 门槛；不自动调用 review/promote。类型等暂不受 Ingest 支持时保留 Suggestion 和阻塞原因，不编造兼容类型。所有结果 available_for_bind=false、approval=pending，冻结 Catalog 不变。
