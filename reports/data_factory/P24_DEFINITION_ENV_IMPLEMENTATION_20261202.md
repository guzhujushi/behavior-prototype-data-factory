# P2.4 实现记录

基于 P2 fcf2fb9，独立分支 fix/p24-trusted-definition-environment-20261202；未合并 P1/P3，未修改正式协议字段。设计和迁移约束见 [规格说明](P24_DEFINITION_ENV_SPEC_20261202.md)。

## 供给链路

`definition_environment.prepare` 只生成 pending 文档；与可信输入域复用 digest 和调用者外部 allowlist 信任根。审批记录、包版本/模块、完整源码/hash/位置、依赖清单、顺序初始化路径、Profile/Runtime、builtins 和外部修改/重绑定约束全部进入文档摘要。命名空间包与有源码的包初始化明确区分；实际包需提供父包初始化源码。所有声明的依赖均被分析；未建模的相关依赖、循环、初始化和默认表达式保持 UNKNOWN。

`analyze` 不执行源码、导入源码模块或调用源码里的目标。它只解析 AST；零参数 object 调用目标须通过 module/import/重绑定检查以及 pinned builtins.object 运行时绑定检查。规则创建保留在 P2 Heap 中的 AbstractObject token，记录模块实例、位置和证据；字符串位置只是出处，不能单独证明身份。名称别名保留同一个 ObjectRef，模块实例之间使用不同 token/Heap。

常量、名称引用、list/tuple、受限 set/dict 字面量可供给事实。集合和字典键仅允许精确内置标量，防止执行用户 hash/equality。类型注解/装饰器、通用初始化调用和导入不在此第一阶段规则中。不能因 source approved 就假定这些行为成功。未知副作用清除可能被修改的模块和默认事实，未知定义路径阻止建立后续默认事实。初始化前缀中已知的事实不因无副作用的未决名称读取而整体删除，最终模块验收仍 UNKNOWN。

## 定义与调用

P2 Heap.define 增加 Python API 的 default_references 参数，先验证全部同 Heap、live 引用及索引，再保存到 Definition.defaults；不是新 BCS 字段。省略参数从该定义实例保存的引用绑定；显式 None 是另一绑定；随后模块重绑定不改变 defaults。调用 globals 从 Analysis.global_reference 的当前映射读取；源码内 global 写会撤销对应全局稳定性事实。当前不实现完整 Python 模块执行器或 first 的可执行全局装载器。

Validator 不接受外部对象或 PASS：每次从批准文档重新分析，再比较源切片 AST 和实际模块函数、签名及默认描述。只忽略切片移动造成的 span 偏移；表达式、参数模式、源码等仍须相同。BIND.DEFAULT 可通过独立建立的真实抽象引用解决，但不缩窄所有调用参数，不豁免 TYPE.INPUT 或 TYPE.DEFAULT。无环境/未审批/不匹配时继续原 UNKNOWN；默认 semantic_kernel=False 不消费环境事实。

## 细粒度 Profile、Elaborator 和回放

原 Profile.resolve 在 environment_obligations 非空时阻止所有名称解析，连 ValueError 也被阻断。现在只允许具有独立 pinned builtin 证据、未被模块或 global 写遮蔽的名称穿过该整体阻断；可能修改 builtins 的未知初始化不获这项证据。完整模块里的遮蔽名称、global 写及函数名重绑定同步到切片 Profile，防止因为切片省略赋值而误认稳定绑定；显式写入 builtins 的路径保留 UNKNOWN。

只有相关环境/初始化完全建立时，Elaborator 才消除环境型 context-obligation；类型、装饰器等其他义务照旧。一个默认依赖未解决时，ValueError 的独立绑定可以保留，但 context-obligation 和默认 UNKNOWN 仍阻塞最终验收。

Data Factory API、ValidatorAdapter 和源 artifact 传递文档，外部 approvals 单独传入；guarded patch 回放不从 artifact 自取批准状态。无审批的相同源回放被拒绝。新增模块进入 validator 实现指纹与 semantic_revision，文档及 approvals 进入版本依赖，变化后重新分析。旧环境分析快照不作为跨版本可复用 PASS。

## 测试及明确范围

16 项独立测试覆盖用户所列 12 类要求，另测未知前置初始化路径、完整模块遮蔽不能因切片而丢失。测试只执行明确拥有的 native fixture 作为独立 Oracle；生产来源仅 AST 分析。source 未执行的负例也验证未知初始化不会实际调用 os.system。

实际 first 包环境尚无具体来源审批记录；已提供 pending 完整文档，没有自行签发批准。另以保持 first 函数源码不变的、明确标注为自有最小程序的环境验证集成机制；该 fixture 不冒充实际 more-itertools 模块环境。结果及边界见 [验收报告](P24_TRUSTED_DEFINITION_ENV_20261202.md)。
