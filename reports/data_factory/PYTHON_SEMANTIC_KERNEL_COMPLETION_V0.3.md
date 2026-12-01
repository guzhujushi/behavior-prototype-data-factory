# Python 行为语义内核与 Data Factory v0.3 验收报告

日期：2026-12-01。基线：`f85040a`，修复分支：`fix/reverse-translator-20261130`。正式协议、Primitive 准入与统计标准保持冻结。

本轮交付了可验证的既有 Primitive lowering、显式可信输入域及若干正式已有行为算子的实现。**工单总体状态为 PARTIAL**：三个试点仍为 0/7、0/16、0/56，不能满足最终完整覆盖目标。普通保守扫描的完整覆盖函数仍为 0；一个明确审核的 fixture 域使固定语料中的真实函数获得 10/10 覆盖。未合并 main、未开始正式生产、未新增正式 Primitive、未使用付费 API。

## 1. 可复核证据与范围

所有下述数据来自实际运行，原始记录见 [证据目录](semantic-kernel-v03/)。关键入口：

- [固定身份/源码清单](semantic-kernel-v03/manifest.json)、[扫描脚本](semantic-kernel-v03/scan.py)、[对照脚本](semantic-kernel-v03/compare.py)、[完整对照](semantic-kernel-v03/comparison.json)。
- [基线逐函数记录](semantic-kernel-v03/f85040a.json.gz)、[最终逐函数记录](semantic-kernel-v03/current.json.gz)。
- [五个基线探针](semantic-kernel-v03/probes-f85040a.json)、[最终探针](semantic-kernel-v03/probes-current.json)、[负例](semantic-kernel-v03/negative-evidence.json)。
- [基线试点](semantic-kernel-v03/pilots-f85040a.json)、[最终试点](semantic-kernel-v03/pilots-current.json)、[仅审核输入事实的试点](semantic-kernel-v03/pilot-reviewed-inputs.json)。
- [独立有限行为对照](semantic-kernel-v03/behavior.json)、[优化模式对照](semantic-kernel-v03/behavior-opt.json)、[冻结核查](semantic-kernel-v03/frozen-audit.json)。
- [最终一致性核对及源码/证据摘要](semantic-kernel-v03/release-verification.json)、[核对脚本](semantic-kernel-v03/verify_release.py)。

运行环境是 CPython 3.12.3；常规模式与 `-O` 的 domain 分开签定。固定依赖源码版本：more-itertools `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179`，boltons `d31d821d56c8f7756af9c30a864077f2e5855321`。扫描使用历史提交隔离导出，不切换或修改 main。

## 2. 基线复现与最小探针

工单中的 311 是较早轮次测试数；`f85040a` 实际 discover 为 **335**，常规和 `-O` 都是 334 成功、1 个既有 DF_T21 跳过。没有删掉 24 项来对齐旧数字。[常规日志](semantic-kernel-v03/baseline-tests.log)、[优化日志](semantic-kernel-v03/baseline-tests-opt.log)、[D1/D2 日志](semantic-kernel-v03/baseline-d1-d2.log) 保存了原始结果。

| 探针 | 基线原始覆盖 | 最终默认保守覆盖 | 明确受信 fixture 域下 |
| --- | --- | --- | --- |
| `abs(3)` | 0/4 | 4/4 | 无参数，不需域补给 |
| `len("abc")` | 0/4 | 4/4 | 无参数，不需域补给 |
| `x: int; return x + 1` | 0/4 | 0/4 | 4/4，exact int |
| `x: list[int]; return x[0]` | 0/4 | 0/4 | 4/4，包含 IndexError 语义 |
| `x=False; return x` | 0/2 | 0/2 | 参数省略/默认绑定仍待协议决策 |

前两个属于 Primitive 原型实现缺口；中间两个同时涉及类型事实、可信输入域和算子实现；最后一个涉及签名/定义时绑定表达能力。未将这些问题笼统归入 `frozen_wire_gap`。可信域版本的实际 bundle/报告见 [受信探针](semantic-kernel-v03/probes-reviewed.json)，通用测试见 [新增测试](../../tests/test_semantic_kernel_v03.py)，其中还覆盖注解冲突、越域输入和自我声明审核的负例。

