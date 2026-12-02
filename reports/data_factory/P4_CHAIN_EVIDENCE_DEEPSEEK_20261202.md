> 核对注记（Muse，2026-12-02）：本文件为 DeepSeek 原稿的核对后副本。Oracle（10 正例 + 5 反例）与状态轨迹（10 用例）已在天逸 CPython 3.12.3 上独立重跑通过（常规与 -O）；引用的 CPython 3.12.3 行号原文有误，已按上游 v3.12.3 tag 逐条更正，内容、期望值、用例均未改动。原稿存于 v0.1 目录。

# P4 首卷 `itertools.chain.from_iterable` 证据报告（2026-12-02）

## 结论

本轮只收集证据，不写实现、不写 catalog/provider/pins、不修改候选 JSON、不作准入决定。候选条目保持原文状态：`state=BLOCKED_BY_APPROVAL`、`admitted=false`、`ir_equivalence=NOT_RUN`。

- Oracle：**正例 10 个，全部通过**；**机械反例 5 个，全部被区分**；失败 0。
- 状态轨迹：**10 个用例，全部通过**；失败 0。普通模式与 `python3 -O` 均通过。
- MISSING：**8 项**；不补造期望，不以测试替代缺失证据。
- 最大缺口：**`ir_equivalence` 仍是 `NOT_RUN`**。本报告只证明固定输入下的 CPython 3.12.3 可观察行为，不证明 IR 等价、动态协议全称语义或 flatten 闭环。

## 运行环境与执行

```text
CPython 3.12.3 (main, Aug 31 2026, 10:18:26) [GCC 13.3.0]
itertools: built-in module (__file__ is None)
```

```text
$ python3 reports/data_factory/P4_CHAIN_ORACLE_20261202.py
summary: positive=10 negative=5 failures=0

$ python3 reports/data_factory/P4_CHAIN_TRACE_20261202.py
summary: trace=10 failures=0

$ python3 -O reports/data_factory/P4_CHAIN_ORACLE_20261202.py
summary: positive=10 negative=5 failures=0

$ python3 -O reports/data_factory/P4_CHAIN_TRACE_20261202.py
summary: trace=10 failures=0
```

证据文件：

- `reports/data_factory/P4_CHAIN_ORACLE_20261202.py`：Part C 风格的独立可执行 Oracle。
- `reports/data_factory/P4_CHAIN_TRACE_20261202.py`：独立可执行的迭代协议状态轨迹。
- 本报告。

本轮没有改动源码、候选 JSON、catalog/provider/pins 或准入状态；没有提交、合并、推送。

## 来源与 flatten 对应关系

### CPython 3.12.3 直接来源

以下行号取自 CPython `v3.12.3` tag：

- `Lib/test/test_itertools.py:236-242`，`test_chain_from_iterable`：

```python
def test_chain_from_iterable(self):
    self.assertEqual(list(chain.from_iterable(['abc', 'def'])), list('abcdef'))
    self.assertEqual(list(chain.from_iterable(['abc'])), list('abc'))
    self.assertEqual(list(chain.from_iterable([''])), [])
    self.assertEqual(take(4, chain.from_iterable(['abc', 'def'])), list('abcd'))
    self.assertRaises(TypeError, list, chain.from_iterable([2, 3]))
    self.assertEqual(list(islice(chain.from_iterable(repeat(range(5))), 2)), [0, 1])
```

- `Lib/test/test_itertools.py:1888-1889`：

```python
def test_chain_from_iterable(self):
    self.assertEqual(''.join(chain.from_iterable(['ABC', 'DEF'])), 'ABCDEF')
```

- `Lib/test/test_itertools.py:2485-2491`，`test_long_chain_of_empty_iterables`：

```python
it = chain.from_iterable(() for unused in range(10000000))
with self.assertRaises(StopIteration):
    next(it)
```

- `Doc/library/itertools.rst:222-227` 只有文字说明和一个注释形状的 `# chain.from_iterable(['ABC', 'DEF']) → A B C D E F`；**不是可直接执行的 doctest**。因此直接正例取自 `Lib/test/test_itertools.py` 的单元测试，不能写成“直接 doctest 已覆盖”。

### flatten 文档来源

