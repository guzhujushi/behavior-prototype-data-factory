# B1 有状态协议语义变更正式提案（2026-12-06，待审）

## 0. 结论与审批边界

**建议选择“独立、版本化的 Python Profile 验证上下文/状态账本”，先在可检查的精确内置输入域内实现对象身份、阶段效果和跨调用义务传播。** 它是验证器消费的语义状态，不是第四种核心 IR，也不能只是报告附件。BIR v0.2 / BCS v0.1 / Primitive v0.2 的现有 wire 本轮不修改。若实现设计发现必须扩展 wire，须另列字段、版本与消费者迁移提案，再行审批，不得以本提案方向性批准代替。

本文完成 B1“形成提案”交付；**审批尚未发生**。用户本轮原话为“好的，请继续完成B1”，仅授权完成该工单，不能解释为接受本文建议或批准实施。历史 P4.2 文档中的“已定”是该文历史记录，本提案不据此补造新的授权。

本轮仅新增提案及更新工作队列；未实现任何语义、安装机制或认证路径。chain 的历史卷宗 `admitted=false` 保留，M7 正例仍 BLOCKED；E2/E3 缺口不因提案消失。正式准入、安装、B3 实施与最终验证分别决策，提案审批也不自动准入任何 Primitive。

### 决策摘要（均待用户决定）

| 编号 | 对应原始问题 | 本提案建议 | 批准后允许的下一步 / 不包含的授权 |
|---|---|---|---|
| D1 | 表示形式 | 独立 Profile 状态账本；BCS/Profile 可选字段作为备选 | 允许按该方向准备 B3 具体实施工单；不批准 wire 改动 |
| D2 | 最小语义集合 | referent、状态集合、阶段转移、共享依赖、义务、控制流传播，加上凭据/有效性 | 不把类型、自然语言或卷宗完整性当状态语义 |
| D3 | 输入域 | 第一阶段精确内置 list[list[int]]，附可检查访问/修改约束 | 是新范围，不重写历史宽域，不授予 chain 准入 |
| D4 | 工程顺序 | B2 的独立机制先按工单推进；协议正例等语义落地 | 本提案不代替 B2 的相应工单批准 |
| D5 | 证据门槛 | 文档准入、实现验证、具体 Primitive 准入三层分开 | 本文只有设计与既有反例；不声称新机制已跑通 |
| D6 | 受限先行 | 当前没有已证明可先行正式使用的范围 | 单调用、立即消费、窄输入均不豁免状态与延迟义务 |

## 1. 依据与当前事实

基线 main `d7a2911`。只读源码与已提交材料；不重新运行探针，不写 Store、不调用模型/网络，不复制独立 Oracle。以下证据区分“当前实现”与后续“拟议规则”；旧报告行号仅作路标，本轮按符号核对，引用未发现需纠正的符号漂移。

