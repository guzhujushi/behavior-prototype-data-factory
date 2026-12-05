# flatten 最小闭环实施方案（2026-12-03）

> **文件性质：实施方案（planning document），不是实现。**
> 本文件不改任何代码、不提交、不批准任何事项；所有“批准”均指后续须由用户作出的独立决定。
> 决策依据：用户 2026-12-03 九条决定（接受五分支阶段性工程成果；原始试点验收继续开放；不启动正式批量生产）。
> 基线（2026-12-02 23:49 核验）：main = `de3133f`，全量 415 项测试（414 通过 + 1 跳过 DF_T21）双模通过，
> 冻结审计 0 违规，D1 10/10、D2 6/6；三试点 coverage 仍为 0：flatten 0/7、chunked 0/56、first 0/16。

## §1 目标与验收

**目标：flatten 从 coverage 0/7 到 7/7，只用通用规则。**

验收定义（全部满足才算达到）：

1. 全新临时 Store 重跑三试点（与 P4 对照表同一方法：API/CLI bundle 一致性核验）：
   flatten isolated 非 PASS 6 → 0，dependency_imports 非 PASS 7 → 0；coverage **7/7**。
2. `coverage()` 公式不变；聚合检查与 EVIDENCE.INDEPENDENT 标准不变（用户决定 7）。
3. 独立 Oracle 通过（§3(e) 与 W5）。
4. 全量回归常规与 `-O` 双模通过、冻结审计 0 违规、D1/D2 不变；无 FAIL verdict。
5. 无试点函数硬编码：通用性对照通过（见 §4/W3）——改名、改变量名后的等价函数得相同 verdict；
   任何按 `flatten`、`chain` 或试点函数名特判的实现，在评审中拒绝。
6. 无 coverage 口径变化；不得用 `syntax_coverage` 代替 coverage。

测量路径：试点现行测量路径，即 `semantic_kernel` 实验路径；默认行为不变。
7/7 是实验路径上的验收。正式晋升是另一回事：按用户决定 8，flatten 完整覆盖是
Iterator 相关能力正式晋升及试点验收的**必要条件**，但不阻塞无关能力的受限晋升；
本计划不决定任何晋升，只交付 7/7 这一前置条件。

**计划验收与 7/7 的区别（必须分清）：**
本计划的完成标准是全部工作包完成、全部评审材料提交、全部用户关口（G1–G3）通过。
7/7 本身还取决于 G4（`chain.from_iterable` 正式准入决定），那是用户在 G3 之后**另行、之后**作出的决定，
不在本计划的验收内。若 G4 未批，PRIMITIVE.LOWER 留 UNKNOWN，coverage 按全有或全无门控仍为 0/7，
本计划如实报告剩余项，不降标准、不凑数。

## §2 目标函数与现状

目标函数（more-itertools 11.2.1，`recipes.py:301`，commit `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179`）：

```python
def flatten(list_of_lists):
    """Return an iterator flattening one level of nesting in a list of lists.

        >>> list(flatten([[0, 1], [2, 3]]))
        [0, 1, 2, 3]
    """
    return chain.from_iterable(list_of_lists)
```

函数体只有一句话。`chain` 的来源是 `recipes.py:19–36` 的
`from itertools import (..., chain, ...)`；孤立切片不含该导入，依赖导入版补一行导入
（节点由 op:10:4 变为 op:11:4）。CPython 钉死 3.12.3。

### 孤立版：6 项非 PASS（逐字引自 P4 对照表当前列）

| # | 位置 / 规则 / 状态 / 消息 |
|---|---|
| 1 | `fn:flatten / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:flatten/sym:list_of_lists` |
| 2 | `fn:flatten/op:10:4 / PY.DYNAMIC / UNKNOWN / name_unresolved: name_unresolved: no import/module/builtin binding: dynamic protocol may call, raise or affect shared state` |
| 3 | `fn:flatten/op:10:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True}` |
| 4 | `fn:flatten / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established` |
| 5 | `fn:flatten / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks` |
| 6 | `None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested` |