- `Doc/library/itertools.rst:829-831` 的 recipe：

```python
def flatten(list_of_lists):
    "Flatten one level of nesting."
    return chain.from_iterable(list_of_lists)
```

- `Doc/library/itertools.rst:1228-1230` 的 list-of-lists doctest：

```python
>>> a = [[1, 2, 3], [4, 5, 6]]
>>> list(flatten(a))
[1, 2, 3, 4, 5, 6]
```

- `Doc/library/itertools.rst:1500-1501` 的 tuple/空内层 doctest：

```python
>>> list(flatten([('a', 'b'), (), ('c', 'd', 'e'), ('f',), ('g', 'h', 'i')]))
['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i']
```

对应关系：`flatten(list_of_lists)` 的函数体就是 `return chain.from_iterable(list_of_lists)`。Oracle `O-P08` 的输入 `[[1, 2, 3], [4, 5, 6]]` 是要求的 list-of-lists 形状，期望值逐字取自上述 flatten doctest；它在语义上对应 `list(chain.from_iterable([[1, 2, 3], [4, 5, 6]]))`。但来源仍是文档中的 **flatten 包装函数**，不是直接的 `chain.from_iterable` doctest。`O-P09` 同样只通过 flatten 包装覆盖 tuple 输入和空内层。

flatten 试点目前仍显示 `TYPE.INPUT`（`sym:list_of_lists`）、`PY.DYNAMIC/name_unresolved`（`op:10:4`）和 `TYPE.RETURN UNKNOWN`。这些证据不能关闭 flatten 的动态绑定、类型贯通或准入问题；本轮也没有尝试关闭它们。

## Part C Oracle 结果

Oracle 机制：每个用例固定输入和期望值，实跑 CPython 3.12.3，正例要求 `got == want` 或命中指定异常；反例是机械变异，要求 Oracle 拒绝错误的期望。反例的“期望”不是正确行为，只用于检验区分能力。

### 正例（10/10 通过）

| ID | 输入 | 期望 | 实跑 got | 来源 | 结果 |
|---|---|---|---|---|---|
| O-P01 | `list(chain.from_iterable(['abc', 'def']))` | `list('abcdef')` | `['a', 'b', 'c', 'd', 'e', 'f']` | `test_itertools.py:237` | PASS |
| O-P02 | `list(chain.from_iterable(['abc']))` | `list('abc')` | `['a', 'b', 'c']` | `test_itertools.py:238` | PASS |
| O-P03 | `list(chain.from_iterable(['']))` | `[]` | `[]` | `test_itertools.py:239` | PASS |
| O-P04 | `take(4, chain.from_iterable(['abc', 'def']))` | `list('abcd')` | `['a', 'b', 'c', 'd']` | `test_itertools.py:240` | PASS |
| O-P05 | `list(chain.from_iterable([2, 3]))` | `TypeError` | `TypeError: 'int' object is not iterable` | `test_itertools.py:241` | PASS |
| O-P06 | `list(islice(chain.from_iterable(repeat(range(5))), 2))` | `[0, 1]` | `[0, 1]` | `test_itertools.py:242` | PASS |
| O-P07 | `''.join(chain.from_iterable(['ABC', 'DEF']))` | `'ABCDEF'` | `'ABCDEF'` | `test_itertools.py:1889` | PASS |
| O-P08 | `list(flatten([[1, 2, 3], [4, 5, 6]]))` | `[1, 2, 3, 4, 5, 6]` | `[1, 2, 3, 4, 5, 6]` | `itertools.rst:1228-1230`（经 829-831 的 flatten） | PASS |
| O-P09 | `list(flatten([('a', 'b'), (), ('c', 'd', 'e'), ('f',), ('g', 'h', 'i')]))` | `['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i']` | `['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i']` | `itertools.rst:1500-1501`（经 829-831 的 flatten） | PASS |
| O-P10 | `next(chain.from_iterable(() for unused in range(10_000_000)))` | `StopIteration` | `StopIteration` | `test_itertools.py:2485-2491` | PASS |

### 机械反例（5/5 被区分）

