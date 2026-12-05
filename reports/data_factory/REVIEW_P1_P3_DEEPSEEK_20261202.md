# P1 / P3 一审核对表（DeepSeek，2026-12-02）

审计对象：`fix/p1-type-system-20261202`（86d6afd）与 `fix/p3-identity-membership-20261202`（d805bcd），基线均为 `69be281`。

审计方式：只读。两分支已导出为 `/tmp/review-p1`、`/tmp/review-p3`；全量日志只读核对，未重跑全量；定向测试按提示词允许范围复核并重跑（P1 14/14、P3 8/8）；未改代码、未改报告、未提交、未合并、未推送。下文证据路径均为证据仓库内路径。

---

## P1（`fix/p1-type-system-20261202`）

**总体结论：PARTIAL，相符。** 报告明确写“状态 PARTIAL / 未达到 flatten 闭环验收”（`reports/data_factory/P1_TYPE_SYSTEM_20261202.md:3`），三试点 coverage 全部未变（`:18-22`），P1 负责项仍为 UNKNOWN。未发现伪造数字或越界改动；但“nested-list flatten 返回 `Iterator[int]`”只有手工注入参数类型的单元级证据，端到端与试点均未成立，是否满足“最小验收”需 Muse 判断。

### 1. 验收覆盖

- **要求**：P1 提示词“验收”要求五项：最小验收（nested-list flatten 返回 `Iterator[int]`、`next(iterator, default)` 的 T/D 关联、生成器入口/终值不混淆、未知元素不获全类型 PASS、自定义协议保持效果与证据义务）；三试点逐条对照；flatten 闭环（coverage 非 0 + 独立 Oracle）；361 重扫；回归/冻结审计；规格修订稿与迁移方案。
- **报告声称**：报告逐项回应：`:4-12` 列 P1.0–P1.4 与边界；`:14-24` 给三试点与 flatten 剩余阻塞；`:34-38` 给 361 重扫；`:40-61` 给回归、D1/D2、审计与限制；规格/实现/迁移分别交付。
- **证据实际**：`P1_TYPE_SYSTEM_20261202.md` 覆盖全部验收条目；`P1_SPEC_V086_DRAFT.md` 含规格与“迁移方案与版本保证”；`P1_IMPLEMENTATION_20261202.md` 单独记实现。唯一关键缺口是“最小验收”的第一项只有 `tests/test_p1_type_system.py:98-110` 的手工 `parameter_types` 注入证据，报告 `:23-24` 自述“该测试不构成 Validator 的调用效果证据”。
- **结论：基本相符；最小验收第 1 项仅部分成立。** 报告没有漏项，但“nested-list 输入”在端到端 Validator/试点中尚未成立（试点 flatten 仍 `0/7`）。

### 2. 数字自洽

- **要求**：回归总数/通过/跳过、三试点非 PASS、D1/D2、361 重扫须与日志和 JSON 一致；不得把 `syntax_coverage 65` 当 coverage。
- **报告声称**：`:40-61` 声称全量 364 项、363 过 + 1 跳过（常规与 `-O`）；`:18-22` 声称 flatten `0/7→0/7`、chunked `0/56→0/56`、first `0/16→0/16`；`:57` 声称 361 函数 `2 fully_lowerable、359 rejected、0 error`、耗时 199.2 秒；D1 10/10、D2 6/6、审计 0 违规。
- **证据实际**：
  - `p1-type-system/tests-final.log`：`Ran 364 tests in 873.571s`、`OK (skipped=1)`；`tests-final-opt.log`：`Ran 364 tests in 882.111s`、`OK (skipped=1)`。
  - `p1-type-system/pilot-comparison.json`：六上下文 `baseline_nonpass` / `p1_nonpass` 分别为 flatten 6/6、6/6；chunked 20/20、24/24；first 15/15、15/15。`p1_coverage` 的 `explicit` 全为 `0.0`，coverage 为 `0/7`、`0/56`、`0/16`。
  - `p1-type-system/d1.log`：`Ran 10 tests ... OK`；`d2.log`：`Ran 6 tests ... OK`。
  - `p1-type-system/yield_results_p1.json` 的 `summary.combined`：`total 361`、`fully_lowerable 2`、`rejected 359`、`error 0`、`sliced 360`；`more-itertools 0/184`、`boltons 2/177`；`elapsed_seconds 199.2`；`yield-scan-final.log` 同为 199.2。
  - 两个 `fully_lowerable` 为 boltons `default_visit`、`_cardinalize_time_unit`（`yield_results_p1.json` 对应条目）。
  - 报告 `:31` 明确“不改用 syntax_coverage”，`:38` 明确 fully_lowerable 不是 coverage；未发现把 65 当 coverage 的表述。
