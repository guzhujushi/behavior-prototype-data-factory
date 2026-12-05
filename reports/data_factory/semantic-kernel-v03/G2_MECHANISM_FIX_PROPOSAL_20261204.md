# G2 机制修复提案（工作稿，未批准）

> **状态：工作稿，未批准。** 方向已由用户 2026-12-04 决定（G2 先不批，走 (a) 修机制路线）；本文件只写提案，不批准任何事，不改变代码与默认行为，不启动实现。
>
> **G2 是什么：** flatten 的 `chain` 导入 prelude 来源批准（flatten 最小闭环计划 §3(b) 的 G2 门）。prelude 文档（`reports/data_factory/flatten-chain-prelude-pending.json`）本身已核实全对，但它宣称的效果不成立——`analyze()` 对真实包建不起 `chain` 的绑定。G2 先不批，等机制修好再重审。
>
> **不批准的内容：** 任何 Primitive 均未准入；`chain.from_iterable` 仍为 `admitted=false`；prelude 文档仍为 `review: pending`，未签发任何批准文件。
>
> **不变的东西：** BIR v0.2 / BCS v0.1 / Primitive v0.2 冻结版本与常量不变；不新增核心 IR；不新增 BIR 算子；不新增 BCS 必填字段；`coverage()` 公式、聚合检查与 `EVIDENCE.INDEPENDENT` 标准不变；`semantic_kernel` 默认关闭；不启动正式批量生产；G1 已批的 flatten 域（`list[list[int]]`，摘要 `0fdb4e63…102c0f`）不受影响。

## 0. 本提案回答什么

G2 核实（`~/workspace/proactivity/g2-verification-20261204.md`）+ 两次实跑确认的结论是：prelude 文档的事实全对，但机制接不上——分析器对真实包模块走不完初始化，`chain` 的绑定从未建立；而且试点级实跑证明，**今天把批准的 prelude 传给试点，报告反而变差**（孤立版 +3 个 UNKNOWN；依赖导入版多出一个 FAIL 检查，`FUNCTION.LOCAL` 由 UNKNOWN 变 FAIL）。

本提案给出修机制的三条候选路线（§2），以及它们共同必须满足的硬约束（§3）与可跑、可量的验收标准（§4）。提案本身须经评审；代码改动走分支，另行出实现提示词。

**先说结论：推荐候选 B**（收窄 prelude：只分析 `chain` 绑定所需的语句 + 全模块无重绑定扫描）。候选 A（完整建模）最通用但最重——它是 P2.4 实现记录明言推迟的“完整 Python 模块执行器”；候选 C（受信 prelude）代码量最小，但要先过“断言口径”这一概念关。§2.6 有对照表，§6 列出待决问题。

------------------------------------------------------------------------

## 1. 问题与根因

### 1.1 现状数字（全部已实跑，2026-12-04，天逸，`.venv-df`，只读）

**`analyze()` 对真实 prelude（批准测试版：`review.state='approved'` + 摘要在 allowlist 内）：**

- 状态 UNKNOWN；unknowns **93** 个；`unsafe_initialization=True`；`chain` 绑定为 None；`recipes` 绑定为空；`definitions` 为空。
- 不批时：UNKNOWN `'definition environment not authorized'`（授权门本身正常）。

**93 个 unknowns 的逐项构成（按 `(module, reason)` 计数，实跑）：**

| 模块 | 原因 | 数量 |
|---|---|---|
| `more_itertools.__init__` | `unmodeled module initialization: ImportFrom`（行 3、4，两条星导入） | 2 |
| `more_itertools.__init__` | `prior initialization path not established`（行 6，`__version__` 赋值） | 1 |
| `more_itertools.recipes` | `function definition path is not established`（67 个 FunctionDef 全数） | 67 |
| `more_itertools.recipes` | `prior initialization path not established`（6 条顶层 Assign 全数） | 6 |
| `more_itertools.recipes` | `unmodeled module initialization: Try` | 2 |
| `more_itertools.recipes` | `unmodeled module initialization: If` | 1 |
| `more_itertools.recipes` | `unmodeled module initialization: ClassDef` | 1 |
| `more_itertools.recipes` | `unmodeled module initialization: Import`（行 11，`import random`） | 1 |
| `more_itertools.recipes` | `module dependency missing: <owner>`（bisect、collections、contextlib、dataclasses、functools、heapq、itertools、math、operator、random、sys 各 1） | 11 |
| `more_itertools.recipes` | `selected function definition/current binding is not established: flatten` | 1 |