| 结论 / 约束 | 文件、符号与原文引用 |
|---|---|
| B1 的六个问题真源 | [CHATGPT_P42_BLOCKERS_AND_DECISIONS_20261205.md](CHATGPT_P42_BLOCKERS_AND_DECISIONS_20261205.md)「待决策的问题」1–6：`协议变更的形式`、`语义最小集合是否完备`、`输入域怎么定`、`顺序关系`、`协议变更提案的证据门槛`、`是否存在受限支持路线`。本文 D1–D6 一一对应。 |
| 能力审计结论及提案范围 | [P42_CAPABILITY_AUDIT_20261205.md](P42_CAPABILITY_AUDIT_20261205.md) §5：`返回对象没有可用的 referent/state 关联`；§7：`两种形式尚未选择，不预设要改 wire`、`保持状态与类型分离`。本文给建议，不将原审计写成选择已定。 |
| 返回 Value 没有协议状态承载 | [resolve.py](../../behavior_proto/resolve.py) `Value` 只有 `type: dict` 与 `locations: frozenset`；`join` 用 `a.locations | b.locations`，但没有协议状态、义务或对象承担者。位置集合不能直接升级为跨激活对象身份。 |
| Heap 可复用但集成未完成 | [binding_state.py](../../behavior_proto/binding_state.py) `ObjectRef` 有 `heap`、`allocation`；`Heap.adopt`：`Object identity comes from the retained actual object, never an input string`。这可作为受信执行引用的基础，不证明 Validator 静态返回对象已接入，静态分析不得执行 provider 来取得真实对象。 |
| 调用当前只合并 effects | [validator.py](../../behavior_proto/validator.py) `FunctionCheck.expression`：`self.effects.update(child.effects)`；演示分支：`self.effects.update(proof['effects'])` 并返回 `Value(certified_iterator_type(...))`；`FunctionCheck.run`：`shared-effect upper bound could not be established`。函数级上界存在，阶段状态转移尚无落点。 |
| 演示凭据不是正式认证 | [stateful_certification.py](../../behavior_proto/stateful_certification.py) `bind_calls`：`No source execution, spelling-based identity, new wire fields, or deserialization of user-supplied identity tokens`；`certify_stateful`：`Bounded mechanism verdict, never a Primitive admission or E3 claim`，proof 的 `'admitted':False,'ir_equivalence':'NOT_RUN'`。 |
| 当前输入域较宽 | 同文件 `in_domain`：`Exact finite nested containers; unknown/generic iterators never qualify`，递归 `key in ('list','tuple')`；`nested` 接受 int/bool/none/str。不能重命名为一层 list 规格。 |
| 已有受信域与运行门禁可复用 | [input_domain.py](../../behavior_proto/input_domain.py) `authorize`：`domain not authorized by the external trust root`、`domain source hash mismatch`、`domain bundle revision mismatch`；`matches`：`type(value) is list`、`type(value) is expected`；`enforce_arguments`：`Runtime admission guard, before executing task-domain lowered behavior`。它不证明别名无修改或惰性期间域保持。 |
| 现有正式策略仍失败关闭 | [primitive.py](../../behavior_proto/primitive.py) `link_primitives`：`provider["evidence"]["kind"] != "fixture_tests" or semantic["effects"]`，返回 `provider evidence/effects do not meet the prototype binding policy`；[primitive_semantics.py](../../behavior_proto/primitive_semantics.py) `certify`：`no reviewed semantic expansion`。不得删门禁换 PASS。 |
| unsupported 不应成为捷径 | [validator.py](../../behavior_proto/validator.py) `FunctionCheck.expression` 调用 certify 后仍 `report('PRIMITIVE.LOWER', 'UNKNOWN', ...)`；正常 op=call 路径已经存在。P4.2 §2.4/§7 第6项要求正式安装走正常路径，未安装保持 UNKNOWN。 |
| 证明与使用边界 | [P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md](P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md) §2.3：`Declared / Supported / Verified / Permitted / Bounded` 五条件；§2.5：`保留 (verdict, proof) 接口`，`无法移交的义务、本次范围内 MISSING 或能力未知均阻塞正式 PASS`；§6 工程与具体准入分开验收。 |
| 现有观测不能泛化 | [runtime.out](p42-capability-audit/runtime.out) 原文 `runtime CPython 3.12.3`、`first RuntimeError audit-inner`、`alias-second value 7`。同一异常后可能恢复，不可把所有异常状态强制设为不可恢复吸收态；这仅是特定观察，不是所有输入的证据。 |
| 冻结边界 | [SPEC_APPROVALS_V0.3.md](semantic-kernel-v03/SPEC_APPROVALS_V0.3.md) 开头：`这些提案不修改当前正式 BIR v0.2、BCS v0.1、Primitive v0.2`。本文不把其历史草案标题推断成当前所有子项均未实施；仅沿用冻结与先审批约束。 |

## 2. D1：表示形式比较与建议

| 方案 | 承载与实际调用入口 | 兼容性 / 主要风险 | 判断 |
|---|---|---|---|
| A：BCS 可选契约 / Profile wire 字段 | 版本化声明阶段、状态转移、对象关系；Validator 逐节点实例化 | “可选”仍会影响 schema、摘要、读写器及旧消费者；旧消费者忽略字段会错误放行；静态契约仍不能代替对象实例账本 | 可审的备选，需要逐字段协议与迁移审批；不是无成本兼容方案 |
| B：独立 Profile 验证上下文/状态账本 | 受信上下文绑定 source/bundle/contract/installation 与调用凭据；Validator 在正常 call、next、foreach、赋值、调用/返回及异常边读写同一分析状态 | 不改核心 wire 形状，但改变 Profile 验证语义与缓存依赖；上下文遗漏、伪造、分支混用或未接入调用路径都可能不健全 | **推荐**；必须批准上下文格式与转移规则，不能借“不改 wire”绕过语义审批 |
| C：混合式 | 稳定公共契约在版本化 Profile 中，实例状态在 B 的账本 | 声明与上下文双版本迁移，存在双重事实源风险 | 可作为未来演进；当前不并行维护两套状态契约 |

