# P2.0–P2.3 原型实现记录

规格与迁移方案单独见 [v0.8.6 草稿](P2_SPEC_V086_DRAFT.md)。本分支以 `69be281` 为基线，不包含 P1 提交，不改变正式冻结常量。

## P2.0：实例、引用和 cell

新增 binding_state：受外部 evidence 参数授权的 Heap/Definition/Activation/ObjectRecord/ObjectRef/Cell。运行引用必须由所属 Heap 的实际对象记录支持；跨 Heap 不据序号判同一对象。登记同一实际输入对象复用记录，不会把两个可能别名参数强造为不同对象。状态由实际对象和值保存，不放进类型。

Definition 默认引用只在定义事件建立，Activation 不重建默认对象。父 activation 的实际 Cell 被多个子 Definition 捕获；捕获必须匹配指定父 activation 的词法 cell，不接受同 Heap 的其他实例冒充。父调用返回后 cell 仍由闭包及 Heap 持有，显式 Heap.release 结束证据窗口并拒绝后续访问。不模拟 GC 时刻或宣称支持任意 finalizer。

别名重用 resolve.alias；可能引用集合通过 Value/join 合并，得到 MAY_ALIAS，而不是虚构确定关系。静态嵌套调用按可重复执行上下文分析其分配位置，不以相同源码 ID 宣称跨调用 MUST_ALIAS。Heap 的真实引用与 native Python 闭包是实例证据，静态字符串位置不是。

## P2.1：signature 和调用绑定

以已有 SemanticTranslate.signature 脚手架为起点，新增 BCS signature。普通旧式函数可继续省略该字段以保持默认行为；出现模式、默认值或闭包时写入明确 signature。BCS params 顺序与新参数顺序一致，诊断保留原有描述顺序供旧消费者读取。

新 wire 经 shape 严格校验参数模式/顺序、required、默认对象引用、来源、span、闭包父子及自由变量名称。known literal 诊断为 LITERAL_DESCRIPTOR，不再称缺少冻结字段；未知表达式仍 UNKNOWN。已支持的 signature-obligation/parameter-binding-contract 删除，真实字段由 guarded patch 的保护接口覆盖，不允许靠删元数据消除义务。

inspect.Signature 绑定真实调用值，区分省略、None、posonly、kwonly、varargs/kwargs。针对 CPython 3.12 inspect.bind 对“默认 posonly 的同名关键字进入 **kwargs”的误拒绝做了独立对照处理，保留原关键字顺序。重复赋值、缺参、过多位置参及错误关键字拒绝。

Validator 只在 kernel 下发新增 PASS。能定位到实际词法定义的 invoke 记录实参与 parameter ID 的绑定并以当前捕获值分析同步调用；递归/动态目标及超过 4 层的调用保持 UNKNOWN。一般回调、外部未知 callable 并不因 invoke wire 获得可信契约。参数包的标注不能被当成整个 tuple/dict 的标量类型；现有输入域没有精确参数包守卫，故其输入验证保持 UNKNOWN。字面默认与声明类型独立比对，不以 default 缩窄参数域。

## P2.2：默认对象与 lowering

字面默认使用 const/list/tuple/dict/set 的结构化表达，不 eval/exec source。未经授权的分析阶段只描述语法和静态类型；Heap.define 的显式定义事件才通过受限 builtin 构造器产生默认对象。未知 Name、调用、属性保留表达式及环境/异常义务。

lower 由描述生成真实 AST 参数，保留 /、*、位置/关键字默认、可变参数；默认对象由 Python 的函数定义执行创建，跨调用共享。未知默认的全局环境不能被复制 source 文本绕过。标注假设只在显式调用 lower/validate 的 assume_annotations 参数下成立，不由 signature 自动取得。

## P2.3：闭包实例与组合

嵌套函数保存在 BCS/BIR 索引，define_function 保留原定义位置，closure 指向父作用域及 free/nonlocal 符号，invoke 指向实际词法 callable。lower 输出真正嵌套 FunctionDef 与 nonlocal，不在模块顶层创建伪共享闭包。

静态验证先检验子定义引用，再在同步调用的具体抽象绑定与捕获上下文检查函数体；返回值、nonlocal 类型状态和未处理异常传回调用者。无调用实例时不会提前执行子函数体，也不会把 CLOSURE.INSTANCE 的运行证据当成已提供（final UNKNOWN）。含生成器的 ret 定义可表示，但调用/恢复、yield、迭代推进依赖 P1，不在 P2 伪实现。

独立测试执行固定 fixture 的受验证 lowering：同一 activation 内 bump 两次共享 nonlocal，重复外层调用分别初始化；另以 Heap 的真实共享 Cell 验证外层返回后的兄弟闭包和不同外层实例隔离。捕获的同一个 Python iterator 由两闭包引用保留，next 的观察仅在独立测试中运行，P2 不准入 next 或解释生成器生命周期。

## 完整性、默认路径与版本

原 normalize 的 sparse 保留扩展；Validator 从通过 shape 的 sparse 挂接 signature/closure，再计算 function digest 和检查，不将丢失字段后的投影误报已支持。lower 读取完整 bundle。没有修改冻结 normalizer 文件。

扩展代码纳入 semantic implementation 指纹及 CLI replay revision。源码回放核对 signature/closure，patch 不可改变这两项受保护接口。实验语法不加入默认教师能力目录；默认教师 schema/工具行为保持原集合。冻结 Runtime、协议、Scorer、coverage、gate_status、gates 均未修改。

## 仍为 UNKNOWN 的边界

未知默认/模块环境、一般动态调用、动态 *args/**kwargs 展开、异步闭包、复杂递归、逃逸 callable 的完整返回类型/运行证据、参数包 exact 域、生成器生命周期和迭代状态验证不声称支持。Heap 是显式证据窗口中的受限实例模型，不替代任意 Python 执行器。