**试点级四组对照（`reverse()`，`context='slice'`，当前分支代码与 main `de3133f` 一致）：**

| 上下文 | 是否传批准 prelude | 检查数 | 非 PASS 数 | 关键项 |
|---|---|---|---|---|
| 孤立版 | 否（基线） | 8 | 6 | op:10:4 CALL_UNKNOWN，`name_unresolved: no import/module/builtin binding`；无 `PRIMITIVE.LOWER` |
| 孤立版 | 是 | 11 | **9** | op:10:4 理由变为 `environment_missing`，仍无 `pending_primitive`；新增 `DEFENV.ANALYSIS` UNKNOWN、`PY.DYNAMIC` context-obligation UNKNOWN、`CONTRACT.REQUIRES` UNKNOWN；交付的 bundle 摘要也变了（context-obligation 被插进 BIR） |
| 依赖导入版 | 否（基线） | 9 | 7 | `PRIMITIVE.LOWER` UNKNOWN op:11:4（`pending_primitive` 在，target 已定，`BOUND`） |
| 依赖导入版 | 是 | 10 | **8，其中 2 个 FAIL** | `DEFENV.ANALYSIS` **FAIL** `'slice source mismatch'`；`PRIMITIVE.LOWER` UNKNOWN 保留；`FUNCTION.LOCAL` UNKNOWN → **FAIL**；`workspace_commit` 门 FAIL |

**结论：** 今天传批准的 prelude 不但拿不到 `PRIMITIVE.LOWER`，反而让两份试点报告都变差。这是 G2 先不批的实测依据——不是追踪推测。

### 1.2 根因一：`__init__` 的两条星导入清空全部绑定

`__init__.py` 在文档内只有 4 条语句（源码以文档为准）：行 1 docstring；行 3 `from .more import *`；行 4 `from .recipes import *`；行 6 `__version__ = '11.2.1'`。

- `definition_environment.py:133`：`ImportFrom` 只处理非星导入（`all(a.name != '*' ...)`）；星导入落到 `:167` 的 `else` → `Unestablished('unmodeled module initialization: ImportFrom')`。
- `:174` 的 `has_effects` 判定：`ImportFrom` 本身就在效果节点类型（`Call/Attribute/Subscript/Import/ImportFrom`）里 → `effects=True`。
- `:61-70` 的 `unknown()`：`effects=True` 时置 `unsafe_initialization=True`，且 `:67` 清空**全部**模块的绑定、`:68` 清空定义、`:69` 污染全部模块、`:70` 清空 builtin 别名。
- 行 6 的 `__version__` 赋值随即在 `expression()` 的 `:73` 失败：模块已在 `path_unproven` 里 → `'prior initialization path not established'`。
- 更严重的是连锁：`analyze()` 的 `:266` 规定“任一依赖有 unknown，就把目标模块加入 `path_unproven`”——于是 recipes 的 67 个 FunctionDef 在 `:149` 全数失败（`'function definition path is not established'`），6 条 Assign 在 `:73` 全数失败。**两个星导入一到，整个模块的初始化路径就断了，`chain` 的绑定连被建立的机会都没有。**

### 1.3 根因二：recipes 的 11 个 stdlib 导入没有来源模块

recipes.py 顶层 90 条语句的构成：FunctionDef 67、ImportFrom 11、Assign 6、Try 2、Expr 1（docstring）、Import 1、If 1、ClassDef 1。

- 行 11 `import random`：只有 `import builtins` 在 `:128-132` 建模；普通 `import` 落到 `:167` → `'unmodeled module initialization: Import'`，且 `effects=True`（`:174`）。
- 行 13–40 的 11 个 `from X import ...`：`:133-141` 要求 owner 模块在文档内（`:138` 的 `self.module(owner)` → `:112` 的 `row is None` → `'module dependency missing: <owner>'`）。11 个缺失的 owner：bisect、collections、contextlib、dataclasses、functools、heapq、itertools、math、operator、random、sys。
- **关键一行：行 19–36 的 `from itertools import (...)` 含 `chain`，但 owner `itertools` 不在文档内**（文档的 `dependencies` 只有 `more_itertools.__init__`）——`:141` 的绑定句（`bindings[...] = self.modules[owner][...]`）永远执行不到。`global_reference('chain')`（`:212-213`）返回 None，`definitions` 为空。
- 附带：`TRUSTED_MODULES`（`reverse_profile.py:32-33`）只有 12 个模块；本次实际需要的 11 个里，bisect、dataclasses、heapq、sys 四个**不在**其中——即使要钉死 stdlib，也须先评审扩钉（见 §6 问题 2）。
- 另：6 条 Assign 里，42、101、1184 行为已建模表达式（常量列表、`object()` 调用、常量列表），268 行为名字引用，**1070、1227 行为 Call 表达式**（`tuple(sieve(211))`、`random.Random(...)`）——`expression()` 的 `:106` 对 Call 一律 `Unestablished`（`object()` 除外）。67 个 FunctionDef 里 1 个带装饰器（`:150-151` 装饰器求值未建模）、22 个带默认值（默认值须逐个核对是否在已建模表达式集合内）、4 个带 `*args/**kwargs`。这些是候选 A 必须逐项收敛的清单，不是猜测——实现时以 `analyze()` 重跑的 unknown census 为准。

