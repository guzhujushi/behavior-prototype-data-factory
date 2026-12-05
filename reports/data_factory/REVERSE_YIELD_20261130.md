# 逆向翻译收率报告（2026-11-30，脚本跑通，无 Codex/GPT）

## 结论（先说）

- **两库合计 361 个顶层函数，当前翻译器能完整落入的只有 2 个（0.6%）**——都在 boltons，more-itertools 是 0 个。
- 这 2 个还是极简函数（一个 `return key, value`，一个 `if value == 1` 分支），且类型全 unknown、coverage 0.0。按“完整落入”这个口径批量，**产不出可用的任务内容**。
- 失败分两层，缺一不可：
  - **第 1 层（切片门）拦住 212 个（58.7%）**：参数默认值 211 个、装饰器 1 个。门都过不了。
  - **第 2 层（BIR 落入）拦住 147 个**：149 个过了切片门的函数里，147 个（98.7%）的 BIR 仍含 unsupported 标记——主因是无法建模的调用 115 个，其余 32 个是 Try/Assign/Compare/Raise/For 等语句与表达式形式落不进去。
- 所以**只修默认值（补翻译器的第 1 项）不够**：门放开后，第 2 层的落入率目前只有 1.3%（2/149），批量仍产不出东西。调用与表达式的建模必须一起补。
- 扫描本身零错误、零模型调用、零费用，38.6 秒跑完 361 个函数。

## 1. 方法

- **范围**：boltons（`/tmp/boltons-pilot/boltons`，已批 commit d31d821）与 more-itertools（`/tmp/mi-pilot/more_itertools`，已批 commit aa99776）的全部顶层函数定义（`def`/`async def`），非测试文件（tests 目录不在包内，包内也无测试文件）。共 361 个（more-itertools 184，boltons 177）。
- **逐函数实测，不是静态推测**：每个函数用 ast 单独提取后调 `data_factory.reverse_translate.reverse(source, store, context="slice")`（进程内调用，与试点同一入口），再从 Store 读回 bundle 检查 BIR。
- **提取含装饰器**：`ast.get_source_segment` 会丢装饰器，本扫描改按行切片（从首个装饰器行到 `end_lineno`），否则带装饰器的函数会被误测。
- **“完整落入”的严格定义**（二者缺一不可）：
  - (a) 切片状态为 `sliced`（`output["context"] == "slice"`）；
  - (b) BIR 里零条 `unsupported` 语句（`op == "unsupported"`，或任何嵌套 `{"unsupported": ...}` 值）。
- **拒绝分类**（每函数取最具体的适用项）：defaults（参数默认值/参数模式 `*args`/`**kwargs`/kwonly/posonly——翻译器把这几项并成一条原因，故归一类）、decorators、nested function、unmodelable call、other。
- **脚本**：`reports/data_factory/reverse-pilot/yield_scan.py`；结构化结果：`reports/data_factory/reverse-pilot/yield_results.json`；专用 Store：`reports/data_factory/reverse-pilot/yield-store/`（与试点 Store、真实 `data/` 均隔离）。全部未提交。

## 2. 总数

| 库 | 总数 | 切片通过 | 完整落入 | 完整落入占比 |
|---|---:|---:|---:|---:|
| more-itertools | 184 | 84（45.7%） | 0 | 0.0% |
| boltons | 177 | 65（36.7%） | 2 | 1.1% |
| **合计** | **361** | **149（41.3%）** | **2** | **0.6%** |

- 拒绝 359 个，出错 0 个（翻译器在 361 个函数上一次都没崩）。
- 试点 3 个函数复现一致：flatten 拒绝（unmodelable call，BIR 2 条 unsupported）；chunked、first 拒绝（defaults，各 1 条 unsupported-signature）。

## 3. 拒绝分类

| 类别 | 数量 | 占总数 | 说明 |
|---|---:|---:|---|
| defaults | 211 | 58.4% | 切片门：带默认值或特殊参数模式 |
| unmodelable call | 115 | 31.9% | 过了切片门，但 BIR 里有无法建模的调用 |
| other | 32 | 8.9% | 过了切片门，但 BIR 里有其他落不进去的语句/表达式形式 |
| decorators | 1 | 0.3% | 切片门：带装饰器 |
| nested function | 0 | 0.0% | 从未成为唯一的阻塞原因 |
| **合计** | **359** | **99.4%** | |

### 3.1 第 1 层：切片门拦住 212 个（58.7%）