## 3. 实际架构与兼容边界

复用了既有 Python Profile、Resolver、canonical BIR/BCS、Validator、inventory 和 lower。新增能力通过同一 Validator 的显式 `semantic_kernel=True` 上下文启用；逆向翻译入口使用该上下文。冻结 Runtime 的默认上下文继续保守处理原先不支持的能力，原有独立 Oracle 的审计边界没有放宽。

链路为 Source/AST/symbol → reverse profile → sparse BIR → 既有 Elaborator/Resolver → 单一 canonical bundle → 同一 ValidatorAdapter → 原始 coverage。交付 bundle 就是 Validator 实际收到的 bundle；没有为了验证另造投影方言。缓存签名包含语义实现版本、输入域及外部审核摘要；过期 source replay 被拒绝。

主要实现：[Profile](../../behavior_proto/profile.py)、[Validator](../../behavior_proto/validator.py)、[控制流](../../behavior_proto/kernel_control.py)、[Lowering](../../behavior_proto/lowering.py)、[反向 AST](../../behavior_proto/reverse_ast.py)、[反向语义事实](../../behavior_proto/reverse_profile.py)、[Data Factory 入口](../../data_factory/reverse_translate.py)、[CLI](../../data_factory/cli.py)。teacher 的动态 schema/capability 适配同步了正式已有算子的原型表示；冻结静态协议 schema 未改。

## 4. Primitive 生命周期与验证

实际顺序：精确对象/名称检索 → Resolve → 既有 Link（版本、环境、输入形态）→ 实参数量和类型绑定 → 独立语义证书 → 类型/效果/异常传播 → 函数级验证。`LINK PASS` 不能生成 `LOWER PASS`；原实现没有独立 lowering 证据，因此没有 PASS 分支。

[语义实现](../../behavior_proto/primitive_semantics.py) 与 [版本固定表](../../behavior_proto/data/semantic-lowering-pins.json) 只使用已有 seed：

| 路径 | 既有 Primitive | 证据 |
| --- | --- | --- |
| canonical BIR 展开 | int.absolute、int.increment、int.clamp_nonnegative、str.length、list.int_count、list.int_sum、int.checked_divide | 通用参数化实现，同一内核验证接口、效果、异常、契约；clamp 的非负后置条件另有区间证明 |
| 已有可信 builtin 契约调用 | str.strip、str.upper、int.to_text | 精确捕获的 builtin 对象、Provider/语义版本、未改动的原 seed fixture 文件摘要、环境/契约检查、执行入口输入输出保护 |
| 无可信实现/绑定 | 原 db/file 项及未准入候选 | 保留 UNKNOWN |

`abs` 不按具体字面量折叠；`len` 按元素计数语义展开，支持 Unicode。认证阶段不执行 Provider 以取得 PASS。未知契约、缺失证据、错误参数、非法效果或版本变化会 FAIL/UNKNOWN；见负例证据。native 三项依赖既有契约和固定环境，是可信计算基础的一部分，有限差分不是全动态 Python 等价证明。独立验收证据未自动写成 `final_acceptance PASS`。

## 5. 可信输入域接口

[输入域实现](../../behavior_proto/input_domain.py) 与 [准备接口](../../data_factory/input_domains.py) 把 Declared、Inferred、Trusted Domain、Runtime-observed、Verified 和 UNKNOWN 分开。prepare 只生成 pending 文档，不授予信任。审批摘要由调用者另行提供；源码或 JSON 自写 `approved` 不构成审核。

域绑定到精确源码哈希、canonical bundle 摘要、函数/参数 ID、环境、来源引用、审核证据和验证边界。当前支持 exact builtin int/bool/str/none、嵌套 list、Optional，以及数值/长度约束。bool 不冒充 int，子类/任意协议对象不冒充 exact builtin。注解冲突、未知参数、陈旧摘要、环境不符不能进入行为保证；执行入口也校验实际值、约束和运行环境。

