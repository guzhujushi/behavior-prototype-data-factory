# P4 原型实现记录

从 main 69be281 创建 fix/p4-primitive-admission-20261202；不含 P1/P2/P3 分支。

elaborate_reverse 新增默认 false 的 semantic_kernel 参数；reverse() 中既有 ValidatorAdapter 已显式开内核，本分支在同一 reverse() 的 elaborate_reverse 调用点也显式开。直接调用默认行为不变。

有原始导入及受信 stdlib 对象身份、明确单位置参数的 chain.from_iterable 被记录为 pending_primitive。输出仍使用已有 unsupported wire 义务，不生成未准入的 catalog call，不添加新 wire。阴影绑定、未知 chain、动态展开与错误元数不走该路径。

Validator 在显式内核上下文中对 pending obligation 调用现有 primitive_semantics.certify，并报告 PRIMITIVE.LOWER UNKNOWN；即便未来同名契约通过，unsupported 义务也不能升为 PASS 或变成执行路径。效果仍保守标记 possible_call、possible_exception、unknown_shared_effect。

正式 catalog/provider/pins 与 IMPLEMENTATIONS 均未改。提案仅在报告目录，不被运行时加载。canonical 路线不支持共享迭代状态/延迟协议，native 路线尚需独立规格；ir_equivalence 诚实保留 NOT_RUN。现有证据不能消除这个机制缺口。

孤立 flatten 源码没有 chain 导入，仍保留 name_unresolved；补原始依赖导入的同一函数到达 PRIMITIVE.LOWER UNKNOWN。若验收要求孤立版也消除 name_unresolved，则必须先有受信定义环境输入机制，不能猜名称或编造绑定。
