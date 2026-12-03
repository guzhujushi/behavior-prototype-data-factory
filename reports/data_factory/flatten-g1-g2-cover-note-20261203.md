# flatten G1/G2 评审包说明（W1 + W2 草稿，2026-12-03）

> **文件性质：评审包草稿，不是批准。** 四份 JSON 全是 `review: pending`，
> 没有任何一项自称已批准。G1（域文档批准）与 G2（prelude 来源批准）只能由用户作出；
> 批准的签发方式见下文“用户还须做的事”。本说明不改代码、不提交、不批准任何事项。
> 基线：main `de3133f`；more-itertools `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179`（简称 `aa99776`）；CPython 3.12.3。

## G1 批准记录（2026-12-04）

- **决定：** G1 通过。`flatten-trusted-domain.json` 获批，域 `list_of_lists : list[list[int]]` 接受为 flatten 的受信输入域。
- **审查人：** Muse（用户 2026-12-04 委托：“你直接审就可以了”）。独立核实：bundle_digest 与 source_hash 在 main `de3133f` 上重算一致；`describe()` 通过；域与源码 / doctest / Oracle Part C 逐项对上；`authorize()` 正负用例均已验证（见下）。
- **最终摘要：** `0fdb4e63691de6f8137c6e2f08557abdf887702bf823d36ad127e5a264102c0f`（批准后文档的 `digest()`）。
- **批准文件：** `flatten-domain-approval.json`（新建，独立文件，未并入已有的 `fixture-domain-approval.json`——后者的 SHA 钉在 `release-verification.json` 里，动它会把旧钉弄脏；CLI `--domain-approval` 接受任意路径）。
- **生效验证：** `authorize()` 对批准后文档 + 批准文件 + bundle + 源码返回 PASS（“explicitly approved task domain; restricted guarantee”）；待批摘要、无批准、错源码三项分别回 UNKNOWN / UNKNOWN / FAIL，fail-closed 完好。
- **批准前修正：** `evidence_ref` 里悬空的“P1 acceptance item 1”引文已改为 flatten 计划 §3(a)；“Part C”已注明是 flatten 计划 §3(e) 的分节名；MISSING“empty input”已注明是缺 Oracle 证据、不是域外（`[]` 本身在域内）。
- **“未能核实项 1”已解决：** bundle_digest 已算出填入，`describe()` 通过。
- chunked / first / G2 仍待审，不变。

## 四份文件

| 文件 | 内容 | 状态 |
|---|---|---|
| `flatten-trusted-domain.json`（1,299 B） | W1：flatten 受信输入域，提议 `list_of_lists : list[list[int]]` | G1 已批（2026-12-04） |
| `chunked-trusted-domain.json`（1,485 B） | W1：chunked 受信输入域（草稿，后审） | 不在本计划验收内 |
| `first-trusted-domain.json`（1,102 B） | W1：first 受信输入域（草稿，后审） | 不在本计划验收内 |
| `flatten-chain-prelude-pending.json`（54,675 B） | W2：flatten 的 `chain` 导入定义环境（仅此一项） | G2 待签发 |

## 每份文件主张什么、不主张什么

**W1 三份（域文档）。** 只主张：所列参数在所列精确类型内的输入域。
`flatten-trusted-domain.json` 主张 `list_of_lists` 是外层 list、内层 list、元素精确 int；
`chunked` 主张 `iterable: list[int]`、`n: int`（约束 `min: 0`，见源码 `more.py:234-235` 的
`n < 0 → ValueError`）、`strict: bool`；`first` 只主张 `iterable: list[int]`，
**`default` 一项有意未列**——它或是省略（→ `_marker` 哨兵对象）或是任意类型的值，
现有证据不能把它写成一个精确内置类型；它是 P2.4 定义环境的事，不是输入域的事。
三份都不主张：返回类型、Primitive 准入、定义环境。域是评审决定，不是机制默认；
没有把任何域放宽到“任意可迭代”，多态域 `list[list[T]]` 明确不在提议内。

**W2 一份（prelude 文档）。** 只主张：`recipes.py` 里 `chain` 这一名的定义环境事实——
它由 `from itertools import (...)` 语句引入（见下文逐定义条目），在 `flatten` 内无遮蔽，
在 `recipes.py` 内无重绑定。不主张：输入域、返回类型、Primitive 准入。
`recipes.py` 其他模块级语句（`import random` 等）不在本文件认证范围内，不执行、不假定。
注意：本文件只提供分析证据，不保证 `analyze()` 返回 PASS（见“分析结果预期”）。

### W2 逐定义条目（JSON 的 schema 没有 definitions 字段，条目写在这里）

