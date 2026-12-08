# 门3 B3.1：抽象引用与有限状态账本（2026-12-08）

结论：独立通用账本已实现，定向 15/15 通过，包含 1,296 条四步独立操作序列及两类错误实现变异对照。**B3.1 已通过批准范围内的完整验收。** 本项仅是结构与状态基础，不连接正式 Primitive，不声称 Python 协议、Iterator 正式认证、M7 或整个门3完成。

## 1. 改动清单与依据

新增 [protocol_state.py](../../behavior_proto/protocol_state.py)，对应 [B3 工单 §2](B3_WORK_ORDER_PLAN_20261206.md) 原文“先建立可独立验证的抽象语义基础，不连接正式 Primitive 使用”。没有修改 Value、Heap、Validator、核心 wire 或旧卷宗。

| 能力 | 文件/符号/原文证据 |
|---|---|
| 受信抽象引用 | `StateLedger.allocate`：`ref = Reference(next(self._counter), self._family)`；引用来自上下文内部计数器和 family token，不从源码 site、字符串或模型字段恢复；`_owns` 拒绝异上下文或无内部登记引用。fork 共享分配器，避免分支分配发生 ID 碰撞。 |
| 身份与状态分离 | `Reference` 仅保存 ordinal/family，`Cell` 保存 contract/states/single/valid；`World.bindings` 存符号→引用集合。`alias` 原文 `world.bindings[target] = world.bindings[source]`，没有复制状态 cell。 |
| 强弱更新 | `transition` 原文 `strong = len(refs) == 1 and cell.single`；精确单实例唯一目标使用新状态，否则将旧状态与新状态并集，不从相同源码位置推导运行身份。状态无有效依赖或事件缺转换时不返回 PASS。 |
| 两类依赖 | `World.data` 和 `World.consumption` 分开；`transition` 只使消费依赖失效，数据共享不引入共享游标。`invalidate` 使数据修改及其传递依赖保守失效。 |
| 有关联的合流 | `fork` 为每个 world 保留 guards；`join` 原文 `merged.worlds = [w.copy() for w in self.worlds + other.worlds]`，没有挑选有利状态或把分支别名、效果、义务拆散再并集。 |
| 预算 | max_worlds/max_objects/max_states 均可显式传参，有缺省值；对象/状态预算耗尽返回 UNKNOWN；world 预算耗尽保留所有状态上界、效果与带分支义务并失效，不丢弃其他分支来取得 PASS。 |
| 证据与义务结构 | `Fact` 保存 node/phase/owner/detail；`obligation/transfer` 保留来源，仅改变明确承担者。这里没有解除义务的 API，不宣称已实现跨函数履约。 |
| 上下文依赖 | `valid_context`：`analysis context dependencies changed` 时全局失效；这是结构有效性接口，不读取准入/安装或证明正式撤销语义。 |

## 2. 定向验收与独立性

新增 [test_protocol_state.py](../../tests/test_protocol_state.py) `LedgerTests` 共 15 项。最初 14 项基础版通过后，扩大同一序列测试至六类操作，环失效补查后为 15 项。操作字母表是 step_a、step_b、alias、allocate_b、invalidate_a、fork_join，长度 4，共 6^4=1,296 条；每一步检查 a/b 的状态及有效性，fork 两边保留相同预期，另有专门的分支关联正反例。

`test_exhaustive_sequences_match_independent_mutable_bit_objects` 的预期使用 Python 实际可变对象别名与整数 XOR 奇偶，不调用账本的转移表或更新函数生成预期。`test_mutation_controls_detect_alias_copy_and_accidental_cursor_merge` 在隔离对象中注入别名复制及错误复用引用：前者不再共享状态、后者错误共享游标，分别与未变异实现对照并被检测。没有修改生产规则取得通过。

两种不同契约为 two-position 的可往返切换与 resource 的 open→closed 单次释放，证明账本不依赖某个候选名或同一状态机改名。resource 的重复释放输出 CONFLICT；这不是 Python 迭代器已耗尽语义。共享数据与消费依赖测试分别验证失效方向；预算反例要求所有义务保留且整体 UNKNOWN。

依赖环补查：新增消费依赖 A→B→A 的反例，修正 `_invalidate_dependents` 的可达节点集合，使环回到起点时起点也失效。先前双模主动中断退出 130，日志保留 interrupted-*，不计通过；以修正后重新完整运行结果验收。

## 3. 验收数据

