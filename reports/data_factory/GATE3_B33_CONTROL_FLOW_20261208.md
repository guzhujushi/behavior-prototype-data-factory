# 门3 B3.3：受限控制流与跨调用义务（2026-12-08）

结论：源码绑定的独立协议分析已实现，15 项新定向、16 项账本、14 项 Profile 回归通过；实际自编程序的 if、for/break、普通函数传参与内部返回、受限内置异常及重抛均有 CPython 对照。**B3.3 批准范围内验收通过。** 新上下文只给出当前受限协议分析结果，不授予准入、安装、E3 或 W5 结论；正式正常 call 的消费者及当前授权集成由 B3.4 完成。

## 1. 改动与依据

新增 [protocol_analysis.py](../../behavior_proto/protocol_analysis.py)，实际消费 B3.1/B3.2 账本及规则；[validator.py](../../behavior_proto/validator.py) 新增显式可选 `protocol_context`，将 `P4.CONTEXT` 与分析结果放入真实报告，先加入该检查再计算 FUNCTION.LOCAL。默认缺省不运行新分析，不覆盖原 unsupported、FUNCTION/EFFECT/EVIDENCE 聚合标准。

| 能力 | 文件、符号及原文证据 |
|---|---|
| 源/IR 绑定 | `Analyzer.__init__` 重用 `elaborate_reverse` 和 `stateful_certification.bind_calls`；非原 canonical bundle 或严格合法投影即 `source/bundle correspondence missing`，不接受模型自填的节点/Primitive 名称。构造身份依据既有解析器 `pending_primitive`，推进依据解析到的 `builtins.next`，不按后缀或试点名特判。 |
| 域授权 | `authorize(input_domain, domain_approvals, bundle=bundle, source=source, observed=environment())`；root 参数缺外部授权即 `root parameter domain not externally authorized`，不凭类型注解授信。内部普通函数只继承实际调用者的受信参数事实。 |
| 分支关联 | `Path` 将 values 与 Profile 共同复制；`branches` 用值 origin 的谓词身份 fork，完整 world/别名/状态随路径保存。没有先把变量指向与游标状态分别并集再选有利组合。 |
| for 固定点 | `for_loop` 使用待检查队列和 `state_key`，状态、值域、guard、效果、义务、活动异常均进入键；标量循环携带拓宽至类型，回边投影本轮条件，效果去重。只在队列穷尽时完成，超过 max_loop_states 则 UNKNOWN，不用固定展开次数宣布证明完成。 |
| 耗尽与 break | 循环控制的 StopIteration 分支成为正常完整循环出口；break 直接保留当时 Profile，不执行 drain。`loops[].exit_states` 将 exhaustion/break 分开记录，不把含 break 的全部 normal completion 说成耗尽。 |
| 函数传参/返回 | `invoke` 传递同一个 Reference 能力及完整 Profile，调用内推进对调用者可见；内部返回沿原 reference，不重新分配。进入/退出普通调用更新 continuation owner，并保留原证据节点。 |
| 异常义务 | `Completion('exception', …)` 携带当时完整 Path；内置异常、匹配 handler、异常后的继续推进及活动异常重抛不重置游标。只允许固定受审内置异常；任意用户对象协议、异常对象绑定或 finally 失败关闭。 |
| 外部逃逸 | root 返回游标或 callable 时 `external object/callable escape has no consumer contract`；内部返回并继续消费可通过。没有为了返回正例放开外部逃逸，也不强制所有局部游标必须耗尽。 |
| 定义/身份保护 | 通过 symtable 的 local 集合拒绝未初始化局部遮蔽，拒绝模块导入/函数重绑定、默认值/装饰器/动态注解求值、捕获闭包、递归或超深调用。解析器不执行 source、Provider 或任意用户模块。 |
| 预算和不完整证据 | source/step/path/call-depth/loop-state/literal-bit/Profile 预算显式参数化；超预算 UNKNOWN。中途失败保留当时可获得的义务，标 `obligation_inventory_complete=false`，不把不完整枚举写成义务已解除。 |
| 验证器接线 | `validate` 校验 `ProtocolContext.check`，将 context identity 纳入版本依赖；`P4.CONTEXT` 在对应 FUNCTION.LOCAL 计算前发出。`effective_view[target].protocol_analysis` 保存结果，默认无上下文没有此字段。 |

本项不重写 `Value`、Heap 或原有类型/聚合口径；状态仍在独立上下文，不塞入类型。新普通函数分析是源绑定的受限语义解释，不是执行输入 Python 函数。实际源码程序进入该分析路径，B3.4 再将已证明节点与正常正式调用消费者接线，不能将本项额外旁证误写成已完成那一步。

## 2. 准确支持范围

支持直线赋值/返回、有限 if/else、精确局部游标上的普通 for、break/continue、受审普通函数（无递归、无捕获闭包、无默认参数或动态模式）、内部对象返回，以及受限内置异常/handler/重抛。基础表达式限当前实现的精确整数运算、简单比较、字面量与局部引用。

未知调用、写入/一般堆逃逸、外部对象返回、while 不变量缺失、finally、异常对象绑定、动态签名、star/keyword/nested-call 参数、并发/重入/GC/任意动态对象协议等均 UNKNOWN。普通 builtin list 的独立 for、非本 Profile 的外部迭代器和其他外部调用并未被本分析器普遍支持；旧 Kernel 的这些能力保留，但不能凭它们替换本项缺失的协议证明。完整原试点闭环仍不是本项交付。

## 3. 独立对照、变异与测试修正