### 1.4 根因三：`resolve()` 的环境义务检查先于导入检查

- `reverse_profile.py:204-205`：`environment_obligations` 非空、且名字不在 `independent_builtins` 里 → 直接返回 `environment_missing`，**根本到不了 `:206-208` 的导入检查**。
- 义务的来源（`reverse_ast.py:469-480`，`elaborate_reverse`）：`:469` 先算 `prelude_obligations()`（对 flatten 切片本身为空——切片只有函数，无导入、无默认值）；`:470` 调 `analyze()`；`:475-476` 只要 `unknowns` 非空就追加 `'related definition/initialization path is not established'`；`:477-478` 只有 `unsafe_initialization` 为 False 时才设 `independent_builtins`——本例 `unsafe` 为 True，所以 `independent_builtins` 根本没设，`:204` 的 `getattr(..., set())` 取到空集，`chain` 也被挡。
- 附带：`:474` 把 `definition()` 为 None 的全部函数名加入 `global_writes`（本例 67 个函数定义全未建立，全进 `global_writes`）。
- 孤立版 op:10:4 的两种死法：无 prelude 时 `:204` 不触发，走到 `:216` 的 `'no import/module/builtin binding'`；有批准 prelude 时 `:204` 触发，理由变为 `environment_missing`——**只是换了理由文字，仍是 `CALL_UNKNOWN`，`pending_primitive` 始终为空**（`:349-356` 的 pinned-descriptor 检查要求 `target` 非空）。

### 1.5 根因四（新发现，试点级实跑纠正核实记录）：slice 哈希门把依赖导入版挡在门外

- `definition_environment.py:258`：`source_hash(source) != doc['slice_hash']` → 抛 `'slice source mismatch'`，`analyze()` 在 `:277-278` 捕获后返回 `(None, {'status': 'FAIL', ...})`。
- `elaborate_reverse` 的 `:470` 与 `validate()` 的 `:591` 传给 `analyze()` 的 `source` 都是**上下文源码**；依赖导入版的源码是“导入块 + 切片”，哈希永远对不上只含切片的 `slice_hash`。
- 实测后果（纠正核实记录第 5 条的追踪预测）：依赖导入版 + 批准 prelude 时，`analyze()` 在哈希门就 FAIL 了，`definition_analysis` 为 None，`reverse_ast.py:471-480` 全部跳过，环境义务根本没加上——**所以 `PRIMITIVE.LOWER` 没丢，`pending_primitive` 保留**。核实记录里“依赖导入版会丢掉已有的 `PRIMITIVE.LOWER`”这一句追踪预测不成立，特此纠正；真正的损害在下一条。
- 真正的损害：`DEFENV.ANALYSIS` FAIL 被 emit（`validator.py:674-675`，只要传了 definition_environment 就 emit，不管证据是 UNKNOWN 还是 FAIL）；`FUNCTION.LOCAL` 是该函数全部非 final 检查的最差状态（`validator.py:702` 调 `gate_status`，`:60-61` 任一 FAIL 即 FAIL）——`DEFENV.ANALYSIS` 的 `function` 为 None，被计入每个函数的聚合，于是 `FUNCTION.LOCAL` 由 UNKNOWN 变 FAIL；再经 `:71` 的 `gates()`（任一 FAIL 检查即 `workspace_commit` FAIL），整份报告多出一个 FAIL 门。**含义：prelude 机制今天只能在孤立版被消费（源码恰好等于切片），而依赖导入版——唯一需要它的上下文——连门都进不去。** 这不是文档写错，是机制的 slice 身份口径与上下文源码口径不一致。三个候选都必须含 S1（§2.1）。

