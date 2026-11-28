# 原型表示与增量设计

| 稀疏位置 | 含义 |
| --- | --- |
| `version, profile` | `prototype-0.2` / `python-3.12`，兼容读 v0.1 |
| `bcs.defaults, modules` | 任务默认及模块通过 `parent` 形成的默认链 |
| `bcs.classes, traits` | 属性定义，可选 `extends` 引用，同级冲突失败 |
| `bcs.functions` | 唯一接口、作用域、类型、参数和符号槽 |
| `bcs.types` | 结构化类型注册表，函数接口可用 `{"type_ref":"TypeID"}` |
| `bcs.contracts` | 原子契约定义以 ID 索引，`scope` 绑定函数，函数用 `contract_refs` 引用。旧内联契约继续可读 |
| `bcs.resources` | parameter 资源以符号 ID 绑定，file/network/database 可表示后触发拒绝。函数 `writes` 引用资源 |
| `bir[fid]` | 有序结构化操作和数据接线。符号绑定可更新，原地突变独立记录。语句位置 ID 来自函数与源码跨度 |
| `source_map` | AST 机械提取的文件、起止行及 UTF-8 字节列，列从 0 起 |
| Primitive 数据 | L0 接口、契约及效果，独立 provider 版本及证据，L1 body 只引用接口 |

规范化按固有语义、局部显式、Class/Trait、最近模块、Task、Profile 组织来源。普通属性的覆盖和约束的合取是独立机制。同级冲突阻止进入实现。Profile 性质 UNKNOWN 不会被缺省值替换。有效视图在 BCS 符号和类型定义之上构造；原始输入快照不受修改视图影响。

作用域的原型取值流仍使用函数级绑定槽。分支取必定有值的交集，循环考虑零次和进入循环前已有绑定的类型稳定性。列表位置区分绑定槽、分配点和参数。静态 `read_locations` 按可能接触到的对象位置做保守记录；`write_locations` 含可能别名。已知共享写必须有声明和来自调用方的授权。文件、网络与数据库请求仍受边界阻止。

覆盖口径为顶层函数体递归的语句和表达式，排除赋值目标 Store Name；签名、装饰器、注解和模块初始化在分母外，嵌套定义及其位置仍计入。原始 syntax mapping 和经 gate 核准的 coverage 分开。Python lowering 只从结构化 IR 构造 AST，再由 CPython 编译检查。往返运行仅针对项目自带 fixture。

与 Core v0.2、Behavior IR v0.1 中正式字段的对应关系仍为 BIR 表达有序操作、BCS 定义一次符号与接口、Primitive L0/L1 共享语义锚点。Runtime v0.1 的 C1–C5 在本原型中体现为局部结构/契约/证据检查，小型门槛作为后续完整事务输入。更多兼容和缺口见 [SPEC_GAPS.md](reports/SPEC_GAPS.md)。
