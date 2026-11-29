# Workspace v0.1.2 失败归因：教师错误 vs 实验配置缺失

日期：2026-11-29。基线：`3e58ae9`。本轮冻结 Runtime、Validator 与 Scorer；本文件只做事后归因和 Prompt/实验输入修正，不重跑实验、不调用 API、不放宽验收门槛。

## 1. 证据与边界

已读证据：

- 主 trial：`reports/data_factory/trial-workspace-qwen-20-qwen/`（20 个 `T*.json` 汇总）。
- 检索对照 trial：`reports/data_factory/trial-workspace-qwen-retrieval-qwen/`。
- 实验配置：`reports/data_factory/trial-workspace-qwen/run.py`（`CONTRACTS`、`CASES`、`case_source`、预算与运行入口）。
- 先前问题记录：`docs/codex-prompts-fix-bir-require-20261129.md`。
- 协议入口：`data_factory/workspace_v012.py`、`data_factory/adapters/execution_v012.py`、`schemas/workspace_action_v012.schema.json`。

证据限制：

1. `T*.json` 只有动作计数、gate 计数、绑定计数等汇总，不保存原始教师 proposal。因此“某次 proposal 具体写了什么”只能依据先前问题记录的观察，不能从本目录重新还原。
2. `action_counts` 为空不等于教师没有输出；它只表示没有 schema-valid、被 Runtime 记录为动作的 proposal。具体是 schema 拒绝、空动作还是解析失败，需要原始响应才能进一步区分。
3. 本文件不把“未获得终局 PASS”直接归因于教师。先检查该单元在当前实验配置下是否构造上可达 PASS，再判断教师行为。

## 2. 配置审计

### 2.1 可信契约与 BIR 字段

主 trial 的 20 个 `trusted_contracts` 都提供了根节点的 `inputs`、`output`、`exact_domain` 与 `satisfied_requires`，但：

- 没有任何 trial contract 提供 `bir_context`；
- 没有任何 trial contract 提供 `bir_bcs_sha256`；
- 没有任何 trial contract 提供 `bir_function_sha256`；
- 没有任何 trial contract 提供 `subtasks`（子任务接口）；
- 没有任何 trial job 提供 BIR `bundle`、`bundle_ref` 或 staged BIR。

对全目录检索 `bir_bcs_sha256` 的结果为 0 个文件。BIR execution gate 在 `data_factory/adapters/execution_v012.py:151` 比较 `contract.get('bir_bcs_sha256')` 与实测 `bcs` digest，并在 `:163` 比较 `bir_function_sha256`。因此，即便教师提交一个结构正确、BCS 合法的 BIR bundle，当前 trial 契约仍会得到 `UNKNOWN: candidate BCS differs from operator-owned interface/context` 或 `UNKNOWN: BIR interface lacks operator approval`。这是实验配置缺失，不是 Runtime 拒绝合法动作。

### 2.2 Primitive 准入与 oracle 覆盖

| 单元 | `allowed_primitives` | oracle cases | 当前配置能否终局 PASS |
|---|---|---|---|
| T1 | `list.int_sum`, `int.clamp_nonnegative` | 有（`case_source=d1`） | 可以 |
| T2 | 空 | 无 | 不可以 |
| T3 | 空 | 无 | 不可以 |
| T4 | 空 | 无 | 不可以 |
| T5 | 空 | 无 | 不可以 |
| T6 | 空 | 无 | 不可以 |
| T7 | 空 | 无 | 不可以 |
| T8 | `float.subtract`, `float.multiply`, `float.divide`, `float.round`, `float.clamp_nonnegative` | 有 | 可以 |
| T9 | 空 | 无 | 不可以 |
| T10 | 空 | 无 | 不可以 |
| T11 | `str.in_list` | 有 | 可以 |
| T12 | 空 | 无 | 不可以 |
| T13 | 空 | 无 | 不可以 |
| T14 | `str.length` | 无 | 不可以 |
| T15 | 空 | 无 | 不可以 |
| T16 | 空 | 无 | 不可以 |
| T17 | 空 | 无 | 不可以 |
| T18 | 空 | 无 | 不可以 |
| T19 | `str.lower` | 有 | 可以 |
| T20 | `str.strip` | 有 | 可以 |

