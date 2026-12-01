# 逆向翻译器第二轮：规范语义展开与固定语料验收

本轮交付 canonical `prototype-0.2` BIR/BCS，Validator 检查交付本身；不再交付分析方言并验证降级副本。**未达到完整工单验收：三个试点 coverage 仍为 0，361 函数的真实完整覆盖仍为 0，不建议合并或批量生产。** 下列结果来自离线重测，无付费 API、Primitive 准入或任务生产。

## 1. 原始问题及根因

`5011b5e` 将 Python 节点保存为 `python`/`semantics: UNKNOWN` 分析对象；它们不是冻结 wire 的合法行为操作。`kernel_projection` 再把这些对象替换为 unsupported。故“结构无 unsupported 65 个”与合法 IR、可执行语义及原始 coverage 都不等价。

第二个独立问题是人口：默认值切片放开后，149 个函数变为 360 个，函数级 callable 拒绝数 115→228 不能直接解释为回归。第三个问题是只推断局部符号、没有完整返回流合并；调用名称匹配又把识别与建模混淆。

## 2. 已有组件复用及权威材料

已核对 [Proposal v0.8.6](../../../../docs/behavior-model-proposal-v0.8.6.md)、[Core v0.2（含 BIR/BCS/Primitive）](../../../../docs/spec/behavior-model-core-spec-v0.2(1).md)、[Python Profile 工单](../../../../docs/spec/python-profile-validator-work-order-v0.1.md)、[Data Factory Proposal](../../../../teacher-model-data-factory-proposal-v0.1.md)、本原型 DESIGN/README、[上一轮报告](REVERSE_FIX_TRANSLATOR_20261130.md)及实际代码。单独旧版 BIR v0.1 文档未找到，不补造其内容。

| 能力 | 实际复用 | 边界 |
| --- | --- | --- |
| Profile/类型语法/环境 | [profile.py](../../behavior_proto/profile.py)、现有 python-3.12 数据 | 不增加正式 union/泛型/协议类型 |
| 属性默认、继承和来源 | [elaborate.py](../../behavior_proto/elaborate.py) normalize | 这是属性缺省，不是 Python 参数默认值绑定器 |
| 编译器词法作用域 | symtable + [resolve.py](../../behavior_proto/resolve.py) scope_inventory/Value | 外部运行时对象值仍可未知 |
| 操作、符号、原始单位 | [inventory.py](../../behavior_proto/inventory.py) Translate/OP_NAMES/annotation | 原始 coverage 及分母不变 |
| 类型查询 | 现有 FunctionCheck.expression/literal_type/valid_type | 查询不产生可信验证证据 |
| Primitive 签名和链接 | [primitive.py](../../behavior_proto/primitive.py) CATALOG/link_primitives | 不新增、不准入候选；链接不等于可执行 |
| 结构及语义验证 | 原 shape、normalize、validate、ValidatorAdapter | 不替代、不放宽冻结内核 |

现有 normalize 负责属性与引用规范化，未实现 Python AST、参数绑定、任意调用、异常控制流展开。因此仅在非冻结翻译/Profile 适配层补充静态规则，不能声称旧 Elaborator 已具备这些能力。

## 3. 实际展开架构

```text
Python 源码 → AST + symtable（内部 sparse representation）
  → PythonReverseProfile：编译器绑定、可信 stdlib 对象身份、既有类型/签名查询
  → SemanticTranslate：已有 wire 操作 + 无法展开的显式义务
  → shape + normalize（默认属性、来源、引用）
  → 实际交付 canonical BIR/BCS → 原 ValidatorAdapter.check
  → 原验证诊断 + 原 inventory.coverage
```

AST、签名默认表达式、名称绑定、推断候选及语义缺口存于单独诊断材料；它们不冒充 wire 行为。标准库仅静态查询固定可信模块对象，不执行源文件 import/default。原 Resolver 仍在实际 validate 中完成引用检查；适配层的编译器索引用于确定 Python 绑定。

`validation.input_ref == bundle_ref`；验证报告的 bundle digest 与交付相符。旧 projection API 保留为 shape-check + deepcopy 恒等函数，拒绝旧分析方言。未支持节点从一开始就是 canonical unsupported，不先伪造已实现操作再删除其语义。

## 4. 修改文件与设计决策

