# 逆向翻译试点报告（2026-11-30，脚本跑通，无 Codex/GPT）

## 结论（先说）

- **Live 路径：NO-GO（跑不起来）**。`reverse --live` 走 `simple_reverse → bulk`，bulk 用的 FREE_LLM_* 在 `configs/.env` 里根本不存在；CLI 0.4 秒就以 `ClientError("credential missing")` 退出，零网络调用、零 token、零预算消耗。要跑 live，要么用户提供 FreeLLM 凭证，要么把 `simple_reverse` 改路由到学校 API（设计改动，需用户拍板）。本次试点没有改任何配置。
- **AST 路径：工具能跑、格式合法，但内容太薄——批量按现有方案做是 NO-GO**。3 个函数都产出了结构完整的 IR bundle（bcs+bir+profile+source_map，校验无 FAIL），但 BIR 主体基本是 `unsupported` 标记：flatten 唯一真正的操作（`chain.from_iterable` 调用）无法落入 BIR；chunked、first 因参数默认值连切片都不支持，整个函数体被一个 `unsupported-signature` 标记替代。全部类型 unknown，coverage 0.0，semantic NOT_RUN。批量翻 40 多个函数，产出的将是一批骨架，不是可用的任务内容。详见第 4 节的三个出路。

## 1. CLI 调用方式（实测为准）

入口是 `data_factory/reverse_translate.py` 的 `main()`（`run("reverse")`），不是 `cli.py` 直接跑。实测调用：

```bash
# AST 路径（非 live，确定性，无模型调用）
./run-df.sh -m data_factory.reverse_translate \
  --input <函数源码.py> --root <Store> --context slice --resume pilot-<name>

# Live 路径（调模型出 reverse_patch 提案）
./run-df.sh -m data_factory.reverse_translate \
  --input <JSON> --root <Store> --live --resume pilot-live-probe
```

### Live 与 AST 是两种不同的操作，不是同一功能的两种模式

| | AST 路径（非 live） | Live 路径（`--live`） |
|---|---|---|
| 输入 | 原始 Python 源码（文本） | JSON（`visible = parse(text)`） |
| 做的事 | `reverse_translate.reverse()`：`behavior_proto.translate_source` 做 AST 翻译 + 依赖切片 + ValidatorAdapter 校验 | `Client.request("simple_reverse", "reverse_patch", visible)`：请模型对一个已有 base_revision 出 `reverse_patch` 提案 |
| 输出 | `{"mode": "static", "bundle_ref": ..., "validation": ..., "inventory": ..., "coverage": ..., "slicing": ..., "target_ids": [...], "semantic": "NOT_RUN"}` | `{"mode": "live-proposal-only", "proposal": ..., "note": "requires local validation/review before merge"}` |
| 模型调用 | 无（本地确定性） | 有（但本次被配置拦住，实际 0 次） |
| 产物落点 | Store：bundle artifact + `reverse` channel + `raw` channel 记录 | Store：proposal artifact + `raw` channel 记录 |

关键：live 的 `reverse_patch` 是**对已有 bundle 打补丁**（schema 要求 `base_revision`、`target_ids`、`bir_patch`、`bcs_patch`、`source_mapping`），不是从源码从头翻译。它的提示词（`prompts/reverse_translate.md`，经 `reverse_patch → reverse_translate` 别名）明确写着 “Reuse mechanical AST extraction”——live 是建立在 AST 产物之上的第二步，不是替代品。没有 AST 先跑出 bundle，live 连 `base_revision` 都没有。

### 计划里写的输出位置，代码里不存在

计划（`PLAN_50_TASKS_20261129.md`）说输出到 `data/staging/reverse/` 与 `data/review/primitives.jsonl`。实测：全仓库 grep 这两个路径**零处引用**。实际产物只在 Store 里（见上表）。计划要么改口径，要么另建导出步骤。另：AST 路径**不产生 Primitive 建议**（`reverse()` 返回值里没有 suggestions 字段），所以 “Primitive 建议进 `data/review/primitives.jsonl`” 这一步目前没有任何代码在做。

## 2. Live 探针（只跑一次，失败是确定性的）

- CLI live 尝试：exit code 2，0.4 秒，stdout 为通用 ERROR JSON（`{"category":"ClientError","message":"Input/configuration or proposal rejected; inspect controlled artifacts","status":"ERROR"}`，CLI 故意不透露原因）。
- 直接探针（复现 CLI 的 live 行为，`network_enabled=True`）：`ClientError("credential missing")`。注意：脚本里第一次直接探针漏了 `network_enabled=True`，报的是 `network disabled`，那是探针本身的失误，已在 `results.json` 里标注并以纠正后的探针为准。
- 环境核查（source `configs/.env` 之后）：`FREE_LLM_BASE_URL/API_KEY/MODEL` 全部 false；`UNIVERSITY_*` 全部 true。
- 路由（`configs/data_factory.json`）：`simple_reverse → bulk`；bulk 用 `FREE_LLM_*`；`reasoning`（学校 API）只接 `high_level_decomposition`。
- 结论：live 被配置拦在 credential 检查之前，无网络调用、无 ledger 写入、无预算消耗。这不是代码 bug，是已知的配置缺口（实验 G 的阻塞项之一）。

