# P4.2 正式有状态安装机制提案（规格提案，待审）

> **状态：规格提案，待用户审批。** 本文件只写规格，不批准任何 Primitive，不改变代码与默认行为，不启动实现。
>
> **用户审查（2026-12-05）：** §7 七项决策全部接受，3/4/5/7 按审查意见进一步明确（已折入 §2.1、§2.3、§2.5、§2.7、§6、§7，见 §9）。审查依据为七项决策与之前的问题报告，未检查修改后的完整 P4.2 文档与实际源码，因此不对具体字段与实现兼容性作最终确认。
>
> **背景：** P4.1（G3 已通过，2026-12-04）给有状态候选建了认证路线（卷宗 + E1/E2/E3），chain 的演示 verdict 能跑通；G4 准备（2026-12-05）发现正式安装机制不存在——正式认证路线全部拒绝有状态契约，且演示路径与正式路径不连通。本提案给出缺的那条正式安装机制。
>
> **ChatGPT 审阅（2026-12-05，`docs/chatGPT-answer-on-g4.md`）：** 诊断为“有状态 Primitive 缺少完整的准入、安装、绑定与认证生命周期”，建议统一 `certify()` 入口 + 三策略分派、证据/准入/安装三记录分离、效果策略检查器、Translator/Validator 分工、M1–M7 实施顺序。本提案采纳该架构，但每条都按真实代码核对过；ChatGPT 没看过源码，凡是它断言而代码不支持或没验过的，本提案标成待核实/开放问题，不写成已定事实（见 §8）。
>
> **不批准的内容：** 任何 Primitive 均未准入。`chain.from_iterable` 仍为 `BLOCKED_BY_APPROVAL`、`admitted=false`，只是首个正式安装实验候选，不是已准入项。本提案不批准 chain，也不批准任何其他候选。
>
> **不变的东西：** BIR v0.2 / BCS v0.1 / Primitive v0.2 冻结版本与常量不变；不新增第四种核心 IR；不新增 BIR 算子；不新增 BCS 必填字段；`coverage()` 公式、聚合检查与 `EVIDENCE.INDEPENDENT` 标准不变；`semantic_kernel` 默认关闭；不启动正式批量生产；不放宽任何失败关闭门禁（effects 门禁、native 契约边界、独立证据）。
>
> **与 P4 / P4.1 的关系：** P4 是逐卷准入的框架与候选材料；P4.1 是 P4 框架内的一条认证路线（演示 verdict）；P4.2 是 P4 框架内的正式安装机制——它规定一个已准入的有状态候选要经过什么程序、凭什么记录，才能进入正式运行环境并被正式调用。P4 的逐卷审批、DECOMPOSE 规则、用户保留准入决定、P4.1 的卷宗与证据等级全部继续有效；P4.2 不代替其中任何一条，也不把演示 verdict 说成正式安装。

## 0. 本提案回答什么

G4 准备的结论是：正式安装不是"改几个数据字段"，而是缺一整条机制。本提案给出那条机制：**正式有状态安装机制（P4.2）**——它规定证据卷宗、准入记录、安装记录三者如何分离；`certify()` 如何按策略分派正式认证；效果策略检查器如何判定非空 effects；Translator 与 Validator 如何分工，使已安装的 Primitive 进入正常调用路径；以及 PASS 的语义如何区分证据等级、认证范围、依赖假设、未解决义务与最终 verdict。

本提案不写实现。安装记录的落点、判定扩展与测试迁移，须按本提案另行提案与审批后实施。**必要的协议表达与义务传播能力是正式有状态使用的前置条件，不得留到安装后补做并预先承诺 PASS。** 隔离测试可验证接线，但不能代替真实用户准入或正式可用性。

------------------------------------------------------------------------

## 1. 问题：为什么正式安装机制不存在

### 1.1 六个已核实的阻塞点（main `a3878a8`，均亲手核对）

**（一）`certify()` 没有有状态策略。** `behavior_proto/primitive_semantics.py:44` `certify()` 的分派是：`ref` 在 `NATIVE_TARGETS`（同文件 `:31`，仅三个种子绑定）中则走 `certify_native()`；否则要求 `SOURCES`（同文件 `:21`，七个无调用函数）中有展开且 pins 摘要一致，否则返回 UNKNOWN（`'no reviewed semantic expansion'`）。chain 两者都没有。G4 准备在内存副本中加入卷宗的 catalog/provider/pins 后仍返回 UNKNOWN——分派本身没有第三条路，不是数据没填对。

**（二）`certify_native()` 的门禁与有状态契约直接冲突。** 同文件 `:123` `certify_native()`，`:134-136`：`semantic['effects']` 或 `semantic['obligations']` 非空、或 `contracts` 不恰为 `{'requires': ['exact_input_domain'], 'ensures': []}`，即返回 UNKNOWN（`'native contract outside reviewed binding boundary'`）。chain 的 catalog effects 为 `['possible_call', 'possible_exception', 'unknown_shared_effect']`、obligations 为 `['P1 Iterator; P2.0/P3.1 references', 'individual user approval']`、contracts 含 `reviewed_binding`（`01-chain.json`）。三条全不满足。即使补上 native 身份、`IMPLEMENTATIONS` 与当前 fixture 摘要，仍被这道门禁挡住；删掉效果与义务去拿 PASS 是明确禁止的。

**（三）`link_primitives()` 以 effects 非空为独立门禁。** `behavior_proto/primitive.py:25` `link_primitives()`，`:44`：`provider["evidence"]["kind"] != "fixture_tests" or semantic["effects"]` 即返回 UNKNOWN（`"provider evidence/effects do not meet the prototype binding policy"`）。输入具体化为 `list[list[int]]` 后仍是 UNKNOWN。effects 非空与证据种类是同一行的两个条件，缺一不可。

**（四）Translator 仍把 chain 派往 pending。** `behavior_proto/reverse_profile.py:36` `PINNED_CHAIN_DESCRIPTOR`，`:351` 身份检查、`:356` 设 `pending_primitive = 'itertools.chain.from_iterable'`；`behavior_proto/reverse_ast.py:94-96` 把它降为 `primitive_admission_pending` 义务。正式 catalog 里注册 chain 本身不改变这条分派——分派认的是 pinned-descriptor 身份，不是 catalog 里有没有这个名字。

**（五）Validator 的 unsupported 路径丢弃 `certify()` 的结论。** `behavior_proto/validator.py:168-191`：`unsupported` 分支先试演示 verdict（须有 `stateful_calls` 绑定 + `stateful_dossiers` 快照）；否则调用 `verdict, proof = certify(ref, observed=self.env)`，然后**不管返回什么**都直接报 `PRIMITIVE.LOWER UNKNOWN`（`'admission pending; ' + proof['reason']`），再落入 `unknown_protocol`。已用 mock 验证：把 `certify()` mock 成返回 PASS，`certify_called=1`，仍输出 `PRIMITIVE.LOWER UNKNOWN` 与 `PY.DYNAMIC UNKNOWN`。所以即使正式认证通过了，也不会被用上——这不是 `certify()` 的错，是 unsupported 路径没有"正式认证通过"的分支。

**（六）`check_completeness` 要求 `admitted` 必须是 False。** `behavior_proto/stateful_certification.py:52` `check_completeness()`，`:54-55`：`record['admitted'] is not False` 即抛 `ValueError('candidate identity/admission boundary differs')`。同一份卷宗在准入后无法通过这道门禁；`certify_stateful()`（同文件 `:254`）捕获后降为 UNKNOWN。翻转演示卷宗的 `admitted` 字段既破坏演示，也建立不了正式路径。

### 1.2 演示 verdict 与正式安装的区别（已核实）

W3 已合入的演示路径（main `a3878a8`）是：`validate()`（`validator.py:628`）显式传入 `stateful_dossiers`，`bind_calls()`（`stateful_certification.py:196`）用受信定义环境恢复调用凭据，`certify_stateful()`（同文件 `:254`）返回 PASS，proof 明确写 `'admitted': False, 'ir_equivalence': 'NOT_RUN'`（同文件 `:272`），Validator 两处落点（`validator.py:186` 与 `:286`）报 `PRIMITIVE.LOWER PASS` 并应用返回类型 `Iterator[int]`（`validator.py:46` `certified_iterator_type()`）。该路径只在调用方显式传入卷宗快照时才走；它不读正式 catalog、不走 `certify()`、不注册 provider、不改变 `admitted`。**演示 PASS 不是正式安装；把演示说成安装是本提案明确禁止的。**

