# P4 单卷 01-chain：itertools.chain.from_iterable

状态 PARTIAL / BLOCKED_BY_APPROVAL；admitted=false；formal_library_modified=false。单独审批。

| 必填字段 | 材料 |
|---|---|
| 真实目标 | itertools.chain.from_iterable，不能凭拼写认定身份 |
| 版本 | CPython 3.12.3；提案 p4-proposal-1 |
| 签名 | `(iterable, /)` |
| 参数绑定 | 上述形态独立审查；动态星号/关键字不猜测；现有定长 catalog 尚不能描述全部形态 |
| 契约 | Acquire outer iterator now; inner acquisition and consumption are lazy; preserve ordering and exception timing. |
| 状态 | 不复制或重放输入；固定状态测试不证明一般动态协议 |
| 效果 | 输入迭代协议回调可能读写、抛错；无纯度假设 |
| 异常时点 | Acquire outer iterator now; inner acquisition and consumption are lazy; preserve ordering and exception timing. |
| 惰性行为 | Acquire outer iterator now; inner acquisition and consumption are lazy; preserve ordering and exception timing. |
| 引用关系 | 捕获输入引用，不假定身份独立；P2.0/P3.1 待定 |
| 环境 | CPython 3.12.3；标准库，无外部依赖 |
| 独立证据 | [测试](../../../tests/test_p4_primitive_admission.py)：test_existing_chain_oracle_and_traces |
| 是否隐藏任务需求、契约、决策 | **DECOMPOSE**：尚不能证明复用不隐藏 P1 Iterator; P2.0/P3.1 references；当前不放行复用 |

## 认证与提案

建议扩展现有 native 身份绑定路线；当前 certify 返回 UNKNOWN。canonical 无调用小函数不能表达惰性回调、共享推进、耗尽。

外部依赖：P1 Iterator; P2.0/P3.1 references。不替 P1/P2/P3 决定。现有 link_primitives 对 effectful provider 仍判 UNKNOWN；不能仅添加 pins 取得 PASS。

[catalog/provider/pins 提案](01-chain.json) 保留字段形状；类型 UNKNOWN 是占位，IMPLEMENTATIONS 不存在，当前原型不加载本提案。变长接口须独立修订，不冒充当前合法绑定。ir_equivalence=NOT_RUN；有限观察不能填补 IR 等价缺口。

## 独立证据与缺口

既有上游正例 10 个、机械反例 5 个、状态轨迹 10 个，均在常规及 -O 重跑全过。新增外层/内层 __iter__ 的 RuntimeError 时点及异常对象传播观察，并有普通列表有限差分。 常规与 -O 均通过。

O-P08 为 list-of-lists，O-P09 为 tuple/空内层，均经上游 flatten 包装。直接 chain.from_iterable doctest 不存在，直接正例来源是上游单元测试。

[首卷证据报告](../P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md)、[Oracle 日志](chain-oracle.log)、[轨迹日志](chain-trace.log)；[八项 MISSING 核对](EVIDENCE_BOUNDARIES.md)。

[测试](../../../tests/test_p4_primitive_admission.py)；[上游逐字片段及摘要](upstream-excerpts.json)。示例证明固定值，机械反例证明对这些错误期望的区分，状态轨迹/有限差分证明所列输入的公开行为；均不能证明全称动态协议、IR 等价或准入。

剩余：__next__ 非 TypeError 异常后行为、重入/并发、跨实现及 IR 等价仍未证明。 ir_equivalence=NOT_RUN；no universal Python dynamic-protocol proof。

## P4.1 草稿：适用域与证据解释

依据 [P4.1 工作提案](../semantic-kernel-v03/P41_STATEFUL_CERTIFICATION_PROPOSAL_20261203.md) §2、§3、§5、§6，以及 [执行提示词](../../../docs/codex-prompts-p41-chain-dossier-20261203.md) 中用户已定的 §7 决定。本卷宗不作任何准入主张；原有 DECOMPOSE 结论不变。提案示例状态不是定稿依据。

