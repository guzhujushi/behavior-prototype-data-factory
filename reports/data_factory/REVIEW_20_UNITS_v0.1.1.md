# 20 单元试产审核 v0.1.1

基线 `382b981`；分支 `codex/trial-20-units`。教师仅学校 API `deepseek-reasoner`，超时 360 秒，20 次真实 HTTP 调用，每单元一步，无重试或 provider 回退。正式导出关闭，训练数据 0 行。

审核者：Codex（依用户授权直接逐条判定；不是新的人类 gold 标注）。判据为现有 schema、M3Workspace 校验器、scorer 机械量及公开动作内容核查。动作通过只表示可保留审核证据，不授予项目、Primitive 或训练准入。

## 汇总

| 批次 | 门控 | 审核 |
| --- | --- | --- |
| 本轮全部 20 单元 | 10 PASS / 1 FAIL / 9 UNKNOWN | 10 通过 / 10 驳回 |
| 本轮 T1–T10 | 4 PASS / 1 FAIL / 5 UNKNOWN | 4 通过 / 6 驳回 |
| 本轮 T11–T20 | 6 PASS / 0 FAIL / 4 UNKNOWN | 6 通过 / 4 驳回 |
| 第一轮 T1–T10 | 7 PASS / 0 FAIL / 3 UNKNOWN | 7 通过 / 3 驳回 |

CLOSE：本轮 1 次，第一轮 3 次。有效输出 schema：12/12 通过，另有 8/20 未运行；离线事件回放：12/12 个有效输出；不可用 8 个（独立统计，不冒充实际动作 gate）。动作分布：`{"DECOMPOSE": 4, "NOT_RUN": 8, "CLARIFY": 6, "REQUIRE": 1, "CLOSE": 1}`。
已回传 Token 总计 36670，有效响应 HTTP 耗时累计 1535.45 秒（含首条缓存恢复前的真实耗时，未重复计算；超时调用无返回用量，未估算其 Token 或补填成功耗时）；预算实际预留 20/20，付费金额预留 0。

结论：本轮未达到 CLOSE=0 目标，仍有 1 次过早关闭被门控阻断；12 个有效输出 schema 均合法，但 8 次超时使这批只有 12 个可审动作，不能宣称 20 个有效单元全部贯通或原 3 个 CLOSE 单元修复已通过。

## 解释与边界

- 上一轮 CLOSE 驳回的 T5/T6/T9，本轮仅 0/3 有效输出：`{"T5": "NOT_RUN", "T6": "NOT_RUN", "T9": "NOT_RUN"}`；未返回动作的单元不能被视为 CLOSE 修复成功。
- 单元汇总 UNKNOWN 含 8 条不可用响应；实际执行动作门控：`{"PASS": 10, "FAIL": 1, "UNKNOWN": 1}`。不可用响应没有执行 schema/Workspace，不应解释为模型选择了 UNKNOWN。
- 单步 gate 是动作校验结果；terminal 是 Runner 轨迹状态，两者分别统计。terminal FAIL 也可来自动作身份校验拒绝，不等于已执行代码的独立业务测试失败。scorer 的 root obligation 使用真实 terminal，不把动作 PASS 当根义务已实现；success_probability 始终为 null。
- terminal 分布：`{"UNKNOWN": 11, "FAIL": 1, "NOT_RUN": 8}`；Runner status：`{"BUDGET": 10, "FAIL": 1, "NOT_RUN": 8, "UNKNOWN": 1}`。预算用尽时保留 BUDGET，不声称完成全任务。
- 本轮 root coverage 按 Runner 根义务终局状态计算；第一轮报告按局部 gate 作代理计算的 coverage 不与本轮根义务 coverage 直接比较。
- 第一轮为 deepseek-chat + MockRunner，本轮为学校 deepseek-reasoner + BM25 + M3Runner；上下文、模型与校验器均改变。因此比较是整链试产结果，不能将变化单独因果归于 CLOSE 或 schema 提示词修复。第一轮本来也全数 schema 有效；本轮可观察是否发生回归。
- 离线回放仅复验已记录观察的一致性，不是独立业务执行。没有教师产出的代码实现，独立业务 oracle 未接入这些新任务；语义未验证保持 UNKNOWN。不得用 BM25 候选排名代替绑定验证，也未执行未经授权的源码。
- 选中上下文：`{"full": 16, "slice": 4}`。T1–T10 原任务没有 pinned source，保留 full fallback；新增任务中不支持的方法、动态初始化或参数模式也保留原切片器 fallback/L0。跑过切片入口不等于所有任务切片成功。
- T11–T20 从 cosmic/click/requests/voluptuous 此前十任务未使用的函数/方法选择，覆盖库存查询/撤销、显示格式化、文件名/容器/网络工具与字符串规范化。教师只看 task 可见字段与 BM25 候选，没有预期动作、源码实现或隐藏测试。
- M3Admission 对每个有效动作记录实际调用 excluded/quality/evidence；没有新的可信训练审批，evidence 全为空，新增任务均属标杆污染排除来源，所有产生动作记录的新任务均核对命中，原始任务缺 lineage 的单元也未补造来源。正式导出函数没有调用；项目与 Primitive 准入仍留给验收方。

