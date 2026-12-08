# 门3 B3.2：精确内置嵌套整数序列 Profile（2026-12-08）

结论：新版本 `nested-exact-int-v1` 局部规则已实现，定向 14/14、账本回归 15/15 通过，独立 CPython 事件/值/终止对照通过。**B3.2 批准范围内验收通过。** 当前为显式隔离分析规则，不授予任何 Primitive 准入或安装，不把规则测试称为正式有状态认证。B3.3 的真实程序控制流与 B3.4 正式消费者尚待接入。

## 1. 改动清单与证据

新增 [iteration_profile.py](../../behavior_proto/iteration_profile.py)；[protocol_state.py](../../behavior_proto/protocol_state.py) 仅新增 `StateLedger.clone`，复制独立 world 并保留受信引用 family/分配器，供正常/异常分支隔离使用。历史 `stateful_certification.in_domain`、历史宽域卷宗及 admitted 字段未改。

| 能力 | 文件、符号与原文证据 |
|---|---|
| 新精确域 | `INPUT = {'list': {'list': {'builtin': 'int'}}}`；`IterationProfile.guard` 先要求 `type(value) is list`、`type(group) is list`，再复用 [input_domain.py](../../behavior_proto/input_domain.py) `matches` 的精确内置类型谓词；bool、tuple、str、深层 list、生成器与子类拒绝且不执行其协议回调。 |
| 构造不消费 inner | `construct` 初始状态为 fresh 或 fresh:N，stage fact 原文 `no inner consumption`；构造只建立数据依赖与新游标引用，不推进协议状态。读取数据做运行域检查与消费 inner iterator 是两件事。 |
| 对象与数据分离 | 每次 `construct` 独立 `ledger.allocate(contract, initial, single=not repeated)`；数据依赖用另一个 `_DATA` 引用承载。provenance 仅是 may-share/失效索引，明确不是运行对象身份。参数增加 `param:*` 标记，避免把两个参数当作必不相交对象。 |
| 正常/异常分支 | `advance` 分别调用 `_branch(symbol, 'yield', …)` 与 `_branch(symbol, 'exhaust', …)`，返回独立 normal/exception Profile；空分支表示该结果不可行，不是假造一个正常返回。已耗尽对象只存在 StopIteration 分支，重复耗尽不重置。 |
| 未知长度 | `_contract(None)` 为 fresh/active/exhausted 的保守上界，正常产出与耗尽分别处理；只有 normal 分支返回 int 类型事实。它不声称知道参数的具体值或长度。 |
| 闭合字面量 | `_contract(size)` 使用有限剩余计数状态，原源码内明确给出的字面量才能附带精确值；值只在内部分析使用，`summary` 不输出字面量、运行输入或 Oracle。真实源码到此事实的绑定由 B3.3/4 负责，模型不能用本 API 自证源/IR 一致。 |
| 完整循环与提前退出 | `drain` 文档原文 `Only a proven normal, finite, read-only full loop may call this rule`；它只是显式规则，不能把 break 或未知循环自动当作耗尽。B3.3 的控制流消费者必须建立该前置条件。 |
| 干扰和异常后未知 | `interfere` 对可能共享数据传播失效；未知调用/空来源使整体 UNKNOWN。失效保留原状态上界，不把错误后状态强制设为耗尽或重置。任意用户协议异常仍为域外/UNKNOWN，不将其计为已支持恢复正例。 |
| 预算/环境 | literal、guard、world、object、state 预算均为显式参数及缺省值，耗尽 UNKNOWN；环境钉住当前 CPython 3.12 的实际版本及 optimize，不跨环境继承。summary 同样检查环境。 |
| 多实例精度 | summary 游标不能被误做强更新；`_branch` 要求 `cell.single` 且 cell 有效，否则 UNKNOWN。B3.1 的弱更新保留，本 Profile 不把精度不足伪装成精确行为。 |

新契约与范围材料见 [profile-contract.json](gate3-b32-20261208/profile-contract.json)，它是研究证据材料，不是 catalog 注册或正式准入。该 API 只表达规则；真实输入授权继续使用既有 `input_domain.authorize/enforce_arguments`，本工单不以类型注解或 `guard` 自行授予授权。

## 2. 独立对照与变异检出

新增 [test_iteration_profile.py](../../tests/test_iteration_profile.py) `ProfileTests` 14 项。独立 Oracle 使用 CPython 标准库原生实现实际 next/StopIteration，不调用 Profile 的转移规则生成预期。

