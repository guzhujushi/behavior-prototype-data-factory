# doctest→Oracle 试点报告（2026-12-01，脚本跑通，无 Codex/GPT）

## 结论（先说）

- **这一步能跑**：3 个试点函数共产出 **8 个 Oracle 用例**——正例 5 个（flatten 1、chunked 2、first 2），全部在真实函数上跑过（`/tmp/mi-pilot` 的 more-itertools，commit aa99776）；反例 3 个（每函数 1 个），全部按预期失败（错误期望被正确拒绝）。
- **正例期望值全部来自 doctest 原文**，没有手写期望值；反例是正例期望值的机械变异（去尾元素 / 数字 +1），明确标注为变异、不是已验证的期望。
- **覆盖很薄**：5 个正例只覆盖了最基本的调用；chunked 的 `strict=True` 报错路径、first 的空可迭代对象无默认值报错路径，docstring 里只有文字描述、没有 doctest——这些记为 MISSING，没有补假数据。
- 总花费：0（零模型调用、零 Codex、零费用）。方法：标准库 `doctest` 解析 + `eval` 实跑 + `OutputChecker` 比对。

## 方法

脚本：`reports/data_factory/reverse-pilot/doctest_oracle.py`（未提交，试点脚本）。

1. 从 `/tmp/mi-pilot` 导入真实的 more-itertools（脚本校验 `__file__` 以 ` /tmp/mi-pilot` 开头，拒绝跑错副本；实测 `module_file = /tmp/mi-pilot/more_itertools/__init__.py`）。
2. 用 `doctest.DocTestParser().get_examples(docstring)` 提取每个函数的 doctest 示例；正例期望值（`want`）逐字取自示例原文。
3. 每个示例在包含真实函数的命名空间里 `eval` 执行，输出用 `doctest.OutputChecker.check_output` 比对。
4. 反例：取每函数第一个正例，用通用规则机械变异其期望值（list 去尾元素、int +1、bool 取反、str 加后缀），再跑一次；变异期望必须被拒绝才算 Oracle 有区分能力。
5. 每个示例还做了机械的 call 拆分（调用名 + 参数源码 + 外层 `list(...)` 包装），供将来拼任务 Oracle 用；拆不出时记 null，不编造。

方法备注：第一版脚本有比对 bug——表达式示例的输出缺了 doctest 捕获 stdout 时自带的末尾换行，`check_output` 判 0/5 通过；已按 doctest 语义修正（表达式输出补 `\n`），重跑后 5/5 通过。修正过程与两版结果都在 `doctest_oracle_results.json` 的生成记录里（结果文件是修正后重跑的）。

## 逐函数结果

### flatten（more-itertools `recipes.py:301`）

正例 1 个，全部通过；反例 1 个，区分有效。

| # | 种类 | source | want | got | 结果 |
|---|---|---|---|---|---|
| 0 | 正例（doctest） | `list(flatten([[0, 1], [2, 3]]))` | `[0, 1, 2, 3]` | `[0, 1, 2, 3]` | PASS |
| 0 | 反例（变异） | `list(flatten([[0, 1], [2, 3]]))` | `[0, 1, 2]`（去尾元素） | `[0, 1, 2, 3]` | 按预期失败，区分有效 |

call 拆分：`call=flatten, args=[[0, 1], [2, 3]], wrapper=list`。

### chunked（more-itertools `more.py:215`）

正例 2 个，全部通过；反例 1 个，区分有效。

| # | 种类 | source | want | got | 结果 |
|---|---|---|---|---|---|
| 0 | 正例（doctest） | `list(chunked([1, 2, 3, 4, 5, 6], 3))` | `[[1, 2, 3], [4, 5, 6]]` | `[[1, 2, 3], [4, 5, 6]]` | PASS |
| 1 | 正例（doctest） | `list(chunked([1, 2, 3, 4, 5, 6, 7, 8], 3))` | `[[1, 2, 3], [4, 5, 6], [7, 8]]` | `[[1, 2, 3], [4, 5, 6], [7, 8]]` | PASS |
| 0 | 反例（变异） | `list(chunked([1, 2, 3, 4, 5, 6], 3))` | `[[1, 2, 3]]`（去尾元素） | `[[1, 2, 3], [4, 5, 6]]` | 按预期失败，区分有效 |

