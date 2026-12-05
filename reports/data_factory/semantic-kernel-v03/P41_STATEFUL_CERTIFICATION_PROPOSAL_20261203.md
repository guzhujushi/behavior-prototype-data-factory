# P4.1 有状态 Primitive 契约认证路线（规格提案，待审）

> **状态：规格提案，待用户审批。** 方向已由用户 2026-12-03 原则上批准（新增 P4.1 有状态 Primitive 契约认证路线）；本文件只写规格，不批准任何 Primitive，不改变代码与默认行为，不启动实现。
>
> **G3（2026-12-04，用户通过）：** 认证规格、证据等级、适用域审查通过，接受 P4.1 为 chain 的认证路线。§6 准则 2 为部分达成——verdict 机制已在域内样例上演示，真实 flatten 的 `PRIMITIVE.LOWER` 待 G1（flatten 受信域批准）后补全。G3 通过不是准入；chain 仍为 `admitted=false`，G4 正式准入另行、之后决定。
>
> **不批准的内容：** 任何 Primitive 均未准入。`chain.from_iterable` 仍为 `BLOCKED_BY_APPROVAL`、`admitted=false`，只是首个认证实验候选，不是已准入项。
>
> **不变的东西：** BIR v0.2 / BCS v0.1 / Primitive v0.2 冻结版本与常量不变；不新增第四种核心 IR；不新增 BIR 算子；不新增 BCS 必填字段；`coverage()` 公式、聚合检查与 `EVIDENCE.INDEPENDENT` 标准不变；`semantic_kernel` 默认关闭；不启动正式批量生产。
>
> **与 P4 的关系：** P4 是逐卷准入的框架与候选材料（`SPEC_APPROVALS_V0.3.md` P4 节、八卷卷宗、候选记录）；P4.1 是 P4 框架内新增的一条认证路线，专用于有状态 / 惰性候选。P4 的逐卷审批、DECOMPOSE 规则、用户保留准入决定全部继续有效；P4.1 不代替其中任何一条。

## 0. 本提案回答什么

P4 分支的结论是：现有两条认证路线都装不下惰性共享状态，`chain.from_iterable` 卷的复用决定为 DECOMPOSE，`ir_equivalence` 为 NOT_RUN（`p4-primitive-admission/01-chain.md`；`P4_PRIMITIVE_ADMISSION_20261202.md`“首卷接线与未满足的验收项”一节）。本提案给出缺的那条路线：**有状态 Primitive 契约认证路线（P4.1）**——它规定一个候选要凭什么、经过什么程序，才能让验证器对其调用报告 `PRIMITIVE.LOWER` 的认证 verdict；以及什么证据算数、什么不算。

本提案不写实现。判定扩展、测试与 chain 卷宗的补齐，须另行提案与审批。

------------------------------------------------------------------------

## 1. 问题：为什么现有两条路线认证不了惰性共享状态

### 1.1 两条现有路线是什么、卡在哪里

**路线 A：canonical 语义展开**（`behavior_proto/primitive_semantics.py:44` `certify()`）。

- 机制：候选必须在 `SOURCES` 中有一段无调用的 canonical 展开——一段普通 BIR 函数（`expansion()`，同文件 `:36`），经同一 kernel 验证 `enter_behavior` 为 PASS，且实际效果落在 catalog 声明的效果内；另须 catalog / provider / pins 三处摘要一致。
- 卡点：`expansion()` 对不在 `SOURCES` 中的候选返回 `None`，`certify()` 随即返回 `UNKNOWN`（`'no reviewed semantic expansion'`）。无调用函数在结构上不能表达以下四件事：
  - **惰性回调**：调用发生在推进时而非构造时，展开函数没有"以后再调用"的位置；
  - **共享推进**：同一迭代器对象被 Primitive 内部与调用方先后推进，展开函数没有跨越调用边界的共享对象；
  - **耗尽**：`StopIteration` 是状态转移的结果，不是返回值，展开函数的 return 模型装不下它；
  - **异常时点**：构造时与第一次推进时的异常在展开函数里无法区分。
