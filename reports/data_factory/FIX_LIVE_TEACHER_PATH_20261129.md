# Live 教师路径修复交接（未运行验收）

日期 2026-11-29。继续使用 `codex/fix-teacher-harness-recursion-20261129`，未创建新分支、未合并或提交 main。依据 [工单](../../docs/codex-prompts-live-teacher-path-20261129.md)，测试和 live 验收交给 Muse。本轮没有运行测试、项目 import/编译检查、模型 API、业务 worker、训练或正式导出；只读回既有验收数据、编辑代码/用例/文档及检查差异空白。

## 已有现场与本轮判断

已读取 [上轮驱动](trial-recursion-fix/run.py) 和四组结果，并用 stdlib SQLite 只读接口检查旧 Store 的公开响应、错误和 wire 输入。这是旧证据读回，不是重跑。

A 组真实送出的 exploration.response_schema 已包含 bir_body、workspace_action 两个分支。报错展示的 11 个 tool_call 分支只是全局 oneOf 中的一个子分支，不能据此断言根 Schema 只有工具调用。

deepseek-chat-A 的一个公开候选确实有 kind=bir_body；但其中 args 使用 `{"input":0}`，赋值目标/ref 使用 `total`，而不是 BCS 中的完整符号 ID。前者属于 Primitive DAG，不能被作为合法 BIR 放行。我们没有把这份候选认定为语义正确或添加可绕过核心校验的“兼容对象”。

旧 wire 输入中也可看到探索 history 已带前面失败。因此本轮同时改进错误的具体性和提示词示例，并新增用例直接断言第二次发给 HTTP fixture 的 messages 里有上次错误，而非只断言日志存在。

上轮 4 组都 BUDGET/business_verified=false 是旧结果；本轮没有新的四组合结果，不外推成功率。

## 三项修复

### 响应与错误反馈

[teacher_schema.py](../../data_factory/teacher_schema.py) 新增 validate_exploration：以当前启用工具的完整 Schema 验证实际输出，再挑选对应 kind/tool 的具体错误。禁止的工具明确说明禁用；外包 tool_call 明确给出根信封格式错误；BIR 结构错误保留实际字段/约束，并解释 BIR ref 与 DAG input/step 的区别。

[Client](../../data_factory/common/client.py) 与 [Harness](../../data_factory/teacher_harness.py) 共用该入口，不再先用全工具 Schema 生成宽泛错误后才检查启用菜单。BIRBody、WorkspaceAction、建议和工具调用继续分离。工具结果仍不能由教师声称生成。未接受任意 candidate 对象，也不自动解包未知对象。

[提示词](../../prompts/teacher_exploration_v012.md) 补上精确裸 JSON、关闭工具时的选择、BIR/Primitive 分界及 VERIFY/CLOSE 的正式顺序。旧缓存隔离升级 wire_input_version=2。

格式错误的公开响应若确有 usage.total_tokens，Client 异常携带该实际用量，Harness 继续汇总 known；没有 usage 才 missing。未用预留数当实际用量。

### 跨 Workspace 步骤的预算

[teacher_budget.py](../../data_factory/teacher_budget.py) 使用现有 Store 的 immutable raw 记录和进程锁，统一约束整个 Store 的模型 producer 尝试。默认 max_global_model_calls=12（见 [配置](../../configs/teacher_exploration_v012.json)），不随 sample、步骤或 Harness 重新创建而重置。原每 sample 最多 8 次、Token、时间、候选和工具限额继续有效。

每次 producer 前检查模型预留总数与已有 Client HTTP ledger 剩余额度；Client 的硬 HTTP/费用门禁保留。不提高 max_total_calls=12，不通过隐式重试来补格式错误。

全局额度用完返回正式 DEFER，保留预算原因、generated_by=harness、budget_stop、known/reserved/missing 等计数。后续不再进入 producer；幂等重放不重新消耗。已经提交的 Primitive 意图可以继续本地发正式前置动作，仍受外层 action/time/token 预算及 Runtime 校验限制，不能用它绕过执行预算。

同 Store 外部并发 Client 可能在预算检查后消耗最后名额，因此原 Client ledger 仍是硬兜底；不宣称消除了所有并发竞争。全局模型预算是保守尝试数，HTTP 数必须另查 ledger。

### 正式 BIND → IMPLEMENT

[teacher_actions.py](../../data_factory/teacher_actions.py) 是 Data Factory 适配层。收到正式 IMPLEMENT Primitive plan 后，先发第一个缺失/STALE 绑定的正式 BIND。下一 Workspace 决策只在对应真实存储事件 PASS、after revision 与当前分支一致时继续；所有绑定有效才发 IMPLEMENT。