适用域：有限精确内置输入，list / tuple / str 的有限嵌套；语义仍只串接一层，不递归展开产出的嵌套值（CPython 文档双层循环示意）。单位置参数，无星号/关键字；环境 CPython 3.12.3。生成器作内层不在域内，另行审查；生成器外层、range、repeat、自定义 ProbeIterator、用户协议对象、容器派生迭代器均不是本卷声明的精确内置容器输入。阴影绑定、未知拼写、错误元数不进入认证路径。域外行为一律 UNKNOWN；边界观察不扩展适用域。

证据分层：O-P01–04、07–09 提供域内有限值观察；O-P05 的坏内层是拒绝边界观察，**不证明坏外层构造期异常**（该事实由 T-09 支撑）。O-P06 使用 repeat(range(5))，O-P10 使用生成器外层，均为域外补充。T-01–T-10 的 ProbeIterator 只证明所列公开协议事件顺序，不是精确内置输入证明。O-P08/O-P09 的来源仍是上游 flatten 包装，不是直接 chain doctest。这些区别修正了提示词中将所有正例概括为域内证据的过宽描述，不改原始证据。

### （一）对象身份

P2.0 Heap / P3.1 SAME、DISTINCT、UNKNOWN 仅作身份词汇，不构成规格批准，也没有伪造可执行 Heap 记录。以下符号指向每次运行的实际对象引用，不是源码位置或名字身份。

| 对象 | 身份凭据与返回对象关系 |
|---|---|
| 外层可迭代 O | S-01/02 的 inner 列表为实参；R is O 为 False，故该观察 DISTINCT。T-08 的 outer 为同一个探针引用。 |
| 外层迭代器 OI | T-01 的 outer.__iter__ 返回 self，故探针 OI SAME O；S-03/04 中 iter(it) SAME it，S-05/06 中 R DISTINCT it。精确容器的隐藏 OI 身份没有直接 is 观察，UNKNOWN。 |
| 当前内层可迭代 I | S-01/02 实际 list/tuple source 引用；R is I 为 False，观察 DISTINCT。T-08 预取值 is first_inner 为 True。 |
| 当前内层迭代器 II | T-07 的 __iter__ 返回同一 inner 探针；S-03/04 的派生迭代器 iter(it) is it，调用方与 chain 交错观察同一推进状态。精确容器内部隐藏 II 的具体身份 UNKNOWN。 |
| 返回迭代器 R | S-01/02 观测 iter(R) is R；与实参 O 和 I DISTINCT。对未测的对象组合保留 UNKNOWN，不推出通用关系。 |

[现有绑定检查](../../../behavior_proto/reverse_profile.py) 的 pinned descriptor、__self__、内置函数身份仅确立被调目标，不承担上述输入/返回身份结论；不以名称拼写认定身份。

### （二）共享状态

R 持有外层推进及当前内层的延续；OI、II 持有各自消费位置。这是公开行为模型，不断言 CPython 内存布局。调用方与 Primitive 内部若持有同一迭代器，消费同一推进状态，不是两个重放副本：内层 T-07、外层 T-08。新增 [共享 Oracle](../P41_CHAIN_SHARING_ORACLE_20261203.py) S-03/04 依次由调用方、chain、调用方取到 1、2、3；S-05/06 外层先取 [1]，chain 得 2，调用方得 [3]，之后 chain 为空。双模 [常规](p41-sharing.log)、[优化](p41-sharing-opt.log) 均匹配。

这些新观察使用 list/tuple 派生迭代器，严格说仍是域外补充，**未补得严格声明域内的可预推进实参证据**；容器本身没有 next 状态。不能偷偷把派生迭代器纳入适用域。对精确容器，内部迭代器的别名共享仍 UNKNOWN，另行审查。R 返回后持续消费的 T-03/04 证明该固定对象的延续存活；生命周期义务跟随 R 直至耗尽或释放，不是已经完成引用生命周期的全称证明。

