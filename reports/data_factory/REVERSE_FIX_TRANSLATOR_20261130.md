# 逆向翻译器修复记录（2026-12-01 执行）

> 历史记录：本文仅描述5011b5e。第二轮结果与真实语义验收见[语义展开报告](REVERSE_FIX_SEMANTIC_ELABORATION.md)。

## 交付状态

分支：`fix/reverse-translator-20261130`，基于 `be3b568`。**这是可审阅的分析层实现，尚未满足提示词的全部验收，不建议据此启动正式批量或合并。**

默认参数不再阻止切片；常见调用、赋值、比较、异常处理和下标访问能保留结构。冻结内核的语义 coverage 仍为 0，全体调用拒绝数也未低于原来的 115。下面分别列出新增表示、实际测量和未完成项，不能把新增的结构计数当成可执行 BIR 收率。

## 实现和兼容性边界

- [reverse_ast.py](../../behavior_proto/reverse_ast.py) 是新增的 AST 分析翻译层；[reverse_translate.py](../../data_factory/reverse_translate.py) 接入分析产物、切片和保守校验投影。原来的 `behavior_proto.translate_source` 及冻结 Runtime、Validator、Scorer、Primitive catalog/provider 未修改。
- 分析产物使用显式版本 `reverse-ast-1`，沿用 BCS/BIR 索引，但**不是现有 `prototype-0.2` 的可执行 wire grammar**。新增表达式采用 `python` 字段，新增语句采用 `op: python`；`semantics: UNKNOWN` 表示尚未取得内核语义支持。调用注册表描述 Python 符号，没有新增或准入任何 Primitive。
- `kernel_projection` 把新增表达式/语句投影为内核已有的 `unsupported`，把默认值/参数模式转成显式 UNKNOWN guard；不会丢掉这些限制后让内核接受。`validation.projection_ref` 保存实际受检对象，`validation.scope` 说明范围。原始分析 bundle 与校验投影使用不同 artifact ref；不能把投影的机械结构校验解释为原 bundle 的语义认可。
- 原 `coverage` 保留算法和含义。新增的 `syntax_coverage` 明确标为 “AST mapping only; not validated semantic coverage”。没有用它替换、提高原 coverage，亦没有放宽验收。
- 后续消费方若直接读取分析 bundle，需要识别新版本。原始 bundle 不能直接送入既有 `lower`、`ValidatorAdapter.apply_patch` 或训练导出链。需要内核检查时必须使用保守投影；原冻结 wire 路径仍可直接使用 `behavior_proto.translate_source`。这是明确的兼容性限制。

## 五项调整

### 1. 默认值与参数模式

BCS 增加 `signature`，记录参数 ID、posonly/positional/kwonly/vararg/kwarg 模式和默认绑定。布尔、整数、字符串及 None 默认值保存原值和 `default_type`；其他默认表达式保存源码、`unknown: true` 和 definition-time value/identity 尚未建立的原因，不执行默认表达式。

`strict=False` 保留布尔默认值，但不会据此把调用者可传入的 strict 参数强行约束为 bool。`default=_marker` 保留哨兵名称，值与身份仍是 UNKNOWN。默认值在模块作用域求值、不出现在函数 symtable 中，因此切片单独加入默认表达式的依赖，覆盖 `DEFAULT = 7; def f(x=DEFAULT)` 这种情况。

### 2. 常见调用注册机制

依据两个源库的 361 个函数重新统计：len 125 次、ValueError 106、tuple 64、range 63、isinstance 62、map 59、list 56、iter 51、next/zip 各 35、islice 34、TypeError 33、type 31、enumerate 29、repeat 23 等。注册表覆盖这些高频 builtin，以及 itertools、functools、operator、collections、math、contextlib 和部分 os.path/random/datetime 调用。完整频次保存在 [comparison.json](reverse-fix-20261130/comparison.json)。

调用保留规范目标、位置参数、关键字参数和星号展开。支持显式导入及别名。未导入的 stdlib 简写只保存候选目标与候选返回类型，`resolution` 明确为 UNKNOWN，不能当成已解析绑定。完全限定的 `itertools.*` 名称也不会因拼写正确就假定模块已导入。

