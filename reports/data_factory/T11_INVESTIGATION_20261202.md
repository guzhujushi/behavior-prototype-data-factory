# T11 静态 UNKNOWN 机制调查报告

日期：2026-12-02

状态：只读调查；本报告只新增本文件，未修改代码、冻结文件或任务定义。

## 结论先读

T11 这里有两个不同层级的结果，不能混为一谈：

1. **原始 T11 教师记录**（`reports/data_factory/trial-20-units/T11.json`）是任务级记录：`gate=PASS` 表示动作/schema 门通过，不是 Validator 的执行门；`action=CLARIFY`，`run.status=BUDGET`，`run.terminal=UNKNOWN`。教师理由是任务定义不足：SKU 格式、`batches` 表示和校验规则未指定。该记录没有 Validator artifact。
2. **operator fixture 的静态 Validator 结果**来自 `configs/protocol_tasks_v012.json` 把 T11 映射到 `contains_sku`：12 条检查中 5 条 PASS、7 条 UNKNOWN；`enter_behavior=UNKNOWN`、`final_acceptance=UNKNOWN`，两臂均被挡住。这 7 条属于冻结 Validator 的能力/默认路径问题，不是原始 `is_valid_sku` 的集合推导或 `allocate` 调用在本夹具中被观测到的结果。

因此，以下说法必须区分：

- “T11 教师记录为什么 `CLARIFY/BUDGET`”是任务定义/教师层级的问题。
- “T11 fixture 为什么有 7 条静态 UNKNOWN”是冻结 Validator 层级的问题。
- 本夹具没有出现 `{b.sku for b in batches}`、属性访问 `b.sku`、成员运算 `in`、`allocate` 或 `str.in_list`；不能把这 7 条归因于这些未被夹具观测到的构造。

## 1. 复现结果

### 1.1 原始 T11 任务与记录

`reports/data_factory/trial-20-units/inputs.json` 的 T11 task 定义：

- `target`: `is_valid_sku`
- `description`: `Check whether a SKU occurs among the supplied batches.`
- `unknowns`: `[]`
- `catalog`: `[]`

源码 `reports/data_factory/trial-20-units/sources/cosmic__services.py:12-13`：

```python
def is_valid_sku(sku, batches):
    return sku in {b.sku for b in batches}
```

同文件的 `InvalidSku` 在第 8–9 行，`allocate` 在第 16–22 行，并在第 18 行调用 `is_valid_sku`。切片状态为 `fallback-full`：没有依赖安全的切片，教师使用完整 task bundle；`InvalidSku` 是“当前 translator 只处理顶层函数”的 unsupported 类。

`reports/data_factory/trial-20-units/T11.json` 的关键事实：

- `action.action=CLARIFY`
- `gate=PASS`（动作记录门，不是 Validator 门）
- `feedback.gate=PASS`，`reason=missing decision recorded`
- `run.status=BUDGET`
- `run.terminal=UNKNOWN`
- `run.mode=real`
- `run.steps=1`，`run.max_steps=1`
- `run.oracle=unavailable-independent-oracle`
- `run.verifier=null`

这表示教师在第一步就要求补充任务决策，并没有生成可进入冻结 Validator 的实现 bundle。因此不能把该记录单独解释成“Validator 判定 T11 不合格”。

### 1.2 operator fixture 是什么

`configs/protocol_tasks_v012.json:15` 将 T11 映射为 operator fixture `contains_sku`，路由为 `bir`、`primitives`；同文件 `:30` 声明接口为：

- `sku: str`
- `skus: list[str]`
- `returns: bool`
- 摘要为“Exact string membership in a supplied list of exact SKU strings; Batch object extraction is outside this profile”

对应夹具：

- `examples/protocol-v012/python/contains_sku.py:1-5`
- `examples/protocol-v012/bodies/contains_sku.json:1-6`
- oracle 在 `configs/protocol_tasks_v012.json:42`

夹具 BIR 只有 `foreach`、`candidate == sku`、`return true/false`。它没有集合推导、`b.sku`、`in`、`allocate` 或 `str.in_list`。这说明本次静态 UNKNOWN 调查的是 reduced operator fixture，不是原始 Cosmic 源码的 lowering。

### 1.3 复现方式与两臂结果

使用现有 SearchRunner/Workspace 驱动（与 `reports/data_factory/TEST_TEACHER_HARNESS_v0.1.3.md` 的 T1/T11 operator-replay 方式一致；未新增统一测试脚本），跑了 T11 的两臂：