### （三）状态转换及状态集依据

[JSON 单源表](01-chain-state-transitions.json)，由 [构建脚本](p41-build-table.py) 产生；[渲染/核对脚本](p41-render-check.py) 将同一 JSON 渲染到下表并核对摘要。共 20 行，15 行有观察指针，5 行明确 MISSING（第 16–18 行对应第 3 项；第 19–20 行对应第 4 项）。行号为数组的一基序号。

| 状态 | 确立依据 |
|---|---|
| input | T-01 构造之前的实参；仅入口标签，不暗示已分配 R。 |
| outer-acquiring | T-01 唯一的 outer.__iter__；P4 RuntimeError 测试在此中断。 |
| constructed | T-01 构造后各 index 仍为 0；T-10 构造成功但坏内层尚未访问。 |
| outer-advancing | T-02/03/05/06 的 outer.__next__ 事件。 |
| inner-acquiring | T-02 的 inner1.__iter__；T-10 坏内层及 P4 内层 RuntimeError 首次 next 观察。 |
| inner-consuming | T-02/03 连续 inner.__next__ 及产出值；T-07 不重放。 |
| exhausted | T-04/05 再次 next 仍 StopIteration 且没有新增探针事件。 |
| error-unknown | T-09/10 与 P4 测试只观察抛错；其后 next、恢复及状态保留 MISSING 第 3 项。这是知识边界标签，不断言实际状态相同、可恢复或不可恢复。 |

acquiring / advancing 是按公开事件划分的逻辑阶段，未观测为可暂停的 CPython 内部状态。共享行描述消费历史条件，不声称调用方动作由 chain 主动触发。此表非完整动态协议模型；已知缺口显式入表，域外未列行为仍 UNKNOWN。

<!-- p41-transitions:start -->
| 现态 | 事件 | 次态 | 效果 | 异常 | 证据/MISSING |
|---|---|---|---|---|---|
| input | construct | outer-acquiring | acquire outer iterator | none | T-01 |
| outer-acquiring | outer.__iter__ returns | constructed | retain outer iterator; no inner consumption | none | T-01 |
| outer-acquiring | TypeError | error-unknown | construction fails; no chain returned | TypeError at construction | T-09 |
| outer-acquiring | user_protocol_exception | error-unknown | propagate original RuntimeError; no chain returned | RuntimeError at construction | tests/test_p4_primitive_admission.py::AdmissionEvidence.test_chain_user_exception_timing_and_identity |
| constructed | next(chain) | outer-advancing | call outer.__next__ | none | T-02; T-05 |
| outer-advancing | outer.__next__ returns inner | inner-acquiring | retain current inner; acquire inner iterator | none | T-02; T-03 |
| inner-acquiring | inner.__iter__ returns | inner-consuming | retain inner iterator | none | T-02 |
| inner-acquiring | TypeError | error-unknown | first next fails | TypeError at first advancement | T-10 |
| inner-acquiring | user_protocol_exception | error-unknown | propagate original RuntimeError | RuntimeError at first advancement | tests/test_p4_primitive_admission.py::AdmissionEvidence.test_chain_user_exception_timing_and_identity |
| inner-consuming | inner.__next__ returns value | inner-consuming | advance same inner; yield value; suspend | none | T-02; T-03; T-07 |
| inner-consuming | inner.StopIteration | outer-advancing | finish current inner; call outer.__next__ within same chain next | none | T-03; T-06 |
| outer-advancing | outer.StopIteration | exhausted | finish chain | StopIteration from next(chain) | T-04; T-05 |
| exhausted | next(chain) | exhausted | no new input protocol calls | StopIteration | T-04; T-05 |
| constructed | next(chain), pre-advanced outer | outer-advancing | do not replay previously consumed inner | none | T-08; S-05; S-06 |
| inner-consuming | caller advanced shared inner | inner-consuming | do not replay consumed elements | none | T-07; S-03; S-04 |
| outer-advancing | user_protocol_exception from outer.__next__ | error-unknown | possible callback reads/writes; propagation UNKNOWN | UNKNOWN | MISSING: 第3项：任意推进时 __next__ 用户异常及身份未观测（外层同样未测） |
| inner-consuming | user_protocol_exception from inner.__next__ | error-unknown | possible callback reads/writes; propagation UNKNOWN | UNKNOWN | MISSING: 第3项：内层 __next__ 用户异常时点/身份未观测 |
| error-unknown | next(chain) after error | error-unknown | recovery and retained state UNKNOWN; no returned chain for construction failure | UNKNOWN | MISSING: 第3项：异常后全部行为未覆盖；此节点是知识边界，不断言吸收态 |
| inner-consuming | reentry/concurrency/mutation | error-unknown | all resulting effects UNKNOWN | UNKNOWN | MISSING: 第4项：单线程顺序轨迹不覆盖重入、并发或消费期修改 |
| outer-advancing | reentry/concurrency/mutation | error-unknown | all resulting effects UNKNOWN | UNKNOWN | MISSING: 第4项：外层的重入、并发或消费期修改未覆盖 |
<!-- p41-transitions:end -->

