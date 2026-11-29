# Codex 提示词：修复 workspace_action_v012 提示词——BIR bundle 与“做不了就 REQUIRE”

## 背景

新 Workspace Runtime 全量 20 单元 qwen 测试已跑完（4/20 PASS，0 premature CLOSE）。16 个 BLOCKED 里有两类教师能力问题，根因都是提示词没讲清：

## 根因 1：BIR plan 缺 bundle（7 单元：T2/T3/T4/T5/T7/T10/T15）

教师正确判断“没有兼容的 Primitive”，转去写 BIR IMPLEMENT，但 plan 写成 `{"kind": "bir", "function": "..."}`，**缺了 `bundle` 和 `bundle_ref`**。schema 要求 BIR plan 必须二选一（`oneOf: [{required: [bundle_ref]}, {required: [bundle]}]`），所以提案被 schema 拒掉，action=null。教师不知道 BIR bundle 该怎么写、也不知道没有 bundle 就不能用 BIR IMPLEMENT。

## 根因 2：做不了还反复 IMPLEMENT（6 单元：T9/T12/T13/T16/T17/T18）

这些单元的 `allowed_primitives` 是空的（没有可用 Primitive），教师仍连试 4 次 IMPLEMENT，全是 UNKNOWN“binding missing”，不转 REQUIRE。教师不知道“没有可绑的 Primitive 时 IMPLEMENT 注定失败，应该 REQUIRE”。

## 任务

只改提示词文件 `prompts/workspace_action_v012.md`（如确有必要，可同步改 schema 里对应字段的 description，但不要改 schema 结构与校验规则）。不要改 Runtime 代码，不要改实验数据与 Store。

补两段指引，要求：

**A. BIR IMPLEMENT 必须带 bundle**
- BIR plan 必须包含 `bundle`（BIR/BCS artifact 本身）或 `bundle_ref`（已存 artifact 的 SHA256），二选一，缺一不可。只写 `{"kind": "bir", "function": "..."}` 是无效提案，会被 schema 拒掉。
- 如果你手头没有 bundle（也没有 bundle_ref），**不要用 BIR IMPLEMENT**。改用 REQUIRE，说明缺什么（例如“需要某某功能的 BIR bundle”或“没有兼容 Primitive 且无 BIR artifact”）。

**B. 没有可绑的 Primitive 时用 REQUIRE，不要重复 IMPLEMENT**
- 先看 `allowed_primitives`。如果为空，或 BIND 对所有候选都失败（“no operator evidence”/“incompatible”），说明当前节点无法实现。此时用 REQUIRE，陈述缺什么、需要什么信息或工具。
- 不要重复 IMPLEMENT。没有绑定的 Primitive，IMPLEMENT 一定返回 UNKNOWN“binding missing”，重复尝试只是烧调用。一次 IMPLEMENT 失败后若原因仍是 binding missing，立即转 REQUIRE，不要再试 IMPLEMENT。

**措辞**：简短、直接，放在 BIND/IMPLEMENT/REQUIRE 的说明处，不要另起长篇。保持提示词其余部分不变（包括已有的 binding_node 与多 Primitive 组合说明）。

## 分支与提交

- 在新分支上改（不要直接动 main），分支名自拟（如 `codex/fix-prompt-bir-require`）。
- 改完后读一遍改动处，确认措辞准确、示例 JSON 合法（字段名与 schema 一致）。
- 不要跑 live 教师测试（那是 Muse 的验收工作）；可以跑一次提示词文件本身的完整性检查（如果有现成的 schema 校验命令），但不要为此新建测试。

## 验收

- `prompts/workspace_action_v012.md` 里出现 BIR bundle 指引（“必须带 bundle 或 bundle_ref，没有就 REQUIRE”）与“做不了就 REQUIRE”指引（“allowed_primitives 为空或 BIND 全失败时 REQUIRE，不重复 IMPLEMENT”）。
- 其余内容未被改动（用 git diff 自查，尤其不要动 binding_node 与组合那两段）。
- 改完后把分支名与 diff 摘要告诉用户，等 Muse 验收（重测相关单元）后再合。