CLI 静态 reverse 的 `--input-domain` 必须配合独立 `--domain-approval` 文件。Data Factory API 和 source replay 传递相同事实。没有全局启用 `assume_annotations=True`；catalog 自身参数化展开使用其既有 exact-input 契约，不借此信任任意用户注解。

## 6. 类型与效果传播

共用 annotation parser 和类型规则保留嵌套 list、Optional、既有 named 外层。`T | None` 使用既有 Optional；一般 Union、Iterator 泛型和类型变量没有被偷偷加入 wire。Optional 的真值分支细化与控制流 join 使用相同事实来源。UNKNOWN 的相容性结果保持证据不足；外层类别已知不代表元素已知。

已贯通：域参数 → 局部变量 → 算术/索引/真值 → 已有 Primitive → 分支/循环 → Return → BCS returns → Validator。BCS 返回声明不能替行为节点取得类型证据。未知调用保留外部效果/异常/共享状态义务；被识别的语句不自动拥有空效果。

## 7. 正式已有行为算子

已实现并经过 Profile/schema/Elaborator/Validator/lower/测试链路：exact list/tuple/str 的 get_item、builtin raise（含已知 cause 和词法 re-raise）、try_catch/else/finally、分支、while、break、continue，以及 exact builtin list/str 迭代。切片、一般动态属性及任意用户迭代协议仍不宣称支持。

控制流合并区分正常、返回、异常、break/continue；finally 可覆盖早先返回和异常。异常按来源保存状态，不用异常类别 set 差集误吞重复异常；handler 结束后的异常变量删除也作用于待完成路径。循环保留 carry 和 else 行为，不声称证明一般终止性。`FUNCTION.LOCAL` 与 `EFFECT.BOUNDARY` 仍由原聚合依赖自然决定。

`is` 未变为 `==`；一般 `in` 未降成不等价比较。身份、用户 membership 协议与对象状态的缺口见待审提案。

## 8. 参数绑定与作用域

默认参数、省略、positional-only/keyword-only、sentinel、可变默认对象、定义时求值和捕获 cell 没有用 `true` 契约伪造。源码分析不执行目标/default。模块 prelude 的未建立环境、对象写入、不安全注解或定义效果会产生实质义务；声明信息可保留为候选信息，但不获得运行事实授权。

一般 Function Composition/Scope 已在正式规格中存在，其原型实现不足不能全部归为新协议；但当前 flat BCS 不足以表达定义时默认对象、实例身份和签名绑定。相关新增状态/字段必须先审查。详见 [最小提案 P2](semantic-kernel-v03/SPEC_APPROVALS_V0.3.md)。

## 9. 三试点与完整阻塞

| 试点 | 基线 → 最终原始覆盖 | 已解决的通用前置能力 | 剩余有效阻塞 | 状态 |
| --- | --- | --- | --- | --- |
| flatten | 0/7 → 0/7 | 精确解析真实 chain.from_iterable；嵌套 list 输入事实接口；保留 Iterator nominal 外层 | chain.from_iterable 未正式准入；泛型 Iterator 元素/惰性状态与效果关系缺少正式表达 | BLOCKED_BY_APPROVAL / BLOCKED_BY_SPEC |
| first | 0/16 → 0/16 | exact builtin 迭代与元素传播；匹配 int 元素/default 域可推导 int；异常行为原型 | `_marker` 定义环境及 sentinel 身份；省略与显式默认绑定；一般 T/D 返回关系与 Iterable 协议 | BLOCKED_BY_SPEC |
| chunked | 0/56 → 0/56 | Optional、比较/短路已有路径、异常/循环语义、保留 Iterator 类别 | 默认绑定；iter 的 callable/sentinel 形态、partial/take/islice 候选；嵌套函数与捕获状态/生成器生命周期；泛型元素 | BLOCKED_BY_SPEC / BLOCKED_BY_APPROVAL |

