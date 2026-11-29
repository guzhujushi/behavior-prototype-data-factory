# Codex 提示词：修 Teacher Harness 机制——预算会计与探索收敛（ChatGPT 补充版）

## 背景

依据 Muse 的机制问题报告（`reports/data_factory/MECHANISM_ISSUES_20261129.md`）及 main `a922c4c`，冻结核心 Runtime、Validator、Scorer，优先完成以下任务。

当前状态：live 教师路径已打通（T1 四组合里 qwen-A、deepseek-chat-A 均 business_verified=true）；RecursionError 已修（0 次）；SchemaError 已降到 0；预算机制已修（全局预算、耗尽时干净 DEFER）；先 BIND 再 IMPLEMENT 已修。提示词刚修过（禁用工具置顶已生效、收敛规则未生效）。

下面两个是**机制层面**的问题，提示词文字改不动，需要改 harness / 预算会计代码。

## P0：预算会计审计与修复

### 现象

T1 四组合最新 run（`reports/data_factory/trial-prompt-fix-r1/`）：F 组两组都是 network_calls=0、known_tokens=0，但 ledger 仍是 12（预算在记账层面被消耗了，0 次真实 HTTP、0 个 token）。deepseek-chat-F 的 last_stop 是 `"actual exploration usage exceeded its remaining budget"`（CONFIGURATION_BLOCKED）——探索在预算会计那一层就被拦住了，没走到模型。基线（提示词修之前）是 qwen-F 445,320 tokens、deepseek-chat-F 540,763，HTTP 都是 12 次。

### 任务

1. **先取证，再修复，不直接删预算保护**：逐条关联 ModelBudget reservation、producer invocation、Client ledger、http-start、public response、cache hit、usage，定位 F 组 ledger=12 但 HTTP/tokens=0 的真实原因。先取得证据（哪一层多记了、哪一层少记了），再修。
2. **区分五类消耗，避免跨层重复汇总**：模型尝试预留、HTTP 预留、真实请求、工具调用、实际 Token 及未知消耗——这五类要分开记、分开算，不要跨层重复汇总。一次探索调用只记一次，不要在 harness 层记一次、Client 层又记一次。
3. **检查 token_reservation 的结算机制**：正常完成后按可靠实际 usage 结算（预留多退少补）；中断或未知消耗保留保守预留（不要把没发生的消耗也结算掉，也不要把真实消耗抹掉）。
4. **统一各类预算耗尽路径**：明确区分教师 DEFER、Harness 预算终止、配置阻塞和基础设施错误——四种的记录、原因和状态必须分得清，不要把 harness 代交的 DEFER 记成教师生成的，也不要把配置阻塞记成预算耗尽。

## P1：探索收敛机制

### 现象

- qwen-F：12 次模型调用全花在探索上，生成 10 个候选，**0 次 BIND/IMPLEMENT**；预算烧光后由 harness 代交 DEFER，不是教师自己提交的正式动作。
- deepseek-chat-F：12 次工具调用，**0 候选、0 正式动作**（纯工具调用循环）。
- 提示词里已经写了收敛规则，但两个 F 组教师都没照做——光靠提示词文字不够，需要机制强制。

### 任务

5. **增加 EXPLORE/COMMIT 模式**：根据 Workspace 状态和共享剩余预算，动态预留正式提交、验证、关闭及必要恢复资源，不写死探索次数。进入 COMMIT 后，harness 只接受正式动作。
6. **进入 COMMIT 后动态关闭探索输出**：关闭探索工具、候选暂存及建议输出，Schema 仅允许正式 WorkspaceAction，保留合法 BIR IMPLEMENT 路径。拒绝新的探索调用时返回一条明确错误（“预算将尽，请提交正式动作”），而不是静默丢弃。
7. **去重和安全缓存**：对相同状态下重复查询、相同候选及重复预校验进行去重和安全缓存；持续无新信息时提前收敛。**不替教师选择未经验证的最佳候选**——harness 只强制收敛，不帮教师挑候选。
8. **优化探索上下文**：完整轨迹落盘，默认提供候选索引、验证状态及必要反馈，历史详情按需获取。检查完整 Schema、工具定义及历史是否重复注入（每轮都重注一遍会浪费 token，也可能干扰模型）。

## P2：测试准备

编写以下测试（Mock，不调真模型）：
- 预算预留/结算（预留后按实际 usage 结算、中断时保留保守预留）。
- 缓存（重复查询/候选/预校验去重，第二次命中缓存不重复计费）。
- 异常中断（模型调用中途失败，预算正确结算、状态可恢复）。
- 断点恢复（中断后从检查点恢复，不重复消耗预算）。
- 动态 Schema 切换（EXPLORE→COMMIT 切换时 Schema 正确收窄，且 BIR IMPLEMENT 路径保留）。
- 多步任务预算预留（多步任务的预算按步预留，不一步占光）。

## 约束

- 在分支上改，**绝不直接动 main**；测试与验收由 Muse 做，验完再合。
- 保留全部原始失败证据，不降低验收标准，不将 Harness 代交动作视为教师生成。
- 不放宽任何验收标准；不改冻结的 Runtime/Validator/Scorer 核心逻辑——若修复确实需要动，单独说明理由，不要顺手改。
- 不调付费 API；不生成训练数据；正式导出保持关闭。
- 不碰 50 个任务、不查 T11 的 Validator UNKNOWN、不重跑完整 D 组消融。
- **仅修改代码及测试用例，不执行测试、不调用 API。** 交付根因证据、增量源码和复测命令（Muse 来执行测试与验收）。

## 验收（Muse 做）

- 重跑 T1 四组合：qwen-F、deepseek-chat-F 至少有一组在预算内提交正式动作（BIND/IMPLEMENT/REQUIRE/DEFER 均可，DEFER 须由教师自己提交、写清具体原因，不是由 harness 预算耗尽代交）；F 组 network_calls > 0、known_tokens > 0，ledger 消耗次数与真实调用次数一致。
- 不破坏已通过的 A 组（qwen-A、deepseek-chat-A 仍须 business_verified=true）；RecursionError 继续 0；全量回归不比 267 基线差。