建议的单一事实源：阶段/状态转换契约独立版本化；安装只引用其摘要，账本实例只引用该契约，不在各层重复定义。把声明写入既有任意字段或自然语言 obligations，不是 B 的实现。独立账本是验证内部抽象状态及必要的执行守卫，不承担业务代码表示职能。

**兼容门禁**：对现有无状态 SOURCES/NATIVE_TARGETS 路径，缺省新上下文不改变现有结果；对请求正式有状态能力的调用，缺省/陈旧上下文必须 UNKNOWN，不可静默走无状态路线。配置缺失时流程可继续输出诊断，但不能虚构受信事实。旧消费者不能消费该能力时，分发端必须拒绝把新能力产物标记为兼容；需要版本/能力协商，不能只靠旧消费者自行发现未知字段。

## 3. D2：拟议最小语义与不变量

本节为待审规范，不是现有 API。字段名为提议的逻辑格式，尚未写入 schema。状态与 type 分开：`Iterator[int]` 只描述值类别/元素约束，不编码“刚构造/已推进/耗尽”。

### 3.1 上下文、对象与共享单元

| 逻辑记录 | 必需信息与校验 |
|---|---|
| Context | Profile/语义规则版本，source、bundle、definition-environment、domain、contract、provider、installation、admission、effect-policy 的不可变摘要，以及当前撤销有效性；不得仅钉路径 |
| CallCredential | 受信解析得到的目标身份、当前源节点、参数绑定、所属函数/激活与 bundle 摘要；用户/模型给定字符串不能授予身份 |
| Referent | 分析上下文内受信生成的对象实例引用；同对象所有别名相同；不同构造激活不能只因同一源码 site 而相同；静态摘要引用和真实运行对象引用分层映射，不把抽象分配点当精确身份 |
| ProtocolCell | referent→状态集合、版本/epoch、共享依赖（outer/inner 等对象引用）、延迟效果与义务引用；共享游标归所属依赖单元，而非复制进每个别名 |
| Obligation | 契约/规则来源、主体 referent、承担者、触发事件/阶段、前提、检查点、解除/移交条件及状态；没有来源的义务不得凭空增加 |
| Event / Outcome | 调用节点及凭据、阶段、前状态、正常/终止/异常分支、后状态集合、立即效果、保留效果、参数/返回 referent 与义务增量 |

Context 有效不意味着转移成立；必须对当前操作重新检查。摘要一致不证明代码语义或证据独立。对象进入未知代码、失去受信来源或访问约束时，相应状态和依赖失效，不是换一个新 referent 重新开始。

### 3.2 事件与阶段

按 Primitive 契约定义构造、推进成功、耗尽、异常；“异常”是带阶段的结果，不是独立于 next 的无时序标记。至少区分构造失败与推进失败、协议终止 StopIteration 与其他异常、异常之前已经发生的共享推进。表达式求值和构造前参数求值的效果也不得归入“返回后延迟”。

- 构造：确认身份和输入域，检查立即效果，只在成功返回时分配新的抽象 referent；依契约关联外部资源、初始状态集合和延迟义务。失败时保留此前效果，不生成成功对象事实。
- 推进：沿同 referent 对应 cell 转移，必要时先推进 outer，再获取/推进 inner；事件顺序和对象来源必须可核对。声明的延迟效果此时才被消费，不在构造时预记“已经完成”。
- 耗尽：只有正常终止且范围内相关转移有证据时，才记录耗尽；foreach 中 break、return、异常不能推断完全耗尽。重复 next 的耗尽结果须有契约证据，不能靠返回类型推出。
- 异常：保留异常身份、阶段、已发生效果与可证实后状态；若后状态未证实，则状态集合包含未知，后续操作不能恢复为初始态。`error-unknown` 是认识不足，不意味着物理不可恢复。