### 1.6 P2.4 前例的边界（本提案不重复开发 P2.4，只修分析器）

- first 14→10 是在**自有最小 fixture**上证实的：`reports/data_factory/p24-definition-environment/first-owned-fixture-environment.json`——模块 `fixture.module`，`dependencies: []`，`package_initialization: 'namespace-package'`，源码只有 `_marker=object()` 与 `def first(iterable, default=_marker)` 两条语句，全是已建模语句。
- P24 实现记录原话：该 fixture“不冒充实际 more-itertools 模块环境”；“当前不实现完整 Python 模块执行器”；“类型注解/装饰器、通用初始化调用和导入不在此第一阶段规则中”。
- 结论：P2.4 证实的是“机制在已建模语句上成立”，不是“机制在真实包模块上成立”。真实包这条路从未跑通过。本提案修的是分析器对真实包的建模能力，不是重做 P2.4 的信任机制（用户 2026-12-03 决定 1：受信输入域与 P2.4 机制不再重复开发）。

------------------------------------------------------------------------

## 2. 修复方案

### 2.1 共有子项 S1：slice 身份口径（三个候选都必须含）

- 问题：`definition_environment.py:258` 要求 `analyze()` 的 `source` 与 `slice_hash` 整源相等；依赖导入版源码含导入块，永不相等（见 §1.5）。
- 改法 S1-a（推荐）：把 `:258` 的整源相等改为两项——(i) 选中的函数与模块原文逐字一致（`:259-262` 已在做，保留）；(ii) `source` 的其余顶层语句须全部落在文档 `modules` 的 statements 表内（即非函数部分是已评审的导入块，不是任意源码）。实现点：`analyze()` 的 `:258-262`。
- 改法 S1-b（不推荐）：`reverse()` / `validate()` 在传 definition_environment 时把 `source_context` 换成切片本身（不含导入块）。代价：`analyze()` 看到的源码与 `elaborate_reverse` / `validate` 看到的源码不一致，`slice_hash` 的意义被掏空——而 `chain` 绑定恰恰来自导入块，无法证明“导入块不影响绑定结论”。
- 验收：S1 单独可测——依赖导入版 + 批准 prelude 时，`DEFENV.ANALYSIS` 不再是 `'slice source mismatch'`。

### 2.2 共有子项 S2：CLI plumbing

- 现状：`data_factory/cli.py` 只有 `--domain-approval`（`:42`）；`--input-domain` 与 `--domain-approval` 成对出现；全文无 `definition_environment` 字样——CLI 从不向 `reverse()` 传 definition_environment。`reverse()`（`data_factory/reverse_translate.py:341`）已接受 `definition_environment` + `environment_approvals`，并转发给 `elaborate_reverse`（`:351`）与 `validate`（`:378`）；`validate()`（`validator.py:585`）也已接受。
- 选择 S2-a（推荐）：补 `--environment-approval`（与 `--domain-approval` 同形：读 `{"approved_environment_digests": [...]}`，校验形状，传给 `reverse()`）。代价：一次 CLI 改动 + 端到端验证；收益：G2 批准文件有了真正的消费者，试点能从命令行复现。
- 选择 S2-b：继续只走内存内传递（`verify_supply_chain.py` 的做法），不补 CLI。代价为零，收益也为零——G2 的批准永远只能在测试脚本里消费，试点复现须手写脚本。S2-b 只有在机制修复本身不被采纳时才合理。
- 注意：S2 与三个候选正交，任何候选都可搭 S2-a 或 S2-b；提案建议随机制修复一起补 S2-a。

### 2.3 候选 A：完整建模——把 P2.4 明确推迟的模块执行器补上