新增 [test_protocol_analysis.py](../../tests/test_protocol_analysis.py) 15 项。Oracle 只执行测试中明确自编、有限的纯 fixture 源码，通过真实 CPython/stdlib 取得值与异常；生产 Analyzer 从不 exec 源码、导入输入模块或运行 Provider。没有使用 H1–H20 或冻结 20 开发任务。

- 对照覆盖同对象别名、独立构造、分支别名关联、完整循环后耗尽、提前退出后继续推进、参数推进、内部返回同对象、跨调用 ValueError 后继续推进、StopIteration handler 和重抛。
- 负对照在隔离 Analyzer 副本注入“返回丢失引用”和“break 强制耗尽”，分别导致 UNKNOWN 或丢失本应存在的正常分支，测试能够检出；正确版本与 CPython 实际值一致。
- 首轮 13 项中 12 通过、1 失败：外部逃逸 fixture 声明 int 却返回 iterator，实际先出现接口矛盾 FAIL。将该**新自编 fixture**改为未声明返回类型，保留“外部逃逸 UNKNOWN”精确断言，没有改生产规则或放宽断言。
- 新增预算证据 fixture 初选 step=7，预算在构造前耗尽，故没有已创建义务；改为 step=12，让预算在构造后耗尽，仍精确要求 UNKNOWN、库存不完整及非空部分义务。没有把空库存算作通过。
- 修改 [test_protocol_state.py](../../tests/test_protocol_state.py)：仅新增 1 项相同 guard、相同义务 ID、不同 owner 的预算合并回归，既有断言不变。同步修正 [protocol_state.py](../../behavior_proto/protocol_state.py) `join` 的汇总键，加入 alternative 序号，防止不同 owner 被覆盖。原报告更正已追加，不重写历史全文。

## 4. 验收数据

| 检查 | 当前结果 |
|---|---|
| 新控制流定向 | 15/15，0.224 秒，OK |
| 账本回归 | 16/16，0.137 秒，OK |
| Profile 回归 | 14/14，0.007 秒，OK |
| 全量常模 | 542 项，1049.341 秒，OK (skipped=1)，退出 0 |
| 全量 -O | 542 项，1058.365 秒，OK (skipped=1)，退出 0 |
| D1 | 10/10，33.081 秒，OK，退出 0 |
| D2 | 6/6，16.531 秒，OK，退出 0 |
| d1-d2 目录 Oracle | 6/6，0.719 秒，OK，退出 0 |
| 冻结检查 | 完整双模含冻结检查，0 违规；未使用过期 verify_release |

原始日志见 [checks/](gate3-b33-20261208/checks/)，最终代码指纹见 [implementation-manifest.json](gate3-b33-20261208/implementation-manifest.json)。本项新增 15 项控制流测试及 1 项账本回归，实际全量由 526 增至 542，唯一跳过仍是 DF_T21（datasets/pyarrow 未安装）。本轮全量未中断。

## 5. V01–V18 追踪

| V | 本项结果及保留范围 |
|---|---|
| V01 | canonical 源/bundle、Primitive/next 解析身份与 context token 对照；正式安装身份由 B3.4 |
| V02 | 直线及分支对象、参数/返回 reference 不重新分配；循环多实例无法强更时 UNKNOWN |
| V03 | 实际构造/推进/耗尽节点连接 Profile 阶段事实 |
| V04 | 同对象别名、独立对象、来源 may-share 规则实际消费；未知干扰拒绝 |
| V05 | for worklist、正常耗尽与后续重复 next 对照通过；任意 iterable 不支持 |
| V06 | break/continue/return、受限异常出口保留；finally/复杂退出拒绝 |
| V07 | 固定内置异常及跨调用后状态对照通过；用户协议任意异常未支持 |
| V08 | 普通函数实参、内部返回、继续推进、continuation owner 保留；外部逃逸与捕获闭包拒绝 |
| V09 | 谓词/状态/别名关联、有限固定点与预算 UNKNOWN；一般 while/不收敛拒绝 |
| V10 | root 域必须外部授权；不以注解或模型 JSON 授权 |
| V11 | 局部只读源码约束、未知调用/写入拒绝；并发/重入/GC 仍不支持 |
| V12 | context 源、bundle、域、环境变化拒绝；当前准入/撤销消费者由 B3.4 |
| V13 | 带节点、对象、阶段、owner 的实际程序轨迹与异常义务保留；预算不完整明确标记 |
| V14 | 实际 Validator 显式上下文与默认缺省对照；正常 Primitive call 消费者由 B3.4 |
| V15 | 默认模式无新上下文，不替换旧 unsupported/聚合规则；由全量双模回归 |
| V16 | 通用引用/状态核心继续复用，无试点名特判，不要求第二候选准入 |
| V17 | 不变 Context、版本和域 authority 绑定；Adapter/正式恢复一致性由 B3.4 |
| V18 | 自编程序独立 CPython 值/异常对照及变异检出；不是独立全域 E3 或 W5 |

## 6. 对 BIR/BCS 机制的改动

核心 wire、版本、类型构造、算子、coverage 和聚合公式均不变。增加独立源码验证上下文及 `P4.CONTEXT` 机械检查，生效时不遮盖 UNKNOWN/FAIL；新增实现文件纳入实现摘要，避免旧证明继承新实现。无默认自动启用，未修改正式配置、catalog/provider/pins、准入/安装/导出数据。

## 7. 测试改动清单与下一步

新增控制流测试 15 项、已有账本测试新增 1 项；Profile 与其他原测试均未改，无新增跳过、删除或放宽断言。B3.4 随后复用 B2 当前 registry，将正常构造调用、节点凭据、阶段 proof、撤销/失效、Adapter 与恢复真正接线；本项不提前勾该项，也不解除 M7 BLOCKED 或开始 C1。