call 拆分：例 0 `args=[[1, 2, 3, 4, 5, 6], 3]`、例 1 `args=[[1, 2, 3, 4, 5, 6, 7, 8], 3]`，`wrapper=list`。

### first（more-itertools `more.py:253`）

正例 2 个，全部通过；反例 1 个，区分有效。

| # | 种类 | source | want | got | 结果 |
|---|---|---|---|---|---|
| 0 | 正例（doctest） | `first([0, 1, 2, 3])` | `0` | `0` | PASS |
| 1 | 正例（doctest） | `first([], 'some default')` | `'some default'` | `'some default'` | PASS |
| 0 | 反例（变异） | `first([0, 1, 2, 3])` | `1`（数字 +1） | `0` | 按预期失败，区分有效 |

call 拆分：例 0 `args=[[0, 1, 2, 3]]`、例 1 `args=[[], 'some default']`，无包装。

## 汇总

| 函数 | 正例 | 正例通过 | 反例 | 反例区分有效 | 合计 |
|---|---|---|---|---|---|
| flatten | 1 | 1 | 1 | 1 | 2 |
| chunked | 2 | 2 | 1 | 1 | 3 |
| first | 2 | 2 | 1 | 1 | 3 |
| **合计** | **5** | **5** | **3** | **3** | **8** |

## 仍缺失（MISSING，不补假数据）

以下行为在 docstring 文字里有描述、或属于函数的基本行为，但**没有任何 doctest 示例**，本步不产用例、不编期望值：

- chunked：`strict=True` 时长度不可整除报 `ValueError`（文字有、示例无）；`n=None`、`n=0`、负数 `n` 的行为（示例无）。
- first：空可迭代对象且不提供默认值时报 `ValueError`（文字有、示例无）。注意：`first([], 'some default')` 是“给了默认值”的分支，不能算作覆盖了“没给默认值”的报错路径。
- flatten：空输入、超过一层嵌套、非 list 输入（示例无）。
- 三函数都没有任何抛异常的示例（脚本实测 `any_example_raises = false`）。

这意味着：doctest→Oracle 这一步**机制上通了，但只靠 doctest 产出的 Oracle 覆盖不够做任务**。要补全这些行为的用例，需要手写测试（期望值由人工按真实函数行为写、再实跑验证）或上游补 doctest——那是下一步的工作，不是本步能顺手编出来的。

## 对 50 任务计划的意义

- 第 C 部分的定位成立：IR 只做接口骨架 + 溯源，Oracle 可以从 doctest 来——本步证明了提取、转换、实跑、反例区分四件事都能用脚本做，零模型调用。
- 但不要高估 doctest 的产量：3 个函数只产 5 个正例；批量时每个函数的 Oracle 大概率只有 1–3 个正例，关键分支（strict、默认值缺失报错）还得另补。
- 建议的后续：批量时把“doctest 提取”作为 Oracle 的第一来源，缺失分支用“手写用例 + 实跑验证”补（期望值写完必须跑，不跑不算）；反例继续用本步的机械变异法，保证每个 Oracle 都有区分能力。

## 证据位置（均未提交）

- 脚本：`reports/data_factory/reverse-pilot/doctest_oracle.py`
- 结构化结果：`reports/data_factory/reverse-pilot/doctest_oracle_results.json`（每用例的 source/want/got/通过情况、call 拆分、覆盖缺口统计）
- 本报告：`reports/data_factory/DOCTEST_ORACLE_20261130.md`
- 未动：真实 `data/` Store、H1–H20、20 个冻结任务、`representative_tasks_v013.py` 的 10 个待审 recipe、任何已跟踪代码文件。零模型调用，总花费 0。