### （四）延迟效果

| 阶段 | 协议、读写上界、异常与依据 |
|---|---|
| 构造 | 仅取外层迭代器（outer.__iter__），不推进外层/内层，T-01；用户协议可能回调、读写、抛错，P4 RuntimeError 测试及 T-09。不可称构造纯。精确容器域内不调用用户 __iter__，但隐藏迭代器身份仍 UNKNOWN。 |
| 推进 | outer.__next__、inner.__iter__、inner.__next__；内层耗尽后同一次 next 可继续外层，T-02/03/06。允许推进状态写入；域外用户协议可能任意回调/读写/抛错，不授予纯度或只读权限；任意推进用户异常未测。 |
| 已耗尽 | T-04/05 的后续 next 无新输入协议调用，仅 StopIteration。抵达耗尽的那次 next 仍可能先推进内外层，不能与已耗尽混同；未测的释放/析构效果 UNKNOWN。 |

未列出的效果一律 UNKNOWN，不默认不存在。调用方 EFFECT.BOUNDARY 须包含逃逸依赖的延迟效果，而不只计算构造表达式。

### （五）异常时点与对象传播

| 阶段 | 实际观察 | 仍缺 |
|---|---|---|
| 构造时 | T-09 坏外层 TypeError；P4 test_chain_user_exception_timing_and_identity 的 Bad.__iter__ 抛同一个 RuntimeError，assertIs 成立。 | 其他用户异常类别的普遍传播不证明；失败没有 R。 |
| 第一次推进 | T-10 坏内层 TypeError；O-P05 只观测最终 TypeError，不能单独证明时点。上述 P4 测试内层 Bad.__iter__ 在首次 next 原样抛同一个 RuntimeError。 | TypeError 对象身份未比较；P4 没有继续 next。 |
| 任意推进 | 协议调用点可能抛错，是契约要求，尚无 __next__ 用户异常观察。 | MISSING 第 3 项，表第 16–18 行；异常身份及异常后状态 UNKNOWN。 |
| 耗尽时 | T-04/05 重复 StopIteration；O-P10 是域外生成器外层长空链。 | StopIteration 对象是否同一未观察，不作断言。 |

异常后能否继续推进、是否保留状态均 UNKNOWN；不得把 error-unknown 节点当不可恢复吸收态。

### （六）逃逸依赖

R 逃逸调用边界后，调用方 next(R) 延续同一状态机（T-02/03/04，S-01/02）。R 所依赖的 OI、当前 II 以及其捕获的输入引用形成生命周期义务：在仍可能消费时保持可达输入与状态关系，直至耗尽或释放；具体释放时点/引用计数未测，UNKNOWN。O/I 的实际引用身份按（一）记录，隐藏 OI/II 身份未知不能伪造。

