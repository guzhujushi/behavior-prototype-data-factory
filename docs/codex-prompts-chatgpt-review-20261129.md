# Codex 提示词：按 ChatGPT 审阅修订 Prompt 与实验设计（3e58ae9）

## 背景

读最新合并 `3e58ae9`、Runtime 报告及 `prompts/workspace_action_v012.md`。本轮冻结 Runtime、Validator、Scorer，只解决教师与行为协议之间的表达问题。

## 任务（只改 Prompt、实验输入、配置、测试代码；不跑测试、不调 API）

1. **区分失败归因**：检查失败任务是否具备可信 BCS、BIR schema、必要接口及 `bir_bcs_sha256`。区分“教师错误”与“实验配置缺失”，记录下来。
2. **修正 Prompt 策略冲突**：无 Primitive 不等于必须 REQUIRE。改写相关段落，明确优先级：**优先 DECOMPOSE；DECOMPOSE 不了且无合法 BIR 时，才 REQUIRE**。允许有效分解及合法 BIR 实现。注意：这会修正 8a81067（“没有 bundle/Primitive 就 REQUIRE”）写得过死的问题。
3. **补示例（用非评测任务，避免泄露 T1 等答案）**：给一个简短但完整的 BIR IMPLEMENT 示例、一个 Primitive DAG 示例、一个状态转移示例。
4. **准备 BIR 对照实验**：选一个无现成 Primitive 的受支持纯函数，人工写一个正确 BIR Replay；设计有无 BIR 指导的对照实验（只准备，不执行）。
5. **划分开发集与保留集**：原 20 题作为开发集；另准备 20 个未见同类任务作为保留测试集（只准备任务定义，不跑）。
6. **记录失败归因**：不放宽验收门槛，不针对任务硬编码。

## 约束

- 若发现 Runtime 确实阻止合法动作，记录具体反例，暂不修改 Runtime。
- 分支上改，不要直接动 main。改完后把分支名与 diff 摘要告诉用户，等验收后再合。