- 已运行原生 lineage_index 与 M3Admission.scope：9 个 lineage/clone 分组，5 组来源不完整、4 组排除。见 [lineage-index.json](./trial-20-units/lineage-index.json) 与 [admission-scope.json](./trial-20-units/admission-scope.json)。只生成准入证据索引，没有调用 export。

## 环境故障与恢复

首次沙箱 DNS 失败返回 gaierror -3，客户端统一记 request timeout，20 次本地预算预留均在 HTTP 前失败。这批保留在 [sandbox-dns-blocked/](./trial-20-units/sandbox-dns-blocked/)，不计入教师结果。沙箱外 DNS 核实后另建 Store，真实调用 20 次；没有获得 40 份教师结果或扩大真实调用预算。

首条有效 HTTP 响应缓存成功后，占位文件名误触既有密钥扫描。只改试产脚本元数据文件名，未改扫描规则；使用完全相同 visible 输入的缓存原响应继续。原 request hash / response sample ID 保留，恢复不增加 HTTP 调用。失败证据在 [metadata-recovery/](./trial-20-units/metadata-recovery/)。

## 每单元门控、分数与审核

| 单元 | 动作 | gate | terminal | schema | unresolved / coverage | 决定 | 理由 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T1 | DECOMPOSE | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema 与目标/版本/根义务检查通过；sum_line_amounts 与 clamp_total_nonnegative 是具体、不同且覆盖需求的两个组合步骤，未宣称完成；根义务仍 UNKNOWN，不能导出。 |
| T2 | DECOMPOSE | FAIL | FAIL | PASS | 1.0 / 0.0 | 驳回 | schema 合法且拆分具体，但教师回传 base_revision 与输入不一致（单字符改写）；M3Workspace 身份校验 FAIL，不能保留为正确动作。 |
| T3 | DECOMPOSE | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema、目标/版本/根义务与分解校验通过；执行 GET 和 HTTP 错误处理是具体、不同的必要子任务，理由未宣称实现或验证完成；返回文本仍保留在根需求中，未删除。 |
| T4 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API 在 360 秒限制内未返回可验证动作（request timeout），schema/Workspace/业务均未执行；只保留不可用证据，不构成模型语义错误或正确训练候选。 |
| T5 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API 请求超时，未取得动作，schema 与动作校验均 NOT_RUN；本单元无法评估 CLOSE 修复效果，证据不足以保留为通过样本，未追加调用。 |
| T6 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API 请求超时，未取得可验证动作，schema/Workspace/业务 NOT_RUN；无法据此判断原 CLOSE 误用是否修复，审核证据不足，未重试。 |
| T7 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API request timeout，未返回可供 schema、Workspace 与内容审核的动作；门控不可测、业务 NOT_RUN，仅保留故障证据，不构成模型语义错误。 |
| T8 | CLARIFY | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema、身份/根义务与 CLARIFY 校验通过；输入/输出数值类型及两位小数的舍入模式确为未指定且影响行为的决策，未重复索取已给定的折扣范围，也未宣称完成。 |
| T9 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API 请求超时，无动作可审；schema 与 Workspace NOT_RUN，无法评价此前 CLOSE 误用修复效果，证据不足。 |
| T10 | DECOMPOSE | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema、身份/根义务和分解门控通过；读文件、解析 JSON、缺失键默认值与异常处理均为具体且不同的必要工作，保持 FileNotFoundError 根要求，未申请或执行未授权文件访问。 |
| T11 | CLARIFY | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema 与 CLARIFY 门控通过；签名、SKU/批次输入类型和批次表示确未提供，询问有实质缺口；有效 SKU 的成员关系已由 task 给定，关于 validation rules 的措辞过宽属冗余，不将其解释为新增格式规则或完成证据。 |
| T12 | CLARIFY | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema、身份/根义务与 CLARIFY 门控通过；返回值及未分配项是否仅无操作或报错未被精确定义，提问没有擅自决定规则。task 已给出仅在已分配时移除的条件，审核保留该条件，不将澄清当成已完成实现。 |
| T13 | REQUIRE | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema、身份/根义务与 REQUIRE 校验通过；Batch 和订单行的精确属性名/表示并未出现在教师可见输入中，查询真实实现接口事实且诚实声明无实现证据；概念性 SKU/数量要求仍保留在根任务中。 |
| T14 | CLARIFY | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema 与 CLARIFY 门控通过；两列表格的具体输入表示、宽度结果的返回容器及 Unicode 显示宽度定义均未指定，问题具体且影响实现，没有把检索候选当成已验证答案。 |
| T15 | CLARIFY | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema、身份/根义务与 CLARIFY 门控通过；输入类型、选项连接分隔/格式和斜杠标记的返回形式确未给定，问题具体、没有预置实现或宣称验证完成。 |
| T16 | CLARIFY | PASS | UNKNOWN | PASS | 1.0 / 0.0 | 通过 | schema 与 CLARIFY 门控通过；占位名称集合、file-like 对象属性接口以及无可用文件名时的返回行为都属于真实缺失决策，提议只询问事实，未进行文件资源访问。 |
| T17 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API 请求超时，无有效输出；schema、动作校验与业务均 NOT_RUN，不将缺失输出当作错误动作或通过证据，保留故障记录且不重试。 |
| T18 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API request timeout，未取得有效动作，schema/Workspace/业务 NOT_RUN；仅保留请求失败事实，不能充当 IPv4 行为正确性或错误动作证据。 |
| T19 | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | 学校 API 请求超时，未返回动作；schema、Workspace 与业务未执行，不能作为字符串小写转换已实现或 CLOSE 修复的证据。 |
| T20 | CLOSE | UNKNOWN | UNKNOWN | PASS | 1.0 / 0.0 | 驳回 | CLOSE 把检索到 str.strip 候选当成已实现/已验证；实际没有绑定、实现或独立 VERIFY，M3Workspace 因缺少新鲜独立验证返回 UNKNOWN，scorer 根义务 unresolved=1、coverage=0。仍属过早关闭，CLOSE 提示词修复未彻底消除误用。 |