对非终止循环，分析使用抽象转移/不动点与共享依赖，不枚举无限运行轨迹。只有证明了状态不变量和别名关系才可给循环结论；超过配置中的分析预算或无法收敛时 UNKNOWN。资源有界和程序必终止是两个不同命题，不因有限状态机而声称程序会终止。

### 3.3 别名、控制流与跨函数规则

| 边界 | 拟议规则 |
|---|---|
| `b = a` | 复制对象引用，不复制 cell；a/b 任一推进后另一方读取同一状态 |
| 参数/返回 | 同次调用图传递原 referent 及相关义务；调用摘要须做参数到 referent 的替换，不能为返回值无条件建新对象 |
| 两对象共享输入 | 分别具有返回对象 cell，但共享 outer/inner 依赖；外部消费或修改使所有依赖者同步更新或失效 |
| 分支汇合 | 同 referent 的可能状态取保守并集；义务保留分支条件；未知别名不允许强更新；不能从某分支无义务推出整体无义务 |
| 循环/递归/重复构造 | 分析上下文必须区分单实例与多个可能实例；摘要合并只能弱更新；无法保持所需精度时 UNKNOWN，不以源码 site 构造 MUST_ALIAS |
| 未知调用/反射/回调 | 影响到的共享 cell、域事实及义务检查失效或保守扩大；不得简单当无效果调用 |
| 异常/提前退出/finally | 正常与异常出口都带已发生效果和未解除义务；finally 按实际控制流作用，未证明执行的清理不能抵扣义务 |
| 返回逃逸 | 将对象、依赖、后续义务及有效性凭据交给有能力消费它们的调用方；不能消费时当前正式组合结论 UNKNOWN |

“承担者”不等于唯一持有引用的变量。多个别名可以同时使用，但未来事件必须仍有一个受信检查机制覆盖；不能通过给变量改名或删除变量消除义务。不新增“迭代器必须耗尽”或任意 close 契约。释放、GC/析构、并发、重入未经覆盖时保持 UNKNOWN；允许遗弃对象也须依契约证明无必须履行的退出义务，不能自动宣布释放效果已完成。

### 3.4 认证结果、效果与撤销

保留 `(verdict, proof)`。拟议 proof 必须结构化记录 `verdict / evidence_level / scope / assumptions / unresolved_obligations`，并关联上下文、使用的转移和义务移交凭据；新字段消费者必须逐项核验，不能只读顶层 PASS。当前必须履行的义务未完成则不能 PASS；未来条件义务只有被可靠移交且有强制检查点时可与局部 PASS 共存。移交不解除最终独立验证要求。

效果逐项满足 Declared/Supported/Verified/Permitted/Bounded。现有函数级 effects 上界继续保留；新阶段证明不能删掉未知 token 来获得 EFFECT.BOUNDARY PASS。未来若要使阶段证据改变函数级结论，须有通用聚合规则及 B4/W5 的独立证据，不能在本工单中偷渡。

确定违反已检查约束为 FAIL；缺失身份、许可、范围、证据、后状态或能力为 UNKNOWN。无权调用拒绝正式使用，不因拒绝本身产生模型业务负例。证据 E1/E2/E3 逐级如实记录，E2 不改名 E3。

撤销/过期：每次新正式认证或后续协议操作前检查当前有效性；即使安装文件仍 active，准入撤销也不能复用旧 proof。已完成历史事件保留原始记录，新增使用按当前状态拒绝。第一阶段不支持跨任务/跨进程持久逃逸对象：这类边界必须拒绝或 UNKNOWN。当前验证会话内的在途对象在依赖失效后不得继续获正式通过；停用不等于替对象执行 close/析构，不承诺已撤销外部副作用。

## 4. D3：精确输入域及影响

建议第一阶段采用 **精确内置 list[list[int]]**：外层与各内层均 `type(x) is list`，叶子 `type(x) is int`，不包含 bool、tuple、str、生成器、自定义 iterable、容器子类或更深 list；允许空外层/空内层。实际执行前必须校验；静态注解不能授予精确内置事实。序列长度、分析步数等预算走显式配置，超过预算 UNKNOWN，不把任意固定阈值写成数学域定义。