- `t11-repro:T11:manual_bir`
- `t11-repro:T11:python_to_bir`

证据位置：

- Store：`/tmp/t11-repro-20261202/index.sqlite`
- 统一复现 artifact：`/tmp/t11-repro-20261202/artifacts/23c5c3f7798f2c73ee5f90e3c8221f7eb04c8cb9609382d73598da4d4613d2ae.json`

两臂结果一致：

| 项目 | 结果 |
|---|---|
| `status` | `BLOCKED` |
| `business_verified` | `false` |
| `action_counts` | `IMPLEMENT=1`, `VERIFY=1` |
| `gate_counts` | `UNKNOWN=2` |
| `workspace_commit` | `PASS` |
| `enter_behavior` | `UNKNOWN` |
| `final_acceptance` | `UNKNOWN` |
| 检查数 | 12 |
| 检查状态 | 5 PASS + 7 UNKNOWN |

两臂均没有进入 `CLOSE`；`VERIFY` 后仍被 Validator 的静态未知挡住。Store 记录显示 `mode=mock`、`verification_mode=independent-local-cases`，没有调用外部模型或网络，`network_calls=0`、`money_charged=0`。

本次复现使用的版本：

- bundle：`23eb5f706944506c31c7d62acad9e2c85f2bc6d55d00ce7c7575a1653e9b534c`
- input-domain：`b5bea41b6c623f7c09f1bf24dcae58ebab3c0cdd90ad966bc43a45b44867e12b`
- function `fn:contains_sku`：`b19cc7a584e7cfe5fb9ff14e617998c289112eb7b2f290d9cf23026ea6fdf0f7`
- validator：`0.2.0`
- environment：CPython `3.12.3`，`optimize=0`

artifact 的 `input_domain` 明确为 `status=UNKNOWN`、`reason=no trusted input domain supplied`。本次夹具使用 operator config 的 `trusted_fixture_domain=true`（`configs/protocol_direction_v012.json:9`），所以 `TYPE.INPUT` 不是“没有声明类型”，而是 Validator 对已声明的 `list[str]` 仍不接受；这两点不能混淆。

### 1.4 旧验收与对照

- 旧验收 T11 artifact：`/tmp/acceptance-v013/c-store/artifacts/3308e319bf0904d028c55b5e0f634091c14699983f8c9077ad4972f58a6a8809.json`
  - 与本次一致：Gate 均相同，12 条检查为 5 PASS + 7 UNKNOWN，7 条 message 相同。
- T1 对照 artifact：`/tmp/acceptance-v013/c-store/artifacts/966a2d9e0364082e852fad066e7e3e7ccfa02f7d3a60f37c1966a024ac72579b.json`
  - `enter_behavior=PASS`，`final_acceptance=UNKNOWN`；唯一非 PASS 是 `EVIDENCE.INDEPENDENT`。

因此 `EVIDENCE.INDEPENDENT` 是通用最终接受门，不是 T11 专属的静态语义失败；T11 的特殊性在 `TYPE.INPUT`、`list[str]` 迭代/字符串 `eq` 路径，以及由此派生的效果与局部聚合项。

## 2. 逐条 UNKNOWN 检查

以下 `span=null` 不是没有节点，而是该 operator fixture bundle 没有 source map；检查生成处 `behavior_proto/validator.py:372-389` 用 `source_map.get(node or fid)` 取 span，未命中即为 `null`。表中 node 仍保留了 BIR 节点位置信息（`op:body:N`）。

| # | rule_id | node | span | message | 性质 |
|---|---|---|---|---|---|
| 1 | `TYPE.INPUT` | `fn:contains_sku` | `null` | `unsupported parameter domain: {'list': {'builtin': 'str'}}` | 直接能力缺口 |
| 2 | `PY.DYNAMIC` | `fn:contains_sku/op:body:0` | `null` | `iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state` | 直接能力缺口 |
| 3 | `PY.DYNAMIC` | `fn:contains_sku/op:body:1` | `null` | `eq: dynamic protocol may call, raise or affect shared state` | 直接能力缺口 |
| 4 | `PY.DYNAMIC` | `fn:contains_sku/op:body:1` | `null` | `truth test: dynamic protocol may call, raise or affect shared state` | 第 3 条的下游 |
| 5 | `EFFECT.BOUNDARY` | `fn:contains_sku` | `null` | `shared-effect upper bound could not be established` | 未知协议设置的效果派生项 |
| 6 | `FUNCTION.LOCAL` | `fn:contains_sku` | `null` | `local binding, control, type, interface and effect checks` | 非 final 检查的聚合项 |
| 7 | `EVIDENCE.INDEPENDENT` | `null` | `null` | `external integration and acceptance evidence is not ingested` | 通用最终接受门 |