- 结论：canonical 路线不是"证据不够"，是表示能力上就没有给"状态"留位置。`chain.from_iterable` 不在 `SOURCES` 中，且即使写进去，无调用展开也无法表达它的契约。

**路线 B：native 身份绑定**（`behavior_proto/primitive_semantics.py:123` `certify_native()`）。

- 机制：凭身份绑定一个已准入的 CPython 契约，永不试调：`IMPLEMENTATIONS[ref] is NATIVE_TARGETS[ref]`、catalog / provider / pins 摘要一致、独立 fixture 摘要一致。
- 卡点有三重，且三重都与"有效果"直接冲突（同文件 `:134-136`）：
  - `semantic['effects']` 必须为空，否则返回 `UNKNOWN`（`'native contract outside reviewed binding boundary'`）；
  - `semantic['obligations']` 必须为空；
  - `contracts` 必须恰为 `{'requires': ['exact_input_domain'], 'ensures': []}`。
  - 另：`NATIVE_TARGETS`（同文件 `:31`）只有三个种子绑定（`str.strip`、`str.upper`、`int.to_text`）。
- `chain.from_iterable` 的 `effects` 为 `"Input protocols and callbacks may read/write/raise; no purity assumption"`，`contracts` 含 `reviewed_binding`，`obligations` 含 `"P1 Iterator; P2.0/P3.1 references"`（`primitive-candidates.json` chain 条目；`p4-primitive-admission/01-chain.json`）。三条门禁全不满足。
- 同一门禁也出现在链接层：`behavior_proto/primitive.py:44` `link_primitives()` 在 `semantic['effects']` 非空时返回 `UNKNOWN`（`"provider evidence/effects do not meet the prototype binding policy"`）。

**因此：任何有效果的 Primitive，在现有两条路线下都不可能得到 PASS。** 这不是证据量的问题，是路线没有为"有效果"留出位置。P4.1 就是为"有效果"留出位置的那条路线。

### 1.2 P4 分支已经证明的事（本提案的事实基础）

- chain 卷结论（`p4-primitive-admission/01-chain.md`）："建议扩展现有 native 身份绑定路线；当前 certify 返回 UNKNOWN。canonical 无调用小函数不能表达惰性协议、共享推进、耗尽"；"现有 `link_primitives` 对 effectful provider 仍判 UNKNOWN；不能仅添加 pins 取得 PASS"；是否隐藏任务需求、契约、决策一栏结论为 **DECOMPOSE**——"尚不能证明复用不隐藏 P1 Iterator; P2.0/P3.1 references；当前不放行复用"。
- 证据现状（`reports/data_factory/P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md`，已在 CPython 3.12.3 上独立重跑通过，常规与 `-O` 双模）：Oracle 正例 10 个全过、机械反例 5 个全被区分；状态轨迹 10 个用例全过（T-01–T-10：构造不消费、第一次 next 启动内层、推进顺序、耗尽黏性、空外层/空内层、共享内层/外层不重放、坏外层构造时 TypeError、坏内层第一次 next 时 TypeError）。**但 MISSING 仍有 8 项**：直接 `chain.from_iterable` doctest 不存在；自定义协议非 TypeError 异常时点；重入/并发；跨版本/实现；动态协议全称证明；`ir_equivalence`；flatten 闭环。报告原文："只证明固定输入下的 CPython 3.12.3 可观察行为，不证明 IR 等价、动态协议全称语义或 flatten 闭环"。
- 接线现状：`behavior_proto/validator.py:154-161`——`pending_primitive` 义务在 `semantic_kernel` 下报告 `PRIMITIVE.LOWER UNKNOWN`（`'admission pending; …'`），随后仍落入 `unknown_protocol`；代码注释原话是该义务"不能成为可执行或 PASS"。`behavior_proto/reverse_profile.py:349-356` 的 pinned-descriptor 身份检查（`value.__self__ is itertools.chain`、内置函数、`inspect.getattr_static(...) is PINNED_CHAIN_DESCRIPTOR`、单位置参数、无关键字、无星号）只解决"调用的是不是真的 `chain.from_iterable`"，不解决"它的语义是否已认证"。`behavior_proto/reverse_ast.py:94-96` 把它降为非可执行义务，永不变成 catalog 调用。
- P4 规格草稿的认证建议（`p4-primitive-admission/SPEC_V086_DRAFT.md`）已指明方向："状态化原生候选评估扩展现有 `certify_native` 身份/pins/独立 fixture 检查；增加延迟效果、共享状态与耗尽义务前不支持 PASS。canonical 无调用函数路线不适用。"**P4.1 就是把这句话写成规格。**