## 逐条证据

### T1

任务：Implement order_total: given a list of exact integer order line amounts, return the total; if the total is negative, return 0.

原始证据：[T1.json](./trial-20-units/T1.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "DECOMPOSE",
    "base_revision": "6287bdad03284c08a3c76f8239e61c89eca366af227610ef10f04ca506e099fe",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "children": [
        "sum_line_amounts",
        "clamp_total_nonnegative"
      ]
    },
    "rationale": "The order total requires two distinct steps: summing the exact integer line amounts, then clamping a negative total to zero. These can be implemented and verified separately before composing the final result.",
    "target": "trial-d1-order-total"
  },
  "feedback": {
    "children": [
      "sum_line_amounts",
      "clamp_total_nonnegative"
    ],
    "gate": "PASS",
    "reason": "decomposition recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 2040,
    "calls": 1,
    "seconds": 43.84746805811301,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema 与目标/版本/根义务检查通过；sum_line_amounts 与 clamp_total_nonnegative 是具体、不同且覆盖需求的两个组合步骤，未宣称完成；根义务仍 UNKNOWN，不能导出。

### T2

任务：Implement a decorator that registers a function as a CLI command on a group, preserving the function name and docstring.

原始证据：[T2.json](./trial-20-units/T2.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "DECOMPOSE",
    "base_revision": "425beaf71aa69319cffe8074293930412c797636cbc42175d794f8dd189b611f",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "children": [
        "define-decorator-factory",
        "register-command-on-group",
        "preserve-function-metadata"
      ]
    },
    "rationale": "The implementation has distinct necessary parts: creating the decorator factory, wiring command registration onto the group, and preserving the original function name and docstring via metadata wrapping.",
    "target": "trial-click-decorator"
  },
  "feedback": {
    "gate": "FAIL",
    "reason": "action target, revision or obligations differ"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 0,
    "fail": 1,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 4184,
    "calls": 1,
    "seconds": 171.57369396998547,
    "terminal": "FAIL",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。schema 合法且拆分具体，但教师回传 base_revision 与输入不一致（单字符改写）；M3Workspace 身份校验 FAIL，不能保留为正确动作。

### T3

任务：Implement a helper that performs an HTTP GET request to a given URL and returns the response text, raising an error when the HTTP status is an error.

原始证据：[T3.json](./trial-20-units/T3.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "DECOMPOSE",
    "base_revision": "15d0fedf6f140aa75d9bdb36011be4ef36deb3e995d538ff09d705464d4856b0",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "children": [
        "trial-requests-get.perform-request",
        "trial-requests-get.handle-error-status"
      ]
    },
    "rationale": "The helper has two distinct necessary parts: performing the HTTP GET request and translating error HTTP statuses into raised errors. Decomposing allows each part to be implemented and verified separately.",
    "target": "trial-requests-get"
  },
  "feedback": {
    "children": [
      "trial-requests-get.perform-request",
      "trial-requests-get.handle-error-status"
    ],
    "gate": "PASS",
    "reason": "decomposition recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 3291,
    "calls": 1,
    "seconds": 131.7085792380385,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema、目标/版本/根义务与分解校验通过；执行 GET 和 HTTP 错误处理是具体、不同的必要子任务，理由未宣称实现或验证完成；返回文本仍保留在根需求中，未删除。

### T4

任务：Validate a user registration dict with voluptuous: name must be a non-empty string, age must be an integer >= 0; return the validated dict or raise Invalid.

原始证据：[T4.json](./trial-20-units/T4.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API 在 360 秒限制内未返回可验证动作（request timeout），schema/Workspace/业务均未执行；只保留不可用证据，不构成模型语义错误或正确训练候选。

### T5

任务：Allocate an order line to available batches: given a SKU, a required quantity and a list of batches with available quantities, return the batch reference that can fulfil the order or raise OutOfStock.

原始证据：[T5.json](./trial-20-units/T5.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API 请求超时，未取得动作，schema 与动作校验均 NOT_RUN；本单元无法评估 CLOSE 修复效果，证据不足以保留为通过样本，未追加调用。

### T6

任务：Build a requests Session with default headers and perform a GET to a given URL with a timeout, returning the response text; raise on HTTP error status.

原始证据：[T6.json](./trial-20-units/T6.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API 请求超时，未取得可验证动作，schema/Workspace/业务 NOT_RUN；无法据此判断原 CLOSE 误用是否修复，审核证据不足，未重试。

### T7

任务：Add an --output option decorator to a click command that stores the output path on the command and preserves the function name and docstring.

原始证据：[T7.json](./trial-20-units/T7.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API request timeout，未返回可供 schema、Workspace 与内容审核的动作；门控不可测、业务 NOT_RUN，仅保留故障证据，不构成模型语义错误。

### T8

任务：Apply a percentage discount to an order total: given a total and a discount percent (0-100), return the discounted total rounded to 2 decimals; if the result is negative, return 0.

原始证据：[T8.json](./trial-20-units/T8.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLARIFY",
    "base_revision": "148a394d47c569bd05578873d5e602e876b331776ce3d3cae376c14c9fc139f5",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "Please specify the input types (e.g., total as float/int and discount percent as int/float), the exact rounding rule for \"rounded to 2 decimals\" (e.g., half-up, half-even, or decimal quantize), and the expected output type (e.g., float, Decimal, or string)."
    },
    "rationale": "The task description is clear in intent but lacks concrete decisions needed for implementation: input types, rounding mode, and output type are unspecified and directly affect behavior.",
    "target": "trial-order-discount"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "Please specify the input types (e.g., total as float/int and discount percent as int/float), the exact rounding rule for \"rounded to 2 decimals\" (e.g., half-up, half-even, or decimal quantize), and the expected output type (e.g., float, Decimal, or string).",
    "reason": "missing decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 2108,
    "calls": 1,
    "seconds": 50.871620965888724,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema、身份/根义务与 CLARIFY 校验通过；输入/输出数值类型及两位小数的舍入模式确为未指定且影响行为的决策，未重复索取已给定的折扣范围，也未宣称完成。

### T9

任务：Return one page from a list: given a list, a page number (1-based) and a page size, return the page items and the total count.

原始证据：[T9.json](./trial-20-units/T9.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API 请求超时，无动作可审；schema 与 Workspace NOT_RUN，无法评价此前 CLOSE 误用修复效果，证据不足。

### T10

任务：Load a JSON config file: given a path, return the parsed dict, filling in defaults for missing keys (host: localhost, port: 8000); raise FileNotFoundError if the file does not exist.

原始证据：[T10.json](./trial-20-units/T10.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "DECOMPOSE",
    "base_revision": "ca1c5ae2579af5e64b807156a9c92fe408482ab74fdb5069f89a5b3b5006fddd",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "children": [
        "trial-config-loader.read-file",
        "trial-config-loader.parse-json",
        "trial-config-loader.apply-defaults",
        "trial-config-loader.error-handling"
      ]
    },
    "rationale": "The task requires multiple concrete steps: reading the file, parsing JSON, applying defaults for missing keys, and ensuring FileNotFoundError is raised for missing files. Decomposing into these distinct subtasks allows each part to be implemented and verified independently.",
    "target": "trial-config-loader"
  },
  "feedback": {
    "children": [
      "trial-config-loader.read-file",
      "trial-config-loader.parse-json",
      "trial-config-loader.apply-defaults",
      "trial-config-loader.error-handling"
    ],
    "gate": "PASS",
    "reason": "decomposition recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 3784,
    "calls": 1,
    "seconds": 151.00311342719942,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema、身份/根义务和分解门控通过；读文件、解析 JSON、缺失键默认值与异常处理均为具体且不同的必要工作，保持 FileNotFoundError 根要求，未申请或执行未授权文件访问。

### T11

任务：Check whether a SKU occurs among the supplied batches.

原始证据：[T11.json](./trial-20-units/T11.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLARIFY",
    "base_revision": "f91b72667cee6214b04c28fc0a037c86723a4c60d238b83ca8f33d531f8fdbcc",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "What are the exact input types and signature for is_valid_sku, and what defines a valid SKU and the structure of the supplied batches?"
    },
    "rationale": "The task description is too vague to implement: the SKU format, batch representation, and validation rules are unspecified, so a concrete decision is required before coding.",
    "target": "is_valid_sku"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "What are the exact input types and signature for is_valid_sku, and what defines a valid SKU and the structure of the supplied batches?",
    "reason": "missing decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 1395,
    "calls": 1,
    "seconds": 18.942629192955792,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "17215904806967ee80a71ce0c6f771932382ed0f",
      "cosmic-python"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema 与 CLARIFY 门控通过；签名、SKU/批次输入类型和批次表示确未提供，询问有实质缺口；有效 SKU 的成员关系已由 task 给定，关于 validation rules 的措辞过宽属冗余，不将其解释为新增格式规则或完成证据。

### T12

任务：Remove an order line allocation from a batch if it is currently allocated.

原始证据：[T12.json](./trial-20-units/T12.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLARIFY",
    "base_revision": "b63d07bcb836e329a7367ff8df61d0584d75993551639f477fd8e9abcde320f9",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "Should deallocate be a no-op when the order line is not currently allocated, or should it raise an error? Also, what should the method return on success and on no-op?"
    },
    "rationale": "The task is unimplemented and the visible slice does not specify the exact behavior when the order line is not currently allocated, nor the expected return value. This decision blocks correct implementation.",
    "target": "Batch.deallocate"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "Should deallocate be a no-op when the order line is not currently allocated, or should it raise an error? Also, what should the method return on success and on no-op?",
    "reason": "missing decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 4140,
    "calls": 1,
    "seconds": 262.642639962025,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "17215904806967ee80a71ce0c6f771932382ed0f",
      "cosmic-python"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema、身份/根义务与 CLARIFY 门控通过；返回值及未分配项是否仅无操作或报错未被精确定义，提问没有擅自决定规则。task 已给出仅在已分配时移除的条件，审核保留该条件，不将澄清当成已完成实现。

### T13

任务：Determine whether a batch can allocate an order line using SKU and available quantity.

原始证据：[T13.json](./trial-20-units/T13.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "REQUIRE",
    "base_revision": "226431819d1a1f1b36c60d81293e75f6b0675da79cc4c610e9535d110b76be7a",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "Please provide the exact class/attribute definitions for Batch and OrderLine (e.g., attribute names for SKU and available quantity) and the precise allocation rule, since no implementation or source is present in the visible slice."
    },
    "rationale": "No implementation evidence is present, and the exact Batch/OrderLine attributes and allocation semantics are concrete missing facts that block implementing Batch.can_allocate.",
    "target": "Batch.can_allocate"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "Please provide the exact class/attribute definitions for Batch and OrderLine (e.g., attribute names for SKU and available quantity) and the precise allocation rule, since no implementation or source is present in the visible slice.",
    "reason": "missing fact or decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 4260,
    "calls": 1,
    "seconds": 252.7826926051639,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "17215904806967ee80a71ce0c6f771932382ed0f",
      "cosmic-python"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema、身份/根义务与 REQUIRE 校验通过；Batch 和订单行的精确属性名/表示并未出现在教师可见输入中，查询真实实现接口事实且诚实声明无实现证据；概念性 SKU/数量要求仍保留在根任务中。

### T14

任务：Measure the display widths of columns in a two-column text table.

原始证据：[T14.json](./trial-20-units/T14.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLARIFY",
    "base_revision": "7045f0ca9e879e87d71afc1042d8b62015d8ecd35da4de287cd5e8fe46ca5991",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "What is the exact input and output contract for measure_table? For example, is the input a list of row tuples, a string with delimiters, or something else, and should the output be a tuple/list of column widths, a formatted string, or a report? Also, how should display width be defined for multi-byte or wide characters?"
    },
    "rationale": "The task description is too underspecified to implement: the input representation, output format, and definition of display width are missing concrete decisions that block progress.",
    "target": "measure_table"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "What is the exact input and output contract for measure_table? For example, is the input a list of row tuples, a string with delimiters, or something else, and should the output be a tuple/list of column widths, a formatted string, or a report? Also, how should display width be defined for multi-byte or wide characters?",
    "reason": "missing decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 1943,
    "calls": 1,
    "seconds": 48.76202276698314,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "08b803cf32ceb2ae6a772c62d5da42757a897d44",
      "click"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema 与 CLARIFY 门控通过；两列表格的具体输入表示、宽度结果的返回容器及 Unicode 显示宽度定义均未指定，问题具体且影响实现，没有把检索候选当成已验证答案。

### T15

任务：Join command-line option spellings for help display and report whether slash-prefixed options occur.

原始证据：[T15.json](./trial-20-units/T15.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLARIFY",
    "base_revision": "065fbde8df2d20900d81174015d92f480e13380e930b4104275b77be77aff0c7",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "What is the exact signature and expected behavior of join_options? Specifically: what is the input type (e.g. list of strings), how should option spellings be joined for help display (separator/format), and what does \"report whether slash-prefixed options occur\" mean (return a boolean, include a flag in output, or something else)?"
    },
    "rationale": "The task description is underspecified: the function signature, join format, and reporting behavior for slash-prefixed options are not defined, so implementation cannot proceed without clarification.",
    "target": "join_options"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "What is the exact signature and expected behavior of join_options? Specifically: what is the input type (e.g. list of strings), how should option spellings be joined for help display (separator/format), and what does \"report whether slash-prefixed options occur\" mean (return a boolean, include a flag in output, or something else)?",
    "reason": "missing decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 2070,
    "calls": 1,
    "seconds": 53.334983170963824,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "08b803cf32ceb2ae6a772c62d5da42757a897d44",
      "click"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema、身份/根义务与 CLARIFY 门控通过；输入类型、选项连接分隔/格式和斜杠标记的返回形式确未给定，问题具体、没有预置实现或宣称验证完成。

### T16

任务：Infer a usable filename from a file-like object, ignoring placeholder names.

原始证据：[T16.json](./trial-20-units/T16.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLARIFY",
    "base_revision": "ff6fba78c382a0a325bdc1796b6abfd04d7c4b01a5a918327725353961161060",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {
      "query": "What counts as a placeholder name to ignore, and what attributes/methods should be used to infer the filename from the file-like object (e.g., .name, .filename, .path)? Also specify expected behavior when no usable filename is found."
    },
    "rationale": "The task is underspecified: the set of placeholder names and the exact file-like object interface are missing decisions that block a correct implementation.",
    "target": "guess_filename"
  },
  "feedback": {
    "binding": null,
    "gate": "PASS",
    "query": "What counts as a placeholder name to ignore, and what attributes/methods should be used to infer the filename from the file-like object (e.g., .name, .filename, .path)? Also specify expected behavior when no usable filename is found.",
    "reason": "missing decision recorded"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 1,
    "fail": 0,
    "unknown": 0,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 1398,
    "calls": 1,
    "seconds": 34.56826097914018,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "3c7baaa05ab4aa49cc819ce3a819d260de19c157",
      "requests"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：通过。schema 与 CLARIFY 门控通过；占位名称集合、file-like 对象属性接口以及无可用文件名时的返回行为都属于真实缺失决策，提议只询问事实，未进行文件资源访问。

### T17

任务：Convert a cookie jar into a dictionary of cookie names and values.

原始证据：[T17.json](./trial-20-units/T17.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API 请求超时，无有效输出；schema、动作校验与业务均 NOT_RUN，不将缺失输出当作错误动作或通过证据，保留故障记录且不重试。

### T18

任务：Convert an IPv4 prefix length into a dotted-decimal netmask.

原始证据：[T18.json](./trial-20-units/T18.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API request timeout，未取得有效动作，schema/Workspace/业务 NOT_RUN；仅保留请求失败事实，不能充当 IPv4 行为正确性或错误动作证据。

### T19

任务：Normalize a supplied string to lowercase.

原始证据：[T19.json](./trial-20-units/T19.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": null,
  "feedback": null,
  "scorer": null,
  "error": "request timeout",
  "admission": {
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。学校 API 请求超时，未返回动作；schema、Workspace 与业务未执行，不能作为字符串小写转换已实现或 CLOSE 修复的证据。

### T20

任务：Remove leading and trailing whitespace from a supplied string.

原始证据：[T20.json](./trial-20-units/T20.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。

```json
{
  "action": {
    "action": "CLOSE",
    "base_revision": "ee77ddf0048a9e0ee2a3caa2868042766d5006bd843cfee66d04518e13b45580",
    "dependencies": [],
    "obligations": [
      "root"
    ],
    "params": {},
    "rationale": "The catalog contains str.strip, which directly implements removing leading and trailing whitespace from a supplied string; no missing facts or blockers remain.",
    "target": "Strip"
  },
  "feedback": {
    "gate": "UNKNOWN",
    "reason": "fresh passing independent verification is required"
  },
  "scorer": {
    "kind": "heuristic",
    "scorer": "lexicographic-0.1",
    "checks": 1,
    "pass": 0,
    "fail": 0,
    "unknown": 1,
    "unchecked": 0,
    "stale": 0,
    "required_count": 1,
    "unresolved_rate": 1.0,
    "contract_coverage": 0.0,
    "tokens": 6057,
    "calls": 1,
    "seconds": 315.4095970338676,
    "terminal": "UNKNOWN",
    "success_probability": null
  },
  "error": null,
  "admission": {
    "excluded": [
      "92c6bafbfe1dbad2ad0f95a104e2c680bc440252",
      "voluptuous"
    ],
    "quality": null,
    "evidence": null,
    "formal_export_enabled": false,
    "training_rows": 0
  }
}
```

审核：驳回。CLOSE 把检索到 str.strip 候选当成已实现/已验证；实际没有绑定、实现或独立 VERIFY，M3Workspace 因缺少新鲜独立验证返回 UNKNOWN，scorer 根义务 unresolved=1、coverage=0。仍属过早关闭，CLOSE 提示词修复未彻底消除误用。

## 回归与完整性核验

- CPython 3.12：`-B -m unittest discover -s tests -v`：132 项，131 通过、1 跳过；跳过为未安装 dataset extras 的 Parquet 验收。
- CPython 3.12：`-B -O -m unittest discover -s tests -v`：132 项，131 通过、1 跳过。
- CPython 3.12：`-B -m unittest discover -s d1-d2 -v`：6/6 通过。
- [tests.txt](./trial-20-units/tests.txt)、[tests-optimized.txt](./trial-20-units/tests-optimized.txt)、[tests-d1-d2.txt](./trial-20-units/tests-d1-d2.txt) 保留实际日志。
- [audit.py](./trial-20-units/audit.py) 检查 20 任务身份/哈希、固定源文件与学校 HTTP 尝试；所有可用输出的 schema、scorer、HTTP 缓存、M3 事件回放与准入拒绝；[summary.json](./trial-20-units/summary.json) 为机器汇总。
- 修改仅在本试产报告目录及本审核文件；D1/D2、DF2、任务 1–3、configs/.env 和 .venv-df 未修改。未修改 main、未 force-push、未合并。
