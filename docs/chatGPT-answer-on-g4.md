我看了这个问题。我的判断是：**这不是单纯的 Primitive 注册遗漏，也不是 Validator 的一个局部 Bug，而是有状态 Primitive 缺少完整的准入、安装、绑定与认证生命周期。**

目前的系统已经具有一定的有状态语义表达和证据检查能力，但正式运行路径仍然建立在原型阶段较为严格的、偏向无状态操作的策略上。P4.1 则在正式路径之外建立了一套有状态候选的认证机制，两者之间没有形成闭环。

文档列出的七个问题实际上是这一架构缺口在不同组件上的表现。

我不建议为了让 `itertools.chain.from_iterable` 通过认证而逐个放宽现有门禁，而应该借此建立一套通用的有状态 Primitive 安装机制，否则以后遇到生成器、文件对象、其他迭代器乃至网络连接时，还可能重复遇到相同的问题。

# 一、首先明确四种不同的行为

我认为目前需要严格区分以下四个概念：

| 行为 | 含义 |
|---|---|
| Certification（认证） | 根据证据确定某个 Primitive 的契约在什么条件下成立 |
| Admission（准入） | 决定是否允许该 Primitive 在正式系统中使用 |
| Installation（安装） | 将已准入的 Primitive 及其依赖纳入正式运行环境 |
| Binding（绑定） | 判断某次具体调用是否满足已安装 Primitive 的契约和使用条件 |

这四个概念不应该由一个 `admitted` 布尔值或者一个 `PASS` 全部承担。

例如，`chain.from_iterable` 完全可能处于以下状态：

- 对有限的输入域完成了某种等级的语义认证；
- 尚未获得正式准入；
- 因此尚未安装；
- 因此正式 Validator 不允许使用，但可以在隔离的实验环境中进行验证。

这与文档中目前的实际状态基本一致：E1 complete、E2 partial、E3 尚未运行，并且演示路径的 PASS 明确不代表准入。

因此，目前正式路径拒绝它本身并不是错误。**真正的问题是，即使未来证据满足要求并获得人工准入，系统仍然没有办法将其正式安装和使用。**

# 二、正式认证应该新增第三条路线

文档提出了三种可能的解决办法：

| 方案 | 优点 | 缺点 | 建议 |
|---|---|---|---|
| 扩展 `certify()` | 保持统一认证入口 | 如果直接混入不同语义的认证逻辑，会增加耦合 | 作为统一分派入口 |
| 扩展 `certify_native()` | 改动较小 | 容易破坏原有 native 契约边界 | 不推荐 |
| 正式化 `certify_stateful()` | 独立处理状态、效果、义务和证据 | 需要建立新的安装与绑定机制 | **推荐** |
| 修改 Validator 的 unsupported 路径 | 能修复部分认证结果未被使用的问题 | 容易让 unsupported 成为绕过正式语义检查的通道 | 仅作为辅助修复 |

我的建议是：**统一入口，独立认证策略。**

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

也就是说，不需要维护三套对外认证接口，但内部允许不同种类的 Primitive 采用不同认证策略。

例如，概念上可以实现为：

```python
def certify(call, context):
    installation = registry.resolve(call.primitive_id)

    if installation is None:
        return UNKNOWN("primitive not installed")

    strategy = strategies.get(installation.certification_strategy)

    if strategy is None:
        return UNKNOWN("unsupported certification strategy")

    return strategy.certify(call, installation, context)
```

这里有一个重要区别：**Stateful Certification 并不是 Native Certification 放宽限制之后的版本。**

Native 路线原来要求 effects 和 obligations 满足其特定的契约边界，就应当继续保留。Stateful 路线则应有自己独立的、更适合有状态操作的证明义务。

这样既不会影响现有通过认证的 Primitive，也不会为了支持有状态操作而削弱原有安全边界。

另外，虽然暂时可以沿用这三个认证策略，但不建议将它们设计成永久互斥的 Primitive 类型。一个有状态 Primitive 未来也可能具有可验证的语义展开。这里的分类应当表示**采用什么方式认证**，而不是限制 Primitive 本身是什么。

# 三、不要修改原始卷宗的 `admitted` 字段

