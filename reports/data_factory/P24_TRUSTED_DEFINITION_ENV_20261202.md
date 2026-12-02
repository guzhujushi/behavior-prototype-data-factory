# P2.4 Trusted Definition Environment：实际验收报告

状态：**机制已实现，真实包接入仍 PARTIAL**。独立分支 fix/p24-trusted-definition-environment-20261202，基于 P2 fcf2fb9；未合并/推送，未引入新正式 BCS/BIR 字段。

已交付：[最小设计与兼容迁移](P24_DEFINITION_ENV_SPEC_20261202.md)、[实现说明](P24_DEFINITION_ENV_IMPLEMENTATION_20261202.md)、[独立测试](../../tests/test_p24_definition_environment.py)、[环境分析器](../../behavior_proto/definition_environment.py)。不需要通过新增正式协议字段绕过本轮审批边界。

## 通用能力与反例

审批只授权分析文档中的源码和约束，不直接产生语义 PASS。分析复用可信输入域 digest 外部审批根、现有 Prelude/Profile/Elaborator、P2 Heap/ObjectRef/Definition、签名及调用绑定。对象用保留的抽象 token 及实际 Heap 引用表示，位置与序列号仅作溯源。

测试覆盖：批准的 object() 抽象分配；未审批、缺依赖、object 或 builtin 模块别名遮蔽；默认省略与显式 None；定义后重绑定；模块实例隔离；多个别名；源码/环境/Profile/约束变化失效；未知初始化不执行、不假定成功；无关默认义务下 ValueError 独立建立；默认路径与门控不变。新增负例覆盖前置未知初始化路径和完整模块中的 ValueError 遮蔽、函数重绑定、其他函数的 global 写及显式 builtins 写不会被切片遗漏。

## 用户验收项逐条映射

下列测试位于同一[独立测试文件](../../tests/test_p24_definition_environment.py)，不使用函数名特例。

|验收项|独立验证|
|---|---|
|1 批准的 object 抽象分配|test_approved_object_allocation_retains_actual_abstract_token_and_provenance|
|2 未批准不授信|test_unapproved_prelude_never_yields_trusted_state|
|3 缺依赖 UNKNOWN|test_missing_name_and_module_dependency_stay_unknown|
|4 object 遮蔽|test_shadowed_object_and_module_alias_do_not_use_builtin_rule|
|5 省略引用定义对象|test_omission_preserves_definition_default_explicit_none_does_not|
|6 定义后重绑定|test_rebinding_after_definition_keeps_old_default_and_new_global；独立 native Oracle|
|7 模块实例隔离|test_module_instances_never_merge_and_aliases_share_same_reference|
|8 多个别名|同上，确认 ObjectRef 和实际保留 token 关联|
|9 版本/源码失效|test_source_runtime_constraints_and_profile_changes_invalidate_evidence|
|10 未知初始化不执行|test_unknown_initialization_never_runs_and_invalidates_default_facts|
|11 ValueError 独立绑定|test_valueerror_binding_is_independent_of_unresolved_default|
|12 冻结及 coverage 不变|冻结文件与 coverage/gates AST 审计、全量常规模/-O、D1/D2|

另有供给链路、依赖/容器、前置未知路径、完整模块遮蔽与函数重绑定测试；[源回放集成脚本](p24-definition-environment/verify_supply_chain.py) 验证审批不从 artifact 自授信。

## first 前后对照

[重现脚本](p24-definition-environment/verify_supply_chain.py) 使用实际 more-itertools **11.2.1** 的 first 函数源切片，在全新 Store 下分三种证据边界检查。[完整结果](p24-definition-environment/first-results.json)、[逐项对照](p24-definition-environment/first-comparison.json)。

|证据边界|context-obligation|BIND.DEFAULT|ValueError 构造器绑定|非 PASS 数|coverage|
|---|---|---|---|---:|---|
|P2 fcf2fb9 原始基线|保留|UNKNOWN|未建立|14|0/16|
|P2.4 当前，无环境供给|保留|UNKNOWN|未建立|14|0/16|
|真实包完整文档，未获具体来源审批|保留|UNKNOWN|未建立|15|0/16|
|明确批准的自有最小程序，first 函数源码不变|自然消除|PASS|自然建立|10|0/16|

