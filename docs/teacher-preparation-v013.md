# 教师生产准备接口 v0.1.3（实现未测试）

所有入口默认禁网络、禁业务执行、禁正式导出、禁训练。开发交付不代表验收通过。已有工具的参数、权限、超时、成本和失败语义见 [工具说明](teacher-exploration-v012.md)，累计任务状态见 [交付报告](../reports/data_factory/DEVELOP_TEACHER_HARNESS_v0.1.3.md)。

## 失败队列与分级修复

[RepairQueue](../data_factory/repair_queue.py) 使用现有 Store 的 raw/artifacts，未扩展 Runtime 协议。队列项由 run/task/failure 命名；候选和后续观察使用带 previous/sequence 的不可变事件链，operation_id 支持幂等，冲突仍拒绝。[队列 Schema](../schemas/repair_item_v013.schema.json) 单独约束初始项。

- `enqueue(...)`：记录失败归因、失败前后快照、已获准公开上下文、候选、观察、Validator 引用。配置阻塞/基础设施进入 BLOCKED；合理 UNKNOWN/证据不足进入 DEFERRED；模型静态缺陷/协议错误进入 READY。MODEL_ERROR 是局部候选缺陷归因，不是全局模型质量结论；synthetic 证据保留其范围。
- `capture_runner(runner, task_id)` / `capture_exploration(...)`：从正式动作与 Harness 检查点收集失败；即使最终动作成功，也保留内部工具/协议失败。新实验入口自动调用；旧实验脚本须显式调用，未做历史数据迁移。
- `add_candidate` / `add_static_observation`：保存修复候选及预校验，无 Workspace 提交/独立证据效力。显式 repair_of 的后续 BIR、后续工具观察自动关联；未显式关联的候选仍在原探索记录中，不猜测修复父项。
- `attach_formal_candidate`：验证原始 run 检查点成员资格、真实存储的 IMPLEMENT、目标、历史分支连续性与候选 body/plan 一致性。
- `followup`：核验存储事件哈希、快照、分支、正式安装候选及当前实现一致性。只有独立执行 PASS、相关节点 CLOSED、任务终局 PASS 才记 RESOLVED。其他结果只记 FOLLOWUP。`reconcile` 自动关联后续正式动作；没有凭空生成验证结果。
- `public_packet`：只开放已授权上下文、失败摘要、候选、工具观察和 Validator 摘要。不提供私有快照、任意文件读取权限、Oracle case rows 或 Oracle artifact 引用。完整审计记录留在本地 Store。

[DeepSeekFlashRepair](../data_factory/repair_teacher.py) 是独立的可选付费候选适配器；[配置](../configs/repair_teacher_v013.json) 默认全部关闭、预算为零。构造及 `status()` 不构造 Client，不需要密钥，不阻塞其他任务。model/endpoint 由运营者指定的环境变量提供，没有猜测商业模型标识或价格。

`stage(item_id, operation_id=..., operator_enabled=True, execution_ready=True)` 还要求所有配置许可、正数的独立修复预算、共享 Ledger 上限、币种及环境变量存在。execution_ready 是操作者对执行条件的确认，不是验证证据；仅 real-mode 的模型/协议错误可进入付费修复。配置/基础设施/合理 UNKNOWN 与 Mock 不触发付费。适配器先保存保守预算占用，再复用 Client 的独立共享 Ledger 检查；次数、币种与金额均受限，无隐藏重试。预算是保守上界，不是账单。

同 operation 已完成可重放；已占预算但中断则阻塞自动重采样。返回只能暂存候选或复用 Primitive Ingest 暂存建议，不提交动作、不自动使用建议、不执行验证、不晋升。候选仍需要独立验证和人工审核。真实 Provider 兼容性和计费准确性未验收。此轮未读取或配置真实密钥、未调用适配器。

## 代表任务及扩展

[任务清单](../configs/representative_tasks_v013.json)、[构造器](../data_factory/representative_tasks_v013.py) 复用已有接口、字面量 Oracle、body 和固定 Primitive provider。构造不运行 Validator、Python 转译或业务函数。每项测试状态固定 NOT_RUN。