这是我认为整个问题中最容易解决、也最应该明确的一部分。

文档提到 `check_completeness` 强制要求 `admitted is False`，导致直接翻转字段后，卷宗无法通过完整性检查。

我倾向于保留原来的证据卷宗，并将准入和安装记录单独储存。

## 3.1 分离三个对象

| 对象 | 职责 | 是否允许原地修改 |
|---|---|---|
| Evidence Dossier | 保存测试、轨迹、状态转移和证明证据 | 否，生成新版本 |
| Admission Record | 保存准入决定、准入范围和所依据的证据 | 否，新决定通过新记录表达 |
| Installation Record | 保存当前安装版本、认证策略和依赖绑定 | 通过受控安装事务更新 |

例如：

```text
primitive_registry/
├── evidence/
│   └── chain.from_iterable.v1.json
├── admissions/
│   └── chain.from_iterable.v1.json
└── installations/
    └── chain.from_iterable.v1.json
```

以上是概念设计，不代表必须修改现有目录结构。

一个假设未来获得准入的安装记录，可以具有以下内容：

```json
{
  "primitive_id": "itertools.chain.from_iterable",
  "contract_version": 1,
  "certification_strategy": "stateful",
  "evidence_ref": "...",
  "evidence_digest": "...",
  "admission_ref": "...",
  "contract_digest": "...",
  "provider_digest": "...",
  "effect_policy_ref": "...",
  "input_domain_ref": "...",
  "status": "active"
}
```

安装记录不应重复定义 effects、状态转移或者其他契约内容，而是引用经过固定版本或摘要校验的正式契约。

这符合我们之前强调的**单一事实来源**原则。

## 3.2 完整的生命周期

```text
Candidate
    │
    ▼
Evidence Collection
    │
    ▼
Evidence Review
    │
    ▼
Admission Decision
    │
    ▼
Installation
    │
    ▼
Available for Binding
    │
    ▼
Call Certification
```

任何环节不满足条件，都不能自动进入下一个环节。

还需要允许撤销准入、停用安装和证据失效。例如，当 Provider 实现或 Primitive 契约发生变化时，原有证据不能自动继承到新的版本上。

原始卷宗中的 `admitted=false` 可以保留为历史信息，但不应该再被视为当前正式准入状态的权威来源。

`check_completeness` 则最好逐步重构为真正的证据完整性检查，而将“该卷宗必须属于未准入候选”的约束移到候选阶段专用检查器中。

**证据是否完整，与该证据所对应的 Primitive 是否已经准入，在逻辑上是两个独立的问题。**

# 四、非空 effects 应该如何处理？

这是五个问题中最具有研究价值的一个。

目前 `link_primitives()` 将非空 effects 作为独立门禁，即使输入已经确定为 `list[list[int]]`，仍然无法通过绑定。

这种设计适用于早期原型，但不能作为通用 Primitive 系统的最终策略。

因为我们希望 Primitive 表示的是具有一定抽象能力的行为，而不是仅仅表示纯数学函数。

## 4.1 从「无效果」转向「效果可验证」

原来的策略大致相当于：

```python
if primitive.effects:
    return UNKNOWN
```

未来应该增加一种独立的效果策略：

```python
result = effect_policy.verify(
    declared_effects=primitive.effects,
    evidence=evidence,
    context=call_context,
)

if not result.is_verified:
    return UNKNOWN
```

但这绝对不意味着只要 effects 被声明就能通过认证。

需要区分：

| 效果属性 | 含义 |
|---|---|
| Declared | 效果已经声明 |
| Supported | 系统具备表达和处理这种效果的能力 |
| Verified | 有充分证据支持对应的效果契约 |
| Permitted | 当前调用环境允许这种效果 |
| Bounded | 效果范围可以得到有效约束 |

只有已声明是不够的。其余属性也必须根据具体认证策略和调用环境得到满足。

而且，有界不一定意味着具有固定的执行次数或有限的运行时间，也可以意味着效果被限制在某个对象、资源、状态空间或者操作协议中。

## 4.2 以 `chain.from_iterable` 为例

```python
from itertools import chain

source = [[1, 2], [3, 4]]
iterator = chain.from_iterable(source)

next(iterator)
next(iterator)
```