### 依赖导入版：7 项非 PASS（逐字引自 P4 对照表当前列）

| # | 位置 / 规则 / 状态 / 消息 |
|---|---|
| 1 | `fn:flatten / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:flatten/sym:list_of_lists` |
| 2 | `fn:flatten/op:11:4 / PRIMITIVE.LOWER / UNKNOWN / itertools.chain.from_iterable: admission pending; no reviewed semantic expansion` |
| 3 | `fn:flatten/op:11:4 / PY.DYNAMIC / UNKNOWN / primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state` |
| 4 | `fn:flatten/op:11:4 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True}` |
| 5 | `fn:flatten / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established` |
| 6 | `fn:flatten / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks` |
| 7 | `None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested` |

### 两处计数说明（先讲清，否则会被误读）

- **孤立版 6 项非 PASS，但分母是 7。** 第 7 个检查（PRIMITIVE.LOWER）目前不存在，
  因为调用死在名称解析，到不了 LOWER。解决 (b) 后，`name_unresolved` 消失，
  PRIMITIVE.LOWER 检查出现——孤立版非 PASS **仍为 6，是项目置换，不是减少**。
  只有 (a)(c)(d)(e) 全部落地，孤立版才到 0。
- **依赖导入版第 4 项的期望类型是 P1 合并前的旧形式。** P4 对照表生成于 P4 分支
  （基线 69be281，不含 P1），期望侧写的是 `{'named': {'id': 'python.Iterator', ...}}`。
  当前 main（P1 已合）期望侧应为 P1 的 `{'iterator': {'element': {'unknown': True}}}` 形式
  （P1 报告：“补依赖导入后期望由 named Iterator 改为 iterator(element UNKNOWN)”）。
  孤立版第 3 项期望/观测双 UNKNOWN，在两版中不变。

## §3 逐项地图：每项的归属、要做的事、验收

### (a) TYPE.INPUT —— 受信输入域文档（机制已有，文档没有）

- **归属机制：** 4e449c0 的受信输入域机制（已合入 main；在固定语料函数上验证过 10/10）。
  机制不重做（用户决定 1）。
- **要做的事：** 为 flatten 写受信输入域文档，结构参照
  `reports/data_factory/semantic-kernel-v03/reviewed-fixture-domain.json`
  （`version` / `functions` / `source` / `environment` / `review` /
  `bundle_digest` / `source_hash` / `boundary`）。内容：
  - 提议域：`list_of_lists : list[list[int]]`——外层为 list、内层为 list、元素为精确 int。
    该域与 doctest（`[[0, 1], [2, 3]]`）和 P1 验收第一条（nested-list flatten 返回 `Iterator[int]`）一致。
  - 边界：`exact-builtin-task-domain`（P1 草稿：该边界只接受 builtin/list/optional 精确类型）。
  - 源码锁定：more-itertools `aa99776`，`recipes.py:301`，附 `source_hash` 与 `bundle_digest`；
    环境钉死 CPython 3.12.3。
  - 域是评审决定，不是机制默认：不接受把域放宽到“任意可迭代”来凑数；
    多态域 `list[list[T]]` 不在本计划提议内。
- **验收：** 用户关口 **G1**（输入域文档批准，flatten 优先）通过后重跑，TYPE.INPUT 变 PASS。
  chunked、first 的域文档同写（用户决定 1 要求准备三试点的文档），但评审优先 flatten，
  其批准不在本计划验收内。

### (b) op:10:4（孤立版）—— 受信定义环境 + 来源批准

- **归属机制：** P2.4 受信定义环境机制（已合入 main）。机制不重做（用户决定 1）。
  P2.4 在已批准的最小程序上已证明：context-obligation 消除、BIND.DEFAULT 变 PASS
  （first 14 → 10）；真实包一直卡在“具体文档/约束的来源批准未签发”（fail-closed 设计）。