| 场景 | 已有语义任务 | 路线 |
|---|---|---|
| R01 | order_total | 纯 BIR，foreach、branch、集合 |
| R02 | sum_amounts | list.int_sum，正式 BIND 后 IMPLEMENT |
| R03 | clamp_total | int.clamp_nonnegative |
| R04 | order_total | sum → clamp 多 Primitive DAG |
| R05 | lower_text | str.lower，独立 Unicode/空串案例 |
| R06 | strip_text | str.strip，空白/空串案例 |
| R07 | contains_sku | str.in_list，集合；不声称 BIR list[str] 可执行 |
| R08 | order_total | 显式 UNKNOWN → 注册公共 profile 查询 → 正式 REQUIRE 合并 → BIR；Oracle 固定公共事实版本 |
| R09 | order_total | 安装合法候选 → 错误 symbol 候选 → 本地 BACKTRACK → 修复 → 独立验证 |
| R10 | HTTP 能力边界 | DEFER + 独立 PrimitiveSuggestion；无批准 provider、契约或 Oracle，排除执行任务分母 |

共有 **6 个独立语义任务、9 个执行场景、1 个边界案例**，不是十个全新问题。R08 公共事实只重复原公开契约，不是由工具新授予的业务规则；实际事实仍由正式 Workspace 合并。R09 的坏候选目标是实际引用错误，不预写成功报告。

50 题扩展只定义准入清单：新增 44 个独立问题还需可信公开接口、许可和 provider/BIR 域、独立 Oracle/差分来源、人工审核。没有生成占位题、伪造 gold 或训练标签。已有 Oracle 是有限案例，不能作为普适语义正确性证明。

## 工具消融与实验

[实验配置](../configs/teacher_experiment_v013.json) 及其 [Schema](../schemas/teacher_experiment_v013.schema.json) 默认只允许规划；[入口](../data_factory/teacher_experiment_v013.py) 默认返回 NOT_RUN。

`ablation.default_enabled` → `groups` → `tools` 依次覆盖。可用组是 syntax/interface/retrieval/precheck/diagnostics/context/facts/translation；`suggestions_enabled` 独立控制 Primitive 建议。组定义见 [teacher_ablation.py](../data_factory/teacher_ablation.py)。未知键和非布尔值拒绝。菜单、原生工具定义及结构化输出 Schema 随真实权限一起变化；全部关闭时仍可提交正式动作，原生 Provider 用 JSON 形式返回正式动作。查询权限不能由教师输出授予。

`run_experiment(store, operator_run=False)` 无运行。未来本地回放须显式 `operator_run=True`；执行还须 `allow_execution=True` 与 `execution_enabled=true`。无网络 Client 自动构造；教师臂需显式 producer_factory 和启用网络配置，免费适配器仍拒绝付费路由。`arm='operator-replay'` 与注入教师臂分开记录；不同 mode/arm/ablation 不允许混合统计。

失败不会自动训练标注；实验、修复、候选记录一律 training_eligible=false。异常时 finally 仍保留已产生的反馈和修复队列；后续修复可另行恢复。此接口不实现批量训练导出。

## 实际可见信息与指标

每次调用前保存 `teacher-visible-input` 的 visible_ref，包含公共上下文、实际菜单/Schema、探索历史及预算。Client 在 HTTP 前保存 `teacher-wire-input` 的 body_ref：真实 messages、工具、response_format、model 和生成参数，不含 Authorization/header/key。无效/拒绝/超时也保留先前输入及公开错误。模型私有 reasoning 不保存为教师事实。请求版本纳入哈希，旧缓存不会伪装成本轮完整输入。

[指标实现](../data_factory/experiment_metrics_v013.py) 不修改 Scorer。比例均返回 numerator/denominator/value，空分母为 null。

- Shape Pass：唯一 Validator SCHEMA 报告加实际 ShapeError/IdentityError 拒绝；JSON envelope 在 Shape 前失败不算 Shape 失败。未触发检查不计通过。
- Validator Pass：唯一实际报告 enter_behavior 的 PASS /（PASS+FAIL+UNKNOWN）。预校验与正式报告引用分别列出；预校验不产生正式证据。
- Execution Rate：独立 worker 实际执行次数 / 正式 VERIFY 尝试数。Business Pass：执行 PASS /（执行 PASS+执行 FAIL）。覆盖率、执行场景任务成功率另报；R10 不进入任务成功分母。
- Recovery Rate：满足正式分支与候选一致性、独立执行并终局关闭的队列项 / 已记录修复候选的模型或协议队列项。静态 PASS、无关 beam 和合理 UNKNOWN 不冒充修复成功。
- 工具调用：持久化唯一 call_id 的实际观察数；重复调用按同 scope/tool/arguments 去重，不把缓存重放视作再次执行。有效事实查询按来源/版本归因，另报 novel_successful_tool_reads 和正式 information_gain；“新读取成功”不证明因果贡献或业务通过。
- Token 同时报 known、reserved、missing_usage；Harness 探索预留另列，不能与外层预留相加当真实用量。耗时是本地 wall time。费用只使用实际响应报告的 money；任何缺失则 actual_money/cost_per_success=null，零成功也为 null。付费预算占用不当作已结算费用。