### 2.1 `TYPE.INPUT`：`list[str]` 输入域不被冻结路径接受

- `rule_id`: `TYPE.INPUT`
- node：`fn:contains_sku`
- span：`null`（fixture 无 source map）
- message：`unsupported parameter domain: {'list': {'builtin': 'str'}}`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:514-532`
- 触发条件：
  1. 参数声明或 supplied/assumed 类型为 `{'list': {'builtin': 'str'}}`；
  2. 该类型既不等于标量集合，也不等于 `{'list': INT}`；
  3. `semantic_kernel=False`，因此 `exact_domain_type(value_type)` 分支不可用；
  4. 进入第 532 行的 `unsupported parameter domain`。
- 归因：**Validator 能力缺口**。operator fixture 已经明确声明了 `skus: list[str]`，不是缺少签名或输入定义。`P0_ENGINEERING_REPAIRS_v0.1.2.md:32` 也记录了同一家族：冻结 Validator 的精确列表输入域只支持 `list[int]`。
- 不确定性：artifact 的 `input_domain` 同时记录“没有 trusted input domain”；这是输入域证据层面的另一个缺口。即使未来提供受信输入域，当前第 530–532 行对 `list[str]` 的静态精确域判断仍需单独处理；本次无法仅凭 artifact 判断两者哪一个应先解决。

### 2.2 `PY.DYNAMIC`：非 `exact-int` 序列的 `foreach`

- `rule_id`: `PY.DYNAMIC`
- node：`fn:contains_sku/op:body:0`
- span：`null`
- message：`iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:378-385`
- 触发条件：`foreach` 从 `skus` 取元素；`element` 为 `str`，而 `supported` 只在 `element == INT`，或在 `semantic_kernel=True` 且集合是 exact list/tuple/str 时为真。当前调用未开启 `semantic_kernel`，所以 `str` 元素序列进入 `unknown_protocol(...)`。
- 归因：**Validator 能力缺口**。这里的实际形态是 `list[str]`，不是集合推导，也不是属性提取；不能把本条归为 `b.sku` 或集合推导未建模。
- 相关规划：这可能是 P1.2 的 Iterator/Iterable 元素贯通与 exact sequence 支持的相关问题，但 P1 是否覆盖 `list[str]`、是否只在 `semantic_kernel=True` 下生效，仍需规格和实现共同决定；本报告不把 P1 当作已解决证明。

### 2.3 `PY.DYNAMIC`：字符串 `eq`

- `rule_id`: `PY.DYNAMIC`
- node：`fn:contains_sku/op:body:1`
- span：`null`
- message：`eq: dynamic protocol may call, raise or affect shared state`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:260-273`
- 触发条件：`eq` 只有在两侧类型都为精确 `INT` 时才走静态分支（第 269–272 行）；本夹具两侧都是 `str`，所以落到第 273 行 `unknown_protocol(..., op)`。
- 归因：**Validator 能力缺口**。这是精确 `str` 相等比较，不是集合成员检查；当前 `contains_sku` BIR 中没有 `in`、`str.in_list` 或 identity 操作，不能归因于 P3.1/P3.2 的 membership/identity 检查。
- 相关规划：P3 描述的是 identity 与 membership；截至本证据，P3 不能直接解释本条字符串 `eq` 缺口。是否将精确字符串相等纳入 P1/P3/P4 或独立能力，需要另行规格决定。

### 2.4 `PY.DYNAMIC`：`eq` 之后的真值测试

