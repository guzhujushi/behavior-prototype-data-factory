# Codex 提示词：修复 workspace_action_v012 提示词里的 binding_node 说明

## 背景

新 Workspace Runtime（v0.1.2）在 2026-11-29 上午首次用学校 qwen 做 live 测试（3 单元：T1、T19、T20）。T19 通过（首个业务验证通过），T1 和 T20 均以 BLOCKED 结束。读 Store 原始记录后确认，T1 与 T20 的失败根因相同，与任务本身无关，是提示词缺失导致的。

## 根因（已核实，有证据）

IMPLEMENT 动作的 plan 里每个 step 有一个 `binding_node` 字段。Runtime 的语义（`data_factory/workspace_v012.py` 第 474–477 行）：

```python
owner = step.get('binding_node', node['id'])
if owner != node['id'] and (owner not in self.descendants(node['id'])
                           or self.state['nodes'][owner]['status'] != 'CLOSED'):
    return dict(gate='FAIL', reason='cross-node binding must belong to a closed descendant')
```

即：`binding_node` 是“持有该绑定的节点”，合法值只有两种——当前节点的 ID（target 名），或一个已关闭的子节点 ID；不填时默认当前节点。**绝不能填 Primitive ID。**

但 `prompts/workspace_action_v012.md` 里**一次都没提 `binding_node`**（grep 验证为 0 次）。教师（LLM）只能猜，于是把 Primitive ID 填进去，导致 FAIL：

- T1：IMPLEMENT 的 step 里 `binding_node: "list.int_sum"` → FAIL（记录 [4][5]，重复两次）。
- T20（已用新 Store 重跑确认，非预算问题）：`binding_node: "str.strip"` → FAIL（记录 [2][3]，重复两次）。
- T19：第二回把 `binding_node` 填成节点名 `"Lower"` → PASS（记录 [3]）；后来两次 IMPLEMENT 直接省略 `binding_node` → 也 PASS（记录 [6][7]）。

所以 T19 通了是蒙对了格式，T1/T20 没通是提示词没写清楚。这不是 Runtime 的逻辑问题，也不是教师能力问题，是提示词缺失。

## 任务

只改提示词文件 `prompts/workspace_action_v012.md`（如确有必要，可同步改 `schemas/workspace_action_v012.schema.json` 里对应字段的 description，但不要改 schema 的结构与校验规则）。不要改 Runtime 代码（`workspace_v012.py`、`runner_v012.py` 等），不要改实验数据与 Store。

在 IMPLEMENT 动作的说明里补一段 `binding_node` 语义，要求：

1. 讲清 `binding_node` 是什么：持有该绑定的节点，不是 Primitive。
2. 合法值：当前节点的 target/ID，或一个已关闭的子节点 ID；不填默认当前节点（单节点任务推荐不填）。
3. 明确禁止：不要把 Primitive ID（如 `list.int_sum`、`str.strip`、`str.lower`）填进 `binding_node`；填了会 FAIL，报错是 “cross-node binding must belong to a closed descendant”。
4. 给一个正确示例：任务 target 为 `Strip`、已绑定 `str.strip` 时，IMPLEMENT 的 step 应写成：
   ```json
   {"id": "strip_input", "primitive": "str.strip", "args": [{"input": 0}]}
   ```
   （省略 `binding_node`），或
   ```json
   {"id": "strip_input", "primitive": "str.strip", "binding_node": "Strip", "args": [{"input": 0}]}
   ```
   再给一个错误示例对照（`binding_node: "str.strip"` 是错的）。
5. 措辞要简短、直接，放在 IMPLEMENT 的 plan 格式说明处，不要另起长篇。保持提示词其余部分不变。

## 分支与提交

- 在新分支上改（不要直接动 main），分支名自拟（如 `codex/fix-binding-node-prompt`）。
- 改完后读一遍改动处，确认措辞准确、示例 JSON 合法（字段名与 schema 一致）。
- 不要跑 live 教师测试（那是 Muse 的验收工作）；可以跑一次提示词文件本身的完整性检查（如果有现成的 schema 校验命令），但不要为此新建测试。

## 验收

- `prompts/workspace_action_v012.md` 里出现 `binding_node` 的说明，包含“是什么、合法值、禁止项、正确示例、错误示例”五点。
- 其余内容未被改动（用 git diff 自查）。
- 改完后把分支名与 diff 摘要告诉用户，等 Muse 验收（重测 T1/T20）后再合。