- 目标：`Analysis.module()` 能走完 recipes.py 全部 90 条语句与 `__init__.py` 4 条语句，`chain` 绑定由分析建立。
- 改点（`behavior_proto/definition_environment.py`）：
  - **A1（`:128-141`）：钉死 stdlib 导入。** 新增 `PINNED_STDLIB_MODULES`（以 `reverse_profile.py:32-33` 的 `TRUSTED_MODULES` 为底，评审决定是否加入 bisect、dataclasses、heapq、sys）；`import X`（X 在钉死集内）绑定 live 模块对象；`from X import a` 绑定 live 属性（`getattr` 缺失 → 仍 `Unestablished`）。绑定必须用 live 对象（与 `PINNED_BUILTINS` 同理），并受 `:236-237` 的 pinned-builtin 运行时绑定检查同类保护。
  - **A2（`:133-141` 扩展）：同包星导入。** 把兄弟模块（`more.py`）加入文档 `dependencies` 并递归分析，按 CPython 语义绑定导出名（`__all__` 优先，无 `__all__` 则公开名）；或至少：星导入不清空绑定、只记录 unknown——后者须给出合理性论证（见风险），不能只写一句“星导入无效果”。
  - **A3（`:142-167` 扩展）：其余语句种类。** Try（2 个）、If（1 个）、ClassDef（1 个）、带 Call 值的 Assign（行 1070、1227）、带装饰器的 FunctionDef（1 个）——逐类建模，或证明其效果不触及模块绑定。Try/If 须按分支建模；ClassDef 须处理装饰器求值；Call 值 Assign 须建模表达式（目前 `expression()` 的 `:106` 对 Call 一律 `Unestablished`，`object()` 除外）。
  - **A4：含 S1-a。**
- 保留：授权门（`:234-235`）、逐模块摘要校验（`:254-257`）、fail-closed（任一未建模语句仍 UNKNOWN + 清空）、无新 IR。
- 风险：规模最大——这是 P2.4 实现记录明言推迟的“完整 Python 模块执行器”；星导入导出语义须与 CPython 逐字一致，否则是猜测；钉死集是新增信任面；Try/If/ClassDef 的建模量事先不可精确估计——验收须以 `analyze()` 重跑的 unknown census 为准，分轮收敛（先建模导入，再重跑 census，再定下一轮）。
- 适用：若目标是“P2.4 机制对真实包通用”，选 A；若只为 flatten/G2，A 过重。

### 2.4 候选 B：收窄 prelude——只分析 `chain` 绑定所需的语句 + 全模块无重绑定扫描（推荐）

- 目标：不建模整模块；只分析 import 块（行 19–36）与 `chain` 绑定，其余语句不出分析范围，但须机械证明它们动不了 `chain`。
- 改点：
  - **B1（`definition_environment.py`：`analyze()` 的 `:263-268` 与 `Analysis.module()`）：文档新增可选 `scope` 字段**（声明分析范围的语句 span 表；doc version 仍为 1 时以可选字段加入，须评审定格式）。`module()` 只走 scope 内的语句；scope 外语句跳过，不产生 unknown。
  - **B2（同文件，新增检查，复用 `:116-124` 的 `module_bound_names` 计算）：全模块无重绑定扫描。** `chain` 除 import 块本身外，不出现在任何 Store/Del、global/nonlocal、推导式、`for`/`with` 绑定位置，也无同名 def/class；另须 `chain` 不在 `global_writes` 内。扫描失败 → 整个 `analyze()` UNKNOWN（fail-closed）。注意：scope 外若有星导入，B2 须直接判失败——星导入可绑定任意名，没有兄弟模块源码在文档内就证不了“没绑 `chain`”。
  - **B3（A1 的最小版）：`from itertools import ...` 的绑定仍须建模**——itertools 是钉死模块，绑定 live 的 `itertools.chain`（与 `PINNED_CHAIN_DESCRIPTOR` 同一对象，`reverse_profile.py:36`）。其余 10 个 stdlib 导入在 scope 外，不处理。
  - **B4：含 S1-a。**
- 保留：授权门、摘要校验、fail-closed（scope 内任一未建模语句仍 UNKNOWN + 清空；扫描失败则全 UNKNOWN）；scope 的声明本身进入文档摘要（改 scope 须重批）。
- 风险：scope 是新概念——“范围外语句不影响绑定”的断言依赖 B2 扫描的完备性；扫描须覆盖所有绑定形式（Store/Del、global/nonlocal、推导式、`for`/`with`、def/class、import 别名、星导入），漏一种就是猜测；doc 格式变化须评审。
- 适用：只为 flatten/G2 且不愿动整模块建模时，B 是性价比最高的路线；但它是为单个绑定开的窄口，第二个候选要另写 scope。

### 2.5 候选 C：受信 prelude——信任根断言绑定，分析器只核对来源