真实包 pending 行多一项 DEFENV.ANALYSIS UNKNOWN 是显式审批义务，不代表行为退化。自有最小程序行是独立集成 fixture，**不是实际包环境验证通过**，不能将该结果移植到真实包。它证明有充分、可重放的源码及环境证据时，context-obligation 和默认引用能由通用分析自然解决，且 ValueError 不被身份缺口拖累。

原 P2 [同源基线证据](p24-definition-environment/p2-first-baseline.json) 与本轮源摘要一致。真实包记录为 [first-real-environment-pending.json](p24-definition-environment/first-real-environment-pending.json)，包含 more.py、recipes.py、父包初始化源码及各自摘要、语句位置和环境约束。用户批准的是设计方向，尚未给这份具体文档/约束签发来源审批；本轮没有伪造 reviewer 或批准 digest。另附[未授信的初始化语法清单](p24-definition-environment/first-pending-initialization-inventory.json)。实际包还有 frozenset 调用、导入及初始化路径等超出本阶段规则的内容，即使后续只批准来源，也不能自动认为它们已验证。

定义/调用环境的对象证据单独验证：定义一次保存默认引用；省略参数在两次 activate 中引用同一对象；模块重绑定后 globals 是新对象而默认仍为旧对象；独立 native fixture 给出相同行为。真实 first 还未获得可接受的模块实例、默认和调用 globals 证据，因此保持 UNKNOWN。未经批准或其他版本的文档不能复用对象事实。

first 还保留 TYPE.INPUT、迭代元素/状态、返回类型、纯 Identity（P3 分支未合入）、效果和独立验收等义务。本轮没有追求 first 非零 coverage；没有缩小参数实际输入域来伪造通过。

## 细粒度解析与保护

已确认原 context-obligation 会使 Profile.resolve 全局短路。现在有独立 builtins 稳定性和遮蔽检查证据时，ValueError 等名称可独立解析；缺默认对象仍有独立 UNKNOWN。完整模块中的名称写入同步进入切片遮蔽检查。未知初始化可能修改 builtins 或函数 defaults 时不提供这项信任，不删除相关义务。

Validator 独立重分析、绑定 source hash/函数 AST/签名；审批状态不直接转换为默认对象、输入域或行为 PASS。guarded patch 使用外部 approvals 回放；[集成日志](p24-definition-environment/first-integration.log) 对应重跑证明已审批的精确回放一致、无批准回放被拒绝。无源码执行、无通用模块 import、无新 Primitive 准入。

## 回归与冻结

|检查|最终结果|
|---|---|
|独立 P2.4 测试|16/16，常规模和 -O 均通过|
|P2.4/P2/反向 AST/反向语义/kernel 定向回归|80/80，常规模和 -O 均通过|
|全量常规模|381 项：380 通过 + 1 既有 DF_T21 parquet skip，952.765 秒|
|全量 -O|381 项：380 通过 + 1 同一 skip，960.742 秒|
|D2|6/6|
|D1 + teacher trials|10/10|
|冻结审计|0 违规，coverage/gate_status/gates AST 不变|

证据：[常规模全量](p24-definition-environment/full-tests.log)、[-O 全量](p24-definition-environment/full-tests-opt.log)、[独立测试](p24-definition-environment/p24-tests.log)、[-O 独立测试](p24-definition-environment/p24-tests-opt.log)、[定向](p24-definition-environment/targeted.log)、[-O 定向](p24-definition-environment/targeted-opt.log)、[D1/D2](p24-definition-environment/d1-d2.log)、[审计](p24-definition-environment/frozen-audit.log)、[最终实现指纹](p24-definition-environment/implementation-pins.json)。

全量最终运行覆盖了函数/global 重绑定与显式 builtins 写入的最终修复。较早的中间运行被新一轮取代，不作为最终成功证据。

冻结 Runtime/Scorer/协议和开发任务、coverage/gate_status/gates 均不改。旧 bundle 默认不迁移；证据钉死源码/依赖、环境、Profile、实现指纹和审批文档，变化即重验。没有执行正式训练导出或批量任务。

## 剩余阻塞

实际包的具体来源/环境约束审批缺失；其相关初始化行为还需独立建模或提供可审查证据，不能仅加 approved 标签。本实现限定确定性常量/名称/字面量/object 分配；一般导入初始化、动态默认、装饰器/注解执行、完整调用 globals 装载器仍未实现。若后续需把对象环境引用持久化进正式 BCS，应另提最小字段、语义、兼容迁移并等待单独审批。