- 来源文件：`more_itertools/recipes.py`（`aa99776`，SHA `227cd3fd…421f0e`，46,417 字节）。
- span：`from itertools import (...)` 语句，**`recipes.py:19–36`**，其中 `chain` 一名在**第 21 行**。
  **纠正：flatten 计划 §2/§3(b)/§9 写的是 `17–32`，是错的。** 第 17 行是
  `from functools import lru_cache, reduce`，第 18 行是 heapq 导入；该语句实际起于 19 行、
  止于 36 行（右括号）。本文件用核实后的 `[19, 36]`（该 span 也在 `modules` 的
  `statements` 表里；first 模板的同一张表同样记为 `[19, 36]`）。
- 定义形式：from-import 引入的 stdlib 名（`itertools.chain`），无 asname。
- 源码 SHA：模块 SHA 见上；切片（flatten 函数源，`recipes.py:301–310`）SHA
  `e2fb8313…79a9a3b`（即本文件 `slice_hash`，与 W1 flatten 文档的 `source_hash` 是同一值——
  两份文件绑定的是同一个切片字符串）。

## 核实过的值与方法（全部是本轮现算的，不是抄来的）

- **源码 SHA**：`recipes.py` `227cd3fd…421f0e`、`more.py` `a350948d…12526`、
  `__init__.py` `e7988a22…aeccc`——均为 `sha256(文件原文)`，与 first 模板里的三值逐字一致。
- **切片 SHA**：`ast.get_source_segment` 取目标函数源（行首到行尾，无尾随换行）再 `sha256`。
  flatten `e2fb8313…79a9a3b`、chunked `6a09a7c7…320cc`、first `3f0f831e…38238`。
  约定本身已验证：first 的值与 first 模板的 `slice_hash` 逐字一致，说明切片取法与
  P2.4 生成器（`verify_supply_chain.py`）一致。
- **profile_hash**：`be73349a…aa926`——对 main 的 `behavior_proto/data/python-3.12.json`
  取解析后对象、`digest()`（`sha256(json.dumps(sort_keys=True, …))`）算得；
  与 first 模板的值逐字一致，说明 main 的 PROFILE 未变。
- **statements 表**：`ast` 顶层语句 `[lineno, end_lineno]`。recipes.py 90 条（与 first 模板
  的表前 12 条及全长一致）；`__init__.py` `[[1,1],[3,3],[4,4],[6,6]]`。
- **chain 扫描**（对 `aa99776` 的 `recipes.py` 全文跑 `ast`，结果逐条）：
  `chain` 出现 10 处，全是 Load；无任何 `Assign`/`AugAssign`/`AnnAssign`/`Delete`/
  `global`/`nonlocal`/推导式/`for`/`with` 绑定 `chain`；无名为 `chain` 的 def/class；
  无 `import ... as chain`；`flatten` 内无对 `chain` 的 Store；全文件唯一的 itertools
  导入就是 19–36 行那一条（953 行的 `from itertools import batched` 在函数内，与 `chain` 无关）。
  结论：无重绑定、无遮蔽——三项约束核实通过，不是断言。
- **W1 schema**：逐字段对过 `behavior_proto/input_domain.py` 的 `describe()`——
  8 个键恰好、`version` 1、`boundary` 恰为 `exact-builtin-task-domain`、类型递归精确、
  约束只用 `min`（仅限精确 int）。`review` 三键齐全、`state` pending。
- **W2 schema**：逐字段对过 `behavior_proto/definition_environment.py` 的 `prepare()` 与
  `analyze()`——11 个键恰好；`dependencies` 等于 `sorted(set(modules) - {module})`；
  `package_initialization` 取 `source-modules`（见下文说明）；`invalidation` 六项原样。

## 用户还须做的事

**G1（flatten 域文档批准）。** 审 `flatten-trusted-domain.json`：域 `list[list[int]]`
是否接受；`bundle_digest` 填好后再算一次文档摘要。批准的签发方式：批准人算出**最终版文档**
的 `digest()`（`behavior_proto.input_domain.digest`，即 `sha256(json.dumps(sort_keys=True, …))`），
把该 digest 写进**外部批准文件**（approvals allowlist），在校验时作为 `domain_approvals`
传给 `authorize()`。文档本身 `review.state` 改不改不重要——`authorize()` 只认外部 allowlist
里的 digest 加 `review.state == 'approved'`，文档自己写 `approved` 不算数。
chunked/first 两份同理，但评审在后，不在本计划验收内。

