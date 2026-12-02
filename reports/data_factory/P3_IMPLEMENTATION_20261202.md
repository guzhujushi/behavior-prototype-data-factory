# P3 原型实现记录

基线 69be281；独立分支 fix/p3-identity-membership-20261202。对应规格及迁移方案见 [P3_SPEC_V086_DRAFT.md](P3_SPEC_V086_DRAFT.md)。本文件只记录原型行为，不宣告正式协议发布。

## Identity

[identity_membership.py](../../behavior_proto/identity_membership.py) 独立声明实验 identity/not_identity，验证后 [lowering.py](../../behavior_proto/lowering.py) 发出原生 is/is not，绝不映射为 eq。Shape 校验两个参数，默认教师 OPS/schema 集合不扩大；引用扫描接受实验名，但语义验证默认 UNKNOWN。

`semantic_kernel=True` 时分别求值操作数并检查局部引用证据：None 单例、同一已解析 symbol、两个直接新 list 构造。返回类型 bool 不表示已知关系；引用证据不足仍有独立 `P3.IDENTITY UNKNOWN`，并阻塞原有行为门控。Value/alias 的位置有时仅表示可达性，因此不把 get_item 或两个不同 symbol 的相同位置自动当作相同对象。重复执行的新分配仍 UNKNOWN。操作数自身的未知绑定或动态调用也保留义务。

P2 分支 fcf2fb9 的 binding_state 模块已只读核对，未合入或复制。当前没有 Heap/ObjectRef/Cell 可用，未实现跨定义/调用引用传输、生命周期检查或可信实例证据入口。后续必须与 P2 的实际引用记录而非字符串标签对接，并重新核验别名、环境、闭包实例；可能需要重做 identity_relation 的保守适配层。

## Restricted membership

反向翻译 API 增加默认 False 的 `semantic_kernel` 参数；Data Factory 既有实验语义路径显式传 True。仅对 int/str 常量 needle 和同类型常量元素组成的 list/tuple 字面量建立逐处证明，发出既有 eq/or/not；空序列用 False。证明保存在 translation/analysis artifact 的 membership_proofs，包含 function、源 span、精确输入值/类型、效果、共享状态排除、理由及完整展开。切片时同步过滤证明。

默认反向翻译仍将 is/in 保留 UNKNOWN。闭合成员表达式在实验翻译后已经是普通合法 eq/or/not wire；对这个显式交付的展开 bundle，既有验证器可照常检查旧算子，没有额外虚构的通用 membership verdict 或运行时协议。源 artifact 钉死翻译开关，guarded patch 回放读取同一开关，并保留原有接口保护。验证器实现指纹和 CLI semantic_revision 都包含新增模块，防止旧证据缓存命中。

名字、输入参数、混合类型、bool/None、调用、嵌套元素、iterator、自定义 contains/eq 都不展开。当前范围比“所有精确标量容器”窄，没有凭注解或用户自报类型扩大可信域。没有通用成员算子、foreach+eq 通用替换或结果缓存。

## 验证范围

新增独立测试覆盖四个最小反例、字面量正负 Oracle、默认开关、重复分配/可达性歧义、结构参数错误和源回放。完整运行结果及试点、361 扫描见 [P3_IDENTITY_MEMBERSHIP_20261202.md](P3_IDENTITY_MEMBERSHIP_20261202.md)。P3.3 仅有 [待审材料](P3_GENERAL_MEMBERSHIP_REVIEW_20261202.md)。

未变更 Runtime/Scorer/冻结协议、coverage/gates、Primitive 准入、教师默认行为。没有执行任意来源代码或默认表达式获取静态事实；测试执行的代码仅为本测试明确构造的受控 fixture。未启动生产或训练导出。