未执行候选、失败案例和原始观察全部保留，没有自动负标签。当前没有可报告的成功率、成本或能力增益实测结论。

## 2026-11-29 live 路径后续修复（待 Muse 验收）

[后续工单](codex-prompts-live-teacher-path-20261129.md) 的增量实现不修改 Runtime/Validator/Scorer：

- 原响应 Schema 已包含 BIRBody。新增 `validate_exploration` 用完整启用菜单的 Schema 检查，之后仅针对实际 kind/tool 给具体字段错误；没有通过接受非法 BIR/DAG 混合语法或关闭权限来消除 oneOf 报错。提示词增加裸 tool_call、合法 BIR ref、正式动作和工具关闭时的精确示例。
- [ModelBudget](../data_factory/teacher_budget.py) 默认全 Store `max_global_model_calls=12`，跨 sample、Workspace 步骤、Harness 重建共享；先保守预留，再允许进入 producer。并检查现有 Client 共享 HTTP ledger 的剩余额度，Client 的原硬门继续有效。A/F 不通过提高 API 额度解决问题。预留覆盖错误/中断，不退款；本地缓存/检查点重放不重新调用模型。并发外部调用仍由 Client ledger 硬门兜底。
- 全局模型或已有 Client HTTP 额度不足，Harness 生成明确 `DEFER`、rationale 和 budget_stop 元数据，generated_by=harness，不冒充模型提案或成功。每 sample 的原有局部预算耗尽仍按原 BUDGET 路径记录。已提交计划的后续正式 BIND/IMPLEMENT 不需新模型调用，仍可在模型额度用完后完成；外层 Workspace action/time/token 预算继续生效。
- [PrimitiveActionSequence](../data_factory/teacher_actions.py) 将教师正式 Primitive IMPLEMENT 意图分成逐次 Workspace BIND→BIND→IMPLEMENT。每个 BIND 仍由原 executor 按 binding_contracts、provider 和权限校验；只依据实际存储 PASS 与精确 after revision 继续，验证失败回到教师并附 workflow_feedback。不会直接安装绑定、假设预校验通过、在关闭子节点新增绑定，或自动 VERIFY/CLOSE。
- 意图与 action-step 记录包含原 sample 命名空间。每步使用新 base_revision；不同 run/beam 不借用别处 PASS。原始教师 IMPLEMENT 输出、自动发出的正式动作及其 Runtime 反馈分别保留。Harness 本地续行动作/预算 DEFER 的 transport=harness-local；不要把这些步骤统计为额外模型成功或实际 HTTP。
- Client 在 schema 拒绝时保留已返回的 total_tokens，Harness 汇总 known/missing，而非把实际返回 usage 的格式错误全部计成 missing。请求 wire_input_version 已升为 2；旧缓存/旧 run 不伪装成新修复记录。

新增 [live 路径回归用例](../tests/test_live_teacher_path.py)，包括读取“下一次真实 wire 请求”的错误反馈、Store 预算/重启/已有 ledger 门禁、实际 Runtime BIND 失败、正确正式绑定顺序及未来独立 worker 验证。用例尚未运行，HTTP 均为本地 MockTransport；真实四组合由 Muse 另行验收。

独立组 Store 的只读汇总入口为 [summarize_live_store](../data_factory/teacher_live_evidence.py)。新增实际进入 http.post 前的标记及响应协议 PASS 标记，区分 ledger 预留、发送尝试、原始返回、协议通过、自动正式动作和业务独立成功。旧 Store 缺少 instrumentation 时相应统计为 null；不能从旧日志补造请求或成功证据。