### 1.3 一句话总结

缺的不是某一个注册项，而是一条从“用户准入决定”到“正式认证、安装、调用”的完整接线，以及与之配套的效果与义务语义。P4.2 规定这条接线是什么、由哪些记录承载、每一步的门禁是什么；它不放宽任何已有门禁，也不把有限演示冒充为正式安装。

------------------------------------------------------------------------

## 2. 机制

### 2.1 生命周期：证据卷宗、准入记录、安装记录三者分离

认证（Certification）、准入（Admission）、安装（Installation）、绑定（Binding）是四件不同的事，不得由一个 `admitted` 布尔值或一个 `PASS` 全部承担：

| 行为 | 含义 | 承载记录 |
|---|---|---|
| Certification（认证） | 根据证据确定某个 Primitive 的契约在什么条件下成立 | 证据卷宗 + 认证策略判定 |
| Admission（准入） | 决定是否允许该 Primitive 在正式系统中使用、在什么范围内使用 | 准入记录（用户决定） |
| Installation（安装） | 将已准入的 Primitive 及其依赖纳入正式运行环境 | 安装记录（受控安装事务） |
| Binding（绑定） | 判断某次具体调用是否满足已安装 Primitive 的契约和使用条件 | 每次调用的 Linker / Validator 判定 |

**三条记录分离（采纳 ChatGPT 架构，已按代码核对）：**

| 记录 | 职责 | 是否允许原地修改 |
|---|---|---|
| Evidence Dossier（证据卷宗） | 保存测试、轨迹、状态转移和证明证据；P4.1 的七项有状态字段与 E1/E2/E3 等级 | 否。演示卷宗的 `admitted=false` 保留为历史；新证据生成新版本 |
| Admission Record（准入记录） | 保存准入决定、准入范围、所依据的证据卷宗摘要与等级 | 否。新决定通过新记录表达；撤销通过新记录表达 |
| Installation Record（安装记录） | 保存当前安装版本、认证策略、依赖绑定、效果策略引用、输入域引用、状态 | 通过受控安装事务更新；状态可为 `active` / `inactive`（撤销后） |

存放（已定，2026-12-05 用户审查）：

```text
p4-primitive-admission/
├── evidence/
└── admissions/
    ├── decisions/
    └── revocations/

behavior_proto/data/
├── primitives.json
├── providers.json
├── semantic-lowering-pins.json
└── installations.json
```

目录名称只是示意，不必强制采用。这种设计实现**研究证据与运行时数据的解耦**：

| 数据 | 回答的问题 |
|---|---|
| Evidence | 为什么认为它正确？ |
| Admission | 是否允许使用它？允许在哪些范围使用？ |
| Installation | 当前系统安装了什么？ |
| Contract | 它具体具有怎样的语义？ |

安装记录必须通过稳定 ID 和内容摘要绑定证据、准入决定以及正式契约。不能出现证据文件已经被修改、但安装记录仍然引用原来的文件路径并继续获得 PASS 的情况。

安装记录不重复定义 effects、状态转移或其他契约内容，而是引用经过版本或摘要校验的正式契约（单一事实来源）。它至少包含：`primitive_id`、`contract_version`、`certification_strategy`（`stateful`）、`evidence_ref`、`evidence_digest`、`admission_ref`、`admission_digest`、`contract_digest`、`provider_digest`、`effect_policy_ref`、`input_domain_ref`、`status`（`active` / `inactive`）。

**`check_completeness` 的重构（本提案的规定）：** `stateful_certification.py:52` 的 `check_completeness()` 改回真正的证据完整性检查——只检查七项有状态字段、C0 六要素、证据等级记录与摘要一致性；“该卷宗必须属于未准入候选”（`record['admitted'] is not False` 即抛错，`:54-55`）这条约束移到候选阶段专用检查器中。证据是否完整，与该证据对应的 Primitive 是否已经准入，在逻辑上是两个独立的问题。重构之后应该满足：

$$\operatorname{Complete}(D) \not\Rightarrow \operatorname{Admitted}(D)$$

即证据完整不代表获得准入，获得准入也不应该导致证据突然变得不完整。

**不许只删 `admitted is not False` 检查而不给替代**——替代包括两道独立门禁：候选阶段检查器在进入准入程序前核对候选阶段状态；安装授权检查器在安装前核对有效且范围匹配的用户准入记录。安装阶段不通过历史卷宗的 admitted 字段判断是否获准；不能翻转历史字段代替准入记录。

效果策略、输入域及其依赖引用也必须钉住不可变版本或摘要，不能只引用可变路径；具体 schema 待审批。安装记录的 active 本身不是调用许可。

**撤销：** 准入可撤销、安装可停用、证据可失效。Provider 实现或 Primitive 契约发生变化时，原有证据不能自动继承到新版本上。安装记录的 `status` 改为 `inactive` 后，Translator、Linker、Certification 与 Validator 必须拒绝新的正式绑定；准入撤销或证据失效也须拒绝，缓存 proof、旧 bundle 与历史安装记录不得绕过当前有效性检查。在途执行与已逃逸对象的处置尚待设计，不宣称已解决完整撤销语义（见 §2.4 与 §6 M7 验收）。

**撤销门禁（已定，2026-12-05 用户审查）：** 撤销工作流可以暂缓，撤销的实际语义不能暂缓。否则系统虽然能够记录一个 Primitive 已经被撤销准入，却依然允许它通过正式认证，那就失去了撤销记录存在的意义。最小可行的撤销机制：追加撤销记录 R1 后，原始准入记录 A1 不再具有有效授权，相关安装不能继续获得正式认证。即使安装文件仍然显示 `active`，只要对应的准入已经被有效撤销，就应该拒绝新的正式认证。有效安装状态是多个条件共同决定的，而不只是读取一个字段：

$$
\begin{aligned}
\operatorname{Usable}(p)={}&
\operatorname{Installed}(p)\\
&\land\operatorname{AdmissionValid}(p)\\
&\land\operatorname{EvidenceValid}(p)\\
&\land\operatorname{DependenciesValid}(p)
\end{aligned}
$$

如果存在认证缓存，还需要保证撤销之后，旧的缓存不能继续支持新的正式认证。已经生成的历史数据、正在运行的任务、依赖传播和自动重新认证等问题，留待后续完整工作流解决。

### 2.2 统一 `certify()` 入口 + 三策略分派

**不新维护三套对外认证接口。** `certify()`（`primitive_semantics.py:44`）继续作为统一入口，但按安装记录的 `certification_strategy` 分派到三种内部策略：

```text
                    certify()
                        │
                查询正式安装记录
                        │
                  按认证策略分派
                        │
       ┌────────────────┼────────────────┐
       ▼                ▼                ▼
 Semantic Expansion   Native          Stateful
  Certification    Certification   Certification
       │                │                │
       └────────────────┼────────────────┘
                        ▼
                统一认证结果
```

概念上的新增正式安装分派（伪代码，不是实现方案；既有种子兼容要求见下文）：

```python
def certify(call, context):
    installation = registry.resolve(call.primitive_id)
    if installation is None or not installation.is_current_and_active():
        return UNKNOWN("primitive not installed")
    if not registry.references_and_admission_valid(installation, context):
        return UNKNOWN("installation evidence or admission invalid")
    strategy = strategies.get(installation.certification_strategy)
    if strategy is None:
        return UNKNOWN("unsupported certification strategy")
    return strategy.certify(call, installation, context)
```

**四点硬规定：**

1. **Stateful 不是 Native 放宽版。** Native 路线原来要求 effects 与 obligations 为空、contracts 恰为 `{'requires': ['exact_input_domain'], 'ensures': []}`（`primitive_semantics.py:134-136`），就应当继续保留。Stateful 路线有自己独立的、更适合有状态操作的证明义务（见 §2.3）。**不许为了让 chain 通过而改动 Native 门禁。**
2. **M2 是扩展已有分派，不是新建入口。** `certify()` 现已按 `NATIVE_TARGETS` 与 `SOURCES` 分派（`:44-48`）；M2 只是在该分派中增加第三条策略分支（按安装记录的 `certification_strategy`），不新建对外接口。ChatGPT 原文说“建立统一认证分派机制”，按代码核对应修正为“扩展已有分派”。
3. **保持既有种子兼容。** 上图的新安装查询不能使既有 SOURCES / NATIVE_TARGETS 种子因没有安装记录而退化。实现提案须明确保留既有受信种子路径，或提供等价且可核对的记录迁移；兼容安排不得成为未安装 Stateful 候选的回退通道。
4. **策略分类表示“采用什么方式认证”，不是 Primitive 本身的类型。** 一个有状态 Primitive 未来也可能具有可验证的语义展开；分类不得限制 Primitive 本身是什么。安装记录的 `certification_strategy` 可随证据变化而在新版本中改变，但改变即新版本，不得原地改写。