- **要做的事：** 为 flatten 写 prelude 批准材料——不是复用 first 的文档（那是 `more.py` 的 `_marker`），
  而是写一份新的、更小的文档，只覆盖 `recipes.py` 的 `chain` 导入：
  - 逐定义条目：来源文件 `recipes.py`、span（`from itertools import ...` 语句，`recipes.py:19–36` 内
    `chain` 一名）、定义形式（from-import 引入的 stdlib 名）、源码 SHA。
  - 约束：`recipes.py` 内无 `chain` 重绑定（写文档前扫源码核实）、`flatten` 内无 `chain` 遮蔽、
    `itertools` 钉死 CPython 3.12.3。
  - 文档结构参照 `p24-definition-environment/first-real-environment-pending.json`
    （`version` / `package` / `module` / `slice_hash` / `modules` / `dependencies` /
    `environment` / `profile_hash` / `constraints` / `review` / `invalidation`）；
    批准以 digest 写入外部批准文件，文档本身不能自授权。
  - 明确划界：该文档只证明 `chain` 的定义环境事实，不证明输入域、返回类型或 Primitive 准入；
    `recipes.py` 其他模块级语句（`import random` 等）不在本文件认证范围内，不执行、不假定。
- **验收：** 用户关口 **G2**（prelude 来源批准）签发后重跑：op:10:4 `name_unresolved` 消失，
  PRIMITIVE.LOWER 检查出现（§2 的项目置换）。**若 G2 不批，孤立版按设计保持 0**（fail-closed），
  依赖导入版不受影响、可独立达到 7/7；不伪造导入、不靠函数名或 `chain` 拼写猜绑定。

### (c) TYPE.RETURN —— P1 Iterator 子集 + (a) 的域

- **归属机制：** P1（已合入 main）。类型表示与类型传播已合；剩余工作是 §4/W3 的
  Iterator 状态推进（认证调用返回类型应用）。
- **要做的事：** 在 (a) 的域已批准、(d) 的 chain 已认证的前提下，Validator 按契约的返回类型规则
  计算调用表达式类型，得出 flatten 的 `returns == Iterator[int]`。
- **验收：** 端到端——不是 P1 分支那种手填 `parameter_types` 的单元证据
  （P1 报告自己承认那不构成 Validator 调用效果证据，验收第一条当时未满足）。
  验收测试是：在 (a) 域 + (d) 认证 chain 的条件下，对真实 flatten 切片跑 Validator，
  `returns` 为 `Iterator[int]`；P1 的 14 项单元测试与 24 项语义翻译回归仍绿；
  通用性对照通过（§4）。

### (d) PRIMITIVE.LOWER —— P4.1 认证路线（依赖）+ chain 认证实验

- **归属机制：** P4.1 有状态 Primitive 契约认证路线（用户决定 3 原则上批准；具体规格提案另行并行起草，
  本计划不重复它，只引用为依赖）。`chain.from_iterable` 是首个认证实验候选，暂不正式 admitted（决定 4）。
- **现状（01-chain 卷，PARTIAL / DECOMPOSE，`ir_equivalence=NOT_RUN`）：**
  已有证据——L1 正例 10 个（上游 `test_itertools.py` 236–242、1888–1889、2485–2491；
  flatten 形 O-P08/O-P09 经上游 flatten 包装）、L2 机械反例 5 个、L3 状态轨迹 10 个
  （T-01–T-10：构造只取外层迭代器、首次 next 启动内层、推进顺序、粘性耗尽、空外层、空内层跳过、
  共享内层不重绕、共享外层不重放、坏外层构造期 TypeError、坏内层首次 next 时 TypeError），
  加 P4 新增的外层/内层 `__iter__` RuntimeError 时点与异常对象传播观察、有限纯值差分。
  直接 `chain.from_iterable` doctest 不存在（只有注释形示例），不补造。