- **结论：相符。** 报告数字与日志/JSON 全部一致；全量从基线 350 增至 364 可由新增 14 项测试解释。

### 3. 声称与证据

- **要求**：每个实质性声称须有证据；无证据的逐条列出。
- **报告声称**：P1.0 wire 校验/可信标注/局部类型变量；P1.1 三值相容、元素协变、send 逆变、同形 join、规范 Union；P1.2 foreach 元素传播、reverse element 接入、next 关联；P1.3 Generator 类型与 body return 分离；P1.4 有限 Union；以及“独立通用测试得到 `Iterator[int]`”。
- **证据实际**：`behavior_proto/profile.py` 的 `union_type`（:129）、`instantiate_type`（:160）、`compatible`（:175）、`join_type`（:208）与报告一致；`reverse_profile.py`/`validator.py` 的 diff 与 P1.2/P1.3 描述一致；`tests/test_p1_type_system.py` 逐项覆盖；`tests/test_p1_type_system.py:98-110` 确实在注入 `parameter_types` 后断言 `bundle['bcs']['functions']['fn:f']['returns'] == iterator(INT)`，并明确该调用仍为 `unsupported`。
- **结论：相符。** 未发现无证据的核心声称；但“最小验收第 1 项”的证据层级是单元级，报告已如实限定，不构成夸大。

### 4. 范围

- **要求**：不碰冻结核心（`workspace_v012`、`runner_v012`、scorer、protocol）、冻结函数 `coverage()`/`gate_status()`/`gates()`、H1–H20、20 个冻结任务、`representative_tasks_v013.py`；冻结审计 0 违规。
- **报告声称**：`:3` 与 `:10` 声称未改 Runtime/Primitive/协议，未合并 main。
- **证据实际**：`git diff --stat 69be281..86d6afd` 只涉及 `behavior_proto/profile.py`、`reverse_profile.py`、`validator.py`，新增 `tests/test_p1_type_system.py`，修改两条既有测试断言，以及报告/证据文件；未出现 `workspace_v012`、`runner_v012`、scorer、protocol、H1–H20、20 个冻结任务或 `representative_tasks_v013.py`。`p1-type-system/audit-final.log`：`status: PASS`、`violations: []`、`frozen_function_ast_equal` 的 `coverage`/`gate_status`/`gates` 均为 `true`。
- **结论：相符。** 未碰冻结核心；审计证据支持 0 违规。

### 5. 诚实性

- **要求**：如实写仍 UNKNOWN / PARTIAL，不得把 P1 完成说成 flatten 闭环。
- **报告声称**：`:3` 直接标 PARTIAL；`:20-22` 明列三项试点仍全 UNKNOWN 及原因；`:23-24` 明说独立测试不构成 Validator 效果证据；`:26-31` 列 flatten 剩余阻塞；`:61` 明说“不能声称完整泛型调用、全部 P1 最小验收或 flatten 闭环通过”。
- **证据实际**：pilot JSON 中 P1 负责项仍为 UNKNOWN：flatten `op:11:4 TYPE.RETURN`（期望 `iterator(element UNKNOWN)`、实际 `unknown`）；chunked 两条 `TYPE.RETURN` 仍 UNKNOWN；first 两条 `TYPE.RETURN` 与 `op:18:4` `PY.DYNAMIC`（消息含 `iteration outside homogeneous exact-int sequence`）仍 UNKNOWN。报告与 JSON 一致。
- **结论：相符，未发现夸大。** 报告对未完成部分的披露充分。