**Stateful 策略的判定内容（概念，不定实现细节）：** 安装记录存在且 `status == 'active'`；证据卷宗摘要与安装记录的 `evidence_digest` 一致；准入记录存在且范围覆盖本次调用的输入域；效果策略检查器的五项条件和协议能力门禁全部通过（见 §2.3）；证据等级满足准入记录的要求（见 §3）；摘要钉版（contract / provider / pins）一致。任一不满足即 UNKNOWN，不得降级为 PASS。

### 2.3 效果策略检查器：从“无效果”到“效果可验证、可约束”

**现状（已核实）：** `link_primitives()`（`primitive.py:44`）与 `certify_native()`（`primitive_semantics.py:134-136`）把 `semantic['effects']` 非空作为独立门禁；Validator 的 `EFFECT.BOUNDARY`（`validator.py:618-621`）是二元的——`unknown_shared_effect` 在 effects 集合中即 UNKNOWN，否则 PASS；`EFFECT.POLICY` / `EFFECT.DECLARED`（同文件 `:609-617`）按 spec 的 effects 列表逐项审查，`io:` / `file:` / `network:` / `db:` 开头即 FAIL，其余即 UNKNOWN（“需要复审”）。效果在 BCS 里只是扁平字符串列表（`elaborate.py:189-191` 的 `effects` 字段；`validator.py:119` 的 `self.effects` 集合），没有时序、阶段或归属。

**效果策略检查器（本提案的规定）：** 新增一个独立的效果策略检查器（概念名，不定落点；见 §7 第 3 项，已定），它对每次调用的 effects 按五项并列条件判定（缺一不可，不是晋级阶梯）：

| 效果属性 | 含义 |
|---|---|
| Declared（已声明） | 效果已经声明 |
| Supported（系统支持） | 系统具备表达和处理这种效果的能力 |
| Verified（有证据） | 有充分证据支持对应的效果契约 |
| Permitted（环境允许） | 当前调用环境允许这种效果 |
| Bounded（有界） | 效果范围可以得到有效约束 |

**只有已声明是不够的。** 其余四项条件必须根据具体认证策略和调用环境得到满足。有界不一定意味着固定的执行次数或有限的运行时间，也可以意味着效果被限制在某个对象、资源、状态空间或操作协议中。

**“效果可验证、可约束”的含义（本提案的定义）：** 五项条件必须分别报告判定、依据和范围，全部 PASS 且满足以下约束，才能认定本次范围内的效果检查通过。确定违反约束为 FAIL；证据、许可或语义能力不足为 UNKNOWN。效果声明和用户准入均不能代替验证。

1. **语义映射与双向覆盖。** catalog.effects 与转换表 effects 都是字符串列表，不能假定二者词汇相同。须有经审查且版本钉住的映射，将声明效果对应到阶段、状态、对象/资源及具体转移；逐项核对适用范围内的双向覆盖，未映射效果保持 UNKNOWN。“至少出现一次”或字符串相等不构成效果证明。
2. **可核对的范围隔离。** 输入域、调用形态、环境、阶段、状态必须匹配准入范围；范围内所有可达且相关的转移均需证据，相关 MISSING 即 UNKNOWN。全表 MISSING 必须保留，只有经可复核证据证明某行在本次范围内不可达才可划出，并记录依据；不能仅用标签、类型或批准宣布不可达。无法证明隔离则保持 UNKNOWN，不宣称 E2 complete。
3. **能力、许可与边界。** Supported 须有系统能够表示、传播及检查效果和义务的依据；Permitted 须有受信调用环境的权限依据；Bounded 须能检查对象/资源/状态/协议约束。精确容器类型不证明没有别名修改、并发或释放效果，缺依据时 UNKNOWN。
4. **阶段与逃逸义务。** 构造期检查不代替推进、耗尽、异常或释放阶段检查。返回对象的延迟效果、共享依赖及后续义务须绑定到对象身份，随返回、别名与后续操作传播；区分已完成义务与已可靠移交的义务。缺少承担者、传播机制或后续检查点时，正式认证保持 UNKNOWN。

**协议能力门禁（硬规定）：** 卷宗描述一种行为，不等于系统能处理这种行为。BIR/BCS 与已批准的验证上下文若不能正确传播、跟踪和检查所需效果时序、对象状态或跨调用义务，正式认证仍为 UNKNOWN，安装不得向正式调用发布可用的 active 状态。可在隔离环境验证记录、分派和拒绝行为，但不得据此宣称 chain 正式可用。必要协议语义是相关正式 PASS 的前置，不是 W5 聚合可以代办的工作；表示方式（既有扩展点、Profile 验证上下文或独立状态账本）须另行审批，不暗改冻结 wire。

**以 chain 为例（概念说明，不是定稿契约）：** `chain.from_iterable` 的创建行为与它返回对象的后续行为是不同的。构造时只取外层迭代器；第一次 `next()` 才启动内层；后续 `next()` 继续推进同一状态机；耗尽后进入耗尽状态；输入迭代过程的异常可能在后续拉取时才暴露。契约只写 `list[list[int]] → Iterator[int]` 即使类型完全正确，也无法完整表达该行为——至少在语义层面还需要：立即发生的效果与延迟发生的效果、返回对象所引用或共享的状态、调用后续操作时的状态转移、异常发生的条件及阶段、尚未履行的义务如何传递给后续操作。尤其注意：即使输入类型被限定为 `list[list[int]]`，也不能仅凭类型断言不存在共享状态问题，因为列表可能被其他引用修改。

### 2.4 Translator / Validator 分工：已安装的进正常调用路径

**现状（已核实）：** Translator（`reverse_ast.py`）把未安装的 chain 调用降为 `unsupported` 节点（`reverse_ast.py:94-96`，`primitive_admission_pending` 义务，义务保留在 wire 之外，同文件 `:4` 注释）；Validator 的 unsupported 路径（`validator.py:168-191`）只认演示 verdict，否则 UNKNOWN。正常调用路径（`validator.py:276-310`，`{'expr': 'call', 'primitive': ref}`）则走 `link_primitives()`（`PRIMITIVE.LINK`）+ `certify()`（`PRIMITIVE.LOWER`），并返回 `CATALOG[ref]["output"]` 作为类型——**该路径已存在，只是 chain 从未进入过它**，因为 Translator 根本不把 chain 调用写成 `call`。

**建议的数据流（采纳 ChatGPT 架构，已按代码核对）：**

```text
Python AST
    │
    ▼
Translator
    │
    ├── 普通可表达操作 ─────► Normal BIR
    │
    ├── 已安装 Primitive ───► Primitive Call
    │
    ├── 已发现但未安装 ─────► Pending Primitive
    │
    └── 无法表达的语义 ─────► Unsupported
                                  │
                                  ▼
                               UNKNOWN
```

正式 Primitive Call 再进入：

```text
Primitive Call
    │
    ▼
Resolver
    │
    ▼
Linker
    │
    ▼
Certification
    │
    ▼
Validator
    │
    ├── PASS
    ├── FAIL
    └── UNKNOWN
```

**各组件的责任（按现有代码映射）：**

| 组件 | 职责 | 现有代码落点 |
|---|---|---|
| Translator | 将源码转换成结构化 IR，识别正式 Primitive 调用 | `reverse_ast.py`（`elaborate_reverse`） |
| Resolver | 确定调用实际指向哪个定义（凭 pinned-descriptor 身份，不凭名字拼写） | `reverse_profile.py:349-356`（pinned-descriptor 身份检查） |
| Linker | 绑定契约、Provider、类型及调用环境 | `primitive.py:25` `link_primitives()` |
| Certification | 根据证据和策略检查具体调用 | `primitive_semantics.py:44` `certify()`（统一入口，三策略分派） |
| Validator | 综合结构、类型、效果、义务和认证结果 | `validator.py:628` `validate()` / `FunctionCheck`（`:106`） |
| Runtime Adapter | 执行操作，并在必要时履行运行时检查义务 | `primitive_semantics.py:145` `invoke_native()`（现有三种子绑定）；有状态的运行时适配另行设计 |