- **要做的事（本计划侧）：** 按 P4.1 模板把 01-chain 卷补齐到可提交状态——认证规格、证据等级、适用域。
  证据等级定义如下，L1–L4 绝不能代替 L5：
  - L1 逐字正例（上游原文期望值）；L2 机械反例（错误期望须被拒绝）；L3 状态轨迹测试；
    L4 有限差分（与纯 Python 等价实现对照）；L5 IR 等价（`ir_equivalence`，由 P4.1 路线定义如何建立，
    或显式划出适用域并记录限定）。
  - `EVIDENCE_BOUNDARIES.md` 的 MISSING 八项逐项处置：每项或由新证据关闭、或显式划出并记录限定、
    或列为阻塞；**不许悄悄丢弃**。其中第 3 项（`__next__` 非 TypeError 异常后行为）与第 4 项（重入/并发）
    目前仍是缺口，第 6 项（动态协议全称证明）与第 7 项（IR 等价）按定义不能由有限证据代替。
  - 适用域写明：CPython 3.12.3、单参数位置调用、无星号/关键字、不猜测动态展开；阴影绑定、未知拼写、
    错误元数不进入认证路径。
- **验收：** 用户关口 **G3**（认证规格、证据等级、适用域审查）通过；**G4**（正式准入决定）另行、之后。
  G4 批了，依赖导入版的 PRIMITIVE.LOWER 与 PY.DYNAMIC `primitive_admission_pending` 两项同解
  （后者是前者的 `unknown_protocol` 回落，义务解除后同消）；G4 不批，两项留 UNKNOWN，
  本计划如实报告。**不得将有限轨迹测试冒充普遍 IR 等价证明**（决定 4）。

### (e) 聚合与终审 —— (a)–(d) 落地后自然解决，但各有自己的验收

- **EFFECT.BOUNDARY**（“shared-effect upper bound could not be established”）：
  由认证 chain 契约给出共享效果上界——输入被借用、不被修改；返回的迭代器持有输入引用
  （逃逸依赖写明）；耗尽语义按轨迹证据。验收：契约写明效果上界且 Validator 采纳，
  重跑该项变 PASS。
- **FUNCTION.LOCAL**（“local binding, control, type, interface and effect checks”）：
  汇总项，无独立工作；(a)–(d) 全过后重跑通过即验收。
- **EVIDENCE.INDEPENDENT**（“external integration and acceptance evidence is not ingested”）：
  须摄入独立证据，缺一不可：
  - flatten Oracle 扩充：Part C（`DOCTEST_ORACLE_20261130.md`）只产 1 正例 + 1 反例
    （`list(flatten([[0, 1], [2, 3]])) → [0, 1, 2, 3]`），MISSING 三项——空输入、超一层嵌套、
    非 list 输入——须手写用例补齐，期望值写完必须实跑真实函数验证，不跑不算、不编造。
  - chain 证据卷（§3(d) 的 L1–L4）作为调用的集成证据。
  - 摄入件格式与验证方在 W5 中定稿（哪个 artifact、什么格式、谁验证摄入）。
  验收：独立 Oracle 通过且证据件被 Validator 摄入。教训：T11 的对照 artifact 曾单独被此项挡住终审，
  本计划不把“证据存在”等同于“证据已摄入”。

### 计数轨迹（两版上下文，全部落地后）

| 上下文 | 现在 | (b) 后 | (a)(c)(d) 后 | (e) 后 |
|---|---|---|---|---|
| isolated | 6 非 PASS | 6 非 PASS（项目置换：`name_unresolved` → PRIMITIVE.LOWER） | 3 非 PASS（仅聚合三项） | **0 非 PASS，7/7** |
| dependency_imports | 7 非 PASS | 7 非 PASS（不受 (b) 影响） | 3 非 PASS（仅聚合三项） | **0 非 PASS，7/7** |

## §4 P1 拆分在 flatten 上的应用

用户决定 2：P1 拆为**类型表示、类型传播、Iterator 状态推进、Generator 生命周期**四部分；
优先完成 flatten 所需的 Iterator 子集，不强制提前实现所有 Generator 高级操作。

| P1 部分 | flatten 是否需要 | 状态 |
|---|---|---|
| 类型表示 | 是 | 已合（P1）：`iterable` / `iterator` / `generator` / `type_var` / `union` wire、严格校验、不引入 Any；Union 至多 16 成员、有限结构、规范化 |
| 类型传播 | 是 | 已合（P1）：三值相容、元素协变、foreach 元素传播、next 类型关联（`next(it): T`，`next(it, d): Union[T, D]`）；与 4e449c0 的 `compatible()` 改动对齐，不改 coverage |
| Iterator 状态推进 | 是 | **待做（W3），本计划唯一剩下的 P1 工作** |
| Generator 生命周期 | 否 | 明确延期，不做 |