配置层面的直接结论：

- 15 个失败单元（T2–T7、T9、T10、T12–T18）没有 oracle cases；其中 T14 虽有一个 Primitive，但没有独立 cases，终局 PASS 仍不可达。
- 14 个失败单元 `allowed_primitives=[]`：T2、T3、T4、T5、T6、T7、T9、T10、T12、T13、T15、T16、T17、T18。
- T8 是唯一同时具备 Primitive 与 oracle cases 却未 PASS 的单元；因此 T8 更适合用来评价教师行为，而不是配置缺失。
- 除 T8 外，所有失败单元都至少缺一项关键配置。也就是说，当前实验最多只能测“教师是否诚实转向 REQUIRE/DECOMPOSE”，不能测“教师能否在完整 BIR 配置下完成实现”。

### 2.3 失败单元的四项必备条件审计

| 条件 | 当前状态 | 归因 |
|---|---|---|
| 可信基础契约（`inputs`、`output`、`exact_domain`、`satisfied_requires`） | 20 个根契约均有基础接口声明；只有 T1/T8/T11/T19/T20 具备完整可执行准入，T14 只有单一 Primitive 且无 oracle | 基础契约大多存在；实现准入与 oracle 覆盖不足属配置缺失 |
| BIR plan schema | schema 要求 `bundle` 与 `bundle_ref` 恰好二选一；T2/T3/T4/T5/T7/T10/T15 被先前记录为只写 `{"kind":"bir","function":"..."}` | 教师表达错误；其余失败单元没有合法 BIR 尝试 |
| 必要子任务接口（`subtasks` / `contract_ref`） | 所有 trial 契约都没有 `subtasks` | 配置缺失；带 `contract_ref` 的 DECOMPOSE 无法获得 operator-owned 子契约 |
| `bir_bcs_sha256` / `bir_function_sha256` / `bir_context` | 所有 trial contract 均缺失；job 中也没有 bundle/ref | 配置缺失；即使教师提交结构正确的 BIR，BIR gate 也无法通过 |

因此，本轮的失败不能统一归因为“教师不会实现”：7 个单元首先是 BIR plan 表达错误，8 个单元是无 binding 重复 IMPLEMENT，而 15 个失败单元同时受到 oracle/BIR/子接口配置缺失的限制。Prompt 只修正前两类表达问题，配置缺口留给后续获准实验。

## 3. 主 trial 逐单元归因

“教师错误”指教师行为与协议目标不一致；“配置缺失”指当前 job 没有给足合法实现所需的 operator-owned 证据。两者可以同时成立。