这里存在不同阶段的行为：

| 操作 | 语义效果 |
|---|---|
| 创建 `iterator` | 建立迭代器及其状态，不立即遍历所有元素 |
| 第一次 `next()` | 按需拉取输入，推进迭代状态 |
| 第二次 `next()` | 继续推进同一个迭代状态 |
| 遍历结束 | 进入耗尽状态 |
| 输入迭代过程发生异常 | 异常可能在后续拉取时才暴露 |

关键在于：**Primitive 的创建行为与它返回对象的后续行为是不同的。**

如果契约只描述：

```text
list[list[int]] → Iterator[int]
```

即使类型完全正确，也无法完整表达该 Primitive 的行为。

至少在语义层面，还需要能够描述：

- 立即发生的效果与延迟发生的效果；
- 返回对象所引用或共享的状态；
- 调用后续操作时的状态转移；
- 异常发生的条件及阶段；
- 尚未履行的义务如何传递给后续操作。

例如，概念上的状态转移可以是：

```text
             next / yield
         ┌────────────────┐
         ▼                │
Created ──────► Active ───┘
                  │
                  │ input exhausted
                  ▼
               Exhausted
```

这里只是简化的状态机示意，不是 `chain.from_iterable` 的完整正式契约。

尤其需要注意，即使输入类型被限定为 `list[list[int]]`，也不能仅凭类型断言不存在共享状态问题，因为列表可能被其他引用修改。

因此，我认为正式策略应该是：

> 允许已经被系统理解、被证据支持、且满足当前调用环境约束的效果，而不是简单地允许所有已声明的效果。

如果当前的 BIR/BCS 只能记录这些效果，却不能正确传播、跟踪和检查它们，那么正式认证仍然应该返回 UNKNOWN，而不是依靠准入记录强行通过。

# 五、Translator 与 Validator 应该如何分工？

文档中一个很严重的问题是：Validator 在 unsupported 路径中调用 `certify()`，却忽略认证结果，即使将其 mock 为 PASS，最终仍然是 UNKNOWN。

这个问题需要修复，但我不建议简单地改成：

```python
if certify(call).passed:
    return PASS
```

因为 unsupported 节点可能缺少正常调用节点所具有的结构、参数、类型以及语义信息。

**正确的方式是让已经正式安装的 Primitive 根本不进入 unsupported 路径。**

## 建议的数据流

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

各组件的责任应该保持清晰：

| 组件 | 职责 |
|---|---|
| Translator | 将源码转换成结构化 IR，识别正式 Primitive 调用 |
| Resolver | 确定调用实际指向哪个定义 |
| Linker | 绑定契约、Provider、类型及调用环境 |
| Certification | 根据证据和策略检查具体调用 |
| Validator | 综合结构、类型、效果、义务和认证结果 |
| Runtime Adapter | 执行操作，并在必要时履行运行时检查义务 |

这里尤其不能只根据函数名称判断它是不是正式 Primitive。例如，名称相同但实际指向另一个定义时，不应获得正式契约绑定。

Translator 和 Resolver 可以查询同一个正式安装注册表，但是 Translator 不应自行决定认证通过与否。

对于旧的 unsupported 路径，可以允许它通过正式解析机制尝试重新构造一个完整的 Primitive Call，然后重新走正常校验流程；如果无法重新构造，就继续保持 UNKNOWN。

这样既修复了认证结果被忽略的问题，也不会建立一个绕过正常校验流程的特殊通道。

# 六、E1、E2、E3 与准入的关系

目前 `chain.from_iterable` 已有有限轨迹证据，但状态转移覆盖尚不完整，也没有运行 E3 等价证明。chatgpt-formal-stateful-installation-gap-20261205.md

我建议不要简单地将证据等级映射为准入权限，而是建立**证据能力与准入范围之间的对应关系**。

| 证据 | 能够支持的结论 | 不能直接支持的结论 |
|---|---|---|
| E1：有限轨迹 | 已观察的轨迹满足契约 | 所有可能的轨迹均满足契约 |
| E2：状态转移覆盖 | 特定状态与转移获得了验证 | 状态模型一定完整 |
| E3：IR 等价证明 | 在证明假设下满足等价关系 | 超出证明假设的环境仍然等价 |