**四点硬规定：**

1. **不得按名字分派。** 名称相同但实际指向另一个定义时，不应获得正式契约绑定。Resolver 必须凭 pinned-descriptor 身份（`reverse_profile.py:349-356` 的检查）确定调用目标；Translator 与 Resolver 可以查询同一个正式安装注册表，但是 Translator 不应自行决定认证通过与否。
2. **unsupported 路径不直接改成“`certify()` 通过即 PASS”。** unsupported 节点缺少正常调用节点所具有的结构、参数、类型以及语义信息，直接放行会建立绕过正常校验流程的特殊通道。正确的方式是让已安装的 Primitive 根本不进入 unsupported 路径。
3. **本轮不实现 unsupported 重构补救（§7 第 6 项已定）。** 历史 unsupported 节点保持 UNKNOWN；需要正式调用时重新转译源码，由 Translator 生成完整 Primitive Call 并走正常校验。不得在 unsupported 内重新构造调用或直接消费其他策略的 PASS，以免建立旁路。
4. **演示路径与正式路径并存，不互相冒充。** 演示 verdict（`stateful_dossiers` + `bind_calls` + `certify_stateful`）继续作为实验路径存在，保留在 `semantic_kernel` 实验路径内；正式路径走安装记录 + `certify()` 三策略分派。两者共用 `PRIMITIVE.LOWER` 的报告位置时，必须在 proof 中区分 `execution_route`（演示为 `stateful-evidence-demonstration`，正式为正式安装的执行路由），不得混淆。

**输入情况的处理（已定，2026-12-05 用户审查）：**

| 输入情况 | 处理方式 |
|---|---|
| 已正式安装且能够表达的调用 | 正常 Primitive Call |
| 尚未准入或安装的候选 | Pending / UNKNOWN |
| 无法表达的调用 | Unsupported / UNKNOWN |
| 历史遗留 unsupported 节点 | 保持 UNKNOWN，必要时重新转译源码 |

**回归测试（硬规定）：** 增加回归测试，确保 unsupported 路径不会因为其他认证策略的加入而意外获得 PASS。

### 2.5 PASS 的语义：区分证据等级、认证范围、依赖假设、未解决义务、最终 verdict

**现状（已核实）：** `certify_stateful()` 的 proof 已含 `levels`、`missing`、`ir_equivalence`、`admitted` 等字段（`stateful_certification.py:267-272`），但顶层 verdict 只有一个 `PASS` / `UNKNOWN`。`certify()` / `certify_native()` 的 proof 含 `reason`、`effects`、`contract_checks` 等，同样只有一个顶层 verdict。调用方无法从一个 `PASS` 区分“形式化证明成立”、“有限证据检查通过”、“满足当前工程准入策略”——这三者并不等价。

**本提案的规定：** 正式认证结果必须至少能够区分以下五项，不得只保留一个 `PASS`：

| 字段 | 含义 |
|---|---|
| 证据等级（evidence level） | 本次认证依据的证据等级（E1 / E2 / E3 完成情况） |
| 认证范围（certification scope） | 认证成立的输入域、环境、版本（与准入记录的范围一致） |
| 依赖假设（assumptions） | 本次认证依赖但未证明的假设（例如：输入不被其他引用修改） |
| 未解决义务（unresolved obligations） | 认证后仍须由调用方或运行时履行的义务（须记录对象、阶段、承担者与检查点；不凭空要求迭代器必须耗尽） |
| 最终 verdict | 综合以上四项后的 `PASS` / `FAIL` / `UNKNOWN` |

**最终 verdict 规则：** assumptions 必须有受信环境或可执行约束作为依据，不能只是文字承诺。可靠移交给后续检查机制的延迟义务可以保留，但只表示当前认证范围通过，不表示后续操作已通过。无法移交的义务、本次范围内 MISSING 或能力未知均阻塞正式 PASS，不能仅记入 proof 便视为处理完成。PRIMITIVE.LOWER PASS 不自动改变效果边界、函数聚合或独立证据结论。五项结构化信息可放在现有 `(verdict, proof)` 的 proof 中，是否改变返回接口另行设计。

**proof 的结构（已定，2026-12-05 用户审查）：** 保留 `(verdict, proof)` 接口，没有必要为了扩充认证信息而破坏现有接口。但接口兼容不代表 proof 可以继续是任意形状的数据。按照以上五项信息，proof 的逻辑结构如下（结构示意，不是对现有字段名称的正式修改提案）：

```python
proof = {
    "verdict": "PASS",

    "evidence_level": ...,

    "scope": ...,

    "assumptions": ...,

    "unresolved_obligations": ...
}
```

五项不变量：

| 不变量 | 要求 |
|---|---|
| Verdict 一致性 | proof 内的 verdict 与外层 verdict 不得冲突 |
| 范围一致性 | 认证范围不得超出证据与准入范围 |
| 证据真实性 | 不得将 E1 或 E2 的结果描述为 E3 等价证明 |
| 假设可检查性 | 必须成立的假设应当能够被验证 |
| 义务完整性 | 阻塞性义务不得通过 PASS 被掩盖 |

**义务的区分：** PASS 不一定意味着所有未来义务都已经完成。例如创建迭代器时，可能产生一个需要在后续迭代过程中持续检查的义务。这种义务只要能够被正式表示、传播和强制检查，就不一定阻塞当前节点的局部 PASS；但如果义务只是被记下来，而后续没有任何组件负责处理它，那么当前认证就不应该通过。因此需要区分：当前调用必须履行但尚未履行的义务；合法产生、能够传递给后续节点的义务。否则 Validator 可能在两个极端之间摇摆：要么永远拒绝有状态操作，要么忽略所有延迟义务。

**准入范围与证据能力的对应关系（见 §3）：** 准入记录必须明确范围；Linker 和 Validator 必须有能力检查这个范围。不能因为某 Primitive 在某个精确输入域中获得 PASS，就推导出它对任何合法 Python Iterable 都能获得 PASS。

### 2.6 协议语义的最小验收边界（待审批的规格要求）

本节定义必须验证的信息与行为，不规定新 wire 字段，也不宣称现有实现支持。正式有状态路径至少须能关联：调用凭据与安装/准入版本、返回对象身份及其别名、当前已知状态或状态集合、阶段化效果、后续义务及承担者、异常与未知状态的传播。状态不塞进类型字段；引用 P2 Heap 也不代表已完成集成。

同一对象的后续操作须延续已有状态；不能为每次调用重置状态。遇到未知别名、修改、重入、并发、释放或异常后状态时，只能使用已证实的处理规则，否则保持 UNKNOWN。不能把 error-unknown 当成已证明不可恢复的吸收态，也不能从有限轨迹推导一般等价。

实现提案须给出可跑的构造、推进、交错共享、耗尽与异常后行为对照，以及返回/别名传播和域外拒绝对照；预期允许包含 UNKNOWN，不能为让 chain 正例通过而删除未知分支。缺少必要表达、传播或检查能力时，M3/M5/M7 相关正例仍未达成；记录与分派测试通过不能冒充协议语义验收通过。该依赖必须列入实施计划，不允许默认留到 M7 之后。

### 2.7 协议能力审查（Capability Audit）

**三层区分（已定，2026-12-05 用户审查）：** 卷宗层、Wire 层与调用层是三个层次，三者不能互相替代：

| 层次 | 检查对象 | 回答的问题 |
|---|---|---|
| 卷宗层 | 证据、状态转移、契约描述 | Primitive 的语义是否获得足够证据支持？ |
| Wire 层 | BIR/BCS 中的正式语义表示 | 系统能否正确表达这些语义？ |
| 调用层 | 具体 IR 节点及其上下文 | 此次调用是否满足契约和使用条件？ |

**为什么卷宗层不能独自支持 PASS：** 假设已经证明某个 Primitive 返回一个惰性迭代器、该迭代器具有共享状态、调用 `next()` 会改变状态、某些异常只会在迭代时发生。即使上述结论全部正确，如果 BIR/BCS 无法表达对象身份与状态变化，Validator 仍然无法正确检查下面的程序：

```python
a = chain.from_iterable(data)
b = a

x = next(a)
y = next(b)
```