- 目标：不模拟初始化。文档断言绑定（`chain` = `itertools.chain`，由行 19–36 的 import 建立），分析器核对断言的来源，不执行、不模拟模块体。
- 改点：
  - **C1（文档形状）：prelude 文档新增 `asserted_bindings` 一节**（每条：名字、目标、来源 span、来源语句摘要）；断言本身进入文档摘要（改断言须重批）。doc version 与字段格式须评审定。
  - **C2（`definition_environment.py`：`analyze()` 新增分支）：对每条断言做三项来源核对**——(i) 来源语句在文档模块源码的声明 span 内逐字存在（摘要已校验）；(ii) 全模块无重绑定扫描（同 B2，复用 `module_bound_names`）；(iii) 断言目标是钉死对象（`itertools.chain`，与 `PINNED_CHAIN_DESCRIPTOR` 同一性比对）。三项全过 → 把 live 对象写入 `modules[module][name]` 并记一条 event；任一项不过 → `analyze()` UNKNOWN（不猜绑定）。
  - **C3（同文件，`definition()` 的 `:195-201` 的平行口径）：flatten 本身的定义建立。** 选中函数与模块原文逐字一致（`:259-262` 已验证）即可视为定义已建立（签名与默认值取自被分析的切片本身，即 `analyze()` 的 `source` 参数）。注意：此口径只适用于“选中函数即被分析源码”的情形，不得推广到未被分析的函数。
  - **C4：含 S1-a**（C 也需要：断言核对时 `source` 仍是上下文源码）。
- 保留：授权门、摘要校验、fail-closed（核对失败即 UNKNOWN；断言覆盖的名字之外一律 UNKNOWN）；无新 IR。
- 风险：概念变化最大——机制的 docstring 原话是“never module execution”“Every binding/default still requires an applicable static rule”；C 把“分析建立”换成“断言 + 核对”，信任根从“源码身份”扩展到“语义断言”。边界必须钉死：断言只覆盖具名导入绑定（+ 选中函数定义），不得扩展为通用事实断言；否则 fail-closed 会被一个断言字段掏空。评审负担最重。
- 适用：若评审接受“来源核对可替代初始化模拟”这一口径，C 的代码量最小、上线最快；若不接受，C 不成立。

### 2.6 三候选对照

|  | 候选 A：完整建模 | 候选 B：收窄 prelude（推荐） | 候选 C：受信 prelude |
|---|---|---|---|
| 方向 | 分析建立全部绑定 | 分析建立所需绑定 + 扫描证其余无害 | 信任根断言 + 分析器核对来源 |
| 改动面 | `definition_environment.py` 多处 + 钉死集 + 文档扩到整包 | `analyze()`/`module()` 的 scope + B2 扫描 + 最小钉死绑定 | 文档新字段 + `analyze()` 新分支 + C3 口径 |
| 代码量 | 最大 | 中等 | 最小 |
| 信任面变化 | 新增钉死 stdlib 集 | 新增 scope 概念 | 新增语义断言概念（最大） |
| 通用性 | 真实包通用 | 只承诺 chain 这一绑定 | 只承诺断言的绑定 |
| 主要风险 | 规模不可预估；星导入须与 CPython 逐字一致 | B2 扫描漏一种绑定形式即猜测 | 概念关不过则整个候选不成立 |
| 与 P2.4 的关系 | 补上其明言推迟的执行器 | 不碰其设计，只加 scope | 改动其“分析建立”的基本方向 |

------------------------------------------------------------------------

## 3. 硬约束（每个候选都必须满足，否则不予考虑）

- **fail-closed 不动摇：** 不猜类型、不猜绑定；任一未建模 / 未核对的事实仍为 UNKNOWN；unknown 仍清空可能被影响的绑定（`definition_environment.py:61-70` 的语义不削弱——A2/B1/C2 的范围外处理须各自论证并经评审，不能默认“范围外即无害”）。
- **不针对试点函数硬编码：** 机制不得出现 flatten / chain / itertools 以外的名字特判。钉死集是“模块级”白名单（stdlib 模块名），不是函数名；B 的 scope 以语句 span 声明，不以函数名声明；C 的断言以“模块 + 名字 + span”声明。注意：A1/B3 的钉死集含 itertools——这是模块级白名单，不是 chain 特判；但须在评审中明确这一界限。
- **不改 coverage 口径：** `coverage()` 公式、聚合检查、`EVIDENCE.INDEPENDENT` 不变。
- **不新增核心 IR：** BIR / BCS / Primitive 版本常量不变；不新增 BIR 算子；不新增 BCS 必填字段。B/C 的文档新字段（`scope` / `asserted_bindings`）是 prelude 文档字段，不是 BCS 字段。
- **不动冻结版本口径：** BIR v0.2 / BCS v0.1 / Primitive v0.2；`semantic_kernel` 默认关闭（机制只在 `semantic_kernel` 下消费）。

------------------------------------------------------------------------

