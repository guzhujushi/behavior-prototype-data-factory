# Workspace 增量开发报告 v0.1.2

日期：2026-11-29。源码基线：main `4f5c1cc`。工作分支：`codex/workspace-v0.1.2`。

**交付状态：未测试实现，不能视为已验收。** 本轮没有运行任何测试、Python 编译/import 检查、CLI 演练、业务验证或教师 API；没有生产训练数据。代码、测试用例与配置已编写；下文的能力是实现意图和源码检查结论，不是运行结果。历史 132 项（131 通过、1 跳过）及 D1/D2 6 项的结果属于旧版本，不能移用于本分支。本轮不提交测试通过率或模型策略优劣结论。

## 依据与问题

阅读了 [Chat/Qwen 对照报告](./REVIEW_CHAT_VS_QWEN_v0.1.1.md)、对应两轮试产目录中的 T1/T8/T20 记录、[上一轮审核](./REVIEW_20_UNITS_v0.1.1.md)、当前 M3 Runner、D1/D2、Primitive linker/providers、Oracle、Validator、切片/BM25、Client/Store/Scorer 源码，以及 [Runtime 规格](../../../../docs/spec/reasoning-workspace-runtime-spec-v0.1.md)、[核心规格](../../../../docs/spec/behavior-model-core-spec-v0.2(1).md) 和 [工厂提案](../../../../teacher-model-data-factory-proposal-v0.1.md)。

旧实验主要是单步动作合法性：Chat 19 PASS/1 UNKNOWN（17 REQUIRE、2 DECOMPOSE、1 CLOSE），Qwen 20 PASS（19 DECOMPOSE、1 REQUIRE）。这些数值不能证明任务完成率或某种策略更好。T20 将准确检索到 `str.strip` 当成实现完成，暴露了 Retrieved 与 Verified 混淆及 CLOSE 缺乏独立证据的问题。

因此增加独立版本的 Data Factory workspace envelope `workspace-0.1.2`；没有改 BIR、BCS、Primitive 核心协议，也没有修改旧 M3 schema、prompt、试产配置或实验数据。

## 交付内容与实现边界

| 范围 | 代码与状态 | 行为及限制 |
|---|---|---|
| 多步节点状态机 | [workspace_v012.py](../../data_factory/workspace_v012.py)，未测试实现 | 复用 M3Workspace 的提交链；DECOMPOSE/REQUIRE/CLARIFY/BIND/IMPLEMENT/VERIFY/BACKTRACK/CLOSE/DEFER。保存父子、必要义务映射、依赖、检查点、失败及外部观察。结构副本隔离候选。 |
| UNKNOWN 调度 | 同上，未测试实现 | owner_node、necessity、kind、requirement_refs、stages；支持查询前/后分解。局部类型缺失默认不阻塞分解，真实拓扑阻塞可显式声明；UNDETERMINED 不能被教师降级。独立兄弟可继续。必要性的语义判定依赖可信输入，未实现自动自然语言判定。 |
| Primitive 生命周期 | workspace + [execution_v012.py](../../data_factory/adapters/execution_v012.py)，未测试实现 | catalog 标记 Retrieved；可信语义白名单及原 linker 通过后 Bound，组合实现后 Implemented，独立验证覆盖后 Verified。可直接 BIND，不强制分解。BM25 相似度和类型相同均不能代替契约兼容。 |
| CLOSE | workspace，未测试实现 | 必要义务保持、实现存在、独立执行 PASS、覆盖当前节点义务、证据依赖新鲜、必要 UNKNOWN 消解、子任务关闭；父节点另需集成实现和验证。没有 T20、任务名或 str.strip 专属放行条件。 |
| 独立执行 | [execution_v012.py](../../data_factory/adapters/execution_v012.py)、[worker](../../data_factory/adapters/execution_worker_v012.py)，受限实现且未测试 | 固定 seed provider 的纯函数有向组合；或原 Validator/lower 支持的 BIR。可信完整 BCS 和函数接口 hash 固定。原 D1 JSON 期望、D2 固定期望被适配，非由待测实现计算 gold。有限案例验证不是全域证明。 |
| Scorer | [scorer.py](../../data_factory/scorer.py)，未测试增量 | 新增可信信息增益、义务/验证覆盖、有效绑定、重复查询/分解/动作、状态变化、实际成本及缺失 usage。硬失败与独立最终正确性优先；UNKNOWN 数量仅诊断，不作为惩罚。分数无成功概率含义。旧评分接口保留。 |
| 搜索 | [runner_v012.py](../../data_factory/runner_v012.py)，未测试实现 | 同状态多候选、结构去重、排序、有限 beam/rollout、动作/调用/token/时间/金额/验证预算、候选隔离；同状态比较键固定输入、评估器、策略、预算。跨状态不比较局部分数，只按终局和各组局部名次选择。不是完备规划器。 |
| 持久化 | Runner + [storage.py](../../data_factory/common/storage.py)，未测试实现 | CAS 头、按 run 锁、内容寻址快照、调用前预算预留、中断保留成本、恢复部分轮次和已完成候选。失败/剪枝快照保留，未探索不标负样本。新增 workspace_events/workspace_runs 通道。 |
| 提示与上下文 | [新 prompt](../../prompts/workspace_action_v012.md)、[action schema](../../schemas/workspace_action_v012.schema.json)、[context schema](../../schemas/workspace_context_v012.schema.json) | 鼓励自适应查询、有效分解、复用；没有动作比例指标。教师上下文不含 gold、mock_actions、语义审批或预期动作；BIR 只提供可见公共接口上下文。 |
| Client | [client.py](../../data_factory/common/client.py)，未测试兼容扩展 | 新 envelope 校验、json 模式完整 schema 注入及缓存兼容；新策略适配器默认拒绝网络，需调用方显式授权，并禁止付费 provider/fallback。没有调用该适配器。 |
| 批处理 | [workspace_batch.py](../../data_factory/workspace_batch.py)、[配置](../../configs/workspace_v012.json)，未测试实现 | CLI 只支持离线 ScriptedPolicy，默认禁网络/执行/导出。批预算、恢复、输入与代码版本固定、质量计数、轨迹落盘、存量 hash 审计。无 live/API 命令。 |
| 测试与夹具 | [test_workspace_v012.py](../../tests/test_workspace_v012.py)、[示例](../../examples/workspace-v012/README.md) | 32 个 test 方法，仅编写未执行；状态机 Mock 与真正 worker 测试显式分开。示例为人工功能夹具，不是教师数据。 |