三者使用相同通用规则，没有函数名特判。`pilot-reviewed-inputs.json` 中 DOMAIN.AUTHORIZATION 均 PASS，但上述行为义务仍 UNKNOWN，覆盖仍为零。仅审核类型事实不能批准模块环境、签名或 Primitive。隔离切片与包含真实 imports 的 flatten 分开记录，未把补充环境包装成原始输入。

## 10. 固定队列对照

固定同一 361 身份、源码哈希、2223 原始 AST Call IDs；B149/C211 子群结果也保存在 comparison。没有用 syntax_coverage 替代原始统计。

| 指标 | f85040a | 最终默认保守扫描 |
| --- | ---: | ---: |
| 切片通过 | 360 | 360 |
| canonical bundle | 361 | 361 |
| 诊断：有 canonical 语义实现的调用 | 3 | 121 |
| 部分建模调用 | 659 | 612 |
| 已解析调用 | 1020 | 916 |
| 已知 BCS 返回类型 | 165 | 163 |
| 整函数验证通过的已建模源码调用 | 0 | 0 |
| 完整原始覆盖函数 | 0 | 0 |
| 原始 E / 总单元 | 0 / 18410 | 0 / 18410 |
| enter UNKNOWN / FAIL | 357 / 4 | 359 / 2 |
| 扫描错误 | 0 | 0 |
| 固定语料正式独立 Oracle 准入通过 | 0（逐函数 NOT_RUN） | 0（逐函数 NOT_RUN） |
| 实际任务准入 | 0 | 0 |
| 新增正式 Primitive 准入 | 0 | 0 |

诊断建模 121 **不是 121 个已验证源码调用**；其中包含已能表示的异常构造。完整函数的输入/效果/环境义务仍会硬门控。解析与已知返回略降来自更保守的模块环境、注解和绑定事实处理，未把下降隐藏掉。最终两个 FAIL 为 to_unicode 的隐式 None 返回与 parse_url 的非 exact-int 索引，原始诊断均保留。

另列受限 fixture 域：固定真实 `_cardinalize_time_unit`，源码 SHA `395159b35e6ae382951e8b57ae2d50c6cecf191712b184f47622d1a626f0868d`；unit exact str、value exact int。当前 10/10，旧内核注入同样接口事实的受控 bridge 对照 0/10。**bridge 不是旧版本原始扫描**，不与原始基线混淆。[域](semantic-kernel-v03/reviewed-fixture-domain.json)、[当前证据](semantic-kernel-v03/reviewed-fixture-current.json)、[旧受控对照](semantic-kernel-v03/reviewed-fixture-legacy-bridge.json)。

将这一个明确域的结果与另外 360 个未改的保守记录并列，人口仍 361：完整覆盖 1，E=10、U0=18400、总计18410，显式覆盖约 0.0543183%。这是**条件覆盖**，不是默认收率改善，也不是对其他函数批量信任注解。真实任务准入仍 0。

该 fixture 的有限独立差分函数数为 1（四个输入），其余 360 个未做新增逐函数行为对照，状态 NOT_RUN。它不等同于正式 Oracle 全域准入通过；最终验收门仍 UNKNOWN。历史原始 Oracle 回归继续通过，但没有把那些测试自动记到这 361 个新任务名下。

## 11. 独立验证与回归

新增 15 个通用测试方法，覆盖所有 seed 路径、负契约/版本/效果、域/CLI/cache、类型、控制流/异常、默认和身份保守边界。原 335 个 discover 方法继续保留；前轮自建 reverse 测试中的“应不支持 try/raise”断言迁移为真实语义和未知动态目标断言，未修改原 seed/冻结 Oracle 标准。

最终常规与 `-O` 各 350 项（349 成功、1 个既有跳过），分别耗时 975.427 秒和 984.742 秒：[常规日志](semantic-kernel-v03/tests-release.log)、[优化日志](semantic-kernel-v03/tests-release-opt.log)。D1/D2 八项见 [最终日志](semantic-kernel-v03/d1-d2-final.log)。