- 六组公开自编字面量在真实 CPython 上记录 23 个事件：5 次值产出、18 次 StopIteration（各组含重复耗尽）；原始数据见 [cpython-observations.json](gate3-b32-20261208/cpython-observations.json)。Profile 的值与事件分别对照，不能只看返回类型。
- 未知长度模型对 0/1/2 个内层列表的 13 个有限输入执行独立 CPython 轨迹对照；每个实际事件都必须存在于模型相应分支，耗尽后不可再有 normal 分支。有限对照不是全域 E3 证明。
- 同对象别名交错推进、同列表独立构造、重复内层引用分别测试，不能把共享 list 推成共享游标。
- 三类变异在隔离测试副本注入：提前标耗尽、构造时提前消费、未知干扰后错误重置。CPython 的正常事件/具体值以及正确实现的 UNKNOWN 分别检出这些错误。没有改生产规则或放宽预期。
- 自定义 list 子类和生成器含记录回调，域外 guard 期间回调记录必须为空；不执行任意源码、Provider 或用户对象协议。

本轮运行宿主环境记录在契约、观测和 Profile summary 中。模块/项目级完整执行未新增；这是协议规则与独立观测，不计候选数量、正式安装、可信任务或教师轨迹。

## 3. 验收数据

| 检查 | 当前结果 |
|---|---|
| 新 Profile 定向 | 14/14，OK，详见 targeted.log |
| 账本定向回归 | 15/15，OK |
| 全量常模 | 526 项，1051.558 秒，OK (skipped=1)，退出 0 |
| 全量 -O | 526 项，1064.159 秒，OK (skipped=1)，退出 0 |
| D1 | 10/10，32.407 秒，OK，退出 0 |
| D2 | 6/6，16.561 秒，OK，退出 0 |
| d1-d2 目录 Oracle | 6/6，0.600 秒，OK，退出 0 |
| 冻结检查 | 完整双模含冻结检查，0 违规；未使用过期 verify_release |

日志见 [checks/](gate3-b32-20261208/checks/)。本项新增 14 项，实际总数由 512 增至 526；唯一跳过仍为 DF_T21（datasets/pyarrow 未装）。本轮无中断运行。最终实现指纹见 [implementation-manifest.json](gate3-b32-20261208/implementation-manifest.json)。

## 4. V01–V18 追踪

| V | 本项结果与仍待完成 |
|---|---|
| V01 | Profile 内部引用保持受信；源/安装身份由 B3.4 |
| V02 | 独立构造/同对象别名及多实例拒绝通过；真实程序分配精度由 B3.3 |
| V03 | fresh 构造、正常 advance、exhaust 分阶段通过 |
| V04 | 共享数据与游标分离、重复内层引用、参数 may-alias 失效通过 |
| V05 | 有限 next/重复耗尽与显式 drain 规则通过；真实循环消费由 B3.3 |
| V06 | break 与 drain 的规则对照通过；真实控制出口由 B3.3 |
| V07 | StopIteration 分支通过；域外自定义协议不执行，任意用户异常/恢复未支持 |
| V08 | 未实现真实函数传参/返回，留 B3.3 |
| V09 | Profile fork/join 正常/异常关联通过；真实 if/循环留 B3.3 |
| V10 | 新精确域及全部所列域外反例通过 |
| V11 | 显式干扰失效、只读规则前置条件明确；真实源码访问约束留 B3.3；并发/重入/GC 不声称支持 |
| V12 | 环境变化和上下文失效通过；正式撤销/缓存消费者留 B3.4 |
| V13 | 阶段效果/对象范围及无值泄露 summary 通过；正式 proof 消费留 B3.4 |
| V14 | 只测试显式局部规则；真实 Validator/Translator 钩子留 B3.3/4 |
| V15 | 默认认证和旧宽域路径未改，由全量回归确认 |
| V16 | 复用 B3.1 两契约通用核心；新规则不引用候选名，不要求第二候选准入 |
| V17 | clone/fork/join 对照通过；Adapter/重放留 B3.4 |
| V18 | 独立 CPython 事件/值/终止对照及三类变异通过；不代替全域 E3 或 W5 聚合 |

## 5. 对 BIR/BCS 机制的改动

无 wire、核心类型/算子/版本或 coverage 口径变化。新增独立 Python 内部 Profile 与账本 clone，不改冻结 Validator、scorer、种子数据、历史卷宗或旧 `in_domain`。不会因规则测试通过注册、准入或安装候选，也不增加正式训练导出。

## 6. 测试改动清单与下一步

只新增 14 个 Profile 测试；既有测试未修改，无新增跳过、删除或放宽断言。通过本项后进入 B3.3，将这些规则与可信源码身份、每条控制流状态、真实异常/返回出口及跨调用义务连接；B3.4 再结合 B2 当前授权及正式调用接线。本报告不提前宣告这些后续项完成。

## 表述更正（2026-12-08，B3.3）

“失效保留原状态上界”应收窄为**保留失效前的历史状态记录**。遇到未知干扰后，不能宣称该旧集合仍覆盖真实后状态；
`Cell.valid=false` / 整体 UNKNOWN 使 `advance` 拒绝继续证明，不把未知后状态设为耗尽或重置。原文保留作历史，
该补充不改变代码或当时测试结果，也不把历史记录当成有效的后状态证明。
