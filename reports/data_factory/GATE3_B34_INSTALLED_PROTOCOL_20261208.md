# 门3 B3.4：正常调用、效果接口与当前授权（2026-12-08）

结论：B3.4 的源码绑定正常 call、实际协议消费者和当前授权复核已实现；87 项定向回归通过。全量常模与 -O 各 558 项通过，D1/D2 及冻结检查通过；B3.4 批准范围内验收通过。**隔离正例仅 formal=False；真实正式准入/安装新增 0，真实独立 E3 正例未运行，chain admitted=false、M7 BLOCKED。** B4/W5、原始 flatten 闭环和 C1 不计本项完成。

## 1. 改动清单、符号与原文证据

依据 [TODO](../../TODO.md) B3.4 与 [四阶段工单 §5](B3_WORK_ORDER_PLAN_20261206.md)，复用 B2 的唯一安装有效性来源，不改正式 wire。

| 改动 | 文件 / 符号 / 原文证据 |
|---|---|
| 受信桥接 | [protocol_installation.py](../../behavior_proto/protocol_installation.py) `_verified`：`context.check`；`project_protocol_calls`：`caller must review any new domain hash`。只将精确源绑定构造投影为现有 normal call，重用旧 bind_calls 复核整个投影；不自动批准变更后的任务域。 |
| 上下文快照 | 同文件 `InstalledProtocolContext.live`：`protocol installation context not minted by trusted bridge`、`protocol context requires stateful installation strategy`；`bind_protocol_context` 将 bundle/域/定义环境保存为不可变字符串，凭据由 B2 bind_call 产生。 |
| 语义认证 | 同文件 `certify_protocol`：`source-bound closed protocol proof with current installation authorization`；返回 scope、levels、assumptions、terminals obligations、effects、types、contract、node、formal 等字段，既有 Validator 读取当前契约、错误、效果及正常返回类型。 |
| 证据门禁 | 同文件 `certify_protocol`：`reviewed independent E3 protocol equivalence absent`、`pinned independent E3 proof/Oracle incomplete`、`call bounds not proven inside reviewed finite E3 scope`。正式模式不能只填 E3 complete 标志；须钉住独立 proof/Oracle 记录、有限域及环境。 |
| 分派/绑定 | [primitive_semantics.py](../../behavior_proto/primitive_semantics.py) `certify` 分派 stateful 到 `certify_protocol`；[primitive.py](../../behavior_proto/primitive.py) `link_primitives`：`never override a contradictory input type`。FAIL 的实参类型不被源上下文覆盖；旧种子分派保持原有约束。 |
| 真正消费 | [validator.py](../../behavior_proto/validator.py) `FunctionCheck.protocol_ready/protocol_expression`：`installed-protocol-consumer`；normal ctor 仍经 `PRIMITIVE.LOWER`，advance/function 读取实际站点 certificate，异常进入 `note_error`，无正常后继时停止该路径；受信循环通过 `P4.LOOP` 消费。 |
| 引用与撤销 | 同文件 `primitive_reference` 从显式当前 registry 读取声明，不修改全局 CATALOG；`validate`：`registry changed during validation; fresh proof required`。每次新认证和协议操作重查 live，期间变化追加 P4.AUTHORIZATION UNKNOWN，旧对象/凭据/缓存不豁免。 |
| 源/结果完整性 | [protocol_analysis.py](../../behavior_proto/protocol_analysis.py) `ProtocolContext.check` 校验 `_result_digest` 和 `definition_digest`，不能修改 result 字节后复用 token；当前定义环境审批摘要必须仍在 allowlist。 |
| Adapter | [validator.py](../../data_factory/adapters/validator.py) `ValidatorAdapter` 显式传入 `protocol_context`；直接入口、Adapter 和从同一受信源码重新构造的 context 对账，撤销后均重新拒绝。 |

没有自动加载默认 registry，没有新增第二套准入库，没有执行用户 source/Provider 或读取外部 Oracle 源作为预期值。生产 E3 接口只校验外部受审材料的引用、完整性与声明覆盖，不产生/独立评审该材料的数学充分性；真实证据仍是独立门禁。

## 2. 实际支持范围及未完成项

B3.1–B3.3 已实现的精确内置 list[list[int]]、封闭只读作用域、单线程协议，在显式上下文和有效安装记录下接入。Provider 仅接受当前 CPython 3.12 Profile、无未处理依赖和 `source-context:` 身份；其他 Provider 依赖 UNKNOWN，不能把依赖列表当成依赖已安装。

正式有限 E3 域须有可证明 literal_bounds；只有参数 list[list[int]] 类型授权而缺少有限界，不得到正式 E3 PASS。此限制不是一般无限输入或任意迭代器的证明。未知调用、递归、闭包捕获、外部逃逸、finally、并发/重入/GC 等仍沿前序规则拒绝；不凭拒绝正例宣布对应通用能力完成。

本项完成验证器/认证/绑定的调用接线和效果接口；未做实际 Provider 执行、代码生成或生产 Runtime 端到端 smoke，旧 lower 对新有状态上下文保持失败关闭。受限程序 CPython 独立观测来自前序自编 fixture，不能代替正式安装后的运行验收、独立 E3 或 W5。`EVIDENCE.INDEPENDENT` 保持 UNKNOWN，隔离通过不能使最终正式验收通过。

## 3. 测试改动与修正披露