| ID | 机械变异 | 输入 | 错误期望 | 实跑 got | 结果 |
|---|---|---|---|---|---|
| O-N01 | O-P01 去尾元素 | `list(chain.from_iterable(['abc', 'def']))` | `list('abcde')` | `['a', 'b', 'c', 'd', 'e', 'f']` | 区分有效（rejected） |
| O-N02 | O-P05 改内层类型 | `list(chain.from_iterable([1, 2]))` | `[1, 2]` | `TypeError: 'int' object is not iterable` | 区分有效（rejected） |
| O-N03 | 空外层变异 | `list(chain.from_iterable([]))` | `['unexpected']` | `[]` | 区分有效（rejected） |
| O-N04 | 空内层变异 | `list(chain.from_iterable([[]]))` | `[[]]` | `[]` | 区分有效（rejected） |
| O-N05 | O-P01 反转组顺序 | `list(chain.from_iterable(['ab', 'cd']))` | `list('cdab')` | `['a', 'b', 'c', 'd']` | 区分有效（rejected） |

反例只证明 Oracle 会拒绝这些错误期望，不证明这些变异输入本身覆盖了完整语义。

## 状态轨迹结果（10/10 通过）

轨迹使用自定义 `ProbeIterator` 记录公开迭代协议调用。事件名是探针回调名，不是 CPython 内部实现细节。所有轨迹用例的来源均为：**手写契约 + 固定输入实跑验证**；契约依据候选条目“构造时取外层迭代器，内外均惰性消费，保序、异常时点不变”。

| ID | 场景 | 输入/操作 | 期望事件序列（关键状态） | 实跑结果 |
|---|---|---|---|---|
| T-01 | 构造不消费 | 两个非空内层 | `outer.__iter__`；outer/inner index 均为 0 | PASS |
| T-02 | 第一次 next 才启动内层 | 同 T-01，调用一次 `next` | `outer.__iter__, outer.__next__, inner1.__iter__, inner1.__next__`；结果为 10，outer index 1，inner1 index 1 | PASS |
| T-03 | 多次 next 的推进顺序 | 依次取 10、11、20 | `outer.__iter__, outer.__next__, inner1.__iter__, inner1.__next__, inner1.__next__, inner1.__next__, outer.__next__, inner2.__iter__, inner2.__next__`；值为 `[10, 11, 20]` | PASS |
| T-04 | 耗尽后再次 next | 消费完后再调用两次 | 在 T-03 事件后增加 `inner2.__next__, outer.__next__`；两次都 `StopIteration`，第二次没有新事件 | PASS |
| T-05 | 空外层 | `chain.from_iterable(outer)`，outer 为空 | `outer.__iter__, outer.__next__`；两次 next 均 `StopIteration`，outer index 保持 0 | PASS |
| T-06 | 空内层 | 内层 0 为空，内层 1 为 `[7]` | `outer.__iter__, outer.__next__, inner0.__iter__, inner0.__next__, outer.__next__, inner1.__iter__, inner1.__next__`；首次结果为 7；之后 `inner1.__next__, outer.__next__` 后 `StopIteration` | PASS |
| T-07 | 共享内层不重放 | 先把 inner 推进到 2，再交给 chain | 预推进 `inner.__next__`；随后 `inner.__iter__, inner.__next__` 得 2，剩余 `[3]`；最终再 `inner.__next__` 抛 `StopIteration`，inner index 3 | PASS |
| T-08 | 共享外层不重放 | 先推进 outer 跳过第一个 inner，再交给 chain | 预推进 `outer.__next__`；之后 `outer.__iter__, outer.__next__, second.__iter__, second.__next__` 得 7；不重放 first inner；second 耗尽后 `second.__next__, outer.__next__` | PASS |
| T-09 | 外层非可迭代的时点 | `chain.from_iterable(1)` | 构造阶段即 `TypeError`；没有 `next` 阶段 | PASS |
| T-10 | 内层非可迭代的时点 | outer 产出 `1` | 构造阶段成功；事件为 `outer.__iter__, outer.__next__`；第一次 next 才 `TypeError`，outer index 1 | PASS |

轨迹能证明固定输入下的公开协议调用顺序、惰性启动时点、空输入推进、耗尽黏性和共享状态不重放；不能证明自定义协议异常、线程/重入或所有动态协议行为。