### 1.3 一句话总结

缺的不是证据量，是一条能把"状态"作为一等证据对象的认证路线。P4.1 规定状态以什么形式进入卷宗、以什么等级被验证、以什么程序被批准；它不伪造状态证明，也不把有限观测冒充为等价证明。

------------------------------------------------------------------------

## 2. 路线：P4.1 认证卷宗必须包含什么

### 2.1 继承：P4 模板字段（不改，只沿用）

每卷仍按 `p4-primitive-admission/TEMPLATE.md` 的 16 项逐卷填写：真实目标与身份凭据、版本与源码/环境摘要、签名、参数绑定（位置、关键字、可变参数、错误时点）、契约（输入域、前置、后置）、状态（创建、推进、共享、耗尽、异常后状态）、效果（立即与延迟、回调、读写权限）、异常时点与异常对象传播、惰性行为、引用关系（捕获、别名、生命周期）、环境与依赖版本、独立证据（上游逐字示例、可执行正反 Oracle、有限差分及状态轨迹，各自来源与边界）、是否隐藏当前任务仍需解决的需求/契约/决策（举证；存疑 DECOMPOSE）、catalog/provider/pins 提案与摘要及不可安装项、认证路线与当前 certify 判定及 `ir_equivalence` 缺口、外部 P1/P2/P3 依赖（仅注明）、测试命令与常规/`-O` 结果、迁移与训练素材版本锁、准入决定（用户保留；默认 `BLOCKED_BY_APPROVAL`、`admitted=false`、`formal_library_modified=false`）。

缺字段或证据未齐必须标 PARTIAL，不得把准备材料写成准入完成。P4.1 不改变以上任何一项，只在下面 §2.2 增加七项有状态字段。

### 2.2 新增：七项有状态字段（对应用户 2026-12-03 决定 3）

**（一）对象身份（object identity）。**

- 参与的对象逐个列出：每个对象的身份凭据是什么（P2.0 Heap 记录，见 §4；或 P3.1 身份关系，见 §4）；返回对象与输入对象的身份关系是同一、不同还是未知。
- 禁止用源码位置字符串冒充身份，禁止用名字拼写认定身份。已有的 pinned-descriptor 身份检查（`reverse_profile.py:349-356`）是底线，不是全部：它只确认被调对象是真的 `itertools.chain.from_iterable`，卷宗还须说明输入对象与返回对象的身份事实。
- 未知身份保留 UNKNOWN，不得用"未见反例"写成同一或不同。

**（二）共享状态（shared state）。**

- 指明哪个对象持有推进状态；谁共享它——Primitive 内部消费与调用方消费是同一状态机，不是两个副本。
- 必须有"不重放 / 不复制"的观测证据。范式是 chain 的 T-07（预推进的内层交给 chain 后不重放）与 T-08（预推进的外层不重放第一个内层）。
- 状态的持有者与生命周期：状态随返回对象逃逸而存活；返回对象活多久，状态义务就跟多久（见（六）逃逸依赖）。

**（三）状态转换（state transitions）。**

- 一张有限状态机表：状态集合、事件集合、转换表。转换表的每行写明：现态 + 事件 → 次态 + 效果 + 异常结果。
- 每行必须有证据指针（轨迹或 Oracle 用例编号）或明确标 MISSING；**不允许沉默缺行**（见 §3 E2 的覆盖判据）。
- chain 的参考状态集（示例，不是定稿）：`constructed`（已构造，未推进）、`outer-acquiring`（取外层迭代器中）、`inner-acquiring`（取当前内层迭代器中）、`inner-consuming`（消费当前内层中）、`outer-advancing`（外层推进到下一内层）、`exhausted`（耗尽）、`error`（异常后状态，未证明则 UNKNOWN）。具体状态集由 chain 卷宗按本路线填写，本提案不定死。