调用方共享的 OI/II 若逃逸，不得视为输入未动：T-07/08、S-03–06 的不重放与交错消费支持所列固定观察。调用方 EFFECT.BOUNDARY 须包含这些依赖的后续消费、协议回调、读写与异常；释放/重入/并发无证据的行为仍 UNKNOWN。该义务不是本卷已经实现的静态判定。

### （七）独立状态轨迹与摘要

[原 Oracle](../P4_CHAIN_ORACLE_20261202.py)、[原轨迹](../P4_CHAIN_TRACE_20261202.py) 与 [P4 测试](../../../tests/test_p4_primitive_admission.py) 未改。原证据由 DeepSeek 编写、Muse 核对；本轮 Codex 在 CPython 3.12.3 独立重跑，不等于 Muse 的后续独立验收。摘要逐项列于下方自动生成区，与 [manifest](01-chain.json) 一致；常规与 -O 的四份新日志见证据等级节。轨迹是有限证据，不是证明。

<!-- p41-digests:start -->

| 文件 | sha256 |
|---|---|
| [P4_CHAIN_ORACLE_20261202.py](../P4_CHAIN_ORACLE_20261202.py) | `00a67c17c683d2b36a2c46971550338019bbc8f92e255048471ca153a3f05112` |
| [P4 测试](../../../tests/test_p4_primitive_admission.py) | `6415bc577aa098acbb1d5a888b1f207c60692bc1decf2985379ee53be5703d38` |
| [P4_CHAIN_TRACE_20261202.py](../P4_CHAIN_TRACE_20261202.py) | `23aff71e7e2296233102b47e2ba7bbd69ac9c8a0cd57acefadca874fc5d86b91` |
| [P41_CHAIN_SHARING_ORACLE_20261203.py](../P41_CHAIN_SHARING_ORACLE_20261203.py) | `90b85031fec8e539b254cfddffa85aa1515e2ea7cf94e87cc28d31d929048ccf` |

<!-- p41-digests:end -->

## 证据等级与 E2 逐条判据

E1 complete：[Oracle 常规](p41-chain-oracle.log)、[Oracle -O](p41-chain-oracle-opt.log) 均为 summary: positive=10 negative=5 failures=0；[轨迹常规](p41-chain-trace.log)、[轨迹 -O](p41-chain-trace-opt.log) 均为 summary: trace=10 failures=0；双模对应输出逐字一致。[P4 全模块常规](p41-targeted.log) 与 [优化](p41-targeted-opt.log) 包含指定 chain 用例与 RuntimeError 观察。新增 S-01–06 是 P4.1 补充证据，不冒称 P4 原有。

E2 **partial**：

1. 无沉默缺行：满足。20 行均有 evidence 或明确 missing；第 16–20 行显式缺口。
2. 每种异常时点至少一观察：不满足。构造 T-09/P4 测试、首次推进 T-10/P4 测试、耗尽 T-04/05 有固定边界观察；任意推进 __next__ 用户异常没有观察，MISSING 第 3 项。边界观察也不冒充精确容器域内异常证明。
3. 每个共享断言至少一不重放观察：协议层满足，内层 T-07、外层 T-08，新 S-03–06 补充；严格声明域内不能据此宣称完成，精确 list/tuple 容器派生迭代器不是容器本身，域内共享断言仍 UNKNOWN。生命周期延续有 T-03/04，但释放时点未证明。

E3 NOT_RUN：需求为声明的有限域上的穷尽验证，需明确等价关系、状态/异常时点的观测与独立核对程序；在 E1+E2 完成后另行提出方法提案，本分支不发明方法。E1+E2 的目标是支撑“声明域内按表行事”，不能支撑“与参照实现普遍等价”；本卷 E2 尚 partial，尤其不能泛化。ir_equivalence 保持 NOT_RUN。