## 三级证据能证明什么、不能证明什么

### 1. doctest/上游示例正例

- 能证明：CPython 3.12.3 文档/flatten doctest 和 `test_itertools.py` 中列出的固定示例值，在这个解释器上逐字成立；flatten 的 list-of-lists 和 tuple/空内层示例通过文档给出的 `chain.from_iterable(list_of_lists)` 包装成立。
- 不能证明：直接的 `chain.from_iterable` doctest 存在（文档只有注释形状，没有可执行 doctest）；不能证明文档没有列出的输入、异常或动态协议行为；不能证明 flatten 的一层语义之外的行为。

### 2. Oracle 正反用例

- 能证明：10 个正例在固定输入上全部通过；5 个机械反例全部被 Oracle 拒绝，Oracle 至少对这些错误期望有区分能力。覆盖了直接输出、部分消费、异常期望、长空链、flatten 调用形状、空外层/空内层和顺序。
- 不能证明：这些有限用例等于完整语义；反例只证明“拒绝错误期望”，不证明变异输入是未覆盖分支；值比较不能替代异常时点和共享状态证据。

### 3. CPython 有限差分与状态轨迹

- 能证明：在本机 CPython 3.12.3 上，固定输入的实际值与上述期望一致；10 个轨迹用例的公开协议事件顺序、首次 next 启动内层、内外层耗尽、空输入、共享状态不重放，以及坏外层/坏内层的 TypeError 时点符合记录。
- 不能证明：不是全等证明；不是跨版本或跨实现的证明；不能覆盖自定义 `__iter__`/`__next__` 抛非 TypeError、重入、并发、异常后的对象身份等分支；不能证明 `ir_equivalence` 或任何 P1/P2/P3/P4 决策。
- 结论仍然成立：**no universal Python dynamic-protocol proof**。

## MISSING（8 项，不补假数据）

1. **直接的 `chain.from_iterable` doctest**：`Doc/library/itertools.rst:222-227` 只有文字和注释形状 `# chain.from_iterable(['ABC', 'DEF']) → A B C D E F`，没有可执行 doctest；直接正例来自 `test_itertools.py:236-242` 和 `1727` 的单元测试，不能标成 doctest。
2. **自定义外层 `__iter__` 抛非 TypeError 的时点**：当前只覆盖外层完全不可迭代（构造时 TypeError）；未覆盖用户协议主动抛任意异常及异常身份。
3. **自定义内层 `__iter__`/`__next__` 抛非 TypeError 的时点**：当前覆盖内层值不可迭代（第一次 next TypeError）；未覆盖内层协议主动抛错、抛错后的 next 行为和异常对象同一性。
4. **重入、并发、迭代期间修改外层/内层**：当前轨迹是单线程顺序消费；没有线程安全或重入证据。
5. **其他 Python 版本/实现**：只测 CPython 3.12.3；未测 3.13、PyPy 等。
6. **通用动态协议全称证明**：固定有限输入不能推出所有 `Iterable[Iterable[T]]` 行为，`no universal Python dynamic-protocol proof` 仍成立。
7. **`ir_equivalence`**：候选条目仍为 `NOT_RUN`；没有 normalization/IR 等价证明，也没有 P1 的通用 iterator 类型关系。
8. **flatten 闭环**：试点仍有 `TYPE.INPUT`（`sym:list_of_lists`）、`PY.DYNAMIC/name_unresolved`（`op:10:4`）和 `TYPE.RETURN UNKNOWN`；本轮证据不能关闭 flatten，也不能替代 `binding_modes` 的 fixed/variadic 审查或准入决定。

## 明确未做

- 没有实现 `chain.from_iterable`、没有写 provider/catalog/pins 提案。
- 没有改 `primitive-candidates.json`；`admitted` 仍为 `false`，`state` 仍为 `BLOCKED_BY_APPROVAL`，`ir_equivalence` 仍为 `NOT_RUN`。
- 没有决定 canonical expansion/native 身份绑定或其他认证路线；这些是 P4 分支与用户的保留决策。
- 没有运行全量测试、没有执行 50 任务批量、没有使用付费 API、没有读取或修改任何密钥。