### 6. P1 专项

- **要求**：(a) 只定义类型形式，Generator 的 send 恢复、close/throw、终值调用贯通等执行语义后补；(b) 正式规格中 PASS/FAIL/UNKNOWN 区分须与 4e449c0 的 `compatible()` 改动对齐；(c) Union 规范化与相容规则须写进规格，不能只写“待定”。
- **报告声称**：`P1_IMPLEMENTATION_20261202.md:12` 明说“完整生成器 send/throw/close、共享推进与耗尽语义未实现”；`P1_SPEC_V086_DRAFT.md:14` 写明 named 规则与 4e449c0“两处 FAIL→UNKNOWN”对齐；`P1_SPEC_V086_DRAFT.md:8,15-17` 写明 Union 去重/排序/折叠/Optional 复用与相容规则。
- **证据实际**：`behavior_proto/profile.py:175-205` 的 `compatible` 保留 named 规则、不同 named 的 UNKNOWN/FAIL 分支，与规格一致；`union_type`（:129-150）实现嵌套展平、JSON 排序去重、最多 16 成员、None→Optional；规格 `:14-17` 逐条写明，非“待定”。Generator 的入口/终值分离由 `P1_SPEC_V086_DRAFT.md:23` 与 `P1_IMPLEMENTATION_20261202.md:12` 明确限定。
- **结论：相符。** 类型形式与执行语义边界守住；compatible 对齐与 Union 规则已落实到规格文本和代码。

### 7. P3 专项

- **要求**：本节 P3 专项不适用于 P1 分支。
- **报告声称**：无。
- **证据实际**：P1 未引入 identity/membership 算子，未替 P3 作决定。
- **结论：不适用。**

### 8. 新增测试

- **要求**：新增测试须覆盖正反例与状态轨迹，尤其“自定义协议可能执行回调时保持效果与证据义务”；不能只数数量。
- **报告声称**：`:42` 声称定向 14 项、常规与 `-O` 均过，涵盖独立正反例及不错误消除共享/耗尽义务的静态轨迹。
- **证据实际**：`tests/test_p1_type_system.py` 共 14 个测试，覆盖严格语法、规范化、相容、named 不变、join、annotation、类型变量作用域/约束、exact domain、Generator 入口/终值分离、默认门、next 关联、协议义务、nested-list 单元测试、next 无默认值。`targeted.log` / `targeted-opt.log` 均为 `Ran 14 tests ... OK`。协议义务测试用 `Value(iterator(...))` 两次 `flow`，断言 `possible_call` 且无 `TYPE.ITERATOR PASS`（`tests/test_p1_type_system.py:81-95`）。
- **结论：部分相符。** 正反例和状态轨迹有覆盖；但没有真实自定义 `__iter__`/回调源码 fixture，只验证“协议能力产生 UNKNOWN/效果义务”的通用路径。是否足以满足“自定义协议”验收，建议 Muse 复核。

---

## P3（`fix/p3-identity-membership-20261202`）

**总体结论：PARTIAL，相符。** 报告明确写“状态 PARTIAL…未达成 flatten 闭环或正式协议晋升”（`reports/data_factory/P3_IDENTITY_MEMBERSHIP_20261202.md:3`）。identity 未退化为 eq、P3.2 仅覆盖 int/str 字面量子集、P3.3 仅材料，均有代码/文档证据；三试点目标位置仍全部 `P3.IDENTITY UNKNOWN`。最大疑点是 `data_factory/reverse_translate.py` 相对基线新增 `semantic_kernel=True` 调用，报告“默认开关 False / 既有实验路径显式开启”的表述需要 Muse 判定是否与“默认行为不变”一致。

### 1. 验收覆盖