这只是候选域，**不是充分条件**。必须另证访问期间无未经模型化的修改/并发/重入，或有能即时发现干扰的受信机制；共享输入既可能有别名，也可能重复出现同一内层列表，不能靠类型忽略。若无法证明外部不干扰，则 Bounded/假设检查 UNKNOWN。不得复制输入快照来冒充原函数语义；复制会改变身份、共享和修改时序。

| 候选域 | 机器检查与证据负担 | 对正式准入与闭环的影响 |
|---|---|---|
| 建议窄域 | 新域谓词与正反例；精确访问/修改守卫；原域授权摘要；分阶段内置行为与共享输入证据 | 可降低回调异常的范围，但仍有返回状态/逃逸义务；只支持该域，不能宣称真实试点全域闭环 |
| 历史有限嵌套 list/tuple/str 宽域 | 需逐层元素、嵌套、共享、异常、终止及域一致性证据；现有演示谓词只解决部分类型门禁 | 可作为另一期扩域提案；不得将历史 E2 partial/missing 自动继承为完整新证据 |

新窄域与历史卷宗必须采用新契约/证据版本引用；历史 `in_domain` 和 admitted 字段不回写。窄域不覆盖任意用户协议异常，相关探针在此域应作为域外拒绝；未来若扩大到用户协议，就必须补异常后恢复/不可恢复及回调效果正例。默认 next-with-default、send/throw/close 不在本次最小操作集，遇到它们不静默按 next 解释。

对原试点的输入域与目标规格是否允许收窄，需要单独任务/准入决定；不通过缩小分母、改函数目标或丢弃原义务提高 coverage。

## 5. D4：实施顺序与独立门禁

| 阶段 | 可以做什么 | 不能因此声称什么 |
|---|---|---|
| B1 当前 | 完成六决策提案、证据引用、验收矩阵与审批入口 | 未批准表示形式、未启动实现 |
| B2（相应工单批准后） | M1 记录分离/完整性与授权分离；M2 扩展分派及拒绝；M4 身份/绑定/撤销隔离工程；M6 生命周期守卫准备 | 不借完整卷宗、mock 安装或分派可达给 Stateful 正式 PASS |
| B3 设计收敛（B1 正式审批后） | 将 D1–D3 转成确定的上下文 schema、转移规则、预算、接线点和消费者清单；实现前核对冻结边界 | 如发现需要 wire 改动，另提精确协议迁移，不自行扩授权 |
| B3 实现与验证 | 分步接通对象、阶段、别名、调用/返回/异常边、义务和缓存失效；每步保留缺口 | 未通过矩阵不能发布为可用正式能力 |
| B4/W5 | 不依赖 chain 的通用聚合与独立 Oracle 可独立推进 | 不代替状态语义或补造独立证据 |
| B5/M7 | 语义和工程均有验收、证据等级满足范围、用户另行准入后才考虑正式安装正例 | 架构批准、实现通过都不等于 Primitive 获准 |

不同阶段是依赖关系，不是实际并发授权；项目继续一次一项、main 上提交。chain 正例在相关条件不满足时保持 BLOCKED；允许分别报告独立工程验收结果，不把“机制可测”写成“候选已准入”。

## 6. D5：证据门槛和后续验收矩阵

### 6.1 三层门槛

- **提案可审查门槛（本轮）**：六问题逐项回答；两类表示方案比较；当前证据引用；逻辑记录、阶段、传播、拒绝和迁移规则明确；正反例预期及不确定性有清单。本轮以文档核对完成，不声称设计已证明正确。
- **实现验收门槛（后续）**：下面矩阵必须产生可跑且能追溯的 source→bundle→call→referent→状态/效果/义务→报告证据。fixture 用来证明接线和拒绝，独立语义观测/证明另存；主路径与 Adapter 一致；全量双模、D1 10/10、D2 6/6、冻结审计 0 违规，并披露全部测试差异。不使用已过期 verify_release 作为验收替代。
- **具体 Primitive 正式使用门槛（后续独立）**：经审查的新范围、证据等级和所有相关可达转移；有效用户准入；有效安装/Provider/依赖/效果策略；相关 missing 不得隐藏。E3 NOT_RUN 不因工程通过变为 E3；若准入允许有限证据，必须明确受限承诺，不能宣称一般等价。

### 6.2 最低测试/证据矩阵（拟议，均未在本轮运行）