**（四）延迟效果（lazy effects）。**

- 效果按阶段划分上界，不得把"构造时无效果"写成"全程无效果"：构造期效果（chain：仅取外层迭代器）、推进期效果（取内层迭代器、推进内外层、回调、读写）、耗尽期效果（无新效果，只产生 `StopIteration`）。
- 每阶段列出可能调用的协议（`__iter__` / `__next__` / 回调）、读写权限、异常可能。未列出的效果一律 UNKNOWN，不得默认不存在。

**（五）异常时点（exception timing）。**

- 每种异常的阶段归属必须写明：构造时（坏外层 → `TypeError`）、第一次推进时（坏内层 → `TypeError`）、任意推进时（用户协议异常，按协议调用点传播）、耗尽时（`StopIteration`）。
- 异常对象同一性：同一异常对象是否原样传播；未覆盖的保留 MISSING（chain 的 MISSING 第 2、3 项：自定义协议抛非 `TypeError` 的时点与异常后行为）。
- 异常后状态：能否继续推进、状态是否保留——未证明则 UNKNOWN，不得默认可恢复，也不得默认不可恢复。

**（六）逃逸依赖（escape dependencies）。**

- 列出哪些对象逃逸出调用边界：返回的迭代器、被返回迭代器捕获的输入对象。
- 每个逃逸对象写明身份、生命周期义务与调用方后续义务：后续 `next()` 推进的是同一状态机；调用方的 `EFFECT.BOUNDARY` 须包含逃逸对象的效果，直至耗尽或释放。
- 逃逸后，原输入不得被假定为未动；"输入只读"须有证据，不得默认。

**（七）独立状态轨迹证据（independent state-trace evidence）。**

- 独立可执行轨迹文件（ProbeIterator 风格，只记录公开协议调用，不碰 CPython 内部实现细节），固定输入 + 期望事件序列，常规与 `-O` 双模重跑通过。
- 来源（运行时、版本）、文件路径与 sha256 摘要钉版，收入候选记录的 `evidence_manifest`（沿用 `01-chain.json` 已有形状）。
- 轨迹是证据，不是证明（见 §3）。轨迹全过只说明"这些固定输入按表行事"，不说明域外输入、未列异常或等价性。

### 2.3 状态模型放在哪里（不新增核心 IR）

- **状态不在类型里。** P1 草稿原话："类型中不放状态字段"。P1 的 `iterator:{element:T}` 只表达元素类型，不表达推进位置。
- **状态事实以 BCS / Profile 字段记录**，引用 P2.0 Heap 记录（Definition 实例、Cell、Activation）与 P3.1 身份关系（见 §4 复用映射）；卷宗的状态转换表作为版本化文档产物，由候选记录的 `admission_volumes` 引用。建议转换表做成机器可核对的 JSON（状态、事件、转换行、每行的证据指针、MISSING 标记），与 pins 同样摘要钉版——已定强制用 JSON，见 §7 已决问题 3。
- **不新增 BIR 算子，不新增 BCS 必填字段，不改版本常量。** 状态只活在 BCS / Profile 字段与卷宗文档中。
- **判定扩展点（概念名，不定实现细节）：** 在 `certify`（canonical）与 `certify_native` 之外，新增一条有状态认证路径（概念上称 `certify_stateful`；函数名、落点与签名由实现提案定）。它只在 `semantic_kernel=True` 下、对持有 P4.1 卷宗的候选产生 `PRIMITIVE.LOWER` verdict；其余调用的判定行为一律不变。`pending_primitive` 义务的默认形态不变——卷宗不全或核对未过时，调用仍报告 `PRIMITIVE.LOWER UNKNOWN`（`'admission pending; …'`）并落入 `unknown_protocol`。

------------------------------------------------------------------------

## 3. 证据等级 E1 / E2 / E3（定义与边界）