- [reverse_ast.py](../../behavior_proto/reverse_ast.py)：canonical 展开、顺序/短路保护、原始源单位、精确源映射、定义时参数义务、docstring 元数据。
- [reverse_profile.py](../../behavior_proto/reverse_profile.py)：非冻结语言适配、真实对象绑定、调用分层、流敏感返回事实；不是新的正式 Profile 或 Validator。
- [reverse_translate.py](../../data_factory/reverse_translate.py)：直接验证交付、分析材料独立存储、带翻译版本的源引用；默认参数切片保留。
- [cli.py](../../data_factory/cli.py)：静态缓存键包含源码/规则/内核及环境指纹，避免恢复旧方言缓存。
- [ValidatorAdapter](../../data_factory/adapters/validator.py)：仅源证据重放按版本选择 translator、拒绝过期版本；既有保护字段与原 validate 不变。未版本化旧 fixture 继续旧重放路径。
- [测试](../../tests/test_reverse_semantic.py)、[独立 worker](../../tests/reverse_semantic_worker.py)、[既有逆向回归](../../tests/test_reverse_ast.py)、本报告及可复现证据。

默认参数不会被当作每次调用赋值。诊断保留表达式、定义时作用域绑定、对象共享、literal/mutable、UNKNOWN 值与身份、omitted≠None。wire 缺少调用绑定，因此加入 unsupported 和既有 BCS requires 文本契约；后者是待验证义务，不是实现。删除 BIR 占位也不能得到 PASS，修改契约被原 guarded-patch 拒绝。

## 5. 删除或重构的重复实现

| 旧组件 | 原性质 | 本轮处理 |
| --- | --- | --- |
| ReverseTranslate.operation | 混合原生操作与分析性语法映射 | 改为 SemanticTranslate；仅发既有操作 |
| CALL_REGISTRY | 名称识别表，无普遍可信行为契约 | 删除；实际模块/对象身份解析，既有 catalog 查询 |
| call_type | 按拼写返回类别，部分推断 | 删除；绑定后查询，外层类别仍是条件静态事实 |
| expression_type/infer | 零散类型表/局部推断 | 由 ReturnInference 统一流合并；操作类型复用内核查询 |
| translate_reverse | 交付分析方言 | 返回实际 canonical bundle，兼容原签名 |
| kernel_projection | 有损兼容收缩 | 恒等兼容函数；生产路径不用它 |

没有复制宽松 Validator；测试 worker 是拒绝 unsupported 的有限解释器，仅用于独立差分，不在生产验证路径内。

## 6. 三版本固定队列与固定调用位置

固定 CPython **3.12.3**。more-itertools `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179`；boltons `d31d821d56c8f7756af9c30a864077f2e5855321`。扫描所有非 test 路径的顶层 FunctionDef/AsyncFunctionDef，保留 decorator。历史代码由 git archive 解包进临时目录，用同一解释器/manifest 实测，不切换 main。

[manifest.json](reverse-semantic/manifest.json) 固定 361 个身份、限定名、文件路径、全文/哈希和 2223 个 AST Call 的 structural path/span/hash ID。A=361；B=原始 slice 149；C=原始不通过而新通过的211；余下1个装饰器仍阻塞。B 有733调用，C有1489调用，余下1调用仍计入 A。没有将遗漏输出当修复。

完整指标与逐位置结果见 [comparison.json](reverse-semantic/comparison.json)、三份原始压缩记录 [main](reverse-semantic/be3b568.json.gz)、[上一轮](reverse-semantic/5011b5e.json.gz)、[本轮](reverse-semantic/current.json.gz)。压缩仅节省体积，包含每函数源哈希、检查、coverage、返回类型、未支持操作及每调用状态。