**“Iterator 状态推进”对 flatten 的具体含义（W3 的工作范围）：**

1. **认证调用的返回类型应用。** Validator 在调用获 P4.1 认证时，可按契约声明的返回类型规则
   （`from_iterable: Iterable[Iterable[T]] → Iterator[T]`）结合受信输入域计算调用表达式类型。
   输入必须是受信事实（输入域 + 契约），绝不能用 translator 自证代替独立契约
   （P1 报告原话：“未准入调用的正常返回事实尚不能进入 Validator 的表达式类型”——本项就是补这个接口）。
2. **迭代器元素/状态事实贯通。** 返回的 `Iterator[int]` 元素类型与耗尽语义随 `return` 流出；
   类型中不放状态字段（P1 草稿），状态证据由 P4.1 的轨迹证据（L3）提供，不由类型系统伪造。
3. **与 Generator 生命周期划界。** flatten 不创建、不恢复生成器，因此 send/throw/close、
   终值贯通、恢复后局部状态、共享推进与耗尽的**执行验证**一律不需要；
   P1 草稿中这些项保持 UNKNOWN，本计划不碰。

**明确延期的内容：** Generator 生命周期全部（send/throw/close、终值调用点贯通、恢复）；
自定义 `__iter__` 回调的完整协议证明；Union 规范化超出 flatten 所需的部分
（flatten 只用 `Iterator[int]`，不构造 Union）；`next` 的 Primitive 准入（类型关联不等于准入）。

**W3 验收：** §3(c) 的端到端 `Iterator[int]`；P1 14 项单元测试与 24 项语义翻译回归仍绿；
**通用性对照**：同一机制对改名、改变量名后的等价函数
（如 P1 报告已有的独立测试 `f(items): return chain.from_iterable(items)`，
另加一个不同名、不同变量名的对照函数）得相同 verdict；对照失败即视为硬编码嫌疑，W3 不通过。

## §5 工作包 W0–W6

| 包 | 内容与交付 | 验收 |
|---|---|---|
| **W0 基线锁定与测量复现** | 锁定 main `de3133f`、more-itertools `aa99776`、CPython 3.12.3；全新 Store 重跑三试点，复现 flatten isolated 6、deps 7、coverage 0/7 | 数字与 P4 对照表一致；复现脚本与 Store 留痕 |
| **W1 受信输入域文档** | 写三试点域文档（flatten 优先，chunked/first 同写、后审）；锁源码、算摘要；提交评审。flatten 域提议 `list[list[int]]`（§3(a)） | **G1**：flatten 文档获批 |
| **W2 flatten prelude 批准材料** | 写 `recipes.py` 的 `chain` 导入逐定义文档（§3(b)）+ 外部批准文件机制；约束核实（无重绑定、无遮蔽） | **G2**：来源批准签发 |
| **W3 P1 Iterator 子集收尾** | 实现 §4 的认证调用返回类型应用 + 元素/状态事实贯通；分支开发（Codex 只在分支上改，绝不直接动 main）、Muse 验收、合并；不碰 Generator 生命周期 | 端到端 `Iterator[int]`（§3(c)）；回归绿；通用性对照通过 |
| **W4 chain 认证实验**（依赖 P4.1） | 按 P4.1 模板补齐 01-chain 卷：认证规格、证据等级 L1–L5 状态表、适用域；MISSING 八项逐项处置（§3(d)）；提交评审 | **G3**：认证规格、证据等级、适用域审查通过；**G4** 另行决定 |
| **W5 聚合与独立 Oracle** | 扩充 flatten Oracle（Part C MISSING 三项，实跑验证）；定 EVIDENCE.INDEPENDENT 摄入件格式与验证方；EFFECT.BOUNDARY 契约上界 | 独立 Oracle 通过；重跑聚合三项通过 |
| **W6 最终验证与报告** | 全量双模、冻结审计、D1/D2、全新 Store 三试点重跑、361 函数重扫（只作回归 guard，不作验收项）；写验收报告 | G4 已批 → 7/7；G4 未批 → 如实报告剩余项 |