同名参数、局部/全局赋值、外国模块导入及未知接收者不会冒充 builtin/stdlib。对字面量字符串和一次局部赋值建立的精确 list/dict/set 接收者，记录一组常见方法调用；一般的 `func(...)`、`key(...)`、未知对象方法仍明确 unsupported。没有按 flatten/chunked/first 函数名写例外。

### 3. 类型事实

从常量、直接列表字面量、精确整数/字符串简单运算、部分已解析 builtin 返回值和简单局部赋值提取类型。可变列表局部绑定的元素类型保守放宽，避免后续 append/别名修改后仍宣称原元素类型。未知对象的富比较不会无依据地推断为 bool；identity/membership 比较的布尔结果单独记录。

flatten 返回的是**迭代器，不是 list**。有显式 `from itertools import chain` 时，返回标为 `python.iterator`，元素域未知。原始单函数切片没有 import，chain 的实际绑定未知，所以返回类型保持 UNKNOWN，同时保留候选迭代器类型。这项区别没有被默认类型猜测掩盖。

### 4. 嵌套函数

嵌套函数保留显式 unsupported 行、原定义源码和原因：需要 closure/cell 及 definition-time binding 模型。chunked.ret 不再因默认签名被整个函数体覆盖而看不见，但其闭包和 ret() 调用仍不支持；没有编造成可执行闭包。

### 5. 常见结构

增加解包/多目标/带注解赋值、增量赋值、identity/membership/链式比较、下标与切片、条件表达式、Try/handlers/else/finally、Raise/cause、带 else 或复杂目标的 For，以及 yield 的结构表示。Try 等操作保留子结构供分析；冻结内核只看到显式 UNKNOWN 投影。其余不支持的语法保留具体 unsupported 标记；嵌套定义也保留源码。

## 三函数 CLI 复测

使用与原试点相同的 `-m data_factory.reverse_translate --input ... --root ... --context slice --resume ...`，非 live；直接调用现有 Python 环境，不加载凭证。脚本根据翻译代码内容 hash 使用隔离 Store，避免 CLI resume 复用旧代码产物。完整命令、输出和 bundle 保存在 [pilot-results.json](reverse-fix-20261130/pilot-results.json)。

| 输入 | 基线 | 本次 | 语法映射比例 | 原语义 coverage |
|---|---|---|---:|---:|
| more-itertools flatten | sliced，调用 unsupported | sliced，chain.from_iterable 结构调用；缺 import 的绑定 UNKNOWN | 85.7% | 0 |
| chunked | 默认签名导致 fallback-full | sliced，保留 strict=False、比较、赋值、异常和嵌套闭包原因 | 67.9% | 0 |
| first | 默认签名导致 fallback-full | sliced，保留哨兵默认值 UNKNOWN、identity 比较、raise 与循环 | 100% | 0 |
| flatten + imports（诊断） | 调用仍 unsupported | sliced，解析到 itertools.chain.from_iterable；返回迭代器类型 | 85.7% | 0 |

四次调用的 enter_behavior 和 final_acceptance 均为 UNKNOWN；semantic 均为 NOT_RUN。机械结构 gate 不构成翻译成功结论。chunked 的 iterator 局部绑定具有迭代器类型，strict 默认值具有 bool 类型；first 的 identity 比较具有 bool 结果事实，任意输入/输出及哨兵身份仍未知。

## 361 函数收率复测

[verify.py](reverse-fix-20261130/verify.py) 调用原 [yield_scan.py](reverse-pilot/yield_scan.py)，保持枚举、拒绝分类和统计函数不变，只把输出/Store 定向到独立目录。原基线文件没有被覆盖。两个库共 361 个函数的身份集合与基线逐个核对一致。

| 指标 | 基线 | 本次 |
|---|---:|---:|
| 总函数数 | 361 | 361 |
| 切片通过 | 149 | 360 |
| 原扫描器无 unsupported 标记计数 | 2 | 65 |
| more-itertools 无 unsupported | 0 | 51 |
| boltons 无 unsupported | 2 | 14 |
| defaults 主拒绝类 | 211 | 0 |
| unmodelable call 主拒绝类（全体） | 115 | 228 |
| 扫描异常 | 0 | 0 |