- `rule_id`: `PY.DYNAMIC`
- node：`fn:contains_sku/op:body:1`
- span：`null`
- message：`truth test: dynamic protocol may call, raise or affect shared state`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:135-137`，调用点在第 370 行的 `branch` 处理。
- 触发条件：`eq` 返回 `Value()`（未知类型），随后 `branch` 对条件调用 `truth()`；当不是 scalars、也不是可判定集合，且 `semantic_kernel=False` 时，进入 `unknown_protocol(report, "truth test")`。
- 归因：**下游项**，根因是第 2.3 条的 `eq` 未被静态判定，而不是独立的真值语义检查。

### 2.5 `EFFECT.BOUNDARY`：共享效果上界无法建立

- `rule_id`: `EFFECT.BOUNDARY`
- node：`fn:contains_sku`
- span：`null`
- message：`shared-effect upper bound could not be established`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:549-552`
- 触发条件：前面的 `unknown_protocol()` 在第 130–133 行无条件加入 `possible_call`、`possible_exception`、`unknown_shared_effect`；函数分析结束时，只要 `unknown_shared_effect` 仍在 effect 集合中，就报告本项。
- 归因：**派生项**。它与第 2.2、2.3、2.4 条共享同一个动态协议状态；在本次 artifact 中没有额外的独立效果来源。

### 2.6 `FUNCTION.LOCAL`：局部检查聚合