| A全体指标 | be3b568 | 5011b5e | 本轮 |
| --- | --- | --- | --- |
| 总函数数 | 361 | 361 | 361 |
| 切片通过 | 149 | 360 | 360 |
| 切片失败 | 212 | 1 | 1 |
| 合法canonical交付数 | 361 | 0 | 361 |
| 固定/全体调用位置数 | 2223 | 2223 | 2223 |
| 已解析目标调用数 | 0 | 629 | 1020 |
| 实际语义建模调用数 | 0 | 0 | 3 |
| 部分建模调用数 | 13 | 0 | 659 |
| 固定/全体未建模调用数 | 2223 | 2223 | 2220 |
| 未建模调用率 | 100.0000% | 100.0000% | 99.8650% |
| 原coverage完整覆盖函数 | 0 | 0 | 0 |
| BCS外层已知returns函数 | 2 | 67 | 165 |
| BCS顶层UNKNOWN returns函数 | 359 | 294 | 196 |
| 原始单位分母 | 18410 | 18410 | 18410 |
| 原始explicit/mapped coverage | 0.0 | 0.0 | 0.0 |
| 仅结构无unsupported函数 | 2 | 65 | 2 |
| enter_behavior状态 | {'UNKNOWN': 360, 'FAIL': 1} | {'UNKNOWN': 361} | {'UNKNOWN': 357, 'FAIL': 4} |

| 固定队列 | 函数/调用 | 三版本语义建模调用 | 三版本未完整建模调用 | 三版本BCS外层已知returns |
| --- | --- | --- | --- | --- |
| B_original_sliced | 149/733 | 0 → 0 → 1 | 733 → 733 → 732 | 1 → 22 → 66 |
| C_newly_sliced | 211/1489 | 0 → 0 → 2 | 1489 → 1489 → 1487 | 1 → 45 → 99 |


“语义建模调用”表示在该源位置真正生成既有操作/契约；不表示其输入域、上游值或整个函数验证成功。本轮3个位置为 `_parse_wraps_expected` 的 bool、`rstrip_iter` 的 list()、`reverse_iter_lines` 的 bool。B队列仅1个，C队列2个。最后审查收紧 str/repr 可返回子类的精确域后，撤回了 `format_histogram_counts` 的 str.length 链接，未计作修复。原始 append 类局部支持保留为 PARTIALLY_MODELED，不假定整个调用完成。

独立重现原115个函数队列的 callable 拒绝：**115→72→24**。这是函数/旧原因分类，不是调用语义修复数；本轮分类文案也不同，不用24宣称完成91个调用。严格固定2223调用的语义建模才是 **0→0→3**，剩余2220均未完整建模。历史精细解析仅恢复能与 AST/wire 精确配对的位置；证据不足保持 UNKNOWN。

原始 coverage 每个函数有任一必要 behavior/commit 检查非 PASS 时，其全部单位归 U0。未给可信输入域的参数即使有注解仍 TYPE.INPUT UNKNOWN。361中只有6个零参数函数，其行为也有未决项。因此三版本 E/P/A/H=0、U0=18410，真实完整覆盖函数均0。旧“2→65”是无 unsupported 的结构数，不能作为真实完整覆盖。新增完整覆盖函数清单为空。

## 7. 三个试点的完整结果

[main 结果](reverse-semantic/pilots-be3b568.json)、[上一轮结果](reverse-semantic/pilots-5011b5e.json)、[本轮结果](reverse-semantic/pilots-current.json) 保留完整输入哈希、输出 BIR/BCS、实际 Validator 输入、所有检查/源位置及每原始单位 coverage。isolated 是原输入原分母；另设 dependency_imports，机械选取锁定原模块实际 import，不猜测 chain 的身份。二者分开比较。

| 原输入 | 三版本原始 E/总数 | 本轮 syntax E/总数 | 本轮 returns | 缺口 |
| --- | --- | --- | --- | --- |
| flatten | 0/7 → 0/7 → 0/7 | 3/7 | UNKNOWN；补齐真实 import 后 python.Iterator | 原切片无 chain 定义；补齐后仍缺 iterator 调用契约/输入域 |
| chunked | 0/56 → 0/56 → 0/56 | 14/56 | python.Iterator，元素信息另存 | 默认参数绑定、嵌套 closure、iter/partial/islice、异常和动态调用 |
| first | 0/16 → 0/16 → 0/16 | 9/16 | UNKNOWN | 元素/default 的泛型联合、sentinel、try/raise/next |

所有新增原始覆盖位置集合为空。syntax 是诊断性映射率，docstring 映射为 metadata，不等于执行或原覆盖。三试点交付/输入本轮全部一致，上一轮全部不一致；本轮另有真实 CLI slice 路径与 API bundle 一致性断言。详细操作及 BCS 字段直接见完整 JSON，不用汇总替代原证据。

## 8. 新增规范语义操作与依据

没有新增 wire opcode。复用 assign/return/branch/foreach/append、已有 scalar/list/tuple 表达式和已准入 Primitive：