`a` 和 `b` 指向同一个迭代器。如果 IR 将它们视为两个独立状态，那么局部类型检查和 Primitive 认证都可能成功，但整个程序的语义已经错误。这说明：**Primitive 本身的语义正确性，不等于 Primitive 在 IR 中的组合正确性。** 我们必须同时保证这两件事。

**协议能力审查步骤（已定，2026-12-05 用户审查）：** 在正式效果策略实现之前，增加一个明确的协议能力审查步骤：

```text
Primitive 契约
      ↓
提取必要语义能力
      ↓
检查现有 BIR/BCS
      ↓
 ┌────┴───────────────┐
完全支持     可证明的受限支持     无法支持
    ↓               ↓              ↓
正常实现        限制准入        协议变更提案
```

三种可能的处理方式：

| 情况 | 处理方式 |
|---|---|
| 现有 BIR/BCS 已经具备所需语义 | 补齐工程实现即可 |
| 现有协议只能表达受限情况下的正确语义 | 证明受限范围，并限制准入 |
| 现有协议确实无法表达必要语义 | 提出协议修改方案 |

**不要提前假定一定需要修改 Wire。** 例如，如果能够可靠地证明某个受限调用环境不存在外部可观察的别名、共享状态冲突或异常时序差异，那么可能不需要立即扩充整个状态模型。但是，**范围隔离必须能够被系统检查，而不能只写在卷宗的自然语言描述中。** 这样既避免为了支持 `chain` 而草率修改协议，也避免因为协议暂时不足而阻塞所有其他工程工作。

------------------------------------------------------------------------

## 3. 证据等级与准入范围的对应关系

**总规则（沿用 P4.1 §3）：** 等级是证据的强度刻度，不是准入的自动阶梯。E1 / E2 永远不是 IR 等价；任何把 E1 / E2 表述为 IR 等价的文件一律退回。`ir_equivalence` 字段只有在 E3 实际跑过后才能改写，在此之前保持 `NOT_RUN`。等级本身不批准任何事；准入决定永远是用户逐卷单独作出的。

**不要简单地将证据等级映射为准入权限，而是建立证据能力与准入范围之间的对应关系：**

| 证据 | 能够支持的结论 | 不能直接支持的结论 |
|---|---|---|
| E1：有限轨迹 | 已观察的轨迹满足契约 | 所有可能的轨迹均满足契约 |
| E2：状态转移覆盖 | 特定状态与转移获得了验证（在声明的适用域内） | 状态模型一定完整 |
| E3：IR 等价证明 | 在证明假设下满足等价关系 | 超出证明假设的环境仍然等价 |

**准入范围的写法（本提案的规定）：** 准入记录必须写明以下四项，缺一不可——
1. **输入域**：精确的输入类型与约束（例如 chain：`list[list[int]]` 的有限嵌套；生成器作内层不在域内）；
2. **环境**：CPython 版本、optimize 设置、Profile 版本；
3. **证据等级要求**：本次准入依据的最低证据等级（例如：E1 complete + E2 partial 可作为受限准入评审材料，但必要转移须有证据、缺口须能证明划出且协议能力门禁满足，partial 本身不授予 PASS；一般等价主张必须 E3，沿用 P4.1 §7 已决问题 1）；
4. **有效期 / 失效条件**：什么变化会使准入失效（源码、环境、Profile、输入域、批准变化；见 P4.1 §5 C0 的证据失效分析）。

**Linker 与 Validator 必须有能力检查范围：** 每次调用时，Linker 检查输入类型是否在准入域内（域外即 UNKNOWN 或 FAIL，不得默认通过）；Validator 检查环境是否与准入记录一致（环境不符即 UNKNOWN）。范围检查是绑定的一部分，不是认证完成后的附带说明。

------------------------------------------------------------------------

## 4. 复用映射

P4.2 复用已有模型并提出缺失的生命周期与协议能力要求，不宣称现有代码已实现这些机制。下表是它每一项的来源、落点与状态；凡是表中"待建"或"待决"的，都不是 P4.2 能替它决定的。所有行号均为 main `a3878a8` 上亲手核对。

| P4.2 需要什么 | 来自哪里 | 落在哪里（代码 / 文档位置） | 状态 |
|---|---|---|---|
| 统一认证入口与分派 | 现有 `certify()` | `behavior_proto/primitive_semantics.py:44`（分派：`NATIVE_TARGETS` `:31` → `certify_native()` `:123`；否则 `SOURCES` `:21` + pins） | 已有入口；M2 增加第三策略分支 |
| Native 认证与门禁（不动） | 现有 | 同文件 `:123-136`（effects / obligations 非空、contracts 不符即 UNKNOWN） | 冻结，不改 |
| 链接层与效果门禁（非有状态路线不动） | 现有 | `behavior_proto/primitive.py:25` `link_primitives()`，效果门禁 `:44` | 非有状态路线保留原门禁语义；Stateful 须通过 §2.3 全部检查，不凭安装状态绕过效果检查；分派布局待实现提案 |
| 正式数据文件形状（catalog / provider / pins） | 现有 | `behavior_proto/data/primitives.json`（12 条；字段 id / revision / inputs / output / tags / errors / effects / contracts / obligations / expandable / provenance）、`providers.json`（10 条；字段 id / revision / semantic_revision / implementation / python / dependencies / entry / evidence）、`semantic-lowering-pins.json`（每条 semantic_digest / provider_digest / independent_fixture_digest / backend；canonical 另需 expansion_source_digest，`primitive_semantics.py:57`） | 沿用；安装记录引用这些文件，不重复定义 |
| Pinned-descriptor 身份检查（Resolver） | 现有 | `behavior_proto/reverse_profile.py:36,351,356` | 已有；M4 复用，不凭名字拼写 |
| Pending 义务形态 | 现有 | `behavior_proto/reverse_ast.py:94-96`（`primitive_admission_pending`）；义务保留在 wire 之外（同文件 `:4` 注释） | 已有；未安装候选仍走此形态 |
| Validator 正常调用路径 | 现有 | `behavior_proto/validator.py:276-310`（`call` 分支：`link_primitives` → `PRIMITIVE.LINK` → `certify()` → `PRIMITIVE.LOWER`，返回 `CATALOG[ref]["output"]`） | 已有；M4/M5 让已安装调用进入此路径 |
| Validator unsupported 路径（不直接放行） | 现有 | 同文件 `:168-191`（演示 verdict 分支 + 丢弃 `certify()` 结论后报 UNKNOWN） | 已有；M5 不改成“`certify()` 通过即 PASS”，见 §2.4 |
| 演示 verdict 与返回类型 | P4.1 / W3 | `behavior_proto/stateful_certification.py:254` `certify_stateful()`（proof `:267-272`）；`validator.py:46` `certified_iterator_type()`；`:186, :286` proof 效果并入 | 已有；保留为实验路径，不冒充正式 |
| 调用凭据恢复 | W3 | `behavior_proto/stateful_certification.py:196` `bind_calls()`（受信上下文透传）；`validator.py:628` `validate()` 的 `stateful_dossiers` 参数 | 已有；正式路径是否复用待实现提案决定 |
| 效果跟踪与边界检查 | 现有 | `validator.py:119`（`self.effects` 字符串集合）、`:609-621`（`EFFECT.POLICY` / `EFFECT.DECLARED` / `EFFECT.BOUNDARY` 二元判定）、`:186, :286`（proof 效果并入） | 已有；M3 在此之上加效果策略检查器，不改现有二元判定 |
| 别名 / 身份关系 | P3.1 | `behavior_proto/resolve.py:8-11`（`Value`：仅 `type` + `locations`）；`alias()`（MUST_ALIAS_WITHIN_SINGLE_EXECUTION / MAY_ALIAS / NO_ALIAS / UNKNOWN）；`validator.py:265-268`（`identity_relation`）、`:424, :605, :625`（aliases 记录） | 已有；见 §8——关系能表达，对象状态不能 |
| Heap / 对象状态模型 | P2.0 草稿 | `behavior_proto/binding_state.py:136-307`（`ObjectRecord` / `ObjectRef` / `Cell` / `Heap` / `Definition` / `Activation`） | **草稿已写，待单独审批；Validator 只 import `bind` / `literal_kind`，Heap 未接入验证路径** |
| BCS 函数记录字段 | 现有 | `behavior_proto/elaborate.py:189-191`（name / kind / params / symbols / returns / contracts / writes / effects / properties） | 已有；无 `state` 字段、无义务字段（见 §8） |
| 契约 deferred 标记 | 现有 | `validator.py:529-530`（`deferred` 契约报 UNCHECKED，不检查） | 已有；只标记，不跟踪（见 §8） |
| 证据卷宗与七项有状态字段 | P4.1 | `reports/data_factory/p4-primitive-admission/01-chain.json`（catalog / provider / pins / `evidence_manifest` / `state_certification`）；转换表行结构 `stateful_certification.py:117-122`（每行 `{from, event, to, effects, exception, evidence, missing}`） | 已有；演示卷宗保留为历史 |
| 完整性检查 | P4.1 | `behavior_proto/stateful_certification.py:52` `check_completeness()`（`:54-55` 的 `admitted is not False` 即抛错） | M1 重构为真正完整性检查，候选阶段约束另设检查器 |
| 候选记录 | P4 | `reports/data_factory/semantic-kernel-v03/primitive-candidates.json`（6 条；chain 条目 `admitted=false`、`formal_library_modified=false`、`status=BLOCKED_BY_APPROVAL`） | 沿用；准入记录与安装记录与之关联，不原地改写 |
| 测试守卫（升级为生命周期不变量） | 现有 | `tests/test_p4_primitive_admission.py:215` `test_no_candidate_is_registered_or_admitted`（断言全部候选 `admitted` False、`formal_library_modified` False、目标不在 CATALOG / PROVIDERS 中） | M6 升级，不删除 |
| 发布校验 | 现有 | `reports/data_factory/semantic-kernel-v03/verify_release.py:50`（断言全部候选 `admitted` 为 false）；`p4-primitive-admission/p41-render-check.py:62-64`（受保护字段：admitted / status / formal_library_modified / catalog / provider / pins / non_installable_reasons） | M6 迁移，不悄悄改弱 |
| **不复用 / 不新增** | — | — | 不新增第四种核心 IR；不新增 BIR 算子；不把 pins 摘要当作准入；不把有限轨迹当作等价证明；不放宽 Native 门禁与链接层效果门禁 |