**总规则：** 等级是证据的强度刻度，不是准入的自动阶梯。**E1 / E2 永远不是 IR 等价；任何把 E1 / E2 表述为 IR 等价的文件一律退回。** `ir_equivalence` 字段只有在 E3 实际跑过后才能改写，在此之前保持 `NOT_RUN`。等级本身不批准任何事；准入决定永远是用户逐卷单独作出的（见 §5）。

### E1——有限状态轨迹（finite state traces）

- **定义：** 固定输入 + 期望事件序列的独立可执行轨迹（§2.2（七）），加可执行正反 Oracle（固定输入 + 期望值 / 机械错误期望的区分）。
- **能证明：** 固定输入下的公开协议调用顺序、惰性启动时点（第一次 `next` 才启动内层）、空输入推进、耗尽黏性（耗尽后再次 `next` 无新事件）、共享状态不重放、坏输入的异常时点（坏外层构造时、坏内层第一次推进时）。
- **不能证明：** 自定义协议异常、重入 / 并发、跨版本 / 跨实现、动态协议全称、IR 等价、准入。
- **chain 现状：E1 已完成。** Oracle 10 正例全过、5 机械反例全被区分；轨迹 T-01–T-10 全过；常规与 `-O` 双模全过（`P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md`；`01-chain.json` 的 `evidence_manifest`）。E1 完成不改变 `ir_equivalence`，不改变 `admitted`。

### E2——适用域上的状态转换覆盖（state-transition coverage over a stated input domain）

- **定义：** 在卷宗声明的适用域内，§2.2（三）的状态转换表每一行都有证据指针或明确标 MISSING。覆盖判据三条，缺一不可：
  1. **无沉默缺行**——表里没有证据指针也没有 MISSING 标记的行，不存在；
  2. **每种异常时点至少一个观测**——§2.2（五）列出的每个阶段归属，至少有一条轨迹或 Oracle 用例实际观测到；
  3. **每个共享状态断言至少一个不重放观测**——§2.2（二）的每项共享断言，至少有一条轨迹证明不重放。
- **能证明：** 在声明的适用域内，状态机按表行事。
- **不能证明：** 域外行为、未声明的输入形状、未列出的异常、E3。
- **chain 待建：** 以现有 10 条轨迹为底，补一张转换表；8 项 MISSING 逐项处置——已补、仍缺、或不在本卷适用域内并说明理由。MISSING 留在表里是诚实，不是失败；把 MISSING 藏起来才是失败。

### E3——IR 等价证明（IR equivalence proof）

- **定义：** 候选的 BIR 降低与参照实现的观测行为之间的等价关系，加上证明方法，再加独立核对。
- **需要什么（目前都没有）：** 等价关系的明确陈述（等价的是什么：哪些观测、哪些状态、哪些异常时点）；证明方法——例如状态机双模拟，或声明的有限域上的穷尽验证——**须另行提案**，本提案不假设它存在；独立核对者按同一方法重跑。
- **当前状态：方法不存在。E3 是独立工作项，有自己的方法提案与审批。** E3 未完成前，任何候选的 `ir_equivalence` 保持 `NOT_RUN`；E1 / E2 完成不改变该字段；不得用 Oracle 或轨迹"补齐"该字段（`EVIDENCE_BOUNDARIES.md` 第 7 项原话）。

### 等级与准入的关系

E1 完成 + E2 完成，可以支撑"在声明域内按表行事"这一主张；它支撑不了"与参照实现普遍等价"这一主张。准入决定是否要求 E3，见 §7 已决问题 1——已定：一般等价主张必须 E3，有条件准入不要求。

------------------------------------------------------------------------

## 4. 复用映射（reuse map）

P4.1 不造新东西。下表是它每一项的来源、落点与状态；凡是表中"待批"或"不在依赖内"的，都不是 P4.1 能替它决定的。

