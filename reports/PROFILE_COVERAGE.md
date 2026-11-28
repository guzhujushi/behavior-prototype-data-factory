# CPython 3.12 Profile 范围

规则的条件、来源、版本及测试索引见 [python-3.12.json](../behavior_proto/data/python-3.12.json)。运行档位为 Linux x86_64 上的 CPython 3.12.14。

| 语义 | 当前精确支持范围 | 保守范围与行为测试 |
| --- | --- | --- |
| 绑定、LEGB | 函数槽、if/for 无块级作用域、分支合流与零次迭代；symtable 提供模块槽和闭包、nonlocal、global 的词法身份 | 运行值与晚绑定 UNKNOWN。复杂类、类 cell、注解作用域、推导式及闭包代码生成仍受限。实测原生闭包写回、模块写回和 UnboundLocalError |
| 对象与引用 | 局部稳定分配点、重绑定、append 分析、直接与潜在参数写、同/异分配点、参数 MAY_ALIAS | 未知堆位置、循环分配与逃逸合并保守。实测同一列表作为两个参数，以及两个独立列表 |
| 顺序与短路 | 生成 Python AST 继承原生求值次序；二元 and/or 返回操作数，闭合左值可机械确定返回的类型 | 静态效果保守检查两侧；布尔链暂不 lowering。实测除零分支、非布尔返回、`__len__` 回退和 `__bool__` 优先 |
| 算术和比较 | 精确 int 的加、减、乘、地板除、取模、取负、单次六种比较；保留 Python 的负数规则及除零异常 | 浮点、真除法、链式比较、动态重载依赖未解析，分析不可精确。测试对照 81 组整数并实测富比较的 `NotImplemented` 回退 |
| 属性、索引、迭代与 Callable | 精确 int 序列有限 foreach；可识别普通属性、索引、调用、未知迭代的协议边界 | 动态对象可能调用、抛异常和改变共享状态。测试真实 property/descriptor、索引、迭代及抛异常的 `__call__`。adapters/Primitive 的普通调用只静态链接 |
| 函数类型与优化 | AST 识别 sync / async / generator / async_generator；报告 CPython 版本及实际优化模式。通过 `compile` 检查语言语法边界 | 只有 sync 受限 lowering。和 `inspect` 对照；测试原生 assert 在 opt 0 抛异常、opt 1/2 省略，Profile 保守阻止 assert lowering |
| 类型 | 精确内置类型、list、可引用名义类型及 optional 表示和有限兼容性，未绑定类型 UNKNOWN | optional 输入仍无可执行域，Callable、union 和动态注解解释待扩展 |

基准往返模型是函数调用行为。模块初始化、import 行为、装饰和签名的执行副作用、反射和生成函数的元数据是额外边界。测试与 inventory 均报告真实范围。