- defaults 211 个：其中 191 个带参数默认值，51 个带 `*args`/`**kwargs`/kwonly/posonly 等参数模式（有重叠）；type_params（Python 3.12 类型参数语法）两库里一个都没有。
- decorators 1 个：more-itertools `recipes.py` 的 `_shift_to_odd`（1 个装饰器，无默认值）。装饰器几乎不是问题。
- 嵌套函数：33 个函数体内含嵌套 def，其中 25 个同时带默认值（归入 defaults）、5 个归入 unmodelable call、3 个归入 other；8 个过了切片门。**嵌套函数本身不拦切片**，从未单独成为阻塞原因。

### 3.2 第 2 层：BIR 落入拦住 147 个（过了切片门的 98.7%）

149 个过了切片门的函数中，只有 2 个的 BIR 是干净的。其余 147 个的 BIR unsupported 标记统计（按出现次数，同一函数可含多条）：

| BIR unsupported 原因 | 出现次数 |
|---|---:|
| `callable: dynamic __call__ or unresolved function` | 284 |
| `Expr`（主要是 docstring） | 157 |
| `Assign` | 64 |
| `Compare` | 34 |
| `Try` | 28 |
| `Raise` | 26 |
| `subscription: dynamic __getitem__` | 23 |
| `AugAssign` | 20 |
| `callable: potentially external call` | 20 |
| `attribute access: __getattribute__/descriptor/__getattr__` | 17 |
| `For` | 13 |
| `IfExp` | 11 |

- 主因是**调用无法建模**（284 次，占首位），其次是 docstring 的 `Expr`（157 次）。
- `other` 类 32 个的细节主要是这些语句/表达式形式：Try、Assign、Compare、Raise、For、While、BinOp、Dict、With、GeneratorExp、FunctionDef 等。例如 boltons `setutils.py` 的 `_norm_args_typeerror`：BIR 里有 Assign ×2、Raise、Compare ×2、Expr 各一。

### 3.3 两个非瓶颈（已证伪的猜测）

- **docstring 不是瓶颈**：只有 1 个函数是“仅因 docstring 的 Expr 而失败”（其余 BIR 全干净）。即使翻译器完美处理 docstring，收率也只从 2 个涨到 3 个。
- **嵌套函数不是瓶颈**：见 3.1，从未单独阻塞。

## 4. 唯一完整落入的 2 个函数（已逐个核对 BIR）

| 函数 | 源码 | BIR |
|---|---|---|
| boltons `iterutils.py:1095` `default_visit(path, key, value)` | `return key, value`（另有一行注释） | 1 条真实 return（tuple 表达式），零 unsupported |
| boltons `timeutils.py:227` `_cardinalize_time_unit(unit, value)` | `if value == 1: return unit`；`return unit + 's'` | 1 条 branch + 2 条真实 return，零 unsupported |

- 注意：这两个的 coverage 仍是 0.0（total 4 / 10，全 U0，explicit/mapped 均为 0.0），类型也全 unknown。“完整落入”在这里的意思只是“没有 unsupported 标记”，不是“语义丰富”——连仅有的 2 个都是 1–3 行的极简函数。

## 5. 对批量的结论

- **按当前翻译器、“完整落入”口径批量：能产 2 个函数（0.6%），且都是极简函数、类型全 unknown、coverage 0.0。50 个任务的目标靠这条路凑不出来。Part A（收窄批量）到此为止——范围已经测清，没有可批量翻的存量。**
- **只修默认值不够**：即使第 1 层全放开，第 2 层的落入率目前只有 1.3%（2/149）。按同一比例外推，211 个被默认值拦住的函数里也只能多出个位数——这只是外推估计，不是实测，但方向明确：**调用与表达式的建模（补翻译器的第 2、3 项）必须和默认值一起补，否则批量仍是空的**。
- 反过来说，这份收率表也是补翻译器的验收基线：修完后重跑本脚本，完整落入数应从 2 个显著上升；defaults 类应接近清零（除非有意保留），unmodelable call 类应随 stdlib 调用建模而大幅下降。

## 6. 证据位置（均未提交）

- 本报告：`reports/data_factory/REVERSE_YIELD_20261130.md`
- 扫描脚本：`reports/data_factory/reverse-pilot/yield_scan.py`
- 结构化结果（361 条逐函数记录 + 汇总）：`reports/data_factory/reverse-pilot/yield_results.json`
- 专用 Store：`reports/data_factory/reverse-pilot/yield-store/`
- 扫描耗时 38.6 秒；零模型调用、零费用、零错误；未动真实 `data/` Store、H1–H20、20 个冻结任务、10 个待审 recipe、任何已跟踪代码文件。
