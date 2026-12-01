# 待审最小规格提案（均未实施、未自动批准）

这些提案不修改当前正式 BIR v0.2、BCS v0.1、Primitive v0.2。当前代码只输出既有类型语法与正式已有算子的原型 wire 实现。新增算子参数的原型序列化不视为正式协议版本变更；以下新增类型、对象/参数状态模型则必须先审批。

## P1：Iterator / Iterable / Generator 与类型变量、受限联合

状态：**BLOCKED_BY_SPEC / BLOCKED_BY_APPROVAL**。

当前 `named(id, base=UNKNOWN)` 仅保存类别，不提供迭代元素、状态或关联返回约束。不得把 Iterator 的 base 填成 list 冒充协议，也不得把 UNKNOWN 当成 Any。

建议审查的最小类型语法（示意，不是当前合法 wire）：

```json
{"iterable": {"element": {"type_var": "T"}}}
{"iterator": {"element": {"type_var": "T"}}}
{"generator": {"yield": {"type_var": "Y"}, "send": {"type_var": "S"}, "return": {"type_var": "R"}}}
{"union": [{"type_var": "T"}, {"type_var": "D"}]}
```

需同步确定类型变量的定义/作用域/实例化及 Union 规范化、相容性规则。`T | None` 现已能用既有 Optional 表示，不属于本提案新增 Union。不能因 approve Iterator 就默认 approve 任意 Union、Any/top 或所有第三方协议。

Python Profile 必须区分：调用返回对象、惰性读取时点、迭代元素、next 的异常/终止、生成器最终值、send 的值和共享迭代状态。验证须保留借用输入、读写效果与逃逸后的环境义务。

最小验收：nested-list 输入的 flatten 返回 Iterator[int]；next(iterator, default) 给出 T/D 关联；生成器入口与最终 Return 不混淆；未知元素不获得全类型 PASS；自定义协议可能执行回调时保持相应效果与证据义务。

## P2：参数绑定、定义时默认对象与闭包实例状态

状态：**BLOCKED_BY_SPEC / BLOCKED_BY_APPROVAL**。

当前原型 BCS 参数只是 symbol ID 列表，不能描述 Python 的调用形态及定义时对象；现有 Profile defaults 是属性继承，不是 Python 参数绑定。

建议在正式 function context 中审查 `signature`，至少包括：parameter ref、positional-only/positional/keyword-only/variadic 模式、required/omittable、默认对象引用与 definition-site scope/environment。对象状态必须具备“定义一次、多次调用共享”的实例身份；默认对象不得在调用入口重新构造，也不得用 `None` 代表省略。

默认表达式保留 source/BIR ref 与副作用、异常义务；只有确定性且获授权的定义阶段才产生对象事实。未知 `_marker` 保留符号引用及未知身份。可变默认值、模块重绑定、闭包 free/cell 的引用别名及实例寿命需要明确的实例状态模型；不能用新的字符串 ID 假装实现共享 cell。

嵌套函数和一般函数调用本身是正式已有 Function Composition / Scope 能力，当前 flat 原型实现仍不完整，不应全部误标为正式规格缺口。但 chunked 的捕获迭代状态、参数绑定与生成器生命周期还依赖 P1/P2；单纯把内层 AST 提到顶层不能解决。

最小验收：f() 与 f(None) 不等价；调用次数不改变默认对象创建次数；默认列表跨调用共享；posonly/kwonly 错误调用被拒绝；闭包多个实例和共享 cell 不混淆；未知定义环境不获 PASS；不执行任意源码/default 来取得静态事实。

## P3：身份关系及一般成员协议

状态：**BLOCKED_BY_SPEC / BLOCKED_BY_APPROVAL**。

建议单独审批纯身份操作（例如 `identity`、`not_identity`），定义其为对象身份关系而非 `__eq__` 协议。需要与对象引用及实例状态模型一并确定。

一般 membership 还涉及 `__contains__`、迭代、身份快捷路径及 equality 回调顺序，不能作为 identity 的附赠能力。精确标量/容器的某些 membership 可用已有 foreach/branch/comparison 证明并展开；这是进一步的原型实现工作，不自动要求新增正式算子，也未在本轮伪称全部实现。

最小反例：两个值相等但不同身份的列表；具有副作用的 `__eq__`；sentinel 与显式 None；共享迭代状态。当前 `is` / `in` 继续保留未决义务，绝不改写成不等价的 equality。

## P4：必要 Primitive 候选准入（与 P1–P3 分开）

状态：**BLOCKED_BY_APPROVAL**。

详见 [primitive-candidates.json](primitive-candidates.json)。候选包括 chain.from_iterable、iter 的普通及 callable/sentinel 形态、next、partial、islice 和固定源码版本的 take。它们不在当前 core seed 的可绑定正式 Provider 集合中。legacy Runtime 的局部 provisional 扩展不构成这些候选的全局正式准入。

审查应逐个确认真实目标、版本、契约、异常时点、惰性行为、读写权限、输入状态及独立证据。批准类型语法不等于批准 Primitive；批准一个 Primitive 也不自动批准其他候选、recipe、任务或 50 任务生产。

## 建议审批边界

可分别批准、要求修改或拒绝 P1、P2、P3 和每个 P4 候选；不得以“整体通过工单”代替具体协议/准入决策。当前分支保留 UNKNOWN，等待这些决策，不合并 main、不启动生产。