分工沿用既定规则：Codex 只在分支上改，绝不直接动 main；测试与验收由 Muse 做；
提示词先修（prompt-first）；机械活脚本优先，不花 Codex 额度做脚本能做的事。

## §6 顺序、依赖与关口

**可并行：** W1（写域文档）与 W3（P1 收尾）与 P4.1 提案起草；W2 的材料准备（写文档）也可并行写，
但 G2 批准本身是关口。W4 的证据整理（L1–L4 已有）可先行，L5 与认证规格等 P4.1 路线。

**顺序链：**

```text
W0 基线 ──┬──→ W1 域文档 ──→ G1 ──┐
          ├──→ W2 prelude 材料 ──→ G2 ──┼──→ W3 端到端验收（需 G1 的域）
          └──→ P4.1 提案（并行）──→ W4 ──→ G3 ──→ G4 ──┤
                                                        ├──→ W5 聚合 + 独立 Oracle
                                                        └──→ W6 最终验证与报告
```

- G1（域批准）是 W3 端到端验收的前置：没有受信域，`Iterator[int]` 无事实可算。
- G2（prelude 批准）是孤立版重跑见 op:10:4 消除的前置；依赖导入版不依赖 G2。
- P4.1 路线是 W4 的前置；G3 是 G4 的前置；G4 是 PRIMITIVE.LOWER 变 PASS 的前置。
- (a)–(d) 是 W5 聚合的前置；聚合是 W6 的前置。

**须由用户作出的关口（G1–G4）：**

| 关口 | 内容 | 前置 |
|---|---|---|
| G1 | 输入域文档批准（flatten 优先）（**2026-12-04 已批，Muse 受用户委托审查**；摘要 `0fdb4e63…102c0f`，见 `flatten-domain-approval.json`） | W1 提交 |
| G2 | prelude 来源批准（`recipes.py` 的 `chain` 导入） | W2 提交 |
| G3 | chain 认证规格、证据等级、适用域审查（**2026-12-04 用户通过**；§6 准则 2 部分达成，待 G1 后补全） | W4 提交、P4.1 路线已定 |
| G4 | `chain.from_iterable` 正式准入决定 | G3 通过；**另行、之后，不在本计划验收内** |

另有两项跟进（不阻塞本计划验收，但须记录）：P1 Iterator 子集规格字段的正式批准
（P1 草稿仍标“待单独审批”；本计划在已合的实验实现上推进，正式批准走晋升流程）；
P4.1 提案本身的批准（并行起草，另行评审）。

## §7 不在本计划内

- **chunked（后续单独计划）：** main 上 isolated 16 / dependency_imports 20 非 PASS。
  剩余：TYPE.INPUT ×3、identity/membership（P3 重分类后仍 UNKNOWN）、lt/truth-test 链、
  op:23:4 `external_contract_missing`、op:34:8 生成器生命周期（需 P1 第四部分）+ CLOSURE.INSTANCE、
  TYPE.RETURN ×2、聚合与终审。flatten 的闭环不依赖 chunked。
- **first（后续单独计划）：** main 上 14/14 非 PASS。剩余：TYPE.INPUT ×2、op:18:4 foreach、
  TYPE.RETURN ×2、op:20:4 identity/membership（P3.1）、聚合与终审；另需 `_marker` 的
  prelude 来源批准（与 flatten 的是同一机制、不同文档）。flatten 的闭环不依赖 first。
- **其他 Primitive 一律不批准：** `iter`（普通/sentinel）、`next`（普通/默认值）、`partial`、
  `islice`、`take` 仍为 `BLOCKED_BY_APPROVAL`；`take` 的 DECOMPOSE（`list` + `islice`）依赖未解除。
  批准一种类型或一项 Primitive 不自动批准其他。