Mock policy 与 Mock executor 分别记录。Mock executor 的成功/反例为 `mock_success/mock_counterexample`，不进入 `verified_success/business_counterexample` 偏好判断。即使独立执行通过，所有新通道记录仍 `training_eligible=false`、正式导出关闭。没有调用数据集导出器。

### 证据、失效与查询

证据戳包含节点实现、绑定、相关事实、子任务/显式依赖及评估器版本，不使用整个 workspace revision 作统一失效条件。版本变化同步降级旧验证与生命周期；兄弟局部证据不因无关 revision 改变而整体作废。gold 若依赖查询事实，须按查询 ID 固定 fact revision，否则 UNKNOWN。回滚保留事实、观察、失败、尝试及已花预算，不把外部事实随结构快照倒退。

查询仅接受注册的只读来源及精确权限，来源携带 source/revision/status。无来源保持 UNKNOWN，不用教师文本填事实。规范化文本与显式 alias 去重；重复轮询读取成本仍记账。没有语义向量层面的同义查询识别。服务快照变化、绑定、输入/输出类型与 preconditions 均需通过原 Primitive linker。

### 纯执行接口

`PureExecution.bind/prepare/verify` 将契约兼容、实现链接与实际运行分开。默认 `allow_execution=false`，VERIFY 返回未执行 UNKNOWN。CLI 启用执行须独立配置副本 `execution_enabled=true` 与 `--allow-execution` 双重显式选择。

Worker 仅接受受支持的精确 builtin 域、固定 provider 或校验后的 BIR，有限 DAG/案例/输入/输出、超时与 Linux resource 限制，禁止 I/O 的 audit hook；这些措施**不是内核安全沙箱**，不能用于任意不可信仓库代码。没有 exec 教师原始 Python。业务反例保留实际观察，工具超时/不支持域不冒充业务失败。

## 规格验收映射：仅源码/用例覆盖意图

下表 T01–T22 指 Runtime 规格 §8.2，非历史试产任务编号；均未运行。

| 规格场景 | 当前覆盖/缺口 |
|---|---|
| T01/T14 分解与局部 UNKNOWN | 有先分解后查询、先查询后分解、真正拓扑阻塞的状态机用例；分解新未知项的自动语义发现尚缺。 |
| T02 必要义务不可删除 | 有映射与删除拒绝用例；C3 只证明 ID 保持，未证明自然语言蕴含。 |
| T03/T13/T15 后置条件及必要性未知 | 验证类 UNKNOWN 不能提前通过；UNDETERMINED 保守阻塞 CLOSE。有对应状态用例；未知 ensures 语义自动分析未实现。 |
| T04/T08/T09/T10/T21 新事实、STALE、兄弟与实现变化 | 依赖戳、即刻失效、代码/契约变更和无关兄弟用例；尚无运行证明。 |
| T05 局部与父边界不同 | 分开检查组合类型、父实现和独立父案例；没有一般自然语言父子契约证明。 |
| T06/T07 责任节点 | 可指定拥有检查点的节点回溯并保持外部事实；自动搜索最近真实责任所有者未实现，不能宣称这两项完整覆盖。 |
| T11 未知别名/缺失依赖 | 已声明依赖和未归因 UNKNOWN 保守处理；通用未知 alias 的影响集扩张仍缺。 |
| T12 Primitive 负查询 | 注册表及代码变化使评估器/绑定证据失效；BM25 负查询的增量依赖图和自动重新检索未完成。 |
| T16 过期/重复工具结果 | 显式版本、别名及重复查询用例；revision 无全序，不能识别来源错误返回的旧版本先后。 |
| T17 回溯保留事实与成本 | 有回溯与中断预算用例；未实际检验。 |
| T18 不可用/未运行 | 默认禁止执行返回 UNKNOWN、工具异常不标业务 FAIL；有用例。 |
| T19 有限搜索 | 总预算、有限 beam/depth、无可推进候选返回 BLOCKED/BUDGET；有预算/隔离用例。 |
| T20 Schema 包装修复 | schema 失败保留父状态和已保存实现；没有独立的最终包装修复器，部分实现。 |
| T22 循环/旧边 | 分解拒绝依赖环、遍历有 visited；回滚保守失效子树。任意动态图删边的完整旧影响集保留未完成。 |