------------------------------------------------------------------------

## 5. 安装程序

1. **协议能力与卷宗准备。** 先核对本次范围所需效果、状态和义务能否被表达、传播及检查；能力不足即阻塞正式安装。按 P4.1 §2 填写证据卷宗；证据文件全部可独立重跑（常规 + `-O`），摘要钉版收入 `evidence_manifest`。演示卷宗的 `admitted=false` 保留为历史，不原地翻转。
2. **独立核对。** 独立核对者重跑全部证据；逐项核对卷宗字段与 P4.1 §2 模式；核对复用映射的每一项引用真实存在；核对"无硬编码"（无试点函数名；身份只认 pinned descriptor，不认名字拼写）；核对 E1 / E2 未被表述为 E3；核对 C0 五要素齐全（P4.1 §5）。
3. **适用域与证据能力审查。** 声明的输入域、环境、版本钉版是否明确；证据等级是否满足本次准入的要求（§3）；MISSING 清单是否完整诚实；效果策略检查器是否对已声明的效果返回已验证（§2.3）。
4. **用户准入决定。** 用户逐卷单独决定是否准入、在什么范围内准入。准入决定写入准入记录（新记录，不改卷宗）。批准一个候选不自动批准其他候选、recipe、任务或 50 任务生产。**准入决定本身不安装任何东西。**
5. **安装事务。** 受控安装事务按安装记录写入：正式 catalog / provider / pins 条目、安装记录（策略、依赖绑定、效果策略引用、输入域引用、状态 `active`）、运行时注册（`IMPLEMENTATIONS` 身份）。在隔离暂存视图计算并核对最终摘要，以已批准的证据与准入根为准，不通过重算覆盖不一致；第 6、7 步验收通过且用户准入仍有效后才原子发布正式 active 状态，失败回滚到事务前状态。**安装事务不修改证据卷宗。**
6. **绑定验证。** 在尚未正式发布的隔离安装视图中，在正常调用路径上重跑 chain 的端到端验证：Translator 把调用写成 Primitive Call（不进 unsupported）、Resolver 凭身份确定目标、Linker 绑定、Certification 按 Stateful 策略判定、Validator 综合。PRIMITIVE.LOWER 须经**正式**路线得到 PASS（proof 中 `execution_route` 为正式安装的执行路由，不得与演示的 `stateful-evidence-demonstration` 混淆）。
7. **回归与发布。** 全量双模回归、D1/D2、冻结审计、生命周期不变量测试（§6 M6）全部通过，且协议能力门禁满足、真实准入仍有效，安装才算完成。任一不通过回滚到事务前状态，不改写不可变证据或准入决定。机制测试使用明确标识的隔离测试准入/安装记录，不代替真实用户决定。

------------------------------------------------------------------------

## 6. 机制本身的验收标准

下表列出各阶段的可跑验收目标；验收按本节后文区分工程机制与具体 Primitive 正式使用。工程必做项未完成或回归失败，工程验收不通过；协议能力或独立准入尚不满足时，M7 正例明确标记 BLOCKED，不据此否定已经通过的工程项，也不得宣称整条正式使用链已完成。chain 的准入仍由用户按 §5 第 4 步另行决定。

| 阶段 | 修改内容 | 验收目标 |
|---|---|---|
| M1 | 分离证据、准入与安装记录；重构 `check_completeness` | 三种记录类型存在且 schema / 路径不同；演示卷宗与 M1 前逐字节相同（`admitted=false` 保留）；重构后的完整性检查对历史卷宗仍通过，且对一份 `admitted=true` 的副本也不因 `admitted` 字段本身抛错（候选阶段检查器负责拒绝其进入准入程序）；候选阶段检查器拒绝阶段不符的记录进入准入程序；独立安装授权检查器拒绝无有效用户准入记录的安装；历史 admitted=false 不阻止引用有效新准入记录，单独翻转副本也不授予安装权 |
| M2 | 统一 `certify()` 分派 + 三策略 | `certify()` 按安装记录的 `certification_strategy` 分派；现有 Semantic Expansion 与 Native 路线在全量回归中结果不变（无回归）；无安装记录或安装记录不完整时，Stateful 策略返回 UNKNOWN（不是 PASS）；`NATIVE_TARGETS` 与 `SOURCES` 不变 |
| M3 | 效果策略检查器 | 按 §2.3 审查映射核对效果、可达转移与准入范围，五项条件各有可跑依据；相关 MISSING、无法证明划出的缺口、范围/许可/阶段未知或义务传播能力不足均 UNKNOWN，确定违反约束为 FAIL；`link_primitives()`（`primitive.py:44`）与 `certify_native()`（`primitive_semantics.py:134-136`）对非有状态路线的结果不变（既有测试不改即通过）；chain 当前相关 MISSING 须得到诚实的阻塞结果；只有另行审查的证据/受限范围满足全部门禁后才可作正例，不预设 chain 必须通过 |
| M4 | Translator、Resolver、Linker | 已安装 Primitive 的调用进入正常 `call` 路径（bundle 中为 `{'expr': 'call', 'primitive': ref}`，不是 `unsupported`）；Resolver 凭 pinned-descriptor 身份确定目标，同名冒充者不得获得契约（对照测试通过）；Linker 绑定安装记录的契约 / Provider / 类型 / 环境；未安装候选仍走 `pending_primitive` → `unsupported` → UNKNOWN |
| M5 | Validator | 按 §2.6 验证对象状态与别名/返回义务的传播、阶段化检查、未知与异常后的失败关闭；能力不足不授予正式 PASS；调用路径报告正式认证的 verdict（proof 的 `execution_route` 为正式安装的执行路由，不是演示的 `stateful-evidence-demonstration`）；unsupported 路径对未安装候选仍 UNKNOWN；本轮不实现 unsupported 重构补救，回归测试确认其他认证策略返回 PASS 也不能使该路径意外放行；`EFFECT.BOUNDARY` 行为不变（既有测试不改即通过） |
| M6 | 迁移原型阶段的测试与发布检查 | `test_no_candidate_is_registered_or_admitted` 升级为生命周期不变量测试（未准入不能安装、摘要不匹配不能认证、未知效果不能绑定、超范围调用不能通过、撤销后不能继续用、无状态 Primitive 不回归）；`verify_release.py` 与 `p41-render-check.py` 按新生命周期更新（检查新记录，不删除、不悄悄改弱）；全量双模绿；测试文件的 diff 经复核确认无断言被悄悄删除 |
| M7 | 使用 chain 进行端到端验收（协议能力前置满足后） | 先以隔离测试记录核对正式路由、义务传播、域外/证据不足/撤销/缓存过期的拒绝行为；能力或证据不足即 UNKNOWN，不能计作正例通过。真实 chain 安装须另有有效用户准入决定，满足全部门禁后才要求 `PRIMITIVE.LOWER` 经**正式**路线得到 PASS；演示 verdict 路径在保留的历史卷宗上仍能跑通；**coverage 仍为 0/7**（三项聚合须 W5，见 G4 准备报告的诚实声明），不得声称 flatten 已闭环 |

