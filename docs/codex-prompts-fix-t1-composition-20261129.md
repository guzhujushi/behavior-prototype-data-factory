# Codex 提示词：修复 T1 组合问题——提示词里加“多 Primitive 组合”指引

## 背景

binding_node 修复已验证（T19、T20 均通过，T19 还更快了）。但 T1 仍 BLOCKED，根因换了一个：不是 binding_node，是**多 Primitive 组合**问题。

## 根因（已核实，读 Store 原始记录确认）

任务 T1（order_total）：给一列整数，求和；若总和为负，返回 0。正确解法需要两个 Primitive：`list.int_sum`（求和）+ `int.clamp_nonnegative`（负数钳到 0）。

r2 实测（14 次调用，记录在 `/tmp/df-ws-qwen-r2-store/T1`）：

- 教师绑了 `list.int_sum` 两次（重复绑定），**一次都没绑 `int.clamp_nonnegative`**。
- IMPLEMENT 只做了求和一步的 primitives plan（PASS），没有钳制步骤。
- VERIFY 在负数用例上失败（`[-5, 3]` 应返回 0，实际返回 -2），gate FAIL。
- 失败后教师只会重复 BIR 内联代码（UNKNOWN）和重复同一个求和 plan，从没想过“是不是少绑了一个 Primitive”。

所以问题是：教师不知道一个任务可能需要**多个 Primitive 组合**，也不知道 VERIFY 失败后应该回头补绑缺失的 Primitive。

## 任务

只改提示词文件 `prompts/workspace_action_v012.md`（如确有必要，可同步改 `schemas/workspace_action_v012.schema.json` 里对应字段的 description，但不要改 schema 结构与校验规则）。不要改 Runtime 代码，不要改实验数据与 Store。

在 BIND / IMPLEMENT 的说明里补一段“多 Primitive 组合”指引，要求：

1. **一个任务可能需要多个 Primitive**：任务描述里若有多个行为（如“求和”+“负数返回 0”），每个行为对应一个 Primitive，都要绑。不要只绑第一个就停。
2. **不要重复绑同一个 Primitive**：已绑过的不要再绑一次，重复绑定是浪费。
3. **VERIFY 失败后先想“是不是少了一步”**：不要只重复同一个 plan 或改写内联代码。先重读任务描述，看有没有哪个要求还没实现；若有，绑对应的 Primitive，把 plan 扩展成多步 DAG（后一步以前一步的输出为输入）。
4. 给一个正确示例：order_total 的 plan 应是两步 DAG：
   ```json
   {"kind": "primitives", "output": {"step": "clamp_total"}, "steps": [
     {"id": "sum_amounts", "primitive": "list.int_sum", "args": [{"input": 0}]},
     {"id": "clamp_total", "primitive": "int.clamp_nonnegative", "args": [{"step": "sum_amounts"}]}
   ]}
   ```
   （第二步用 `{"step": "sum_amounts"}` 引用第一步的输出；`{"input": 0}` 只用于引用任务输入。）
   再给一个错误示例对照：只做 `list.int_sum` 一步的 plan 是不够的，负数用例会失败。
5. 措辞简短、直接，放在 BIND/IMPLEMENT 的说明处，不要另起长篇。保持提示词其余部分不变（包括已有的 binding_node 说明）。

## 分支与提交

- 在新分支上改（不要直接动 main），分支名自拟（如 `codex/fix-t1-composition-prompt`）。
- 改完后读一遍改动处，确认措辞准确、示例 JSON 合法（字段名与 schema 一致；`{"step": ...}` 与 `{"input": ...}` 的用法不要写反）。
- 不要跑 live 教师测试（那是 Muse 的验收工作）；可以跑一次提示词文件本身的完整性检查（如果有现成的 schema 校验命令），但不要为此新建测试。

## 验收

- `prompts/workspace_action_v012.md` 里出现“多 Primitive 组合”指引，包含“多行为多绑定、不重复绑定、VERIFY 失败先想少没少一步、两步 DAG 示例、错误示例”五点。
- 其余内容未被改动（用 git diff 自查，尤其不要动 binding_node 那段）。
- 改完后把分支名与 diff 摘要告诉用户，等 Muse 验收（重测 T1）后再合。