[独立 worker](../../tests/semantic_kernel_worker_v03.py) 对固定原始 CPython 源码与实际验证后的 canonical lowering 做每模式 **32 个有限差分**，比较值/异常类别及参数状态。CPU、内存、写文件受限，预加载后禁止外部 I/O；不加载目标第三方包或执行任意候选源码。包含真实语料 fixture 的四个输入。一个 unsupported Pow 明确 NOT_RUN。有限样本通过不等于全输入等价证明，也不改变既有 Oracle 或自动授予任务准入。

## 12. 冻结核查

[核查脚本](semantic-kernel-v03/audit_frozen.py) 对 `f85040a` 全部已跟踪文件逐字节比较，除明确授权的实现文件和前轮自建 reverse 测试外均要求不变；另比较 inventory.coverage 与 Validator gate_status 的 AST。正式数据/schema、catalog/providers、Scorer、Runtime、原始 Oracle 测试/fixtures 均在未变集合中。Python Profile 原型规则 revision 更新；没有修改 BIR/BCS/Primitive 正式规范或 Primitive 正式集合。新语义固定表是实现证据，不是 admission。

## 13. 待审提案与候选

[最小规格/审批提案](semantic-kernel-v03/SPEC_APPROVALS_V0.3.md) 将 Iterator/泛型与受限联合、签名/默认对象/cell 状态、身份/成员协议分开。提案只是示意，当前 wire 不接受这些新字段。

[Primitive 候选档案](semantic-kernel-v03/primitive-candidates.json) 包含 chain.from_iterable、iter、next、partial、islice 与源码固定的 take。每项列出真实名称、版本、接口记法、求值时点、效果/异常、环境及限制。chain 有独立 native 惰性观察，其余证据不足明确 NOT_RUN；所有候选 admitted=false，没有绑定入正式库。批准类型不等于批准 Primitive，批准某候选不等于批准任务/recipe 或生产。

## 14. 逐项验收矩阵

| 编号 | 状态 | 依据/限制 |
| --- | --- | --- |
| AC-01 | PASS | 既有十项 seed 有真实语义路径，Link 与 Lower 分开，负例有效 |
| AC-02 | PASS | 明确源/域/审核接口、API/CLI、运行越域保护 |
| AC-03 | PARTIAL | 已支持类型贯通；泛型 Iterator/T-D 仍 BLOCKED_BY_SPEC |
| AC-04 | PASS | 本轮新增既有算子有检查与执行、独立有限行为证据；不是全集动态 Python |
| AC-05 | PASS | 未伪造默认/作用域；完整绑定仍 BLOCKED_BY_SPEC |
| AC-06 | PASS | 三试点共用同一翻译/验证规则 |
| AC-07 | BLOCKED_BY_SPEC | 三试点仍 0；flatten/chunked 另有 BLOCKED_BY_APPROVAL |
| AC-08 | PARTIAL | 默认完整数0→0；一明确 fixture 域为1，非普通收率或生产准入 |
| AC-09 | PASS | 独立有限 worker、原回归/Oracle、负例；不宣称通用等价 |
| AC-10 | PASS | 原始覆盖公式与门控不变，没有 syntax 替代或人为聚合 PASS |
| AC-11 | PASS | 最终双模式350，既有跳过1，D1/D2 8项通过 |
| AC-12 | PASS | 冻结逐文件/函数核查；无新增正式 Primitive |

## 15. 合并及生产判断

**不具备本工单的最终合并验收条件，不具备正式批量生产条件。** 可以审查本分支已实现能力和有限证据，但不能把 PARTIAL 当成三个试点完整覆盖。后续必须分别决定最小规格提案和 Primitive 准入，再补全相应实现与独立验收；其余原型不足继续归类为实现缺口，不以规格冻结推卸。

本分支正常 Git commit 交付，无 main 合并、强推、正式 50 任务生产或付费调用。报告不把 fixture harness 的输入事实审核冒充人类生产任务审批。最终提交号由 Git 历史和交付消息标识，避免在提交自身内容中产生循环摘要。