## 3. 逐函数结果（AST 路径，`--context slice`）

试点 Store：`reports/data_factory/reverse-pilot/store/`（独立 Store，未碰真实 `data/`）。输入为 ast 提取的单个函数定义（签名 + docstring + 体，不含 import，不含整个文件）。

### flatten（more-itertools `recipes.py:301`）

- 输入：`def flatten(list_of_lists)`，304 字符。无默认值、无装饰器。
- 输出位置：bundle ref `4e76b0f5…`（见 `results.json` 全文）；Store `reverse` channel 有记录。
- 切片：`sliced`，1 个 component，1 个 target；`target_ids = ["fn:flatten"]`；`context_note`：“dependency-safe slices selected: 1 component(s), 1 target(s)”；`unsupported: []`；依赖符号 `['chain']`。
- Bundle 回读：top-level keys `[bcs, bir, profile, source_map, version]`；`bcs.functions = [fn:flatten]`；`bir = [fn:flatten]`。结构完整。
- **但 BIR 内容是空的**（2 条语句）：
  - `{"id": "fn:flatten/op:2:4", "op": "unsupported", "reason": "Expr"}`（docstring）
  - `{"id": "fn:flatten/op:10:4", "op": "return", "value": {"unsupported": "callable: dynamic __call__ or unresolved function"}}`
- BCS：`kind: sync`，参数 `list_of_lists`，**返回与全部符号类型均为 `{unknown: true}`**。
- 校验 gates：`enter_behavior: UNKNOWN`、`final_acceptance: UNKNOWN`、`workspace_commit: PASS`；domain `UNKNOWN`。
- coverage：total 7，全 U0，`explicit: 0.0`、`mapped: 0.0`。
- `semantic: NOT_RUN`。
- PASS 判定：无。`pass_verdict_hits = []`；stdout 里的 "PASS" 只是机械校验 gate `workspace_commit: PASS`，不是翻译结论。

### chunked（more-itertools `more.py:215`）

- 输入：`def chunked(iterable, n, strict=False)`，1135 字符。**有默认值 `strict=False`**。
- 输出位置：bundle ref `0810c883…`；Store `reverse` channel 有记录。
- 切片：`fallback-full`，`target_ids = []`；`context_note`：“dependency-safe slice unavailable: no top-level function has a supported dependency-safe slice; full task bundle used”。
- `unsupported`（诚实标注，未编造）：
  - `chunked`（top-level-function）：“decorators, parameter modes/defaults or type params are not supported”
  - `chunked.ret`（nested-function）：“current translator only lowers top-level functions”
  - dependency-component `chunked`：“component contains unsupported functions: chunked”
- Bundle 回读：结构完整，`bcs.functions = [fn:chunked]`，`bir = [fn:chunked]`。注意：即使切片失败，`translate_source` 仍产出全量 bundle 并跑了校验——fallback 不是报错。
- **但 BIR 只有 1 条语句**：`{"id": "fn:chunked/unsupported-signature", "op": "unsupported", "reason": "decorators, parameter modes/defaults or type params"}`——整个函数体被一个标记替代。
- BCS：参数 `iterable/n/strict` 列出，类型全 unknown。
- 校验 gates：与 flatten 相同（workspace_commit PASS，其余 UNKNOWN）；coverage total 56，全 U0，0.0/0.0；`semantic: NOT_RUN`；无 PASS 判定。

### first（more-itertools `more.py:253`）

- 输入：`def first(iterable, default=_marker)`，756 字符。**有默认值 `default=_marker`**。
- 与 chunked 同型：`fallback-full`，`target_ids = []`，unsupported 原因同为 “decorators, parameter modes/defaults or type params are not supported”。
- Bundle ref `855e035b…`，结构完整，`bcs.functions = [fn:first]`，BIR 只有 1 条 `unsupported-signature` 语句。
- 校验 gates、coverage（total 16，全 U0，0.0/0.0）、`semantic: NOT_RUN`、无 PASS 判定，均与 chunked 相同。

### 诊断加测：flatten 加上 import 再跑一次

为区分“提取方式的人工产物”与“翻译器本身的局限”，另跑了一次 `from itertools import chain` + flatten 函数体：