例如，如果未来允许一个 Primitive 仅在受限输入域中使用，那么准入记录就必须明确该范围，Linker 和 Validator 也必须有能力检查这个范围。

不能因为它在某个精确输入域中获得 PASS，就推导出它对任何合法 Python Iterable 都能获得 PASS。

这里还存在一个需要明确的规格问题：

**PASS 究竟表示形式化证明成立、有限证据检查通过，还是满足当前工程准入策略？**

这三者并不等价。

我建议认证结果至少能够区分证据等级、认证范围、依赖假设、未解决义务和最终 verdict，不能只保留一个 PASS。

# 七、建议的修改顺序

不建议针对 `chain.from_iterable` 单独编写特例，而是将其作为第一项有状态 Primitive 的通用安装机制验收案例。

| 阶段 | 修改内容 | 验收目标 |
|---|---|---|
| M1 | 分离证据、准入与安装记录 | 建立完整生命周期 |
| M2 | 建立统一认证分派机制 | 正式支持不同认证策略 |
| M3 | 建立效果策略检查器 | 支持受控的非空 effects |
| M4 | 修改 Translator、Resolver 和 Linker | 已安装 Primitive 进入正常调用路径 |
| M5 | 修改 Validator | 正确处理认证结果及后续义务 |
| M6 | 迁移原型阶段的测试与发布检查 | 保留所有安全不变量 |
| M7 | 使用 chain 进行端到端验收 | 验证正式安装、认证、调用和拒绝机制 |

原来类似 `test_no_candidate_is_registered_or_admitted` 的测试也不应该直接删除，而应将其升级为生命周期不变量测试。

例如，需要保证未准入的候选不能被正式安装、证据摘要不匹配时不能认证、未知效果不能绑定、超出准入范围的调用不能通过、被撤销准入的 Primitive 不能继续使用，以及原有无状态 Primitive 的认证结果不发生回归。

# 八、是否需要修改 v0.8.6 的核心设计？

我认为目前还不需要推翻核心设计。

| 组件 | 是否需要调整 |
|---|---|
| BIR | 暂时保留，检查其状态与效果表达能力 |
| BCS | 暂时保留，检查契约与义务传播能力 |
| Primitive 概念 | 不需要改变 |
| Primitive Library | 增加正式安装及生命周期管理 |
| Certification | 增加策略分派 |
| Validator | 扩展效果、状态与义务检查 |
| Data Factory | 使用正式安装机制，不应自行决定准入 |

不过，如果后续发现 BIR/BCS 无法表达延迟效果、对象身份、共享状态或者跨调用义务，那么就不再是单纯的工程接线问题，而是需要补充正式协议语义。

这一点仅凭当前问题报告还无法确定。我没有检查实际源码和完整规格，因此上述接口、数据结构及开发阶段都是架构建议，而不是已经验证可行的代码修改方案。

# 九、最终设计决策

我建议采用以下原则：

> **Primitive 可以具有状态，可以具有非空效果，也可以具有延迟义务。正式使用的前提不是消除这些复杂性，而是系统能够表达、验证、约束并正确处理这些复杂性。**

具体而言：

- **认证：**统一 `certify()` 入口，正式化独立的 Stateful Certification 策略。
- **安装：**证据卷宗、准入决定、安装记录相互分离。
- **转译：**已安装的 Primitive 进入正常结构化调用路径，不进入 unsupported。
- **效果：**从要求 effects 为空，发展为根据认证策略检查效果是否可验证、可约束。
- **安全：**保留失败关闭原则，缺少必要证据或语义处理能力时继续返回 UNKNOWN。

这个问题实际上暴露了行为模型从**静态函数组合系统**走向**能够处理有状态行为的程序推理系统**所必须跨越的一道门槛。

如果仅仅为了提高数据工厂的转译覆盖率而绕过它，未来产生的训练数据很可能无法正确反映程序的真实行为。反过来，如果这次能够建立通用机制，未来生成器、迭代器、上下文管理器、资源对象等 Primitive 都可以在这一基础上逐步扩展，而不必每增加一种有状态操作就重新修改整个认证系统。