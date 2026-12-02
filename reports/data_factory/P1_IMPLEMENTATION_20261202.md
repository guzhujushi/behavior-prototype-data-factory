# P1 原型实现记录

本记录与 [规格草稿](P1_SPEC_V086_DRAFT.md) 分开；规格仍待单独审批。

- profile.py 是唯一 wire 校验入口，增加三种迭代能力、type_var、最多 16 成员的规范 Union。annotation_type 解析可信解析器实际解析出的 typing/collections.abc 对象，不执行源码。
- compatible 保留 named 和既有 Optional 分类，新增元素协变、Generator send 逆变、受限 Union 三值判断。未实例化变量始终 UNKNOWN。
- join_type 同形迭代能力递归合并；元素冲突退回 UNKNOWN；不同形式合并仍 UNKNOWN（保守，不自动创建 Union）。Union 显式构造用于 next 默认值。
- instantiate_type 提供函数局部 declarations/绑定的显式约束替换；不实现源 TypeVar 声明识别或自动泛型绑定，也不增加 P2 signature 字段。调用者必须提供经参数匹配证明的绑定。
- reverse_profile 将已有 element 事实接入 iterator/generator 类型，next 的正常返回类型关联独立于 Primitive。chain.from_iterable 仅在实际可信对象解析匹配后传播两层元素；不增加契约准入。
- Validator kernel foreach 传播协议元素，并保留 PY.DYNAMIC UNKNOWN 和 possible_call/exception/shared_effect。未知元素不获 TYPE.ITERATOR PASS。默认检查通过 type_compatible 对新增类型保留 UNKNOWN。
- 诊断的 type 保留旧 named 调用类别以兼容冻结独立 Oracle；新增 capability_type 保存新能力 wire，inferred.type 也保存新类型。bundle 的 spec.returns 使用能力 wire（生成器除外）。
- spec.returns 继续表达生成器体终值，调用类型独立存放。完整生成器 send/throw/close、共享推进与耗尽语义未实现；测试只验证不错误消除状态义务，并用独立 CPython chain 轨迹核对正常输出与耗尽。
- exact_domain_type 无改动：能力类型不能自证实现、状态或回调安全；Union 尚无分支 runtime guard 文档迁移，不授予受信域。
- 不改 kernel_control、冻结版本常量、Primitive 目录、Runtime、coverage/gates；无 API 调用，无生产导出。

## 仍需后续实现或审批

类型变量自动声明/推断、typed 未准入表达式到 Validator 的可信事实接口尚未实现；现有 unsupported 表达式仍产生 UNKNOWN，不能仅凭 translator 正常返回事实发 PASS。该接口不能通过假准入 Primitive 或给 unsupported 自证类型绕过。
P2 负责输入、绑定及状态证据，P4 负责逐个 Primitive 契约；本分支不能完成 flatten 行为闭环，不能声称全部最小验收通过。