| P4.1 需要什么 | 来自哪里 | 落在哪里（代码 / 文档位置） | 状态 |
|---|---|---|---|
| Iterator 类型与元素关联（`iterator:{element:T}`、类型变量声明 / 实例化、相容规则与 `compatible()` 对齐） | P1 | `behavior_proto/profile.py`、`reverse_profile.py`、validator kernel 分支 | P1 草稿已写，待单独审批；P4.1 不替 P1 决定 |
| Iterator 状态推进 | P1 拆分后的第三项（用户 2026-12-03 决定 2） | 同上；状态本身不在类型里，在 BCS / Profile | 随 P1 推进；chain 实验需要它 |
| Generator 生命周期实现 | P1 拆分后的第四项 | 同上 | **不在 chain 实验的依赖内**；不强制提前实现（决定 2） |
| 对象 / 引用 / 实例状态（Heap、ObjectRecord、ObjectRef、Cell、Definition、Activation；`relation` 三值 MUST_ALIAS / NO_ALIAS / MAY_ALIAS） | P2.0 | `behavior_proto/binding_state.py:136-307`；BCS signature / closure 字段 | P2 草稿已写，待单独审批 |
| 参数绑定（signature、`bind()`） | P2.1 | `behavior_proto/binding_state.py:73-135`；validator `invoke` 路径 | 同上 |
| 定义时默认对象 | P2.2 | 同上 | chain 无默认参数，本卷不适用；路线复用其"定义一次、多次调用共享"的身份原则，不另造 |
| 闭包实例状态 | P2.3 | 同上；BCS closure 字段 | chain 不涉及；路线不破坏闭包建模；捕获的 Iterator 状态仍须 P1+P2 联合建模（P2 草稿原话） |
| 可信定义环境（AbstractObject、`prepare`、Analysis；来源批准 + 摘要） | P2.4 | `behavior_proto/definition_environment.py`；prelude 批准文件 | 机制已实现并合入；真实包文档 / 约束的来源批准待用户给（决定 1）；P4.1 不重复开发该机制 |
| 身份关系（`identity` / `not_identity`；`identity_relation` 的 SAME / DISTINCT / UNKNOWN） | P3.1 | `behavior_proto/identity_membership.py` | P3 草稿已写，待单独审批；卷宗的对象身份字段用它表述 |
| 受限成员展开 | P3.2 | 同上（`membership_expansion`，闭合字面量子集） | 仅逐案、须验证适用前提（决定 5）；chain 本卷不使用；`iter(callable, sentinel)` 的终止条件用 Equality 而非 Identity，须在该卷单独验证前提 |
| 精确 str 比较 | 用户决定 6：归入 Python Profile 已有比较语义补全 | `behavior_proto/validator.py`（`PY.STRING`：精确内置 str 操作 PASS） | 不新增正式算子；E2 适用域若涉及 str 相等，引用该机制 |
| 候选记录与契约体系（目标、版本、契约、效果、异常、状态、绑定形态、独立证据、`admission_volumes`） | P4 | `reports/data_factory/semantic-kernel-v03/primitive-candidates.json`；`p4-primitive-admission/TEMPLATE.md`、`01-chain.json` | 沿用，不改字段名；P4.1 只在 `admission_volumes` 的卷记录中增加 `state_certification` 字段（路线、等级、转换表引用、MISSING 清单） |
| catalog / provider / pins 提案形状与摘要钉版 | P4；`primitive_semantics.py` 的 `PINS` 机制 | `01-chain.json`（catalog / provider / pins / `evidence_manifest`） | 沿用；pins 摘要不是准入，不得以 pins 摘要替代用户准入 |
| 判定入口与义务形态 | 现有验证器 | `behavior_proto/validator.py:154-161`（`pending_primitive` → `PRIMITIVE.LOWER UNKNOWN`）、`:243-261`（`call` 分支：`link_primitives` + `certify`）；`reverse_ast.py:94-96`（非可执行义务）；`reverse_profile.py:36,349-356`（pinned-descriptor 身份检查） | 不变；P4.1 的 verdict 只在卷宗齐全且独立核对通过时产生 |
| **不复用 / 不新增** | — | — | 不新增第四种核心 IR；不新增 BIR 算子；不把 pins 摘要当作准入；不把有限轨迹当作等价证明 |

------------------------------------------------------------------------

## 5. 认证程序