## 4. 验收标准

以下全部满足，才算机制修复验收通过；任一条不满足即不通过。

1. **`analyze()` 实跑：** 对批准测试版的真实 prelude（`review.state='approved'` + 摘要在 allowlist 内），`global_reference('chain')` 非空且 `is itertools.chain`；`unsafe_initialization` 的处置有明确口径（A：为 False；B/C：scope/断言外语句不置此旗，且口径写进规格）；unknowns 须逐项列出并处置（A：目标 0；B/C：scope/断言外的语句不计入，但须列出“范围外语句清单”供评审）。
2. **孤立版：** flatten op:10:4 真正出现 `pending_primitive`（`translation['calls']` 中该调用的 `pending_primitive` 为 `'itertools.chain.from_iterable'`，target 非空，`argument_binding` 为 `BOUND`）；孤立版非 PASS 数不高于基线 6（今天传批准 prelude 是 9——修复后不得比基线差）。
3. **依赖导入版：** `PRIMITIVE.LOWER` 检查保留（op:11:4 的 `pending_primitive` 在）；`DEFENV.ANALYSIS` 不为 FAIL；`FUNCTION.LOCAL` 不为 FAIL；`workspace_commit` 门不为 FAIL；依赖导入版非 PASS 数不高于基线 7。
4. **回归：** 全量 415 测试双模绿（414 过 + DF_T21 跳过）；冻结审计 0 违规；D1 10/10、D2 6/6。
5. **G1 不受影响：** `authorize()` 对 `flatten-trusted-domain.json` + `flatten-domain-approval.json` 仍 PASS（摘要 `0fdb4e63…102c0f`）。
6. **其余试点不退化：** chunked / first 两试点非 PASS 数不高于基线（chunked 16/20、first 14/14）；无新 FAIL 检查出现在三试点任一上下文。
7. **CLI：** S2-a 时 `reverse --environment-approval` 端到端跑通（依赖导入版 + 批准 prelude 的报告与内存内传递一致）；S2-b 时明确记录“无 CLI 消费者”并给出内存内复现命令。

------------------------------------------------------------------------

## 5. 适用域与非目标

- **适用域：** 本次修复服务 flatten/G2（`chain` 导入绑定）。候选 A 的成果可复用于后续真实包 prelude；B/C 的成果只承诺 `chain` 这一绑定（B 的 scope、C 的断言均按绑定逐条声明）。
- **非目标：** 不重做整个模块初始化建模（除非选 A，而 A 也只做到“recipes + `__init__` 走通”，不承诺任意包）；不碰 P1–P4 已合内容；不改 prelude 文档已批部分（G1 的域文档不动）；不碰 P4.1 verdict 机制（`stateful_certification.py` 不动）；不处理 chunked/first 的 prelude（各自由其文档另行提案）。
- **环境：** CPython 3.12.3；`.venv-df`；main `de3133f` 基线（本提案在 G1 分支 `4b79129` 上核实，代码与 main 一致）。

------------------------------------------------------------------------

## 6. 待决问题（须拍板；带推荐与代价）

1. **选哪个候选（A/B/C）？** 推荐 B。代价：A 最重但最通用；C 最快但要先过概念关；B 居中但只解决 `chain`。
2. **钉死 stdlib 集定多大？** 推荐：以 `TRUSTED_MODULES`（12 个）为底，只加本次实际需要的 4 个（bisect、dataclasses、heapq、sys）。代价：集越大信任面越大；集越小后续 prelude 越常要扩。
3. **星导入的口径？** 推荐：A2 按 CPython 语义建模（须兄弟模块源码在文档内）；B/C 遇星导入直接判失败（scope/断言外有星导入即 UNKNOWN）。代价：前者文档变大，后者遇星导入即停。
4. **scope / asserted_bindings 的文档字段格式与版本？** 推荐：可选字段加入，不升 version（version 仍为 1），字段名与形状由实现提案定。代价：旧文档无此字段，`analyze()` 须区分“无字段”（老行为）与“有字段”（新行为）。
5. **S1 选 S1-a 还是 S1-b？** 推荐 S1-a（改 `:258` 的相等口径）。代价：S1-b 更小但掏空 `slice_hash` 意义。
6. **S2 补不补 CLI？** 推荐补（S2-a）。代价：一次 CLI 改动 + 端到端验证；不补则 G2 批准无命令行消费者。
7. **`unsafe_initialization` 在 B/C 下的口径？** 推荐：scope/断言外的语句不置此旗，但须在文档中列出范围外语句并经评审；scope/断言内的未建模语句仍置旗并清空。代价：口径须写进规格，不能只留在实现里。