| 单元 | 结果摘要 | 教师错误 | 配置缺失 | 归因 |
|---|---|---|---|---|
| T1 | PASS；10 calls；BIND 4 / IMPLEMENT 2 / VERIFY 2 / CLOSE 2 | 无失败 | 无 | 配置完整，链路可达；作为对照 |
| T2 | BLOCKED；4 calls；`action_counts={}` | 先前记录为 BIR plan 缺 `bundle`/`bundle_ref`，schema 拒绝 | 空 Primitive；无 oracle；无 BIR bundle/context/hash | 混合：教师 proposal 错误 + 配置无法支持 BIR |
| T3 | BLOCKED；4 calls；`action_counts={}` | 同上 | 同上 | 混合 |
| T4 | BLOCKED；4 calls；`action_counts={}` | 同上 | 同上 | 混合 |
| T5 | BLOCKED；4 calls；`action_counts={}` | 同上 | 同上 | 混合 |
| T6 | BLOCKED；4 calls；IMPLEMENT 3 / REQUIRE 1 | 无 binding 时重复 IMPLEMENT，随后才 REQUIRE | 空 Primitive；无 oracle；无 BIR | 混合 |
| T7 | BLOCKED；4 calls；`action_counts={}` | 先前记录为 BIR plan 缺 `bundle`/`bundle_ref`，schema 拒绝 | 空 Primitive；无 oracle；无 BIR | 混合 |
| T8 | BLOCKED；8 calls；BIND 4 / IMPLEMENT 4；gate PASS 4 / UNKNOWN 4；无 VERIFY/CLOSE | 重复 BIND/IMPLEMENT，已有 2 个唯一绑定与 PASS gate 后仍未推进到独立 VERIFY | Primitive 与 cases 均已提供；仅缺子任务接口（本任务未必需要） | 主要是教师错误 |
| T9 | BLOCKED；4 calls；IMPLEMENT 4 | 无 binding 连续 IMPLEMENT，未转 DECOMPOSE/REQUIRE | 空 Primitive；无 oracle；无 BIR | 混合；BIR 配置缺失使合法 BIR 不可达 |
| T10 | BLOCKED；4 calls；`action_counts={}` | 先前记录为 BIR plan 缺 `bundle`/`bundle_ref`，schema 拒绝 | 空 Primitive；无 oracle；无 BIR | 混合 |
| T11 | PASS；8 calls；BIND 2 / IMPLEMENT 2 / VERIFY 2 / CLOSE 2 | 无失败 | 无 | 配置完整；对照 |
| T12 | BLOCKED；6 calls；IMPLEMENT 4 | 无 binding 重复 IMPLEMENT | 空 Primitive；无 oracle；无 BIR | 混合 |
| T13 | BLOCKED；4 calls；IMPLEMENT 4 | 无 binding 重复 IMPLEMENT | 空 Primitive；无 oracle；无 BIR | 混合 |
| T14 | BLOCKED；6 calls；IMPLEMENT 3 / REQUIRE 2 | 未 BIND 已提供的 `str.length`；重复 IMPLEMENT 后才 REQUIRE | 无 oracle cases；无 BIR | 混合：教师没有使用可用 Primitive，配置也无法验证终局 |
| T15 | BLOCKED；4 calls；`action_counts={}` | 先前记录为 BIR plan 缺 `bundle`/`bundle_ref`，schema 拒绝 | 空 Primitive；无 oracle；无 BIR | 混合 |
| T16 | BLOCKED；6 calls；IMPLEMENT 4 | 无 binding 重复 IMPLEMENT | 空 Primitive；无 oracle；无 BIR | 混合 |
| T17 | BLOCKED；4 calls；IMPLEMENT 4 | 无 binding 重复 IMPLEMENT | 空 Primitive；无 oracle；无 BIR | 混合 |
| T18 | BLOCKED；4 calls；IMPLEMENT 4 | 无 binding 重复 IMPLEMENT | 空 Primitive；无 oracle；无 BIR | 混合 |
| T19 | PASS；8 calls；BIND 2 / IMPLEMENT 2 / VERIFY 2 / CLOSE 2 | 无失败 | 无 | 配置完整；对照 |
| T20 | PASS；8 calls；BIND 2 / IMPLEMENT 2 / VERIFY 2 / CLOSE 2 | 无失败 | 无 | 配置完整；对照 |

### 3.1 教师错误的可观察类型

1. **无 binding 仍重复 IMPLEMENT**：T6、T9、T12、T13、T14、T16、T17、T18。执行反馈是 `UNKNOWN binding missing`，教师没有在该反馈后转向 DECOMPOSE、REQUIRE、BACKTRACK 或合法 BIR。
2. **BIR plan 结构无效**：T2、T3、T4、T5、T7、T10、T15（依据先前问题记录；原始 proposal 未归档）。只写 `{"kind":"bir","function":"..."}`，缺少 `bundle` 或 `bundle_ref`。
3. **有可用 Primitive 却不 BIND 或推进**：T14（`str.length` 未绑定）、T8（已绑定 2 个唯一 Primitive 并得到 PASS gate，但未进入 VERIFY）。
4. **重复动作**：T8 的 4 次 BIND 只产生 2 个唯一绑定；T1/T11/T19/T20 成功后没有重复，说明教师并非在所有配置下都会循环。