BIND 仍走原 Runtime → PureExecution.bind → binding_contracts/链接器；不预写成功，不直接改 Workspace，不因搜索/预校验而授权绑定。失败时不发 IMPLEMENT，保留原 plan 和正式 BIND 反馈供教师修复或拒绝。跨节点只接受已关闭后代已有有效绑定，不擅自重开子节点。

原始教师意图和每个 formal step 分开留存，命名空间含原 sample，避免其他 run 的同类动作冲突。续行动作是 harness-local，不是额外模型响应。VERIFY/CLOSE 仍由正式动作触发，独立证据门槛不变。

## 新用例与 Muse 验收

新增 [test_live_teacher_path.py](../../tests/test_live_teacher_path.py)，8 个测试方法（未运行）：合法 BIR 在 A 组仍被接受、DAG/BIR 混合拒绝、下一次 wire prompt 带错误及实际 usage、跨 sample/重启预算、既有 Client ledger 提前停止、真实 BIND→BIND→IMPLEMENT 顺序、BIND 类型失败不进入 IMPLEMENT、未来独立 Primitive worker 执行。

以下仅为后续命令，本轮执行数为 0：

```bash
.venv-df/bin/python -B -m unittest tests.test_live_teacher_path tests.test_teacher_recursion_fix -v
.venv-df/bin/python -B -O -m unittest tests.test_live_teacher_path tests.test_teacher_recursion_fix -v
.venv-df/bin/python -B -m unittest discover -s tests -v
.venv-df/bin/python -B -O -m unittest discover -s tests -v
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
```

对照工单给出的上轮 259 基线；新数量以实际日志为准，不预填通过数。普通/-O/已有 D1D2 未经本轮验证，RecursionError=0 也仅是上轮 Muse 结论，须继续回归。

四组合重跑仍限定 T1，参考 [上轮修复交接](FIX_TEACHER_RECURSION_20261129.md) 的四组合方法。可复用旧驱动逻辑，但必须指定全新 --root 和 --out（默认输出存在会跳过），不删除或覆盖旧结果。Client max_total_calls=12、max_retries=0，Harness 全局 max_global_model_calls=12，A/F 仅改变工具/建议；其余契约、Oracle、示例开关和独立执行域固定。

证据统计注意：旧驱动 collect_evidence 读取 teacher-model-error 的顶层 error_type/category/stage，但实际结构在 rec.error 内。Muse 应从 rec.error 取值；仅看 traceback_ref 或空字段不能认定没有协议错误。自动 BIND/IMPLEMENT/DEFER 也不能当作额外教师 proposal。

每组应分别报告：原始模型返回数、通过响应协议数、正式 Workspace gate PASS 数、实际独立执行/业务成功数、ledger HTTP 尝试数、known/reserved/missing、主要错误 stage/category 和预算终止原因。若仍全是 BUDGET，逐组指出最后停于 schema、全局/局部预算、BIND、VERIFY 或其他具体门禁。

| 组合 | 本轮模型 proposal / 协议通过 / 业务成功 | 本轮 HTTP / Token | 状态 |
|---|---|---|---|
| qwen A | 未测 / 未测 / 未测 | 未测 | 待 Muse 验收 |
| qwen F | 未测 / 未测 / 未测 | 未测 | 待 Muse 验收 |
| deepseek-chat A | 未测 / 未测 / 未测 | 未测 | 待 Muse 验收 |
| deepseek-chat F | 未测 / 未测 / 未测 | 未测 | 待 Muse 验收 |

本轮没有模型调用、执行成功或业务通过结论。付费路由和正式导出保持关闭；不涉及 50 题、T11 UNKNOWN 或完整 D 组扩展。

新增 [teacher_live_evidence.py](../../data_factory/teacher_live_evidence.py) 可只读汇总每个独立组 Store：`summarize_live_store(store)` 返回 public_model_responses、protocol_passes、workspace_gate_passes、business_successes、known/reserved/missing、错误分类和 last_stop。适用于每组单独 Store，不允许把不同 arm/model 混合后当作某组结果。

Client 增加紧邻 http.post 的 teacher-http-attempt 标记，区分 ledger 预算占用和真正进入发送调用的尝试；teacher-protocol-pass 明确记录响应协议通过，自动正式动作独立计数。HTTP 超时/中断不能据此声称服务端收到或已计费。旧版本没有这些标记时返回 null，不将缺测写成零。此汇总器不重跑验证、不生成训练标签。

重跑配置还需显式核对 Harness 的 exact_fixture_domain 与已获批准的 trusted_fixture_domain：旧临时驱动构造 Harness 时省略该参数，预校验默认保守 UNKNOWN，即使后面的正式 executor 已在批准的 fixture 域中执行。若使用该已审核 T1 fixture，可显式传 exact_fixture_domain=true 对齐两者；不能从教师输出推导批准，也不应为未知任务自动开启。未在本轮偷偷修改旧验收脚本或信任默认值。