- **要求**：P3 提示词“验收”要求：四个最小反例逐条通过且 `is` 不被改写成 `eq`；三试点逐条对照；flatten 闭环；361 重扫；回归/冻结审计；规格修订稿、P3.3 材料与迁移方案。
- **报告声称**：`:5-20` 列交付边界与 P3.1/P3.2/P3.3；`:22-42` 给三试点与指定位置；`:45-52` 给 361 重扫与基线对照；`:55-68` 给回归/审计；`:72-78` 给 P2 接口与未完成项。
- **证据实际**：四类最小反例均有测试（`tests/test_p3_identity_membership.py:27-76`）；三试点六上下文与逐位置结果在 `pilot-comparison.json`；flatten 闭环未达成且报告 `:43` 明说不能声称闭环；361、回归、审计均有日志；规格、实现记录、迁移方案、P3.3 材料四个文件均存在。
- **结论：相符。** 验收条目均有回应；flatten 闭环按提示词允许的方式明确写为未完成并列出非 P3 阻塞。

### 2. 数字自洽

- **要求**：回归、三试点、D1/D2、361 重扫数字须与日志/JSON 一致；不得混淆 syntax 与 coverage。
- **报告声称**：`:28-33` 六上下文非 PASS 为 6/6、6/6、20→18、24→22、15/15、15/15，coverage 仍 `0/7`、`0/56`、`0/16`；`:47` 361 函数 `2 fully_lowerable、359 rejected、0 error、sliced 360`、158.7 秒；`:59-66` 全量 358 项、357 过 + 1 跳过（常规与 `-O`），P3 8/8、定向 57/57、D1/D2 16/16、teacher 10/10、审计 0 违规。
- **证据实际**：
  - `p3-identity-membership/full-tests.log`：`Ran 358 tests in 1023.578s`、`OK (skipped=1)`；`full-tests-opt.log`：`Ran 358 tests in 1032.267s`、`OK (skipped=1)`。
  - `pilot-comparison.json`：`baseline_count`/`p3_count` 为 flatten 6/6、6/6；chunked 20/18、24/22；first 15/15、15/15；`p3_coverage` 的 `explicit` 全为 `0.0`，coverage 为 `0/7`、`0/56`、`0/16`。
  - `p3-tests.log` / `p3-tests-opt.log`：均 8/8；`targeted-final.log` 57/57；`targeted-final-opt.log` 57/57；`d1-d2.log` 16/16；`teacher-tests.log` 10/10。
  - `yield_results_p3.json` 的 `summary.combined`：`total 361`、`fully_lowerable 2`、`rejected 359`、`error 0`、`sliced 360`、`elapsed_seconds 158.7`；`yield_results_baseline_69be281.json` 同为 2/359/0/360；`yield-comparison-69be281.json` 有 83 项 `changes`，两个 fully_lowerable 仍为 boltons `default_visit`、`_cardinalize_time_unit`。
  - `baseline-hashes-before.json` 与 `baseline-hashes-after.json` 完全一致，均含 `yield_results.json` 与 `pilots-current.json` 的 SHA。
  - 报告 `:20` 明说“没有拿 syntax_coverage 当验收指标”，未发现 65 被当作 coverage。
- **结论：相符。** 数字与证据一致；D1/D2 的拆分口径（D2 6/6、D1+teacher 10/10）合计等于 `d1-d2.log` 的 16/16，属于命名差异，不构成数字矛盾。

### 3. 声称与证据

- **要求**：每个实质性声称须有证据；无证据的逐条列出。
- **报告声称**：identity 两个操作数各求值一次、原生 `is`/`is not`、不调用 Equality；P3.2 闭合 int/str 字面量展开并逐处保存输入域/效果/短路/span/展开树；P3.3 仅材料；默认开关 False、identity 验证默认 UNKNOWN、默认教师 OPS/schema 不扩展；未改 `coverage`/`gate_status`/`gates`。
- **证据实际**：`behavior_proto/identity_membership.py:8` 定义 `IDENTITY_OPS = {'identity': ast.Is, 'not_identity': ast.IsNot}`，`behavior_proto/lowering.py:66` 直接生成 `ast.Is`/`ast.IsNot`；`identity_relation`（`:11-27`）仅在相同 ref、双 None、单次执行 alias 时给出 SAME/DISTINCT，否则 UNKNOWN；`membership_expansion`（`:30-54`）只接受 int/str 常量与同类型常量 list/tuple，并保存 `domain`/`effects`/`shared_iteration_state`/`reason`/`expansion`。`P3_GENERAL_MEMBERSHIP_REVIEW_20261202.md:3,19-21` 明说仅材料。审计日志显示冻结函数 AST 一致。
- **结论：大部分相符；开关表述部分不符。** `behavior_proto/reverse_ast.py:402` 的 `elaborate_reverse` 默认确为 `semantic_kernel=False`，但 `data_factory/reverse_translate.py:349` 在 `reverse()` 中显式传 `semantic_kernel=True`，而基线 `69be281` 的同一行未传该参数（即走默认 False）。因此 Data Factory 的 `reverse()` 翻译路径相对基线发生了变化，报告 `:20` 的“既有实验语义路径显式开启”措辞不准确，是否违反“默认行为不变”需 Muse 判定。