## 已知部分实现与阻塞项

1. **语义审批仍需外部可信输入。** allowed_primitives、exact_domain、BIR 接口/BCS hash、独立案例和义务覆盖必须由操作者/既有验证器提供。未实现从自然语言自动证明契约蕴含，也不将检索排名当兼容证明。
2. **适用域有限。** 纯 DAG 与支持的 BIR 可接入；任意 I/O、数据库、副作用、async、完整服务和真实四标杆仓库实现不在执行域。D2 复用了只读政策入口和固定 Oracle 案例适配，不宣称重写/完成通用 D2 副作用执行。
3. **Runtime 首版不等于规格全部实现。** 自动责任归因、一般未知 alias/依赖影响集、负检索查询增量失效、独立输出包装修复器仍缺。可记录规格缺口继续其他实现，未擅自修改研究规格。
4. **恢复审计有限。** `audit_checkpoint/--inspect` 校验存量 hash、快照和终局结构，不是重新执行业务或逐步重新验证转移；不能替代旧 `verify_run` 或真实验收。
5. **预算有限保证。** 调用前预留、不退中断预算、有限步数；token/时间/金额按调用边界检查，API 实际 usage 可超过预留，不能称服务端硬限额。未知 monetary usage 不伪装为实际零成本。每个 run 有锁；同一批任务应单进程运行，尚无跨进程批级总预算锁。
6. **重试策略保守。** 相同依赖下重复动作会去重；暂时不可用验证器恢复但无依赖变化时，可能仍需新 run/显式结构回溯，尚无专门瞬态错误退避队列。来源 callback 需受信、只读、有稳定身份，未隔离有副作用的第三方工具。
7. **无效果结论。** 未做教师多步实验、真实任务成功率、beam 消融、成本收益测量或回归测试；不能用 Mock PASS 宣称策略改进有效。

## 将来获准后可运行的命令（本轮全部未运行）

从仓库根目录、CPython 3.12 环境执行。先做回归，再做新用例；不需要教师 API：

```bash
.venv-df/bin/python -B -m unittest discover -s tests -v
.venv-df/bin/python -B -O -m unittest discover -s tests -v
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
.venv-df/bin/python -B -m unittest tests.test_workspace_v012 -v
```

注意：新 test 文件中的 PureExecution 用例会真正调用本地 worker；只有解除本轮“禁止执行任何测试”后才能运行，不能误当纯静态检查。

离线规划、Mock 轨迹与存量审计命令见 [示例说明](../../examples/workspace-v012/README.md)。规划命令：

```bash
.venv-df/bin/python -B -m data_factory.workspace_batch \
  --manifest examples/workspace-v012/mock-batch.json \
  --config configs/workspace_v012.json \
  --root /tmp/workspace-v012 --run-id mock-01 --dry-run
```

移除 `--dry-run` 只运行 ScriptedPolicy，默认独立执行仍关闭，预期不能凭检索闭合。需要纯函数验证时使用新配置副本与显式执行开关，固定动作示例将 beam_width/candidates_per_state 设为 1。没有提供真实教师批量运行命令，避免把未授权调用混入开发过程。

## 保留与交付

旧实验、旧配置、`configs/.env`、`.venv-df`、`behavior_proto/`、D1/D2 试点和已合入任务代码未修改。修改现有文件仅为 Client 的新任务类型支持、Store 的新固定通道和 Scorer 的新增版本函数；其余为新增文件。工作位于新分支，不改 main、不合并、不 force-push。本轮只交付本地增量，未提交或推送。

## 后续静态修复补充（2026-11-29）

基线已推进到 `14cd11d`，本轮工作转至 `codex/runtime-frontier-fix`；继承本报告描述的未提交开发文件。新入口、HTN frontier、事实参数、兼容检索、标准能力、SpecLevel 与统计订正见 [Runtime 修复报告](./RUNTIME_FIX_REPORT_v0.1.2.md)。原报告关于入口、执行域和去重的内容为此前实现快照，以新报告说明为准。后续修复仍全部未测试，未调用教师 API。