| ID | 场景与检查对象 | 必须得到的结果 / 失败对照 |
|---|---|---|
| V01 | 同名冒充、原调用与修改后 bundle、参数/定义环境摘要 | 只有受信目标凭据进入正式路径；伪造、过期拒绝；不能按字符串绑定 |
| V02 | 相同源码 site 重复构造、循环/递归、不同激活 | 精确独立实例不混为一个；无法区分时弱更新/UNKNOWN，不得假 MUST_ALIAS |
| V03 | 构造与第一次推进的事件顺序 | 构造不消耗 inner 的结论限于所审契约；参数求值/outer 获取效果单列；交换阶段的错误规则应失败 |
| V04 | a/b 同对象交错推进；两个返回对象共享 outer/inner | 同对象共享 cell，依赖对象外部推进可观测；复制状态机的错误实现被反例打掉 |
| V05 | 多次 next、空输入、空 inner、正常 foreach 完成 | 状态递进及终止与独立观测一致；重复耗尽受契约约束 |
| V06 | break、return、异常、finally、嵌套循环 | 非完整遍历不自动耗尽；效果/义务不丢；不可达转移划出有可核对依据 |
| V07 | 构造/推进异常，异常前共享推进，恢复与不可恢复对照 | 域内异常必须按证据传播；不支持的用户协议先域外拒绝，不能伪称已验证其恢复；扩大范围前补正例 |
| V08 | 参数传入、return 逃逸、闭包捕获/存储、未知调用 | 账本和义务随对象传播；无法承载的边界 UNKNOWN；不随返回类型 PASS 而消失 |
| V09 | 条件合流、未知别名、递归与不动点预算 | 状态并集、条件义务完整；不收敛 UNKNOWN，不因选择某分支而丢坏路径 |
| V10 | list 精确域及 bool/tuple/str/deep/generator/scalar/subclass 反例 | 新谓词按 D3 判定；正反例能证明不是复用旧宽域冒充；观察本身不授予输入信任 |
| V11 | 内层重复引用、外部修改、重入、并发、删除引用/释放 | 有模型才按模型检查；缺证明则 UNKNOWN；删除变量不销毁共享对象或清掉义务 |
| V12 | 摘要篡改、缺权限、撤销、active 但准入失效、旧缓存/旧对象再用 | 新正式认证和后续操作都拒绝；保留历史，不重写历史成功；恢复也检查当前有效性 |
| V13 | proof 外内 verdict 冲突、漏 scope/assumption/obligation、效果未映射 | 消费者拒绝；证明字段不被当可忽略 metadata；相关 missing 阻塞 |
| V14 | 账本遗漏/重放到别的节点、禁用转移钩子的负对照 | 不能得到同样正式 PASS；证明上下文真的进入调用路径，而非旁证 |
| V15 | 无状态种子与 unsupported、默认无新上下文、重复恢复 | 原有种子不回归；未安装 Stateful 仍 UNKNOWN；一次事件不被重复消费 |
| V16 | 第二个不同的有状态契约作表达能力对照 | 由契约/策略表达，不在生产代码硬编码候选名；对照不获自动准入/安装 |
| V17 | 同一源码/bundle 的直接 Validator、Adapter 和重放 | 当前上下文与报告一致；变 source/domain/contract/环境后旧证据失效；0 违规 |
| V18 | 独立证据与最终函数聚合 | 语义实现与 Oracle 非循环自证；有限案例不升格全域；局部 PRIMITIVE PASS 不替代 EFFECT/FUNCTION/EVIDENCE |

已有审计的七类关注点（阶段、别名/共享、推进耗尽、异常、返回/跨调用、域、生命周期）及 [probes.py](p42-capability-audit/probes.py) 的 19 程序×2 上下文是反例基线，不能取代 V01–V18。V16 可参考 islice 这一不同契约形状，但不复用 chain 特例，也不认证第二候选。独立证据保留隔离，报告只引用摘要、作用域和结果，不泄露 Oracle 内容。

### 6.3 纸面传播示例（预期规范，不是运行证据）

在 D3 域且无干扰前提已获受信证明时：构造得到 `r` 与 cell S0；`b=a` 后 a/b 都映射 r；第一次 next(a) 成功后 cell 为 S1；next(b) 必须从 S1 推进，不能读回 S0。函数返回 b 时把 r、依赖 epoch 和未来阶段义务交给调用者；调用者无对应 Profile 消费能力时返回边界 UNKNOWN。该例只演示账本关联，不声称给出某个元素的独立 Oracle。

