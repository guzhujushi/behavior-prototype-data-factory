# 机制问题总结（供 ChatGPT 修复）

## 背景

- 仓库：私有 `guzhujushi/behavior-prototype-data-factory`，GitHub main = a922c4c（2026-11-29 晚）。
- 状态：live 教师路径已打通（T1 四组合里 qwen-A、deepseek-chat-A 均 business_verified=true）；RecursionError 已修（0 次）；SchemaError 已降到 0；预算机制已修（全局预算、耗尽时干净 DEFER）；先 BIND 再 IMPLEMENT 已修（已证实）。
- 提示词刚修过（`prompts/teacher_exploration_v012.md`）：禁用工具置顶（已生效，deepseek-chat-A 的 7 次禁用工具尝试归零）、收敛规则（未生效，见问题 1）。
- 下面两个是**机制层面**的问题，提示词文字改不动，需要改 harness / 预算会计代码。

## 问题 1：F 组探索不收敛——需要机制强制，不只是提示词

### 现象（T1 四组合，最新 run `reports/data_factory/trial-prompt-fix-r1/`）

- qwen-F：12 次模型调用全花在探索上，生成 10 个候选，**0 次 BIND/IMPLEMENT**；预算烧光后由 harness 代交 DEFER（rationale 是 "Store-wide model/HTTP budget exhausted; submit DEFER"），不是教师自己提交的正式动作。
- deepseek-chat-F：12 次工具调用，**0 候选、0 正式动作**（纯工具调用循环）；action_counts 是空的 `{}`，连 DEFER 都没交。
- 对比：A 组两个教师（qwen-A、deepseek-chat-A）都正常收敛（BIND×2 → IMPLEMENT → VERIFY → CLOSE 全 PASS，业务验证通过）。

### 为什么提示词不够

- 提示词里已经写了收敛规则（“探索须收敛、预算留尾、探索本身不是成果”），但两个 F 组教师都没照做。
- 教师在 F 组（全工具）下会一直探索：qwen-F 攒候选不决策，deepseek-chat-F 循环调工具。光靠文字约束，模型在探索模式下不会主动停下来交正式动作。

### 需要的机制

二选一或组合，选改动最小且不放宽验收的方案：
- **预算尾段强制收敛**：harness 在共享模型调用预算的尾段（例如最后 2–3 次调用）只接受正式 workspace_action，拒绝新的探索 tool_call；拒绝时返回一条明确错误（“预算将尽，请提交正式动作”），而不是静默丢弃。
- **或“探索后必须收敛”门控**：若已生成候选且预算快耗尽，harness 强制要求下一动作为正式动作（用最佳候选提交 BIND/IMPLEMENT，或 REQUIRE/DEFER 并写清具体缺什么）；否则不予通过。
- 不要写死探索次数上限——预算由 harness 定，机制只保证“探索一定收敛到正式动作或诚实 DEFER”，不保证教师选对候选。

### 验收标准

- 重跑 T1 四组合：qwen-F、deepseek-chat-F 至少有一组在预算内提交正式动作（BIND/IMPLEMENT/REQUIRE/DEFER 均可，DEFER 须由教师自己提交、写清具体原因，不是由 harness 预算耗尽代交）。
- 不破坏已通过的 A 组（qwen-A、deepseek-chat-A 仍须 business_verified=true）；RecursionError 继续 0；全量回归不比 267 基线差。

## 问题 2：探索预算记账异常——F 组 0 真实 HTTP 调用

### 现象（同一次 run，与问题 1 同批数据）

- 基线（提示词修之前）：qwen-F 有 445,320 known tokens、deepseek-chat-F 有 540,763，HTTP 都是 12 次。
- 本轮：两组都是 **network_calls=0、known_tokens=0**，但 ledger 仍是 12（预算在记账层面被消耗了，0 次真实 HTTP、0 个 token 被记录）。
- deepseek-chat-F 的 last_stop 是 `"actual exploration usage exceeded its remaining budget"`（CONFIGURATION_BLOCKED）——探索在预算会计那一层就被拦住了，没走到模型。

### 需要查的

- 是预算会计把探索调用**重复记账**了（一次探索调用被记了多次），还是新提示词让教师发了更多探索调用、导致预算在会计层提前耗尽？
- 关键区分点：ledger 的 12 次“消耗”对应几次真实模型调用？探索调用的记账规则是什么（每次 tool_call 记几次？每次 candidate 记几次？）？
- 先定位记账逻辑（`data_factory/teacher_budget.py`、`data_factory/teacher_harness.py` 的预算相关代码、以及 exploration 调用的计数点），抓到重复记账或提前耗尽的证据，再修。

### 验收标准

- 重跑 T1 四组合 F 组：network_calls > 0、known_tokens > 0（探索真实走到模型），且 ledger 的消耗次数与真实调用次数一致（不再出现“ledger 12 但 0 真实调用”）。
- 不破坏预算机制本身（全局预算耗尽时仍干净 DEFER）；不破坏已通过的 A 组；全量回归不比 267 基线差。

## 约束

- 在分支上改，绝不直接动 main；测试与验收由 Muse 做，验完再合。
- 不放宽任何验收标准；不改冻结的 Runtime/Validator/Scorer 核心逻辑——若修复确实需要动，单独说明理由，不要顺手改。
- 不调付费 API；不生成训练数据；正式导出保持关闭。
- 不碰 50 个任务、不查 T11 的 Validator UNKNOWN、不重跑完整 D 组消融（这些等机制修好、F 组能收敛之后再做）。

## 参考材料

- 最新试产输出：`reports/data_factory/trial-prompt-fix-r1/`（4 个 JSON + 驱动 `run.py`，未提交）。
- 上一轮基线：`reports/data_factory/trial-live-teacher-path/`（4 个 JSON + 驱动 `run.py`，未提交）。
- 验收报告：`reports/data_factory/TEST_TEACHER_HARNESS_v0.1.3.md`（§D，RecursionError 部分）。
- 相关代码：`data_factory/teacher_harness.py`、`data_factory/teacher_budget.py`、`data_factory/teacher_client.py`、`data_factory/teacher_tools.py`、`prompts/teacher_exploration_v012.md`。