**65 只代表原扫描规则下的结构计数，不代表 65 个可执行/已校验函数。** 新方言保留显式 UNKNOWN 分析操作，原扫描器只查 unsupported，因此不能直接把该数当成旧内核的原生落入率。原语义 coverage 在本次 361 个函数上仍全部为 0。

全体调用拒绝数增加，是默认值门打开后暴露了更多函数体。为避免用扩大的总体掩盖调用修复的实际效果，另报固定群体：

- 基线原来属于 unmodelable call 的同一组 115 个函数，本次仍以调用拒绝的为 72 个，减少 37.4%；22 个变为无 unsupported 结构。
- 基线原来能切片的同一组 149 个函数，callable unsupported 出现次数从 304（284 + 20）降为 196，减少 35.5%。

原分类脚本把新 decorators 原因归入 other，所以其 decorators 汇总显示 0；实际仍有一个装饰函数被拒绝，总切片数是 360/361。原 `pilot_functions` 汇总又按名称覆盖了两个库同名的 flatten；请以 [comparison.json](reverse-fix-20261130/comparison.json) 中带 library/file 的逐项记录为准，more-itertools flatten 的 unsupported 数是 0。没有为了得到更好的数字而修改扫描器分类或覆盖原数据。

剩余调用主要包括回调、局部函数、缺失同模块定义、未知对象方法及动态属性协议。没有把它们统一换成“已支持”调用。

## 回归验证

- 普通模式：311 项，310 通过、1 跳过，耗时 1027.712 秒。
- `-O`：311 项，310 通过、1 跳过，耗时 1037.901 秒。
- 原 301 项回归和新增 10 项均纳入上述全量；跳过项仍为 DF_T21 parquet。D1/D2 原有用例包含在全量回归中。
- 全量启动后的收尾增量包括类型事实元数据和“精确接收者须先完成赋值”的限制；这些最终增量又通过了 reverse_ast + chain_slicing 的 16 项定向复测，普通模式 2.877 秒、`-O` 2.828 秒。
- 最终收率扫描仍为 361 项、0 异常，65 项结构无 unsupported；没有改写原有断言。

新增 [test_reverse_ast.py](../../tests/test_reverse_ast.py) 的 10 个测试覆盖五项调整、默认值作用域与不执行、别名/遮蔽/缺导入、精确接收者、变更元素类型后的保守推断、投影 UNKNOWN 与拒绝直接降级。原测试没有改写，未放宽断言。

复测命令：

```bash
.venv-df/bin/python -m unittest discover -s tests
.venv-df/bin/python -O -m unittest discover -s tests
.venv-df/bin/python -m unittest tests.test_reverse_ast tests.test_chain_slicing
.venv-df/bin/python -O -m unittest tests.test_reverse_ast tests.test_chain_slicing
.venv-df/bin/python reports/data_factory/reverse-fix-20261130/verify.py
```

## 未完成验收及下一步边界

1. 原语义 coverage 非零要求未达成。冻结内核把任意 UNKNOWN 行为/提交检查所在函数的 coverage 全部归零；本次没有改这个规则，也没有把语法映射率冒充原指标。
2. 全体 unmodelable call 从 115 大幅下降的要求未达成；实际为 228。固定旧群体的下降另行列出，不能替代全体指标。
3. 新增结构是分析方言，尚不是冻结 wire grammar 能执行的 Try、调用或下标语义。原始分析 bundle 的直接补丁/降级消费不受支持。若后续要求原生 BIR 支持，需要单独决定如何扩展语义契约及其校验边界；本次没有擅自修改冻结内核或准入 Primitive。
4. 原始单函数片段缺少 import、哨兵值及同模块辅助函数，flatten/first 的实际返回域无法凭源码片段确定。没有按名称猜测实际绑定。
5. 未执行正式 50 任务批量、训练导出、live API、merge/push；未改凭证配置、H1–H20、冻结任务或待审 recipes。
