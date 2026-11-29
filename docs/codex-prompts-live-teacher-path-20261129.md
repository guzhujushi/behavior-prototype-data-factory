# Codex 提示词：打通 live 教师路径——修 schema 摩擦、预算对齐、先 BIND 再 IMPLEMENT（v0.1.3 验收后续）

## 背景

分支 `codex/fix-teacher-harness-recursion-20261129` 上的 RecursionError 修复已由 Muse 验证：**crash 修好了**（T1 四组合 live 测试里 RecursionError 出现 0 次，新测试 6/6，全量回归 259 全过）。但 live 教师路径仍未打通，4 组全是 BUDGET、business_verified 全 false。验证细节见 Muse 的验证结论（qwen-A 产了 1 条内容正确的 proposal，但 gate UNKNOWN）。

**本轮在同一分支上继续改，修完、Muse 验过之后再合并进 main。** 不要新开分支，不要动 main。

## 本轮要修的三个问题（按优先级）

### 1. 响应 schema 摩擦（最要命）

现象：A 组各 22 次 SchemaError（`client.response`）。
- 模型把 tool_call 包了一层 `{"tool_call": {...}}`，但响应 schema 要求裸对象。
- 模型直接返回裸 `bir_body`，但响应 schema 的 oneOf 只有 11 个 tool_call 分支，**根本没有 bir_body / candidate 分支**。deepseek-chat-A 返回的那份 bir_body 内容是对的（s1 求和、s2 clamp、s3 return），只是格式不被接受，白白丢掉。

修复（二选一或组合，选改动最小且不放宽验收的方案）：
- 在提示词里给裸 tool_call 的精确示例（不要只写文字描述，给一个能直接照抄的 JSON 例子）。
- 和/或在响应 schema 的 oneOf 里接受 bir_body / candidate 分支。
- 和/或让 harness 内的候选经 `validate_primitive_plan` 提交，而不是只接受 tool_call 信封。
- 另需查一个问题：为什么模型重复 22 次同一个格式错？检查错误反馈是否真的到了模型可见的 Context（不要只查内部日志有没有存错误，要查模型下一轮 prompt 里有没有这条反馈）。如果反馈没进 Context，修反馈投递；如果进了还错，修提示词示例。

### 2. 预算对齐

现象：Client 每 Store 预算 max_total_calls=12，但 harness 每步都是新 sample、每步最多 8 次 model 调用，全程试 22–23 次，后 10–11 次报 "call budget exhausted"。

修复（二选一）：
- 把 live 测试的 Client 预算调高到能覆盖 harness 的实际探索量（并在测试配置里写明新预算值与理由）；或
- 让 harness 跨步强制一个全局 model-call 上限（预算内主动停，不要等 Client 在第 13 次才掐断）。

不要只改数字不改机制：如果选调高预算，要说明新预算是多少、为什么够；如果选全局上限，要保证上限生效后 harness 能诚实终止（REQUIRE/DEFER），而不是静默丢步。

### 3. 先 BIND 再 IMPLEMENT

现象：harness 只产 IMPLEMENT、不先产 BIND。qwen-A 的 proposal 内容正确（primitives 计划 `list.int_sum → int.clamp_nonnegative`），但因为没先做 BIND，Runtime 无法确认绑定，gate 判 UNKNOWN，走不到 VERIFY，business_verified=false。

修复：harness 在组装 Workspace 动作时，对 plan 里的每个 Primitive 先发 BIND（按 binding_contracts 校验类型），BIND 通过后再发 IMPLEMENT。BIND 失败时按现有失败分类处理，不要硬编码跳过。

## 验证（Muse 做，但你先自查）

- 先跑新测试 + 全量回归（普通 + `-O` + D1/D2），确认不比 259 基线差。
- 再跑 T1 四组合 live 测试（qwen / deepseek-chat × A / F，学校免费接口，方法见 `FIX_TEACHER_RECURSION_20261129.md` 的“四组合真实验收”一节）：**目标是至少一组达到 business_verified=true，或至少一组协议门 PASS**；并报告每组 proposal 数 / 协议通过数 / 业务成功数 / 真实 HTTP 次数 / token（known/reserved/missing）/ 主要错误。RecursionError 必须继续保持 0 次。
- 如果四组合仍全是 BUDGET，给出每组卡在哪一步（是 schema、预算还是 BIND），不要只报“BUDGET”。

## 约束

- 在当前分支 `codex/fix-teacher-harness-recursion-20261129` 上改，**绝不直接动 main**；测试与验收由 Muse 做，验完再合。
- 不放宽任何验收标准；不改冻结的 Runtime/Validator/Scorer 核心逻辑——若修复确实需要动，单独说明理由，不要顺手改。
- 不调付费 API；不生成训练数据；正式导出保持关闭。
- 不碰 50 个任务、不查 T11 的 Validator UNKNOWN、不重跑完整 D 组消融——这些等 live 路径打通之后再做。
- 修复后不要只报“修好了”，给出：改了哪几处、四组合重跑结果（每组 proposal / 协议 / 业务数）、回归测试数。