[八项 MISSING 处置](01-chain-missing-disposition.md)：已补 1、仍缺 5、域外 2；不改 P4 历史清单。

## 模板补充：执行、迁移与决定

原模板称 16 项，但 [实际模板](TEMPLATE.md) 有 19 个项目符号；本卷沿用全部项目，未因计数差异遗漏。上述原表 13 项加认证与提案、依赖、独立证据及以下内容覆盖全部字段。

- 测试命令：`.venv-df/bin/python [-O] reports/data_factory/P4_CHAIN_ORACLE_20261202.py`、对应 TRACE / P41_CHAIN_SHARING_ORACLE；`.venv-df/bin/python [-O] -m unittest tests.test_p4_primitive_admission -v`。全量及审计结果见 [本轮报告](../P41_CHAIN_DOSSIER_20261203.md)。
- 版本/摘要：CPython 3.12.3，标准库，无新增依赖。catalog/provider/pins revision 与摘要原样保留，不可安装项全部不变。输入/输出 P1 未定处为 UNKNOWN，不使用临时 Iterator 类型语法冒充批准。
- 迁移与训练素材：遵循 [v0.8.6 工作草稿](SPEC_V086_DRAFT.md)“迁移方案”；旧素材不原地改写，重导出须锁规格/Profile、catalog/provider/pins、验证器、源码、输入域、批准与环境摘要。当前只有卷宗文档版本 p41-draft-1，不改正式 wire/版本常量，不启动导出或生产。
- 准入决定：用户保留；PARTIAL / BLOCKED_BY_APPROVAL，admitted=false，formal_library_modified=false。G3/G4 待单独决定，DECOMPOSE 不变。

## C0 五要素自查（按原文实际六个检查点逐一列出）

| 检查点 | 追溯、证据与自查 |
|---|---|
| 规格追溯 | P4 [逐卷框架](../semantic-kernel-v03/SPEC_APPROVALS_V0.3.md) P4 节：身份、绑定、效果、独立证据与用户逐卷审批；P4.1 §2.1 对应模板，§2.2（一）–（七）对应本卷七字段，§3 对应等级/判据，§5 对应核对及审批程序，§6 对应路线验收；用户已定 §7 按执行提示词，不把提案未更新的“待决”当新授权。 |
| 语义依据 | CPython v3.12.3 itertools 文档 222–227 是注释形状的生成器示意，不是构造时点的证明；构造时点由 T-01/T-09/P4 测试确立。单元测试 236–242、1888–1889、2485–2491 与 O-P01–10、T-01–10 分别提供值/协议证据；不从示意代码推导实际 CPython 身份。 |
| 独立验证 | Codex 独立重跑原始 DeepSeek/Muse 证据，环境 CPython 3.12.3，日志/摘要在 manifest。新增共享 Oracle 是本轮作者编写并实跑，尚待 Muse 独立核对，不冒称已独立验收。 |
| 适用域 | 本节开头精确 list/tuple/str 有限输入及环境/调用限制；自定义探针与派生迭代器只作边界观察，未知不默认。 |
| 证据失效分析 | CPython 源码/解释器版本或实现、Profile、调用绑定/descriptor、输入域、批准内容变化均须重审并重跑；证据脚本、日志、转换表修改使摘要失效。pins 不代表批准，已有 provider 的 3.12.* 不扩大证据环境。 |
| 正确性标准保持 | coverage() 公式、EFFECT.BOUNDARY / FUNCTION.LOCAL / EVIDENCE.INDEPENDENT 聚合及独立证据标准不变。行为验证与最终任务准入分开；P1/P2/P3、G1/G2 不由引用批准，不更改判定路径/default。 |

字段齐全自查仅说明草稿可供审阅，不宣称缺口已消除；路线实现、独立核对及 G3/G4 均未由本卷代行。