- 链式赋值用临时值保证 RHS 一次；已知平坦序列 unpack 先求全部 RHS 后写目标；精确 int 的局部 augassign。
- and/or 按右嵌套展开，保留短路和对象 truth test 次数；bool(x) 用 not(not(x))，bool() 为 False。只有真实 builtin 身份及合法实参形态才使用。
- 链式比较只对已证明无副作用且可复用的操作数展开；其他显式 UNKNOWN。identity/membership 不伪装为 equality。
- list()/tuple() 空调用保留真实分配表示。非空迭代转换不假装已支持。
- Primitive 链接只在目标、绑定、已知精确域满足现有签名时生成；任意用户对象的 str/repr 可返回字符串子类，因此仅保留类别而不据此建立精确 str 域；异常、读写或可执行证据仍由原内核决定。没有“认识 len 就全支持”的规则。
- docstring 内容进入现有 description 属性并保留 trace；pass 是可证明无行为的源单位。未删除后续未支持语句。
- Try/Raise/Subscript/Yield 不剥掉控制语义后冒充内部语句；明确 unsupported + 原文/AST 诊断。

依据为原 Python Profile、编译器词法绑定、CPython既有行为与冻结操作语义。独立行为对照见第10节；这里只证明已实现子集。

## 9. 返回类型推断

追踪常量、现有操作类型、局部赋值/交换、分支/循环、隐式 None、确定 raise 终止、不可达路径、yield/yield from、嵌套函数的条件返回事实。显式注解、推断、候选和独立验证分字段存储；注解不是可信输入域。

同型合并；T/None 使用现有 optional；list 元素不一致保守宽化；任意异型、未知路径保留 UNKNOWN 及候选。普通调用返回类别与 Generator 调用对象、yield 元素、生成器最终 Return 分开。冻结 checker 的 BCS returns 指向内部 Return/fallthrough，因此 Generator 的调用类别存诊断，不能拿它与内部 None 比较。

known_return_type_count 为 BCS returns 外层非顶层 UNKNOWN 的函数数（包含 named/base UNKNOWN、list[UNKNOWN]、生成器内部最终值），**不是完整可信类型数**：2→67→165。补齐原 import 的 flatten 和原 chunked 保留 Iterator，未因 list 输入伪造成 list 返回。first 保留 input 的 element_of 与 default 参数来源候选；wire 不支持一般类型变量/联合关系，最终仍 UNKNOWN。

本轮4个 enter_behavior FAIL：always_iterable、always_reversible、iequals、to_unicode。静态推断可知正常返回类别，但它们关键 Return 在未展开 Try 内，checker看到 fallthrough None。保持失败，未把推断降级以刷绿；不是认定原 Python 错误。

## 10. 独立行为验证

[worker](../../tests/reverse_semantic_worker.py) 以 CPython 原程序为 Oracle，对实际 canonical IR 作另一份有限解释；不调用原 Python 作为 IR fallback，遇 unsupported 拒绝。独立子进程有资源与审计限制。结果 [behavior.json](reverse-semantic/behavior.json)：

- 32 次有限行为比较，覆盖短路、副作用 truth 次数、正常/边界/异常、顺序和赋值；含锁定语料 `_cardinalize_time_unit` 与 `default_visit` 的源哈希校验。
- 其中7次还通过既有 lower 的生成代码比较，其余明确记录现有 lower 不支持的限制。
- 5次原生 Iterator/Generator 外层类型观察；Iterator/Generator IR 执行 **NOT_RUN**，未声称行为等价。

真实语料的两段固定源码从锁定manifest读取并核验原始哈希，单元测试不依赖临时checkout；[可移植Oracle普通](reverse-semantic/portable-oracle.log)、[-O](reverse-semantic/portable-oracle-opt.log)已复测。

这是有限测试，不是普遍等价证明、任务准入或试点全部行为验证。没有按 flatten/chunked/first 名称设置生产规则。


可信证据分层（全361函数；无该类检查记NOT_RUN，不能当PASS）：

| 原检查族 | 检查状态计数 | 函数状态计数 |
| --- | --- | --- |
| structure | {'PASS': 361} | {'PASS': 361} |
| binding | {'PASS': 361} | {'PASS': 361} |
| type | {'UNKNOWN': 1171, 'PASS': 70} | {'UNKNOWN': 357, 'NOT_RUN': 4} |
| contract | {'UNKNOWN': 211} | {'UNKNOWN': 211, 'NOT_RUN': 150} |
| independent_evidence | {'UNKNOWN': 361} | {'UNKNOWN': 361} |