1. **卷宗准备。** 提案方（按 Codex 提示词或脚本）按 §2 填写卷宗；证据文件全部可独立重跑（常规 + `-O`），摘要钉版收入 `evidence_manifest`。
2. **独立核对。** Muse（或独立核对者）重跑全部证据；逐项核对卷宗字段与 §2 模式；核对复用映射的每一项引用真实存在（引用的 P1 / P2 / P3 条款须已写出，不得引用不存在的条款）；核对"无硬编码"（无试点函数名；身份只认 pinned descriptor，不认名字拼写）；核对 E1 / E2 未被表述为 E3；核对 C0 五要素齐全（见第 4 步）。
3. **适用域审查。** 声明的输入域、环境（CPython 3.12.3）、版本钉版是否明确；MISSING 清单是否完整诚实；E2 转换表有无沉默缺行。
4. **C0 五要素（用户 2026-12-03 决定 9）。** 每份卷宗必须包含：**规格追溯**（每项主张追溯到已批规格或本提案的条款）、**语义依据**、**独立验证**、**适用域**、**证据失效分析**（什么变化会使证据失效：源码 / 环境 / Profile / 输入域 / 批准变化）、**正确性标准保持**（`coverage()` 公式、聚合检查、`EVIDENCE.INDEPENDENT` 不变；行为验证与最终任务准入分开，决定 7）。缺任一要素，卷宗退回，不进入准入决定。
5. **用户逐卷准入决定。** 路线验收与候选准入是两个决定。chain 是首个实验候选，准入未授；待其卷宗按本路线完成、证据等级与适用域审查通过后，再单独决定正式准入。批准一个候选不自动批准其他候选、recipe、任务或 50 任务生产（P4 原文）。
6. **实现（本提案之后）。** 路线本身的实现（判定扩展 + 测试）须另行提案与审批；实现前不改变任何默认行为；实现须在 `semantic_kernel` 实验路径内，默认路径保持 UNKNOWN。

------------------------------------------------------------------------

## 6. 路线本身的验收标准

以下全部满足，才算 P4.1 这条路线"能用"。其中任何一条不满足，路线验收即不通过——但不通过的是路线，不是 chain 候选（候选另按 §5 第 5 步单独决定）。

1. **chain 卷宗按本路线补齐。** §2 七项有状态字段完整；E1 已有；E2 转换表已建（每行有证据指针或明确 MISSING）；E3 明确 `NOT_RUN` 且方法需求已写出。
2. **flatten 的 `PRIMITIVE.LOWER` 项在依赖导入上下文中按已认证契约得到 verdict**——调用到达 `PRIMITIVE.LOWER`，不再是 admission pending 的 UNKNOWN。**flatten coverage 仍为 0/7**，直至 `TYPE.INPUT` 等其余项解决；路线的验收只针对 `PRIMITIVE.LOWER` 这一项，不声称 flatten 闭环。
3. **无硬编码。** 无试点函数名；无名字拼写认定；同一模式无需改路线即可表达第二个候选——以 `islice` 为对照（`05-islice` 卷同样需要共享状态 / 延迟效果认证；它的索引校验与跳过推进规则不能直接复用 chain 契约，须自有卷宗）。
4. **无 coverage 口径变化。** `coverage()` 公式、冻结审计、聚合检查、`EVIDENCE.INDEPENDENT` 均不变；回归全绿（当前 415 项口径：414 通过、DF_T21 跳过，双模）。
5. **无新增 IR。** BIR / BCS / Primitive wire 与版本常量不变；状态只活在 BCS / Profile 字段与卷宗文档中。
6. **分阶段晋升衔接（用户 2026-12-03 决定 8）。** 路线验收本身是受限晋升的候选，不是正式晋升；Iterator 相关能力的正式晋升仍以 flatten 完整覆盖为必要条件；无关能力的受限晋升不受此阻塞。日落条件以实际能力、证据、兼容性与迁移完成情况决定，不设任意固定日期。

------------------------------------------------------------------------

## 7. 已决问题（用户 2026-12-03 定，用户接受 Muse 建议）