### 4. 范围

- **要求**：不碰冻结核心与冻结函数、H1–H20、20 个冻结任务、`representative_tasks_v013.py`；冻结审计 0 违规。
- **报告声称**：`:3`、`:20`、`:66` 声称未合并 main、未改冻结函数、审计 0 违规。
- **证据实际**：`git diff --stat 69be281..d805bcd` 只涉及新增 `behavior_proto/identity_membership.py`，修改 `behavior_proto/lowering.py`、`reverse_ast.py`、`shape.py`、`validator.py`、`data_factory/adapters/validator.py`、`data_factory/reverse_translate.py`，新增 `tests/test_p3_identity_membership.py`，以及报告/证据文件；未出现 `workspace_v012`、`runner_v012`、scorer、protocol、H1–H20、20 个冻结任务或 `representative_tasks_v013.py`。`frozen-audit.log`：`status: PASS`、`violations: []`、`frozen_function_ast_equal` 三项均 `true`。
- **结论：相符。** 改动范围与声明一致，冻结审计支持 0 违规。

### 5. 诚实性

- **要求**：如实写仍 UNKNOWN / PARTIAL，不得把 P3 完成说成 flatten 闭环或一般 membership 已解决。
- **报告声称**：`:3` 标 PARTIAL；`:37-43` 明说 P3.IDENTITY 仍 UNKNOWN、检查条数减少不等于 coverage 增加、flatten 剩余非 P3 阻塞；`:49-52` 明说 fully_lowerable 不是行为通过、P3 未提高结构收率；`:78` 明说一般 Membership 未实现、P3.2 未开放输入参数。
- **证据实际**：`pilot-comparison.json` 中目标位置仍为 `P3.IDENTITY UNKNOWN`：chunked isolated `op:20:4`、`op:25:8`；chunked dependency `op:22:4`、`op:27:8`；first isolated `op:20:4`；first dependency `op:21:4`，消息均为 `P2 exact referent provenance missing; reachability/alias locations alone are insufficient`。flatten 与 first coverage 仍为 `0`。
- **结论：相符，未发现把 P3 说成闭环的夸大。** 开关表述问题属于口径准确性，不属于隐瞒未完成项。

### 6. P1 专项

- **要求**：本节 P1 专项不适用于 P3 分支。
- **报告声称**：无。
- **证据实际**：P3 未改 P1 的类型语法与 `compatible()` 分类；`behavior_proto/profile.py` 不在 P3 diff 中。
- **结论：不适用。**

### 7. P3 专项

- **要求**：(a) identity 定义为对象身份、不得把 `is` 改写成 `eq`；(b) P3.2 每次展开逐案证明等价并写明边界；(c) P3.3 只准备材料、不实现一般 membership。
- **报告声称**：`:7-9` 声称 identity/not_identity 使用原生 is/is not、不调用 Equality；`:13-17` 声称 P3.2 逐处保存 domain/effects/短路/span/展开树，范围仅 int/str 字面量；`:18` 声称 P3.3 仅材料。
- **证据实际**：
  - (a) `behavior_proto/identity_membership.py:8`、`behavior_proto/lowering.py:66` 直接生成 `ast.Is`/`ast.IsNot`，无 eq 映射；`tests/test_p3_identity_membership.py:37-53` 用带副作用 `__eq__` 的 `Loud` 验证 `a is b` 不触发 `eq`，且翻译后的 `a is b`/`a in b`/`a == b` 均不获 PASS。
  - (b) `membership_expansion`（`:30-54`）逐 occurrence 构造 `proof`，含 `domain`（needle/container/elements/needle_value）、`effects: []`、`shared_iteration_state: False`、短路理由与完整 `expansion`；or 链保持“找到即停”。但 `reason` 是同一类通用论证文本，不是逐表达式的单独推导；是否满足“逐案证明”需 Muse 判断。
  - (c) `P3_GENERAL_MEMBERSHIP_REVIEW_20261202.md:3,19-21` 明说仅材料；代码中没有通用 membership 算子，也没有通用 foreach+eq 展开，只有闭合字面量的 `membership_expansion`。