------------------------------------------------------------------------

## 7. 评审路径

1. **本提案经评审**（用户拍板候选与 §6 待决问题）。
2. **代码改动走分支：** Codex 只在分支上改，绝不直接动 main；Muse 验收后合并。先出实现提示词（按选定候选写，含 §4 验收命令），再动手。
3. **实现后按 §4 全量验收；** 验收通过后 G2 重审（另行决定，不在本提案内）；G2 通过后 W3 继续，仍待 G4。

------------------------------------------------------------------------

## 附录：来源对照

- 核实记录：`~/workspace/proactivity/g2-verification-20261204.md`（追踪结论 + 确认命令）。**注意：其中第 5 条“依赖导入版会丢掉 `PRIMITIVE.LOWER`”的追踪预测已被 2026-12-04 的试点级实跑纠正**——实际是 `DEFENV.ANALYSIS` FAIL（slice source mismatch），`PRIMITIVE.LOWER` 保留；本提案 §1.5 为纠正后的结论。
- 实跑证据（2026-12-04，天逸，`.venv-df`，只读）：`analyze()` 确认命令（UNKNOWN、93 unknowns、unsafe True、chain None）；93 unknowns 按 `(module, reason)` 计数；`reverse()` 四组对照（isolated/dependency-imports × 无/有批准 prelude），检查数 8/11/9/10。
- 代码（分支 `fix/g1-flatten-domain-approval` `4b79129`，代码与 main `de3133f` 一致）：`behavior_proto/definition_environment.py` 全文（`prepare` `:39-52`；`unknown` `:61-70`；`expression` `:72-106`；`module` `:108-193`；`definition` `:195-201`；`global_reference` `:212-213`；`analyze` `:228-278`）；`behavior_proto/reverse_profile.py`（`TRUSTED_MODULES` `:32-33`；`PINNED_BUILTINS` `:34`；`PINNED_CHAIN_DESCRIPTOR` `:36`；`prelude_obligations` `:147-192`；`resolve` `:194-230`；chain 返回事实 `:337-339`；pinned-descriptor 检查 `:349-356`）；`behavior_proto/reverse_ast.py`（context-obligation `:363-374`；`elaborate_reverse` `:457-480`；diagnostic `:530-535`）；`behavior_proto/validator.py`（`gate_status` `:60-61`；`gates` `:71`；`validate` `:585-594`；versions `:623-624`；`DEFENV.ANALYSIS` `:674-675`；`FUNCTION.LOCAL` `:702`）；`data_factory/cli.py:42`（仅 `--domain-approval`，全文无 `definition_environment`）；`data_factory/reverse_translate.py:341,351,378`（`reverse` 已接 definition_environment）。
- P2.4 前例：`reports/data_factory/p24-definition-environment/first-owned-fixture-environment.json`（`fixture.module`，`dependencies: []`，`namespace-package`，`_marker=object()` + `def first`）；`P24_DEFINITION_ENV_IMPLEMENTATION_20261202.md`（“不冒充实际 more-itertools 模块环境”“当前不实现完整 Python 模块执行器”）；`P24_DEFINITION_ENV_SPEC_20261202.md`。
- G1/G2 包：`reports/data_factory/flatten-chain-prelude-pending.json`（module `more_itertools.recipes`；modules `__init__` + recipes；dependencies `[__init__]`；`package_initialization` `source-modules`；statements recipes 90 / `__init__` 4；package more-itertools 11.2.1）；`flatten-trusted-domain.json`（G1 已批，摘要 `0fdb4e63…102c0f`；分支 `fix/g1-flatten-domain-approval` `4b79129`）。
- 基线数字：main `de3133f`，全量 415 测试（414 过 + DF_T21 跳过）双模绿；D1 10/10、D2 6/6；冻结审计 0 违规；三试点 coverage 0/7、0/56、0/16；flatten 孤立 6 / 依赖导入 7 非 PASS、零 FAIL；chunked 16/20、first 14/14。
- P4.1 提案（结构参照）：`~/workspace/p41-stateful-certification-proposal-20261203.md`。
- 用户决定：2026-12-04 G2 先不批，走 (a) 修机制路线；2026-12-03 九条决定（尤其第 1 条 P2.4 机制不再重复开发——本提案修的是分析器机制，不是重做 P2.4；第 7 条标准不变；第 9 条 C0 五要素）。
