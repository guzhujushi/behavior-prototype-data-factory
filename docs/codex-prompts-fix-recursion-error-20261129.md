# Codex 提示词：修 TeacherHarness RecursionError（v0.1.3 验收 P0）

## 背景

独立验收报告 `reports/data_factory/TEST_TEACHER_HARNESS_v0.1.3.md`（§D）确认：真实教师消融实验被一个确定性 harness bug 堵死，**所有 live 教师调用在教师回话前就崩**，与教师能力无关。

## Bug 现象

- 4 组组合（qwen / deepseek-chat × A 原接口 / F 完整 harness，在 T1 上）**全部以同一个错失败**：`RecursionError: maximum recursion depth exceeded`。
- 成功 proposal：**0**。业务验证：**0**。
- 4 个 Store 内容完全相同（611 条原始记录、1602 个 artifact、0 条 ledger）——确定性 bug，与模型、arm 无关。
- 代表性失败记录：`category: INFRASTRUCTURE_ERROR`，`error_type: RecursionError`，`reason: maximum recursion depth exceeded`，`stage: producer`，`gate: UNKNOWN`。
- `wire_receipt: {model_calls: 1, seconds: 30.0, tokens: 4096, tool_calls: 0}`——一次模型调用耗尽 30.0 秒超时 reservation，然后在 producer 阶段触到递归深度。4096 tokens 是 reservation 数，不是实际用量（从未返回 usage）。

## 疑似根因（未完全证实，需你先抓 traceback 确认）

递归发生在 TeacherHarness 的 live 教师路径，模型调用触到 30 秒超时之后（`teacher_harness.py` 里 `model_timeout_seconds=30`）。疑似位置：`TeacherHarness.propose` 的 error-handling / deadline 路径（`with deadline(turn_seconds):` 块附近，以及 `except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError)` 处理），或 `public()` 对深嵌套 prompt/output 的校验。**已存记录里没有完整 traceback**（只有 error type/reason），先做一次带 traceback 捕获的聚焦调试，再定修复。

## 任务

1. 复现：在 T1 上用学校免费 qwen 跑一次 A 组（原接口），抓到完整 traceback，确认递归点。
2. 修复 RecursionError，保证 live 教师调用能正常走完 propose 流程，不再因 deadline/timeout 处理递归崩掉。
3. 验证：同一组 4 个组合（qwen / deepseek-chat × A / F，T1，max 12 calls）全部能跑出 proposal，至少一组出现成功 proposal；Store 内容不再 4 组完全相同（即失败不再是确定性的同一点）。
4. 回归：全量测试普通模式 + `-O` 模式 + D1/D2 全部通过（修复前先跑一遍记基线，修复后重跑；若修出新失败，先保存原始失败证据再修）。

## 约束

- 在分支上改，**绝不直接动 main**；测试与验收由 Muse 做，验完再合。
- 不放宽任何验收标准；不改冻结的 Runtime/Validator/Scorer 核心逻辑——若修复确实需要动，单独说明理由，不要顺手改。
- 不调付费 API；不生成训练数据；正式导出保持关闭。
- 修复后不要只报“修好了”，给出：复现的 traceback 关键帧、改了哪几处、4 组重跑结果（每组 proposal 数 / 成功数）、回归测试数。

## 不做

- 不补 50 个任务、不查 T11 的 Validator UNKNOWN、不重跑完整 D 组消融——这些等 RecursionError 修好、D 能跑通之后再做。
