# v0.8.6 P2.0–P2.3 规格修订草稿（待单独审批）

不修改当前 BIR/BCS/Profile/Primitive 冻结版本常量。本草稿提供显式 semantic_kernel 实验路径，不批准 P1/P3/P4。

## P2.0 对象、引用、实例与证据

静态源码位置仅是分配来源，不能作为运行对象身份。每个被明确授权的定义阶段产生独立 Definition 实例，包含所属 Heap、定义事件、作用域、环境证据、默认参数对象引用与捕获 cell。Heap 内引用必须指向实际保存的对象记录，记录包含来源、分配事件、生命周期、状态轨迹和证据；未知对象不分配虚假已知身份。
引用比较复用 resolve.alias 的三值关系；只有同 Heap 同分配记录才 MUST_ALIAS，同一次已知执行的不同精确可变分配才 NO_ALIAS，缺来源或未知绑定 UNKNOWN/MAY_ALIAS。跨 Heap 或被释放引用不可据字符串比较。调用输入可能别名，必须按同一实际对象登记，而非每个参数假造新对象。
Cell 为实际可共享的存储单元，捕获保存同一个 cell 对象，写入在同一 cell 可见。每次函数调用建立新 activation；同 activation 的兄弟闭包共享 cell，不同 activation 的 cell 不混淆；闭包引用使 cell 超出外层调用继续存活。所属 Heap 持有证据窗口中的强引用；显式释放 Heap 后不可再使用。任意 GC/finalizer 时点不在本阶段模型内。

## P2.1 function.signature

可选字段 signature = {parameters:[{parameter:符号ID,mode:posonly|positional|kwonly|vararg|kwarg,required:bool,default?:对象ID}], definition:{scope:字符串,environment:literal-only|lexical|UNKNOWN}, objects:{对象ID:默认表达式描述}}。
参数顺序与 params 精确一致，模式顺序遵守 Python 绑定顺序（vararg 放在 kwonly 前），可变参数不 required、不得有 default；普通参数 required 与 default 互斥。绑定先区分省略与显式 None，再按真实模式绑定；多值、未知关键字、位置过多、缺必需参数均拒绝，posonly 名字可被 **kwargs 接收而不绑定位置形参。
调用点保存按 parameter ID 的绑定、来源 explicit/default/variadic、定义实例及 activation。参数包本身是 tuple/dict，不得直接套用元素标注为其类型；没有精确 pack 守卫时保留 UNKNOWN。inspect.Signature 只处理已构造的声明和值，不执行源码或默认表达式。

## P2.2 definition-time default

objects 条目 = {source,span:[line,col,endline,endcol],scope,expression,status,effects}。expression 为递归 literal wire：const/list/tuple/dict（键值对列表）/set（const 仅为 int/bool/str/None，其他值 UNKNOWN），或 binding:符号名，或 unknown:原因。状态 literal/UNKNOWN；binding 保留未知身份。不会因 source 文本像 object()/属性访问而执行它。
只有 literal-only 且具有外部授权证据的显式定义阶段可分配默认对象。字面量构造器为受限 Python builtin，不 eval/exec 源码。跨调用复用定义实例内的实际引用；重新执行定义创建新实例及新的可变默认对象。未知 sentinel 保留 binding，不替换为 None。未知表达式保留副作用/异常义务。
BCS→AST 从结构化字面量生成默认 AST，拒绝 unknown 和未经确立的全局 binding；不复制源码文本执行。词法已绑定 default 可保留外层名字引用，在原嵌套定义位置读取。

## P2.3 closure 与 composition

嵌套函数仍存 BCS/BIR 索引，闭包字段 closure = {parent:父函数ID,captures:[{local:本地free符号ID,outer:父符号ID}],nonlocals:[本地free符号ID]}。不得因索引中存在条目就在模块顶层执行定义。
BIR define_function = {id,op,target,function} 在原控制流位置执行定义；invoke 表达式 = {expr:"invoke",callee:表达式,args:[],keywords:[{name:字符串,value:表达式}]}，不支持动态 *args/**kwargs 展开则保留 UNKNOWN。它们是既有 Function Composition/Scope 的原型序列化，不是 Primitive 准入。
闭包 lowering 保持嵌套 AST 和 nonlocal，交由 Python 创建真实 cell；不以静态 ID 模拟共享状态。静态 Validator 只证绑定和词法关系，不凭捕获类型宣称运行环境、生命周期或迭代状态已证明。捕获的 Iterator 和生成器恢复依赖 P1；P2 不加入相关类型或 yield 驱动语义。

## 三值门禁与层次

语法错误/悬空引用/错误调用 FAIL。结构确定且可判定的绑定规则在 kernel 下 PASS；未知定义环境、未知默认值、可能别名、回调及未建模生命周期 UNKNOWN。默认路径对新增语义保持 UNKNOWN。不增加 identity/membership 算子，不放宽 compatible 的既有 named 规则，不修改 coverage/gates。
标准 normalize 的 sparse 保留扩展，既有 semantic 投影不支持新字段；Validator 必须从已通过 shape 的 sparse 重新挂接 signature/closure（记录为版本化扩展），不得静默丢弃后授予 PASS。正式 normalizer 晋升另审。

## 版本迁移与训练钉版

旧 bundle 无 signature 时保持旧 params 语义；新 bundle 的 signature/closure/define_function/invoke 不能交旧消费者，需明确 kernel 实验路径。不得删除新字段再伪称无损迁移。重新翻译产生新 bundle/Store/验证报告，旧训练素材继续按原版本和摘要读取，不能重标 PASS。
正式发布须分别审批 BCS 结构、BIR composition 原型 wire 与 Python Profile 绑定规则版本。训练保存必须钉住 BIR、BCS、Profile、Primitive 的版本与内容摘要、验证器 commit、kernel 开关、输入域授权、默认定义环境/证据及源码/bundle 摘要；定义实例的运行状态轨迹单独记录，不能用源码位置替代。P2 不启动正式导出，不更新冻结常量。