在分支中仅一路推进，则汇合 cell 为 `{S0,S1}`，不能选择 S1；若 shared inner 被未知调用修改，域/状态假设失效，后续 next 为 UNKNOWN。若准入在两次 next 之间撤销，即使缓存 proof 曾为 PASS，也不得继续认证第二次 next。上述示例将成为 V04/V08/V09/V12 的正反例需求，本轮没有执行。

## 7. D6：是否允许完整协议之前受限先行

**当前证据不能支持“先正式使用 chain”的路线。** 依据能力审计 §5，尚未获得同时具备表达、传播、检查和机器范围隔离的范围；本次只读核对未产生相反证据。结论是“未证实存在可先行范围”，不是证明所有未来受限路线在逻辑上不可能。

以下都不足以解除阻塞：只认证构造但允许返回对象逃逸；仅限单调用；承诺立即耗尽；窄化参数类型；演示卷宗完整；记录 active；顶层 PASS。它们仍可能丢掉延迟效果、共享状态和后续义务。

未来可另行评估封闭消费边界：只在可检查无逃逸的区域内构造、推进、耗尽并处理所有正常/异常出口；但必须先实现该区域的状态/共享/义务与域检查，且完成证据与独立准入。它属于更小的完整协议实现，不是现状上的豁免，更不能用新复合 Primitive 把原任务多步或行为压缩掉。任何路线均不自动完成原试点、W5 或 coverage。

## 8. 兼容性、风险与未决点

1. 静态 referent 的精度和循环/递归别名可能导致大量 UNKNOWN；不以假定唯一实例提指标。
2. 精确 list 域的无修改许可目前没有证据表明能跨逃逸边界强制；即使方向获批，首阶段可能仍只有拒绝验收，无 chain 正例。
3. 账本与 P2 Heap 的关系要分静态抽象和真实对象；两者摘要/epoch 关联格式、序列化恢复及 schema 最终字段需 B3 工单确定，不能反序列化任意身份 token。
4. 受信消费者能力协商和上下文缺失检测必须可测；若不能实现而不改 wire，停止并提交方案 A/混合方案的精确迁移提案，不静默切换。
5. 性能预算、状态集合界限与递归摘要走配置，耗尽输出 UNKNOWN。没有测工作量或性能，不给未经验证的耗时承诺。
6. 更广异常、重入/并发/资源释放、跨进程对象、跨补丁运行时、一般 Python 动态协议不在第一阶段承诺范围；未知必须保留。有限 builtin 域并不保证每种异常都不可能，域内可达异常仍须覆盖。

## 9. 对 BIR/BCS 机制的改动

**本轮实际改动为零。** 未修改 BIR/BCS/Primitive 版本、wire、Profile、类型、Validator、Translator、catalog/provider/pins、dossier、准入或安装记录，也未启动代码实现。

拟议未来变更是 Profile 验证语义：引入与值类型分离的对象/状态/义务上下文，并在现有验证调用链中消费。推荐方案意图保持核心 wire 形状，但其可行性尚未经实现验证；必要时必须走另一次协议字段审批。不得将“wire 未变”写成“语义未变”。coverage、机械量、聚合、EVIDENCE.INDEPENDENT 与正式导出边界不变。

## 10. 本轮核验、交付与后续批准记录

本轮完成六问题追踪、源码/引用核对、文档相对链接与 diff 空白检查；未运行测试、探针、provider、worker、模型、网络或 Store 写入。未新增/修改任何测试、未跳过测试或放宽断言；纯提案未跑全量双模/D1/D2/冻结审计，不引用历史数字冒充本轮新验收。

交付：本提案，以及 TODO 中 B1“提案完成”的日期/提交号与独立待审批关口。没有重写历史报告。后续用户决定须追加记录决定原文、D1–D6 对应范围、限制和未决项；本文当前所有建议均为待审，不填写“已批准”。

下一步仅是审阅 D1–D6 并记录决定。未获相应批准前不开始 B3；B2 按其独立工单权限推进，M7、chain 正式准入和安装继续保持原边界。