| 检查 | 当前结果 |
|---|---|
| 定向账本测试 | 15/15，通过，详见 targeted.log |
| 全量常模 | 512 项，1053.037 秒，OK (skipped=1)，退出 0 |
| 全量 -O | 512 项，1061.527 秒，OK (skipped=1)，退出 0 |
| D1 | 10/10，32.814 秒，OK，退出 0 |
| D2 | 6/6，16.088 秒，OK，退出 0 |
| d1-d2 目录 Oracle | 6/6，0.774 秒，OK，退出 0 |
| 冻结检查 | 完整双模含冻结检查，0 违规；未运行过期 verify_release |

原始证据见 [checks/](gate3-b31-20261208/checks/)。实际发现数由 B2 的 497 增至 512，仅增加本项 15 个测试；唯一跳过仍是 DF_T21（datasets/pyarrow 未安装），没有新增跳过；实现源码与 manifest 指纹逐项一致。

## 4. V01–V18 逐项追踪

本项只记录自身覆盖，不将未来项或拒绝反例冒充完整能力。

| V | B3.1 结果 | 仍待后续 |
|---|---|---|
| V01 | 引用外部伪造/异上下文拒绝 | 正式源/调用/安装身份由 B3.4 |
| V02 | 单/多实例、独立分配与强弱更新定向通过 | Python 控制流分配精度接入 |
| V03 | phase 来源字段保留 | Python 构造/推进阶段规则 B3.2 |
| V04 | 别名同 cell，数据/消费依赖分离通过 | 真实协议依赖识别 B3.2 |
| V05 | 未实现迭代耗尽 | B3.2/3 |
| V06 | 未实现控制出口 | B3.3 |
| V07 | 未实现 Python 异常；不将 CONFLICT 当异常协议 | B3.2/3 |
| V08 | 义务承担者结构转移通过 | 跨函数真实传播与履约 B3.3 |
| V09 | guards/world 关联、预算失效通过 | 真实 if/循环消费 B3.3 |
| V10 | 不实现 Python 输入域判定 | B3.2 |
| V11 | 显式数据/消费干扰失效通过 | 真实局部访问约束 B3.2/3；并发等仍拒绝 |
| V12 | 上下文 versions 变化使结构失效 | 与 B2 当前授权集成 B3.4 |
| V13 | 效果/义务 node/phase/owner 结构通过 | 正式 proof 消费 B3.4 |
| V14 | 未接 Validator | B3.4 的真实接线及移除钩子负对照 |
| V15 | 默认核心机制未修改；由全量回归验收 | 后续语义接入仍须兼容 |
| V16 | 两种不同契约及操作序列通过 | 更广 Profile；不要求第二候选准入 |
| V17 | fork/join 内部结构对照通过 | Adapter/恢复 B3.4 |
| V18 | 序列及变异预期独立，不执行用户代码 | CPython 协议对照 B3.2；W5 聚合另验 |

## 5. 对 BIR/BCS 机制的改动

无。只新增内部 API，不新增 wire 字段/算子/核心 IR 或协议版本，不将状态塞入类型，不改 coverage 与聚合标准。B2 正式门禁、历史 admitted=false 与 M7 BLOCKED 均不改变。本项未写 Store、准入、安装或正式数据，没有教师/网络/付费 API 调用或正式导出。

## 6. 测试改动清单

只新增本项 15 个测试，没有修改已有测试，没有新增跳过、删除或放宽断言。六类操作的预期与变异检出均按上述范围执行，不把固定有限状态枚举称为任意 Python 程序证明。

## 7. 下一项

本项完整验收并提交后进入已批准的 B3.2，加入精确内置 list[list[int]] 的局部构造、推进、耗尽、别名与干扰规则及独立 CPython 对照。B3.3 控制流与跨调用义务、B3.4 正式消费者各独立验收。

## 更正记录（2026-12-08，B3.3 复核）

原“预算耗尽保留所有义务”的表述对**相同 guards、相同义务 ID、不同承担者**的合流不成立：
[protocol_state.py](../../behavior_proto/protocol_state.py) `StateLedger.join` 原键为
`summary.obligations[(world.guards, identity)] = fact`（历史实现 2bbc2b9），后一 alternative 可能覆盖前者。
B3.3 已改为 `(alternative, world.guards, identity)`，新增独立回归同时断言两个 owner 均保留且整体 UNKNOWN。
原 512 项双模结果仍是当时真实运行，但未覆盖本次新反例；不能用历史绿色证明该反例原先正确。
修正与完整验收见 [B3.3 报告](GATE3_B33_CONTROL_FLOW_20261208.md)。