- **结论：相符（附两项复核点）。** identity 不退化为 eq、P3.3 未偷偷实现一般 membership；P3.2 的“逐案”目前是逐处保存证明记录 + 通用域论证，证明粒度是否足够由 Muse 判定。

### 8. 新增测试

- **要求**：四个最小反例每个都有正反测试且通过；`is` 不被改写成 `eq` 的测试必须存在；覆盖正反与状态轨迹。
- **报告声称**：`:72` 声称四个最小反例均有测试，另有逐处证明、native Oracle、默认开关、identity 结构约束、可达性歧义与 source 回放。
- **证据实际**：`tests/test_p3_identity_membership.py` 共 8 个测试：
  - `:27-35` 值相等但不同身份的列表 + alias 正反；
  - `:37-53` identity 不调用 `__eq__`、未知回调/操作数不 PASS；
  - `:55-65` sentinel / None / 默认参数；
  - `:67-76` 共享 iterator 状态不复用；
  - `:78-90` 逐处 membership proof 与 native Oracle；
  - `:92-102` 默认开关与不支持域；
  - `:104-125` source replay 钉死翻译开关；
  - `:127-134` identity shape 与未知实例证据。
  `p3-tests.log` / `p3-tests-opt.log` 均 8/8。
- **结论：基本相符，测试覆盖有缺口。** 四类反例和 `is != eq` 测试均存在；但带副作用 `__eq__` 的验证主要靠 native 与“未知操作数不 PASS”，没有“翻译后包含副作用 `__eq__` 源码 fixture 并验证 callback 计数”的端到端测试。是否足够由 Muse 复核。

---

## 最值得 Muse 复核的三件事（按可疑程度排序）

1. **P3：`reverse()` 相对基线新增 `semantic_kernel=True`，与“默认行为不变/默认开关 False”的口径存在张力。** `data_factory/reverse_translate.py:349` 显式开启 `elaborate_reverse` 的语义展开，基线 `69be281` 同一行未传该参数（默认 False）；`:365` 的 ValidatorAdapter 在基线已是 True，`:388` 的 source_ref 也钉 True。报告 `P3_IDENTITY_MEMBERSHIP_20261202.md:20` 称“默认反向翻译开关 False；Data Factory 的既有实验语义路径显式开启”，但“既有”与基线行为不符。请确认这是有意集成还是应改为默认关闭，以及是否会改变既有 CLI/Data Factory 输入的翻译输出。
2. **P1：nested-list flatten 返回 `Iterator[int]` 只有手工注入 `parameter_types` 的单元级证据，试点 coverage 仍 `0/7`。** 证据在 `tests/test_p1_type_system.py:98-110`，报告 `:23-24` 自述不构成 Validator 调用效果证据；请确认这是否满足提示词“nested-list 输入的 flatten 返回 `Iterator[int]`”的最小验收，还是必须等端到端事实接口。
3. **P3：目标试点位置仍全部 `P3.IDENTITY UNKNOWN`，P3.2 仅限 int/str 字面量，且副作用 `__eq__` 缺少翻译后端到端 fixture。** 证据在 `pilot-comparison.json` 的六处 `P3.IDENTITY` 记录与 `identity_membership.py:30-54`；请确认“明确降级为 UNKNOWN”是否满足提示词，以及现有测试是否足以证明 `is` 不从 `eq` 路径获得 PASS。