**验收拆分：工程机制与具体 Primitive 正式准入分别验收（已定，2026-12-05 用户审查）：** P4.2 不批准 Wire 修改，但是 M7 的正式正例可能依赖 Wire 修改。如果不加以区分，就可能出现 P4.2 的所有可实施工程任务已经完成、但整个工单始终无法通过验收的情况。因此验收分为两个独立维度：

| 验收项 | P4.2 要求 |
|---|---|
| 证据、准入、安装记录分离 | 必须完成 |
| 证据完整性检查重构 | 必须完成 |
| 正式认证策略分派 | 必须完成 |
| 效果卷宗一致性检查 | 必须完成 |
| 失败关闭机制 | 必须完成 |
| Translator 正式分派机制 | 必须完成 |
| 撤销门禁 | 必须完成 |
| 原有 Primitive 回归测试 | 必须通过 |
| BIR/BCS 协议能力审查 | 必须完成 |
| chain 正式安装与认证 | 取决于协议能力和独立准入决定 |
| M7 正例 | 前置条件不满足时明确标记 BLOCKED |

允许通过隔离测试验证安装和认证机制的工程正确性，但不得将测试中的模拟准入记录、测试 Primitive 或 Mock 证据当成 `chain` 的正式安装结果。只有工程必做项均有验收证据且通过、协议能力确有缺口而导致 M7 阻塞时，才可报告为以下示例；工程项未完成时须逐项写明，不能照抄“完成”：

```text
P4.2 工程机制：完成
正式协议能力：存在缺口
chain 正式准入：未完成
M7 正例：BLOCKED
```

而不是宣布所有任务完成，也不是为了完成任务而降低正式认证标准。

**分阶段晋升衔接（沿用 P4.1 §6 第 6 条）：** 机制验收本身是受限晋升的候选，不是正式晋升；Iterator 相关能力的正式晋升仍以 flatten 完整覆盖为必要条件；无关能力的受限晋升不受此阻塞。日落条件以实际能力、证据、兼容性与迁移完成情况决定，不设任意固定日期。

------------------------------------------------------------------------

## 7. 七项决策（已定，2026-12-05 用户审查）

七项决策全部接受，3/4/5/7 按审查意见进一步明确（已折入 §2.1、§2.3、§2.5、§2.7、§6，见 §9）。

1. **记录的存放位置与格式。已定，同意。** 证据卷宗放 `p4-primitive-admission/evidence/`，准入记录放 `p4-primitive-admission/admissions/decisions/`，撤销记录放 `p4-primitive-admission/admissions/revocations/`，安装记录放 `behavior_proto/data/installations.json`（见 §2.1）。目录名称只是示意，不必强制采用。
2. **`check_completeness` 随 M1 重构。已定，同意。** 它是记录分离的前提；重构后满足 `Complete(D) ⇏ Admitted(D)`（见 §2.1）。
3. **效果策略的初始范围：卷宗层不能独自支持正式 PASS。已定，同意，需明确两层责任。** 卷宗层、Wire 层、调用层三者不能互相替代（见 §2.7）；正式效果策略实现之前先做协议能力审查（§2.7），三种结果分别处理（正常实现 / 限制准入 / 协议变更提案）；范围隔离必须能够被系统检查，不能只写在卷宗的自然语言描述中。返回迭代器的义务不能可靠传播时，chain 正式安装与 M7 正例仍阻塞。
4. **若 BIR/BCS 表达能力不足，是否补协议语义。已定，强烈同意。** 必要协议语义先提案、先审批、先验证，再进入正式使用与 M7 正例；形式待定，本文件不批准 wire 修改；不要提前假定一定需要修改 Wire（见 §2.7）。M1/M2 的记录与分派测试可先推进；能力未补齐时 M3/M5/M7 正例保持阻塞，不能通过任意缩小调用点范围掩盖已产生的延迟义务。
5. **PASS 语义的字段形状：保持 `(verdict, proof)` 接口，但约束 proof 的结构。已定，同意。** proof 按 §2.5 的五字段逻辑结构，五项不变量，区分两类义务（当前调用必须履行但尚未履行的义务；合法产生、能够传递给后续节点的义务）。调用方必须消费范围、假设和义务，不可只读顶层 PASS；如另改签名须说明兼容性，不强制破坏接口。
6. **unsupported 路径的重构补救不实现。已定，同意。** 已安装的走 M4 正常路径，未安装的保持 UNKNOWN 即正确的失败关闭行为；另增回归测试，确保 unsupported 路径不会因为其他认证策略的加入而意外获得 PASS（见 §2.4）。
7. **撤销机制：支持追加式撤销，暂缓完整工作流，但必须实际执行撤销门禁。已定，同意。** 记录支持撤销，M1/M4 实现状态检查；追加撤销记录后原准入记录失效，`Usable(p)` 四条件共同决定有效安装状态，撤销后旧缓存不得继续支持新的正式认证（见 §2.1 撤销门禁）。后补自动工作流也不得原地改写准入记录：须追加撤销记录并受控停用安装，测试覆盖新绑定与缓存复用均拒绝；在途与逃逸对象策略仍待设计。

------------------------------------------------------------------------

## 8. 已核实 vs 待核实

### 8.1 BIR/BCS 的表达能力（第一步核实结论，main `a3878a8`）

逐项结论如下。凡是“不能”的，都是亲手读代码确认的，不是推测。

**（一）延迟效果：不能。**
- BCS 函数记录的 `effects` 是扁平字符串列表（`elaborate.py:189-191`）；Validator 的 `self.effects` 是字符串 token 集合（`validator.py:119`：`'raises:X'`、`'possible_call'`、`'possible_exception'`、`'unknown_shared_effect'`、`'write:<loc>'`、`'may_write:<loc>'`）。没有任何时序或阶段字段。
- 卷宗的转换表能按转移记 effects（`stateful_certification.py:117-122`：每行 `{from, event, to, effects, exception, evidence, missing}`，effects 为字符串列表），但 Validator 不读转换表，只用 catalog.effects（proof `:272`）。
- 结论：**“构造时取外层、推进时取内层”这种时序在 wire 里表达不了。** 效果策略检查器（§2.3）只能在卷宗层按转换表核对，不能在 wire 层按阶段核对。

**（二）对象身份：关系能，状态不能。**
- `Value` 只有 `type` 与 `locations` 两个字段（`resolve.py:8-11`）；`locations` 是 `alloc:<site>`、`param:<...>` 之类的 token。
- 别名 / 身份关系是通的：`alias()` 返回 MUST_ALIAS_WITHIN_SINGLE_EXECUTION / MAY_ALIAS / NO_ALIAS / UNKNOWN（`resolve.py`）；Validator 在 `IDENTITY_OPS` 处用 `identity_relation`（`validator.py:265-268`），并记录 aliases（`:424, :605, :625`）。它能回答“两个表达式是否同一对象”。
- 但 **Value 上没有“对象处于什么状态”的字段**；返回的迭代器在后续 `next()` 时的状态机位置无处可挂。P2.0 的 Heap（`binding_state.py:136-307`：`ObjectRecord` / `ObjectRef` / `Cell` / `Heap` / `Definition` / `Activation`）存在，但 Validator 只 import `bind` 与 `literal_kind`，Heap 未接入验证路径。

**（三）共享状态：仅二元 token。**
- `'unknown_shared_effect'` 在 effects 集合中即 `EFFECT.BOUNDARY` UNKNOWN，否则 PASS（`validator.py:618-621`）。不能表达共享的是哪个状态、谁共享、生命周期。
- P2.0 Heap 本可建模共享状态，但未接入（见上）。