- `rule_id`: `FUNCTION.LOCAL`
- node：`fn:contains_sku`
- span：`null`
- message：`local binding, control, type, interface and effect checks`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:675-676`
- 触发条件：对同一函数除 `stage=final` 外的所有检查调用 `gate_status()`；只要存在 UNKNOWN，本项即为 UNKNOWN。
- 归因：**聚合项**。报告它不增加新的根因；根因是前面的类型、迭代、相等和效果检查。

### 2.7 `EVIDENCE.INDEPENDENT`：通用最终接受门

- `rule_id`: `EVIDENCE.INDEPENDENT`
- node：`null`
- span：`null`
- message：`external integration and acceptance evidence is not ingested`
- observed：`UNKNOWN`
- 代码落点：`behavior_proto/validator.py:680-681`
- 触发条件：`validate()` 的函数分析循环中无条件执行最终证据检查；与具体函数节点无关。
- 归因：**通用最终接受门**。T1 对照产物只有这一项非 PASS，`enter_behavior` 仍为 PASS；因此它不是 T11 专属的静态语义缺口，也不能作为把 T11 归为业务失败的证据。

## 3. 归因分类

### 3.1 (a) Validator 能力缺口

直接根因是冻结 Validator 的默认 `semantic_kernel=False` 路径缺少以下 exact 支持：

1. `list[str]` 输入域：`validator.py:514-532` 只把标量、`list[int]` 或 semantic-kernel 的 exact domain 视为可接受；`list[str]` 触发 `TYPE.INPUT`。
2. 非 `int` 的 exact 序列迭代：`validator.py:378-385` 的 `foreach` 仅接受 exact-int 元素，或 semantic-kernel 下的 exact sequence；`str` 元素进入动态协议。
3. 非 `int` 的 exact 相等：`validator.py:269-273` 的 `eq` 静态分支要求两侧都为 `int`；字符串相等进入动态协议。

派生项：

- `EFFECT.BOUNDARY`：由 `unknown_protocol()` 设置的 `unknown_shared_effect` 派生。
- `FUNCTION.LOCAL`：同函数非 final 检查的聚合结果。
- `EVIDENCE.INDEPENDENT`：通用 final 门，不是本任务特有根因。

没有 `FAIL`。本次 7 条都是 `observed=UNKNOWN`、`strength=static_subset`，不存在“业务反例”证据。

### 3.2 (b) 任务定义缺口

**原始 T11 教师记录**确实呈现任务定义缺口：T11.json 的 `action.params.query` 明确要求补充 `is_valid_sku` 的输入类型、签名、SKU 格式和 batches 结构；`rationale` 也写明这些信息不足。这是 `CLARIFY/BUDGET` 的直接原因。

但**本次 7 条静态 UNKNOWN 的 operator fixture**不属于这一类：`configs/protocol_tasks_v012.json:30` 已经给出 `sku: str`、`skus: list[str]`、返回 `bool` 和 exact string membership 的摘要，`:42` 也给出了 oracle。Validator 仍然因为不支持该 exact 类型而报 UNKNOWN。把 7 条全部归为“任务定义缺失”会掩盖实际代码落点。

### 3.3 (c) 与 P1/P2/P3/P4 的可能对应关系

以下只是对应关系，不是已解决的结论：

- **P1（类型系统：Iterator/Iterable/Generator、受限 Union）**：可能覆盖 `foreach` 元素贯通和 exact sequence 支持；P1 文档明确把非齐次 exact-int 序列的元素贯通列为对象。它是否解决 `list[str]` 输入域、字符串 `eq` 和当前默认关闭 `semantic_kernel` 的路径，**不确定**，需要规格与实现验证。
- **P2（signature/绑定及对象语义）**：本次 fixture 是纯 `str`/`list[str]` 比较，没有对象身份、共享迭代状态或跨函数调用；本次证据不支持把 P2 作为直接解锁项。
- **P3（Identity 与 Membership）**：P3.1 的 `is`/`is not` 和 P3.2 的 membership 展开与原始源码的 `sku in {...}` 有关系；但本次 BIR 实际使用的是 `candidate == sku` 的 `eq`，没有 membership，也没有 identity 检查。因此 P3 不能直接解释本次 `eq`/truth 的静态 UNKNOWN；如果调查原始源码的 `in` lowering，需要另取原始 BIR/诊断证据。
- **P4（Primitive 准入）**：本次夹具没有 `chain.from_iterable` 或其他 Primitive 调用；`configs/protocol_tasks_v012.json:30` 列出的 `str.in_list` 也没有出现在实际 BIR 中。本次证据不支持把 P4 作为直接解锁项。

## 4. 影响面

`reports/data_factory/p2-binding-state/pilot-comparison.json` 的六组 baseline 共 86 条非 PASS：

| 试点 | 非 PASS |
|---|---:|
| `flatten:isolated` | 6 |
| `flatten:dependency_imports` | 6 |
| `chunked:isolated` | 20 |
| `chunked:dependency_imports` | 24 |
| `first:isolated` | 15 |
| `first:dependency_imports` | 15 |

按 message/rule 统计：

- `truth test`：10 次
- `EFFECT.BOUNDARY`：6 次
- `FUNCTION.LOCAL`：6 次
- `EVIDENCE.INDEPENDENT`：6 次
- `iteration outside homogeneous exact-int sequence`：2 次（均在 `first` 两个上下文）
- `eq: dynamic protocol...`：0 次

`flatten` 两个上下文各有 `TYPE.INPUT`（`no supported exact runtime domain for fn:flatten/sym:list_of_lists`），以及 `PY.DYNAMIC`、`TYPE.RETURN`、`EFFECT.BOUNDARY`、`FUNCTION.LOCAL`、`EVIDENCE.INDEPENDENT` 各 1 条；其 `TYPE.INPUT` message 与 T11 不同，但同属 exact-domain 能力缺口家族。`chunked` 和 `first` 也有 `TYPE.INPUT`，但分别对应 Iterable/参数和默认值等不同参数，不能声称与 T11 的 `list[str]` message 完全相同。

结论：

- `EFFECT.BOUNDARY`、`FUNCTION.LOCAL`、`EVIDENCE.INDEPENDENT` 在六组 baseline 中均出现，属于通用/下游项；`EVIDENCE.INDEPENDENT` 还被 T1 对照证明不是 T11 专属。
- `truth test` 在试点中普遍出现，但 `eq` 在试点 baseline 中为 0；因此不能凭本次 T11 观察声称字符串 `eq` 已普遍阻挡试点。
- 本次可直接证明的 `list[str]` 输入域问题只出现在 T11 这个 reduced fixture；`flatten` 的二维列表问题属于同一 exact-domain 家族，但 message 和触发参数不同。

## 5. 解开它需要什么

以下按提示词要求分三类记录，不自行选择方案。

### 5.1 规格决定

1. 明确 `contains_sku` 是否是 T11 的正式 profile；若是，确认 `list[str]` exact 输入域、字符串 `eq` 和 `foreach` over `list[str]` 属于哪一层语义、在什么输入域信任条件下生效。
2. 明确是否允许通过 `semantic_kernel=True` 的路径处理本夹具；本报告只确认 Harness 当前没有开启该开关（`data_factory/protocol_assembly.py:189-190` 构造 `ValidatorAdapter` 未传 `semantic_kernel`），不判断开启后是否完整、也不建议直接开启。
3. 明确原始 `is_valid_sku` 中 `in`、集合推导、`b.sku` 和 `allocate` 是否属于后续范围；本次 fixture 没有这些构造，不能把它们的支持程度算作 T11 的当前验证结果。
4. 明确 `EVIDENCE.INDEPENDENT` 对 T11 这类 trial 的 close 条件，以及是否需要独立业务 Oracle；当前它是无条件 UNKNOWN，且 T1 也只卡在这一项。

### 5.2 Validator 实现

1. 让 exact `list[str]` 参数域进入受支持的输入域路径，或在有明确授权的情况下通过 trusted input-domain 机制提供该域；需要同时决定是否修改 `validator.py:514-532` 的默认非 semantic-kernel 分支。
2. 扩展 `foreach` 对受控 exact 序列的元素贯通（至少覆盖本夹具的 `list[str]`），并保留元素未知时不得报 PASS 的边界；落点在 `validator.py:378-385`。
3. 为 exact 字符串 `eq` 提供静态判定，或将其显式映射到已有语义；当前 `validator.py:269-273` 只接受精确 `int`。不得把 `eq` 误写成 identity/membership。
4. 若前两项在语义上可证明为本函数内的纯操作，重新评估 `unknown_protocol()` 设置的 `possible_call`/`possible_exception`/`unknown_shared_effect`，使 `EFFECT.BOUNDARY` 不再因纯 `str` 比较而机械 UNKNOWN；这是实现层选择，需由规格决定其效果上界。
5. 新增针对 `contains_sku` 的 exact `list[str]` 正反测试，并验证 `FUNCTION.LOCAL` 与 `EFFECT.BOUNDARY` 的变化；同时保留最终 `EVIDENCE.INDEPENDENT` 门，不能通过删门让 T11 假 PASS。

### 5.3 任务定义补全

1. 如果目标是原始 `is_valid_sku`：补充 `sku`/`batches` 的精确签名、SKU 格式、batch 表示、成员判定规则、`InvalidSku` 行为和 `allocate` 的边界；当前 task 的 `unknowns=[]`、`catalog=[]` 不足以定义这些内容。
2. 如果目标是 operator fixture：保留 `configs/protocol_tasks_v012.json:30` 的 `sku: str`、`skus: list[str]` 契约，并明确它是 reduced profile；不要再把原始 Batch 对象提取混入该 profile。
3. 如果同时要调查原始源码的集合推导或 `in` lowering，需另取原始 BIR、翻译诊断和对应 Validator artifact；仅凭 `contains_sku` fixture 不能完成该证明。

## 6. 证据边界与未确认点

- 本次没有运行全部 20 个单元，没有调用任何模型/付费 API，没有修改代码、冻结文件或任务定义；只运行了 T11 两臂 operator fixture，并做只读 JSON/SQLite 核对。
- 没有写新的统一测试脚本；复现使用仓库已有 SearchRunner/Workspace 驱动和 operator fixture。
- 原始 T11 教师记录与 operator fixture 的 bundle 不是同一个对象：原始记录停在 `CLARIFY`，没有生成 Validator artifact；本报告的 7 条 UNKNOWN 只属于 `contains_sku` fixture。
- 本次没有证明 P1/P2/P3/P4 中任何一项能够解锁 T11；只记录“可能相关/需规格决定”。
- `span=null` 的原因是 fixture 未提供 source map，不能据此推断不存在源码位置；原始 `cosmic__services.py` 的位置是 12–13 行，但 operator fixture 的 BIR 没有 source map。
- `input_domain` 仍是 `UNKNOWN`；本次观察到的 `TYPE.INPUT` 来自声明类型 `list[str]` 的 exact-domain 检查，不是已提供可信运行时域的证明。这个输入域证据缺口需要在后续决策中显式处理。

## 7. 证据索引

只读证据仓库根：`/home/guzhujushi/SSLM/behavior-prototype-data-factory-v0.1.1/behavior-prototype/`

关键文件：

- 任务与源码：`reports/data_factory/trial-20-units/inputs.json`、`reports/data_factory/trial-20-units/sources/cosmic__services.py`
- 原始教师记录：`reports/data_factory/trial-20-units/T11.json`
- operator fixture：`configs/protocol_tasks_v012.json`、`examples/protocol-v012/python/contains_sku.py`、`examples/protocol-v012/bodies/contains_sku.json`
- Validator：`behavior_proto/validator.py`
- Harness 透传：`data_factory/adapters/validator.py`、`data_factory/protocol_assembly.py`
- 试点对照：`reports/data_factory/p2-binding-state/pilot-comparison.json`
- 既有验收：`reports/data_factory/TEST_TEACHER_HARNESS_v0.1.3.md`、`reports/data_factory/P0_ENGINEERING_REPAIRS_v0.1.2.md`

复现 artifact/Store：

- `/tmp/t11-repro-20261202/artifacts/23c5c3f7798f2c73ee5f90e3c8221f7eb04c8cb9609382d73598da4d4613d2ae.json`
- `/tmp/t11-repro-20261202/index.sqlite`