新增 [test_protocol_installation.py](../../tests/test_protocol_installation.py) 16 项：正常 call 的 scoped proof、raw unsupported 隔离、active 但撤销、错节点/源/bundle/缺 context/伪造凭据、版本与依赖变更、直接/Adapter/重新构造一致、投影域重审与当前授权、完整循环和 break、正式 E3 标志不足拒绝、禁用真实消费者负对照、缺省可选 registry、显式引用与 CATALOG 隔离、当前定义环境授权、验证中途撤销、未支持 Provider 依赖、缺失/矛盾结果字节。

- 首批定向 11 项有 1 项失败：只查询静态 CATALOG 导致显式有效安装声明仍 REF.BODY FAIL。修复实际 `primitive_reference` 消费当前 registry，新增专属回归；未改静态种子或断言来掩盖。
- 后续 16 项有 1 项失败：最初 fixture 想以独立定义环境注入 import，旧解析器不能解析该构造；同时带注解的定义也不在旧定义环境支持范围。最终 fixture 明确在所分析源码里 import，采用无注解函数，仍检查带审批定义环境的正例和撤回当前审批的反例。没有放宽解析器或删掉授权断言；该测试不声称新实现了任意 prelude 注入能力。
- 既有测试未删除、未放宽、未新增跳过；B2 原有“stateful protocol consumer”缺失拒绝断言继续通过。新机制只对新增显式上下文生效。
- 最终定向：87/87，41.074 秒，OK，含新 16、B2 26、账本16、Profile14、控制流15。日志见 [targeted-final.log](gate3-b34-20261208/checks/targeted-final.log)。

## 4. 验收数据

| 检查 | 实际结果 |
|---|---|
| targeted-final | 87 项，41.074 秒，OK，退出 0 |
| full-normal | 558 项，1065.543 秒，OK (skipped=1)，退出 0 |
| full-optimized | 558 项，1076.915 秒，OK (skipped=1)，退出 0 |
| d1-d2 | 6 项，0.844 秒，OK，退出 0 |
| d1 | 10 项，33.282 秒，OK，退出 0 |
| d2 | 6 项，16.893 秒，OK，退出 0 |

全量由 542 增至 558，仅新增本项 16 项；唯一跳过仍为 DF_T21（未安装 datasets/pyarrow）。完整双模含冻结检查，0 违规；未使用过期 verify_release。全量本轮未中断，所有测试期间实现摘要不变。

最终实现摘要见 [implementation-manifest.json](gate3-b34-20261208/implementation-manifest.json)，原始日志见 [checks/](gate3-b34-20261208/checks/)。

## 5. V01–V18 追踪（首期、拒绝、未来分别保留）

| 项 | 当前证据与边界 |
|---|---|
| V01 | 错节点/源/bundle/凭据负例拒绝；动态目标仍未来项 |
| V02 | 前序独立分配、弱更新和别名账本沿用；一般实例精度仍拒绝 |
| V03 | 当前构造、推进实际 certificate 消费，不以旁证替代 call |
| V04 | 继承同对象/独立游标/共享数据规则；更广共享协议未支持 |
| V05 | 完整 for 的 P4.LOOP 与耗尽后 next 消费；广域迭代仍未支持 |
| V06 | break 与 exhaustion 的出口分开；finally 仍拒绝 |
| V07 | 已证明内置异常进入 Validator raises 效果；任意用户异常拒绝 |
| V08 | 已支持普通调用/内部返回沿同引用；外部逃逸/捕获闭包拒绝 |
| V09 | 保留整体路径、固定点与预算 UNKNOWN；通用递归不动点未来 |
| V10 | 域投影后重新审批；授权撤回/摘要变化拒绝；有限正式 E3 与无限参数域分开 |
| V11 | 只读封闭访问约束；并发/重入/GC 的完整语义未实现 |
| V12 | 撤销但 active、旧凭据、版本替换、依赖失效和验证中撤销均有反例；跨进程在途工作流未来 |
| V13 | proof 保存 scope/levels/assumptions/obligations/effects；篡改结果 seal 失败，库存不完整不变成已履约 |
| V14 | 真正常 call/推进/循环消费者；禁用 protocol_expression 改变门禁结论，raw unsupported 不升级 |
| V15 | 无显式上下文保持旧路；无状态种子与历史演示回归；未安装候选拒绝 |
| V16 | 前序两种契约/引用核心复用；无候选名特判，不要求第二候选正式准入 |
| V17 | 直接/Adapter/重新构造 context 一致；域、定义环境、依赖变更后拒绝 |
| V18 | 独立 CPython fixture 对照与变异证据沿用；本项传递效果/义务接口，完整独立 W5 仍未完成 |

## 6. 对 BIR/BCS 机制的改动

正式 wire、版本、类型构造、schema、冻结种子/Provider/pins、coverage 口径和 EFFECT/FUNCTION/EVIDENCE 聚合公式均不变。新增显式源绑定 Python 内部上下文，投影只使用既有 normal call 形状；P4.ADVANCE/P4.CALL/P4.LOOP 与 epoch 检查补充机械证据，UNKNOWN/FAIL 与独立证据不足仍保留。新实现文件纳入实现摘要以防继承旧缓存。

没有修改 configs/.env、网络或付费配置；没有生成正式任务、调用学校教师、正式导出、修改 H1–H20 或冻结开发任务；所有安装记录只存在 unittest 的临时隔离根目录。

## 7. 下一步

B3.4 和 B3 工单按本报告完成回填；门1剩余晋升证据按队列逐项补齐，门2/W5 独立证据及 B5 实际准入/安装保留各自门禁。本项不以工程机制通过代替候选晋升、用户 G4 决定或正式生产批准。