原始分层见[evidence-levels.json](reverse-semantic/evidence-levels.json)，最终代码指纹/证据哈希与测试收据见[verification.json](reverse-semantic/verification.json)。此表的type PASS只指现有TYPE检查，仍可能受其他未知行为阻塞；独立32次行为比较单独计量，不自动填充语料EVIDENCE证据。

## 11. 回归测试与冻结证明

普通与 `-O` 全量各 **335 tests，334通过、1跳过（原 DF_T21）**：[普通日志](reverse-semantic/tests-stable.log)、[-O日志](reverse-semantic/tests-stable-opt.log)。335=原311+新增24；原301项及冻结测试未改。上一轮新增10个逆向测试方法/场景保留，但按用户新要求收紧“合法交付/同一验证输入”等断言；旧断言期待旧方言/不同投影输入，不能继续原样保留。没有删除或跳过这些场景；迁移后又补查原默认依赖kind、starred实参/keyword证据：[普通10项](reverse-semantic/round1-scenarios-final.log)、[-O10项](reverse-semantic/round1-scenarios-final-opt.log)。

全量启动后补充默认绑定 requires 保护，以及 str/repr 可返回子类时不建立精确 builtin 域的保护及对应测试；最终小范围 normal/-O 复测包含61项（reverse_ast、reverse_semantic、Data Factory），各60通过、原1项跳过：[普通](reverse-semantic/tests-final-targeted.log)、[-O](reverse-semantic/tests-final-targeted-opt.log)。D1/D2 已在全量中运行；另保留[D1关键2项](reverse-semantic/d1-acceptance.log)和[D2全部6项](reverse-semantic/d1-d2-acceptance.log)复测日志。

早期并行开发期间一次全量 normal/-O 都遇到 Runtime frontier 的 BLOCKED：执行时改动被其代码指纹检测为 STALE。源码固定后的单项复测通过，再运行上述完整335项通过。未关闭指纹检查。中间专项断言也曾把残余 source map 造成的 SCHEMA FAIL误期待为UNKNOWN；已增加清理映射后的原 validate UNKNOWN 检查。中间失败不作为成功证据。

[frozen-surface.json](reverse-semantic/frozen-surface.json) 对5011b5e追踪的126个内核/Runtime/Scorer/原测试/冻结示例配置文件逐文件 SHA256相等；[gaps.py](reverse-semantic/gaps.py) 自动失败于任何变更。翻译层、薄适配源重放与上一轮自有测试的变更已明确排除，未冒充冻结内核不变证明。正式规格及任务/recipe无改动。

## 12. 尚未支持的 Python 语义

任意外部/动态调用、一般参数绑定、源模块执行后的环境值、星号 import、动态属性/descriptor、用户协议、复杂拆包、闭包调用、异常边、下标/切片、完整迭代/暂停行为、异步、一般 union/泛型尚未完成。已解析但无契约仍 RESOLVED/PARTIAL，未知目标 UNKNOWN；定义时调用与嵌套 lambda/comprehension/class 的作用域不借用外层假解析。

UNKNOWN 分类包含 syntax_unsupported、semantic_unsupported、name_unresolved、type_unknown、external_contract_missing、environment_unknown、frozen_wire_gap。每条含原因、位置、可知目标/返回局部事实。UNKNOWN 不暗示纯、安全或无异常。

## 13. 规格缺口与最小复现

可运行 [gaps.py](reverse-semantic/gaps.py)，完整原 validate 证据见 [spec-gaps.json](reverse-semantic/spec-gaps.json)。**Core文本本身有 get_item/try_catch/raise；阻塞指当前冻结原型 wire/Profile/Validator 的可执行子集，不误称全部正式 BIR 不能表达异常。**