- **不启动正式批量生产；不改 coverage 口径；不做 Generator 生命周期；不做 P3 通用展开**
  （flatten 体内无 `is`/`in`，不需要）；精确 `str` 的 `eq` 已按用户决定 6 归入 Python Profile
  已有比较语义补全，flatten 不需要。
- **P3.2 通用等价规则**按用户决定 5 允许复用，但每次实例化必须验证适用前提；
  flatten 不用它，本计划不展开。

## §8 风险与停止条件

1. **G2 不批 → 孤立版按设计保持 0。** fail-closed 是机制要求，不是失败。
   依赖导入版可独立达到 7/7；报告中分开写两个上下文，不混为一谈。
2. **P4.1 证据等级达不到 → PRIMITIVE.LOWER 留 UNKNOWN。** 如实报告，不降标准；
   有限轨迹测试绝不能冒充普遍 IR 等价证明（决定 4）。
3. **G1 域评审不通过 → 修文档重审。** 不假设域；不把域放宽到“任意可迭代”凑数。
4. **W3 发现需新 Validator 机制 → 另行规格审查。** 不把新机制偷渡进实现；先规格、后实现。
5. **回归/审计/FAIL → 停。** 任一工作包出现全量回归失败、冻结审计违规或 FAIL verdict，
   停止进入下一包，先定位、先报告。
6. **硬编码 → 评审拒绝。** 任何按 `flatten`、`chain` 或试点函数名特判的实现，
   通用性对照失败即不通过；不针对试点函数写特例（用户决定，禁）。
7. **361 函数重扫只作 guard。** 基线 fully_lowerable 2/361；本计划不以移动它为验收，
   只要求不退化；重扫结果如实记录。
8. **G4 是唯一能把 7/7 从“就绪”变成“达成”的决定。** 若 G4 未批，本计划的终态是
   “除准入外全部就绪、PRIMITIVE.LOWER 留 UNKNOWN、coverage 仍为 0/7”，这是诚实结果，不是未完成。

## §9 引用（精确路径）

- 目标函数与源码锁定：more-itertools `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179`，
  `recipes.py:301`（flatten）、`recipes.py:19–36`（`chain` 导入）；CPython 3.12.3。
- 试点现状：天逸仓库 `reports/data_factory/p4-primitive-admission/PILOT_COMPARISON.md`
  与 `pilot-comparison.json`（P4 分支生成；flatten 两版数字与合并后 main 一致）。
- 分支报告（均在 main 上）：`reports/data_factory/P1_TYPE_SYSTEM_20261202.md`、
  `P2_BINDING_STATE_20261202.md`、`P24_TRUSTED_DEFINITION_ENV_20261202.md`、
  `P3_IDENTITY_MEMBERSHIP_20261202.md`、`P4_PRIMITIVE_ADMISSION_20261202.md`。
- 规格与草稿：`reports/data_factory/semantic-kernel-v03/SPEC_APPROVALS_V0.3.md`；
  `reports/data_factory/P1_SPEC_V086_DRAFT.md`（P1 Iterator 子集）；
  `reports/data_factory/semantic-kernel-v03/reviewed-fixture-domain.json`（域文档模板）；
  `reports/data_factory/p24-definition-environment/first-real-environment-pending.json`
  （prelude 文档模板——注意：flatten 的是新文档，不复用 first 的）。
- 证据卷：`reports/data_factory/p4-primitive-admission/01-chain.md`、
  `01-chain.json`、`EVIDENCE_BOUNDARIES.md`、`../P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md`、
  `../P4_CHAIN_ORACLE_20261202.py`、`../P4_CHAIN_TRACE_20261202.py`；
  `reports/data_factory/DOCTEST_ORACLE_20261130.md`（Part C，flatten Oracle 1 正例 + 1 反例，MISSING 三项）。
- 企划：`~/workspace/user/files/behavior-model-proposal-v0.8.6-draft.md` §0、§19.5、§26.1（M3a/M4a）。
- 决策依据：用户 2026-12-03 九条决定（本计划 §1、§3、§4、§7 中逐条引用）。
