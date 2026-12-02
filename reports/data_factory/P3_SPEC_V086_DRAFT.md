# v0.8.6 工作草稿：P3 规格修订（待逐项审查）

本稿先于实现编写，不修改冻结的 BIR v0.2、BCS v0.1、Primitive v0.2 版本常量，不代表发布或默认晋升。

## P3.1 语言无关身份语义

新增实验表达式 identity(a,b)、not_identity(a,b)，恰有两个操作数，按从左到右各求值一次。结果为 bool，关系仅为是否引用同一对象；不得调用 Equality 或 __eq__。否定操作只否定身份结果。类型表达能力，BCS 提供对象引用及状态证据，Python Profile 将它们映射到 is/is not；wire 结构的 IdentityError 与此无关。

确定的对象关系需要 P2.0 提供分配/绑定来源、定义或调用实例、引用关系、状态、生命周期和证据。本独立分支不复制 P2 Heap/Cell，也不把源码位置字符串当真实对象。暂时复用现有 Value/alias：仅两个直接新 list 表达式、同一已解析符号以及 None 单例可提供局部证据；Value 的位置也可能表示可达性，间接别名不能独自证明身份；重复分配、合流、未知默认或捕获对象保持 UNKNOWN。数值相等或相同类型不是身份依据。P2 合入后须审查跨调用、闭包和失效引用接口，存在返工风险。

## P3.2 受限成员展开

仅开放闭合字面量子集：needle 为精确 int 或 str 常量，haystack 为 list/tuple 字面量，所有元素为与 needle 同一精确内置类型的常量。每一处保存源 span、输入域、效果约束和完整比较展开证据。空集合为 False；否则按元素顺序构造 eq 的 or 链，not in 只在外层 not。不新增通用 membership 算子。

逐案证明义务：全部操作数是无回调常量，容器为无自定义 contains 的新鲜内置序列，无共享迭代状态，构造和读取无用户效果；这些精确域的 equality 是纯且总的，identity 快捷路径与 equality 在此域给出同一成员布尔结果。or 保留找到即停；无可观测的重复求值、回调异常或迭代异常。资源耗尽按现有原型的环境义务处理。混合类型、bool、None、名字、调用、嵌套对象、自定义容器和 iterator 一律 UNKNOWN；不能把这个证明推广到一般 foreach+eq。

## 分类及开关

反向翻译新增 semantic_kernel 显式开关，默认 False；实验展开仅在 True 下产生。Identity wire 的验证也须 True，默认 UNKNOWN。普通 eq 的既有规则不变。缺少身份/域证据为 UNKNOWN，不相容的已知类型可 FAIL；保持 compatible() 现有两处 FAIL→UNKNOWN 分类及 coverage 原门控不变。规格/Profile/Primitive 的正式版本发布及 P3.3 一般协议另行审查。

## 迁移与训练素材版本保证

旧 bundle 不自动重写、不把 is 迁移为 eq；原始源、旧 bundle、旧验证报告原样钉版。新实验表达式须重新翻译、验证并运行独立 Oracle，不能继承旧 PASS；关闭开关的旧消费者不能执行实验 identity。正式新版本号与 P2 接口合并后重新确认兼容性。

保存任何训练素材必须同时记录：企划工作稿内容 hash、BIR/BCS/Profile/Primitive 版本及内容 hash、验证器与翻译器 commit 和实现指纹、semantic_kernel 标志、source/bundle hash、域审批摘要、依赖版本、证据 provenance 和 Oracle 版本。任一依赖变化即失效重验，不能仅改标签迁移。本任务不生产正式训练导出。