**（四）跨调用义务：不能。**
- `reverse_ast.py` 把 obligations 保留在 wire 之外（同文件 `:4` 注释）；BCS contracts 的 `deferred` 只标记 UNCHECKED（`validator.py:529-530`，“外部验证已推迟”），不跟踪；没有任何跨调用 / 跨函数的义务账本。
- verdict proof 的 effects 只并入本函数的 effects set（`validator.py:186, :286`），不产生跨调用的义务记录。

**总结论：缺的不只是接线，是协议语义。** 接线缺：正式认证分派（§1.1（一））、Validator 正式分支（§1.1（五））、Translator 分派（§1.1（四））、安装记录与 `check_completeness`（§1.1（六））。协议语义缺：效果时序、对象状态、跨调用义务的表达。P4.2 接线与卷宗核对受协议能力门禁约束；相关能力补齐前正式认证/安装保持阻塞（§7 第 3、4 项已定），表示方式待单独审批，不默认修改冻结 wire。P4.1 §2.3 已定“状态不在类型里”，所以状态表达不能往 type 里塞。

### 8.2 已核实的其他事实

- §1.1 的六个阻塞点全部亲手核对（代码行号见 §4 与附录）；G4 准备的隔离诊断输出（`certify` UNKNOWN、`certify_native` UNKNOWN、`link_primitives` UNKNOWN、mock `certify` 为 PASS 仍 UNKNOWN）已独立重跑复现其中关键两项（`certify()` UNKNOWN 与 mock 仍 UNKNOWN）。
- 正常调用路径（`validator.py:276-310`）已存在且走 `link_primitives` + `certify()`——ChatGPT 建议的“已安装进正常调用路径”有现成落点，不是新建。
- 测试守卫与发布校验的现状（`test_p4_primitive_admission.py:215`、`verify_release.py:50`、`p41-render-check.py:62-64`）已核对；正式数据文件形状（`primitives.json` 12 条、`providers.json` 10 条、pins 四字段）已核对。
- W3 演示路径的状态（verdict 接线、返回类型、`bind_calls` 上下文、九项口径）与 W3 报告一致。

### 8.3 待核实（ChatGPT 断言而本提案未验过的，或设计选择）

- **M1–M7 的工作量：** 顺序合理（ChatGPT 建议），但每阶段的工作量没估过；M3 的五项条件是设计提议，不是代码现状。
- **效果策略五项条件是否完备：** `Declared / Supported / Verified / Permitted / Bounded` 是否足以覆盖有状态效果，是设计选择，没经过第二个候选（例如 `islice`、生成器、文件对象）的检验。
- **其他有状态候选是否适用同一机制：** 没验过；chain 是唯一实验候选。P4.1 §6 第 3 条要求同一模式无需改路线即可表达第二个候选（以 `islice` 为对照）——P4.2 沿用该要求，但 `islice` 的正式安装不在本提案的验收内。
- **安装记录的存放位置已定（§2.1，2026-12-05 用户审查）：** 证据、准入决定、撤销记录放 `p4-primitive-admission/` 下，安装记录放 `behavior_proto/data/installations.json`；最终字段形状待实现提案。
- **wire 层协议语义的具体形式：** 待协议能力审查（§2.7）后决定；三种可能（现有协议已够 / 受限支持 / 须协议变更）分别处理，不提前假定必须修改 Wire。
- **与 ChatGPT 原文的表述差异（已按代码修正，不是分歧）：** ChatGPT 说“建立统一认证分派机制”——已核实 `certify()` 入口已存在，M2 是扩展分派不是新建（§2.2 第 2 点）。ChatGPT 说“BIR/BCS 暂时保留，检查其状态与效果表达能力”——已检查，结论是表达能力不足（本节 §8.1）；这不是与 ChatGPT 不一致，而是它留待检查的问题，本提案已检查并给出答案。
- **架构建议不是已验证的实现方案。** 四概念、三记录与三策略可作为设计方向；效果五项条件、协议表示与 M1–M7 的依赖仍须验证。已核实的能力不足意味着必要协议语义是正式使用的前置，不能承诺后补且不阻塞安装。

------------------------------------------------------------------------

## 9. 用户审查意见（2026-12-05）：四条新增约束

用户审查了 §7 七项决策，全部接受，3/4/5/7 按审查意见进一步明确（已折入 §2.1、§2.3、§2.5、§2.7、§6、§7）。审查依据为七项决策与之前的问题报告，未检查修改后的完整 P4.2 文档与实际源码，因此不对具体字段与实现兼容性作最终确认。

**四条新增约束：**

1. **协议能力审查先于正式有状态效果认证。**（§2.7）
2. **proof 中的关键语义信息必须结构化、可检查。**（§2.5）
3. **撤销记录必须立即影响后续认证，不能只是历史记录。**（§2.1 撤销门禁）
4. **工程机制完成与具体 Primitive 正式准入分别验收。**（§6 验收拆分）

**总原则：** 数据工厂可以发现行为、生产证据、提出契约和准入候选，但不能为了提高数据生产效率，自行降低正式语义系统的正确性标准。这个边界建立好之后，未来新增 Primitive 就应该主要是增加契约、证据和准入记录，而不是不断修改 Validator 的核心代码。

------------------------------------------------------------------------

## 附录：来源对照

- ChatGPT 审阅：`docs/chatGPT-answer-on-g4.md`（438 行；四概念区分、统一入口 + 三策略、三记录分离、效果五档、Translator/Validator 分工、PASS 语义、M1–M7）。
- G4 准备报告：`reports/data_factory/G4_CHAIN_ADMISSION_PREP_20261205.md`（252 行；九项核对表、隔离诊断脚本与输出、消费者追踪表）。
- P4.1 提案：`reports/data_factory/semantic-kernel-v03/P41_STATEFUL_CERTIFICATION_PROPOSAL_20261203.md`（本提案的结构与详略所照的底本）。
- W3 报告：`reports/data_factory/W3_P1_ITERATOR_20261205.md`（演示 verdict 接线、返回类型、`bind_calls` 上下文、九项口径）。
- 代码（main `a3878a8`，行号亲手核对）：`behavior_proto/primitive_semantics.py:21,30,31,36,44,57,123,134-136,145`（`SOURCES`、`PINS`、`NATIVE_TARGETS`、`expansion`、`certify`、`certify_native` 门禁、`invoke_native`）；`behavior_proto/primitive.py:8-9,25,44`（`CATALOG` / `PROVIDERS`、`link_primitives` 效果门禁）；`behavior_proto/validator.py:46,74,106,119,168-191,265-268,276-310,424,529-530,605-621,628`（`certified_iterator_type`、`gate_status`、`FunctionCheck`、`effects` 集合、unsupported 路径、IDENTITY、call 路径、aliases、`deferred`、EFFECT 检查、`validate`）；`behavior_proto/resolve.py:8-11`（`Value`：仅 `type` + `locations`）；`behavior_proto/reverse_profile.py:36,351,356`（pinned-descriptor 身份检查与 `pending_primitive`）；`behavior_proto/reverse_ast.py:4,66-70,94-96`（义务在 wire 之外、`pending_primitive` 义务）；`behavior_proto/elaborate.py:189-191`（BCS 函数记录字段）；`behavior_proto/stateful_certification.py:34,52,54-55,117-122,196,254,267-272`（`load_dossier`、`check_completeness`、`bind_calls`、`certify_stateful`、proof、转换表行结构）；`behavior_proto/binding_state.py:136-307`（Heap 模型，未接入）；`behavior_proto/identity_membership.py`（P3.1 身份关系）。
- 测试与发布校验：`tests/test_p4_primitive_admission.py:215`（`test_no_candidate_is_registered_or_admitted`）；`reports/data_factory/semantic-kernel-v03/verify_release.py:50`；`reports/data_factory/p4-primitive-admission/p41-render-check.py:62-64`（受保护字段）。
- 正式数据：`behavior_proto/data/primitives.json`（12 条）、`providers.json`（10 条）、`semantic-lowering-pins.json`（semantic_digest / provider_digest / independent_fixture_digest / backend；canonical 另需 expansion_source_digest）。
- 证据：G4 准备报告的隔离诊断（`certify` UNKNOWN、`certify_native` UNKNOWN、`link_primitives` UNKNOWN、mock `certify` 为 PASS 仍 UNKNOWN；本提案独立重跑复现其中 `certify()` UNKNOWN 与 mock 仍 UNKNOWN 两项）。
