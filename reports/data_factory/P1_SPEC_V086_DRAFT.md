# v0.8.6 P1 类型规格修订草稿（待单独审批）

本草稿仅供 semantic_kernel 实验实现，不晋升冻结 BIR v0.2、BCS v0.1、Primitive v0.2，不改变版本常量。

## Wire 与作用域

新增单键类型：`iterable:{element:T}`、`iterator:{element:T}`、`generator:{yield:Y,send:S,return:R}`、`type_var:"T"`、`union:[T,D]`。字段必须精确匹配；子元素递归为合法类型。不引入 Any。
Union 至多 16 个不同成员，只接受 builtin/list/optional/这三种迭代能力及 type_var 的有限结构；不接受 named、type_ref 或 unknown 成员。嵌套展开，以规范 JSON 的字典序排序去重，单成员折叠，None 与其他成员组合转为 Optional。非法或无法确定的构造返回 UNKNOWN。

类型变量声明在函数级分析上下文的 declarations 映射，名字须为合法标识符，约束为一个合法类型（UNKNOWN 表示尚未确立约束，不是 Any）。不得跨函数共享 bindings。P1 提供显式声明/替换接口，不新增 P2 signature 字段；wire 有效性只检查语法，未声明变量不可实例化。调用点由调用者提供通过独立参数匹配得到的绑定；不从期望返回类型反推输入。返回点仅替换已绑定变量，未绑定、未知约束或不满足约束均 UNKNOWN。自动泛型调用绑定留 UNKNOWN。

## 相容与合并

既有 named 规则原样保留：同 id 递归 base；不同 id 的 base 任一 UNKNOWN 则 UNKNOWN，否则 FAIL；named 对其他类型 UNKNOWN。与 4e449c0 两处 FAIL→UNKNOWN 对齐，不改 coverage。
未知或未实例化变量相容结果 UNKNOWN。Iterator/Iterable 元素协变；Iterator 可作为 Iterable，Generator 可作为 Iterator/Iterable（yield 类型）。反方向 FAIL。Generator 对 Generator：yield/return 协变，send 逆变。所有必须条件均 PASS 才 PASS；任一确定 FAIL 则 FAIL，其余 UNKNOWN。类型能力不证明效果或协议安全。
实际 Union 每个分支都须被期望接受；期望 Union 任一成员接受即可；无 PASS 但有 UNKNOWN 则 UNKNOWN。实际分支混合成功失败时 FAIL（存在确定反例）。旧 Optional 分类保持不变。
同形迭代类型合并递归元素；Generator send 不同则 UNKNOWN，避免错误协变。不同形式合并退回 UNKNOWN；只有显式关联返回构造有限 Union，未知事实不构造 Union。显式 Union 的冲突分支保留。

## Profile 与状态边界

foreach 在 kernel 下传播三种迭代能力的元素，但能力本身不证明 exact 内置对象，也不授予 TYPE.ITERATOR PASS。自定义协议回调、借用输入、延迟执行、异常和效果仍 UNKNOWN。精确内置 list/tuple/str 仅当元素域递归精确时可报 PASS。协议处理在 Validator 的 kernel 分支；kernel_control 仍只负责控制流，不接管协议。
next(it) 的类型为元素 T；next(it,d) 为规范化 Union[T,D]。这只是静态正常返回事实，不准入 Primitive，不消除 StopIteration/效果义务。
Generator 调用类别为 Generator[Y,S,R]；spec.returns 继续为 body_return_type，即终值 R。send 恢复、close、throw、终值调用点贯通、共享推进与耗尽的执行验证均 UNKNOWN。类型中不放状态字段。

exact_domain_type 的现有 exact-builtin-task-domain 边界保持 builtin/list/optional。Iterator/Iterable/Generator 无法仅凭能力类型证明 exact 实现与初始状态，必须等 P2 状态及独立协议契约，不授信。Union 需逐分支运行时 guard 与授权文档版本扩展；本阶段未完成这些条件，仍不授信，而不是类型相容失败。

## 迁移方案与版本保证

旧 bundle 无需改写；旧训练素材保持原规格/Profile/Primitive/验证器版本及原内容摘要。新 wire 旧验证器会拒绝，因此只能在显式 kernel 实验路径消费；不得自动重标旧数据 PASS。重新翻译须生成新 bundle、Store 与验证报告，不覆盖原报告。正式发布前须分别批准 BIR 类型语法及 Python Profile 修订版本。
训练保存清单必须包含 BIR/BCS/Profile/Primitive 版本与内容摘要、验证器 git commit、semantic_kernel 开关、输入域授权摘要及源码/bundle 摘要；缺一不得宣称可复现或正式训练可用。P1 不改正式导出流程，生产仍暂停。与 P2 共享上述类型语法，但不新增 signature/绑定字段；P4 准入另审。