**G2（prelude 来源批准）。** 审 `flatten-chain-prelude-pending.json`（含本说明的逐定义条目
与扫描结果）。签发方式同上：批准人算出最终版文档的 `digest()`，写进外部批准文件，
在校验时作为 `environment_approvals` 传给 `analyze()`（见 `verify_supply_chain.py` 的
guarded replay：有批准通过、无批准拒绝）。文档本身永远不能自授权。

**分析结果预期（G2 签发不等于分析 PASS）。** `analyze()` 对真实包只会报告它能建立的事实；
`__init__.py` 的 star import 与 `recipes.py` 里大量未建模语句（`Try`、`ClassDef`、
条件导入等）会按设计记为 UNKNOWN。G2 的作用是授权这次分析、让 `chain` 的绑定事实
（无重绑定、无遮蔽）可被引用，从而使孤立版 `op:10:4` 的 `name_unresolved` 消除、
PRIMITIVE.LOWER 检查出现（flatten 计划 §3(b)）；它不是“`analyze()` 返回 PASS”的承诺。

## 未能核实项（逐条列明，含补齐方法）

1. **三份 W1 文档的 `bundle_digest` 均为空位。** 它是 `digest(bundle)`，
   `bundle` 是 `elaborate_reverse` 对切片的实际产出；本轮没有可运行的机制代码
   （天逸 SSH 在本会话被禁，本地 `df-push`/`pr2-check` 是旧版残本，无 `input_domain.py`
   等文件），算不出来。字段已按任务要求写成显式占位
   （`TO BE VERIFIED: run data_factory.input_domains.prepare …`），不是一个假哈希——
   占位值通不过 `describe()` 的 64 位 hex 检查，绝不会被误当成已批准。补齐方法（天逸，main `de3133f`）：
   ```python
   import ast
   from data_factory.input_domains import prepare
   from behavior_proto.input_domain import digest
   src = open('/tmp/mi-pilot/more_itertools/recipes.py').read()  # more.py 同理
   node = next(n for n in ast.parse(src).body
               if isinstance(n, ast.FunctionDef) and n.name == 'flatten')
   selected = ast.get_source_segment(src, node)
   functions = {'fn:flatten': {'fn:flatten/sym:list_of_lists':
       {'type': {'list': {'list': {'builtin': 'int'}}}, 'constraints': {}}}}
   preview = prepare(selected, functions,
       reference='locked repository more-itertools@aa9977698a5e6ae15d3fdfac08a5fc5621c4e179:recipes.py:flatten',
       kind='task')
   preview['domain']['source_hash']   # 应为 e2fb8313…79a9a3b，与本文件一致
   preview['domain']['bundle_digest']  # 填入本文件
   digest(preview['domain'])          # 供 G1 批准文件用
   ```
   注意：`prepare()` 会把 `review` 重置为 `pending/UNREVIEWED/NOT_RUN`；
   本文件的 `evidence_ref` 是草稿所填的引用，重新生成时须由评审人重新填入，
   之后再算最终版的 `digest()` 供批准。
2. **DOCTEST_ORACLE 的逐案引用未能核实。** `reports/data_factory/DOCTEST_ORACLE_20261130.md`
   不在仓库 main `de3133f` 里（天逸未跟踪副本，SSH 被禁无法读取）。本包引用的 Oracle 数字
   来自已核实的来源：flatten Part C（计划 §3(e)：1 正例 + 1 机械反例，MISSING 三项），
   chunked/first 的 doctest（源码原文）与已知缺口分支（`strict=True`、`first` 空输入无默认
   ——2026-11-30 汇总）。chunked/first 文档里的 “Oracle cases … per-case IDs to be confirmed”
   须对照天逸那份报告补上案号，不得凭印象填。
3. **`constraints.package_initialization` 的取值。** main 的 `prepare()` 默认值是
   `'namespace-package'`，first 文档生成时由 `verify_supply_chain.py` 显式改写为
   `'source-modules'`；`analyze()` 两者都接受，后者要求父包 `__init__` 源码在 `modules` 里
   （本文件已含 `more_itertools.__init__`）。本文件沿用 first 文档的 `'source-modules'`。
   若评审人认为应与 `prepare()` 默认一致，改回 `'namespace-package'` 即可，但须同步重算文档摘要。
4. **`environment` 字段。** 取的是模板与 first 文档一致的值
   `{"implementation": "CPython", "python": "3.12.3", "optimize": 0}`；
   `prepare()` 在天逸运行时会自己填 `environment()`，以那次运行的值为准。

## 附：为什么 JSON 里没有说明文字

`describe()`（W1）与 `prepare()`（W2）都要求恰好固定的键集合，多一个键即非法。
所以“主张/不主张”、逐定义条目、扫描结果、未核实项全部写在本说明里，不进 JSON。
JSON 只含机制要消费的字段。