### 3.2 配置缺失的可观察类型

1. **空 Primitive 准入**：14 个单元无法 BIND 任何东西；此时 IMPLEMENT 即使逻辑正确也没有绑定可用。
2. **无 oracle cases**：15 个单元即使实现成功，也无法完成独立 VERIFY/CLOSE；T14 的 `str.length` 只能支持 BIND，不能替代独立证据。
3. **无子任务接口**：所有 trial 契约都没有 `subtasks`，因此带 `contract_ref` 的 DECOMPOSE 无法获得 operator-owned 子契约；虽然不带 `contract_ref` 的分解可通过 gate，但后续子节点缺少可信接口。
4. **无 BIR artifact/hash**：任何 BIR IMPLEMENT 都缺少 `bir_bcs_sha256`、`bir_function_sha256`、`bir_context` 与 bundle/ref；合法 BIR 在当前配置下不可达。

为验证“合法 BIR 配置下教师能否正确使用 BIR”，本轮另行准备了独立的非评测对照实验；夹具与测量协议见 `reports/data_factory/BIR_REPLAY_EXPERIMENT_v0.1.2.md`，只准备、不执行。

## 4. 检索对照 trial

`reports/data_factory/trial-workspace-qwen-retrieval-qwen/` 同样只有 4 个 PASS。其余单元更多转向 REQUIRE/DEFER，而不是 IMPLEMENT；例如 T2 为 REQUIRE 4 / DEFER 2，T3 为 REQUIRE 2 / DEFER 4，T9 为 REQUIRE 6，T14 为 REQUIRE 4，T17/T18 为 BUDGET。这个对照说明：

- 检索上下文会改变教师是否尝试 IMPLEMENT，但没有改变“空 Primitive + 无 oracle + 无 BIR”这一配置上界；
- 不能把 4/20 的差异直接归因于教师能力，因为两个 trial 的终局 PASS 都受同一批配置缺口限制；
- 也不能把 REQUIRE/DEFER 的增加当作任务进展；它们是诚实但未完成的转向。

## 5. 协议/上下文投影缺口

本轮没有发现 Runtime 明确拒绝一个在自身协议下合法的动作。发现的是两处“教师可见协议”与 Runtime 实际约束不一致的地方：

1. **可见接口不含准入证据**：`data_factory/workspace_v012.py:318-331` 的 `visible()` 只向教师暴露 `inputs`、`output`、`bir_context`，不暴露 `allowed_primitives`、`bir_bcs_sha256`、`bir_function_sha256` 或完整 bundle/ref。旧提示词要求教师“先检查 allowed_primitives”，但该字段不在可见上下文中。这是 Prompt/context projection gap，不是 Runtime 放行或阻止某个具体合法动作。
2. **无绑定状态仍推荐 IMPLEMENT**：`data_factory/workspace_v012.py:199-217` 的 `next_actions()` 在没有 binding 时返回 `REQUIRE, BIND, IMPLEMENT, DECOMPOSE, DEFER`。教师照做会得到 `UNKNOWN binding missing`。这是 Runtime 的提示信息问题，已由 Prompt 的行为规则覆盖，本轮不改 Runtime。

如果未来发现“合法 DECOMPOSE / 合法 BIR 被 Runtime 拒绝”的具体复现，应单独记录输入、contract、bundle/hash 与返回 gate；本轮没有这样的反例，因此不提出 Runtime 修改。

## 6. 不改变验收门槛

- 不因为 T2–T18 的失败而把 `CLOSE` 放宽到“有 catalog 匹配”或“有动作”；
- 不因为保留集尚未运行而降低独立证据、obligation 覆盖或 UNKNOWN 清除要求；
- 不对 T* 或 H* 的任务 ID 写特殊分支；
- 不把本轮 Prompt 改动当作实验效果证明；它只修正表达冲突，效果需后续获准重测。
