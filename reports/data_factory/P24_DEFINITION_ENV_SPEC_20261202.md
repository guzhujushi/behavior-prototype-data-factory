# P2.4 最小设计与兼容性

批准方向的受限原型；不新增正式 BIR/BCS/Profile wire 字段，不改冻结版本号。新增 out-of-band definition_environment 文档和外部 digest allowlist，复用 input_domain.digest、Profile 环境指纹、Prelude 源分析、P2 Heap/ObjectRef/Definition 与参数绑定。该文档不是 bundle 自签的可信声明。

文档包含包/版本、模块路径、完整源码及摘要、语句位置、模块依赖、定义/初始化路径、Python/Runtime/Profile 指纹、内置和模块绑定/外部修改约束、审批和证据失效条件。来源批准仅允许分析，不推出模块初始化或函数语义 PASS。未建模调用、导入、动态绑定及相关初始化保持 UNKNOWN；不 import/exec/eval 来源模块。

支持常量、名称引用、容器字面量和已证明目标为 builtins.object 的零参数分配。抽象分配用 P2 Heap 中保留的实际抽象对象 token 及 ObjectRef，不能从位置字符串推断别名。同一模块实例共享引用，不同实例分离；定义时 defaults 保存引用，调用 globals 读取模块当前绑定。未知初始化可使相关模块/默认事实失效。内置稳定性证据只证明该名称，不消除 context-obligation。

兼容：未供给或未批准时保留原 UNKNOWN 路径；新增参数默认 None。验证器重新分析并绑定源 hash 与原签名，不接受外部传来的 PASS/对象事实。证据依赖文档、源码、Profile、Runtime、实现摘要；任何变化重新审批/分析。旧 bundle 不重写，旧报告钉版，缺环境文档的旧训练素材不继承新结论。不得正式导出或准入 Primitive。将来若需把环境引用写入正式 BCS，必须另提字段差异和迁移方案并等待审批。