| 最小程序/探针 | 实际阻塞 | 影响与解阻条件 |
| --- | --- | --- |
| `def f(x:int)->int: return x` | 默认 TYPE.INPUT UNKNOWN，原coverage0；独立可信int fixture才为1 | 所有有参数函数；需独立输入域证据，不能自动信注解或改coverage |
| `from itertools import chain; def f(x): return chain.from_iterable(x)`（合法换行） | 目标可知但无已准入行为契约/调用wire | flatten/同类；需审查现有协议/候选准入，不可隐式Primitive |
| `def f(): yield 1` | 无冻结yield暂停操作；内部final None≠调用Generator | 生成器；需正式执行协议支持 |
| `try: return 1 / except: return 2`（函数内合法缩进） | wire无try_catch；内核看到unsupported后fallthrough | 异常流；不能只铺平body |
| `def f(x): return x[0]` | frozen OPS无getitem | first及索引/切片类；扩展须另审 |
| `def f(x=[]): return x` | 无definition-time对象/遗漏值/参数模式wire | 默认共享与sentinel；保留待证契约 |
| 返回element_of(input)或default | 无一般union/typevar/结构Iterator协议 | first关系仅诊断可存，BCS UNKNOWN |

结构拒绝探针覆盖 try_catch/raise/get_item、未准入Primitive ID、额外signature字段；类型查询证明一般union/结构iterator非法。合法 nominal Iterator 只保留外层身份，base UNKNOWN不提供迭代协议。不能用字符串ID伪装完整类型能力。

## 14. 50任务生产目标的真实进度

本轮新增正式可生产任务 **0/50**；不启动生产、不准入20冻结任务外的新记录、不批准10待审recipe或Primitive、不训练网络。结构上“2/361、65/361”不是已具有可信接口、Oracle和可执行证据的任务数。付费/live LLM **NOT_RUN**；回归的本地HTTP/mock fixture明确只是测试，不能证明live路径可用。

## 15. 验收矩阵与合并建议

| 验收项 | 状态 | 实际证据 | 剩余问题 |
| --- | --- | --- | --- |
| AC-01 | PASS | canonical实际链路、Profile来源、原Resolver/Validator及重放测试 | 仅支持可证明子集，不代表全Python |
| AC-02 | BLOCKED_BY_SPEC | 三试点原分母0/7、0/56、0/16；完整源位置与MRE | 可执行子集/输入域/契约不足 |
| AC-03 | PASS | 输入ref/交付ref、digest、API/CLI相等；投影恒等 | 无有损副本 |
| AC-04 | PARTIAL | 原115队列独立复现115→72；固定调用0→0→3，B中0→0→1 | 改善极小，2220未完整建模；不计名称识别为修复 |
| AC-05 | PARTIAL | dependency-complete flatten/原chunked Iterator；first关系保留 | 原flatten缺import，first泛型与union不可表达 |
| AC-06 | FAIL | 原coverage完整0→0→0，结构2→65→2；新增清单空 | 无真实函数收率改善 |
| AC-07 | PASS | 两模式335项；冻结126文件receipt；最终专项收据 | 原DF_T21仍跳过；自有10测试断言迁移已披露 |
| AC-08 | PASS | 结构/类型/契约来自原检查，独立行为单独记录 | iterator IR/live未运行，不报PASS |

**不建议合并，不具备正式批量生产条件。** 本轮修复了交付/验证一致性、计量可比性及部分真实展开，但没有达到试点覆盖与完整函数收率目标。应将本分支视为可审查的局部修复；后续需单独决策冻结原型的协议/异常/参数绑定能力及可信输入域/外部契约供给。

### 可复现命令

在原型根目录运行；历史版本需本地git对象，源checkout需与manifest锁定哈希一致。三个原试点输入已保存于[inputs](reverse-semantic/inputs/)，其与manifest函数源码仅末尾换行不同，原试点哈希单独保留。首次构建manifest的命令仅用于重新建立新实验，不覆盖本次锁定证据。

```sh
.venv-df/bin/python reports/data_factory/reverse-semantic/scan.py --version be3b568
.venv-df/bin/python reports/data_factory/reverse-semantic/scan.py --version 5011b5e
.venv-df/bin/python reports/data_factory/reverse-semantic/scan.py --version current
.venv-df/bin/python reports/data_factory/reverse-semantic/scan.py --version compare
.venv-df/bin/python reports/data_factory/reverse-semantic/pilots.py --version current
.venv-df/bin/python reports/data_factory/reverse-semantic/gaps.py
.venv-df/bin/python reports/data_factory/reverse-semantic/finalize.py
.venv-df/bin/python -m unittest discover -s tests
.venv-df/bin/python -O -m unittest discover -s tests
```