1. **chain 实验的证据等级门槛。** 已定：E1+E2 可支撑实验与受限 / 有条件的准入表述；把候选当作一般等价则必须 E3。
2. **E3 的方法。** 已定：声明的有限域上的穷尽验证；方法提案在 E1+E2 完成后另行提出，本提案不发明方法本身。
3. **状态转换表是否做成机器可核对的 JSON 产物**（与 pins 同样摘要钉版），还是以卷宗内的文字表为准？已定：JSON，便于独立核对重跑；卷宗内同时渲染一份可读表（同一张表，两种呈现）。
4. **chain 实验的适用域声明。** 已定：先限有限的精确内置输入（list / tuple / str 的有限嵌套）；生成器作内层不在域内，另行审查。
5. **路线实现的分阶段顺序。** 已定：卷宗先行（草稿），实现随后；实现发现缺口再改卷宗。

------------------------------------------------------------------------

## 附录：来源对照

- `reports/data_factory/semantic-kernel-v03/SPEC_APPROVALS_V0.3.md`（P1–P4 提案原文；P4 节为本提案的基底）。
- `reports/data_factory/P4_PRIMITIVE_ADMISSION_20261202.md`、`p4-primitive-admission/01-chain.md`（DECOMPOSE 结论与 `ir_equivalence` NOT_RUN）、`p4-primitive-admission/SPEC_V086_DRAFT.md`（认证建议原话）、`p4-primitive-admission/TEMPLATE.md`（16 项模板）、`p4-primitive-admission/01-chain.json`（catalog / provider / pins / `evidence_manifest` 形状）、`p4-primitive-admission/EVIDENCE_BOUNDARIES.md`（8 项 MISSING）。
- `reports/data_factory/P1_SPEC_V086_DRAFT.md`、`P2_SPEC_V086_DRAFT.md`、`P3_SPEC_V086_DRAFT.md`。
- `reports/data_factory/semantic-kernel-v03/primitive-candidates.json`（六条候选；chain 条目 `admitted=false`、`ir_equivalence: NOT_RUN`；其余五条 `ir_equivalence` 均注"stateful contract certification extension pending"）。
- `~/workspace/user/files/behavior-model-proposal-v0.8.6-draft.md` §0 待决事项 (c)、§19.5 惰性状态认证缺口段、§9.1.1。
- 代码（main `de3133f`）：`behavior_proto/primitive_semantics.py:31,36,44,123,134-136`（`NATIVE_TARGETS`、`expansion`、`certify`、`certify_native` 及其门禁）；`behavior_proto/primitive.py:25,44`（`link_primitives` 及其效果门禁）；`behavior_proto/validator.py:154-161,243-261`（`pending_primitive` 与 `call` 分支）；`behavior_proto/reverse_profile.py:36,349-356`（pinned-descriptor 身份检查）；`behavior_proto/reverse_ast.py:94-96`（非可执行义务）；`behavior_proto/identity_membership.py`（P3.1 身份关系与 P3.2 闭合字面量展开）；`behavior_proto/binding_state.py:73-307`（P2.0/P2.1/P2.2/P2.3）；`behavior_proto/definition_environment.py`（P2.4）。
- 证据：`reports/data_factory/P4_CHAIN_ORACLE_20261202.py`、`P4_CHAIN_TRACE_20261202.py`、`P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md`（10 正例 / 5 反例 / 10 轨迹，双模全过；8 项 MISSING）。
- 用户决定 2026-12-03：第 3 条（P4.1 原则批准；七项支撑能力；复用 P1/P2/P3 与已有契约体系；不新增第四种核心 IR）、第 4 条（chain 首个实验候选、暂不正式 admitted；有限轨迹不得冒充普遍 IR 等价证明）、第 8 条（分阶段晋升；flatten 完整覆盖为 Iterator 相关正式晋升的必要条件）、第 9 条（C0 五要素）；第 1 条（受信输入域与 P2.4 不再重复开发）、第 2 条（P1 拆分；Iterator 子集优先）、第 5 条（P3 通用等价规则逐案验证适用前提；补副作用 `__eq__` fixture）、第 6 条（精确 str 的 `eq` 归入 Python Profile 比较语义补全）、第 7 条（标准不变；行为验证与最终任务准入分开）为依赖与边界。