- 依赖解析变了：`chain` 从 unknown-global 变成真正的 import 绑定（`module: itertools`，含 definition_range 与 reference_ranges）。
- **BIR 没变**：return 值仍是 `{"unsupported": "callable: dynamic __call__ or unresolved function"}`。
- 结论：调用无法落入 BIR 是**翻译器本身的局限**（C 实现的 stdlib 函数调用无法建模），不是提取时缺 import 造成的。

## 4. Go / No-Go（建议，最终由 Muse 定）

**Live 路径：NO-GO。** 配置未通（FREE_LLM 缺失），且 live 是“给已有 bundle 打补丁”，不是从头翻译。解开需要用户决策（提供 FreeLLM 凭证，或把 `simple_reverse` 改路由到学校 API）。本次未改配置。

**AST 路径批量：NO-GO（按现有方案）。** 理由：

1. **2/3 的试点函数连切片都不支持。** 参数默认值是真实代码里的常态（chunked、first 都有），翻译器直接拒绝带默认值的函数。批量若要求 sliced 产物，收率会很低。
2. **即使能切片，BIR 也是空的。** flatten 是试点里条件最好的一个，它的 BIR 也只有两条 unsupported 语句，没有任何可执行的计算表示。批量产出的将是 40 多个结构合法、内容为空的 bundle。
3. **类型全 unknown，coverage 0.0，semantic NOT_RUN。** BCS 只有名字和参数名；校验 3 个 gate 里 2 个 UNKNOWN。所谓“可信接口”目前只有骨架。
4. **Primitive 建议不在这个步骤里。** AST 路径不产出建议；计划里那条输出线目前没有代码实现。

这不是“工具跑不通”——工具跑得很快（3 个函数几秒内完成，零模型调用、零费用），格式也合法。问题是**产出内容的厚度不够做任务**：纯 BIR 类任务尤其受影响（任务本体就是 BIR，而 BIR 是 unsupported 标记）；组合/query/recovery 类受影响较小（它们对 IR 的依赖主要是溯源和接口骨架）。

三个出路（选其一，需 Muse/用户定）：

- **A. 收窄批量范围**：只翻翻译器能完整落入的函数（无默认值、只用可建模的调用与结构）。收率低，但产出是真可用的。先测一下两个库里有多少函数符合，再定批量规模。
- **B. 先补翻译器**：支持默认值、给常见 stdlib 调用（如 itertools）建模、补基础类型推断。这是大活，但不做的话批量只是在复制骨架。
- **C. 改批量产物的定位**：IR 只做接口骨架 + 溯源，Oracle 改从 doctest/手写测试来（3 个试点函数都有 doctest，如 `list(flatten([[0, 1], [2, 3]])) == [0, 1, 2, 3]`）。这需要另建 “doctest → Oracle” 一步，计划里目前没有。

另有两处计划与代码不符，无论走哪条出路都应先修计划：

- 输出位置 `data/staging/reverse/` 与 `data/review/primitives.jsonl` 在代码里不存在；实际产物在 Store（artifact + `reverse`/`raw` channel）。计划应改口径，或另建导出步骤。
- 计划写 `reverse（live）`，但 live 路由未通且 live 不是从头翻译；AST 才是实际的翻译器。计划应写明 AST 为主、live（打补丁）为辅，并把 live 的解通条件写进阻塞项。

## 5. 证据位置（均未提交）

- 试点脚本：`reports/data_factory/reverse-pilot/run.py`
- 输入：`reports/data_factory/reverse-pilot/inputs/{flatten,chunked,first}.py`、`live-visible.json`、`flatten-with-imports.py`（诊断加测）
- 结构化结果：`reports/data_factory/reverse-pilot/results.json`（每函数的完整 CLI 输出、bundle ref、gates、unsupported、PASS 扫描）
- 试点 Store：`reports/data_factory/reverse-pilot/store/`（bundle artifact + `reverse`/`raw` channel；3 条 AST 记录 + 0 条 live 记录）
- 本报告：`reports/data_factory/REVERSE_PILOT_20261130.md`
- Bundle ref（可直接 `Store.read` 验证）：flatten `4e76b0f5726a5662c1496db773285908eff238a16b4c3ca3df178a1a5ff9522b`；chunked `0810c8836418a7a3f9bc3615787515c480114b2c3975e2f98b7c1654e3ea12ae`；first `855e035b349aa876cae6f87dfaa96599f6721f1edf156927136ed35d15dad5b4`
- 未动：真实 `data/` Store、H1–H20、20 个冻结任务、`representative_tasks_v013.py` 的 10 个待审 recipe、任何已跟踪代码文件。零模型调用（live 尝试在 credential 检查处失败，未发请求）；总花费 0。
