# BIR/BCS 协议

> 真源：`reports/data_factory/semantic-kernel-v03/SPEC_APPROVALS_V0.3.md`（P1–P4 语义核）、
> `reports/data_factory/P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md`（P4.2）、
> `reports/data_factory/P42_CAPABILITY_AUDIT_20261205.md`（协议能力审查）、
> `reports/data_factory/B1_STATEFUL_PROTOCOL_CHANGE_PROPOSAL_20261206.md`（B1 §11）。
> 本文件只记决议，不复述提案全文；改协议前读真源。

## 冻结版本

- BIR v0.2 / BCS v0.1 / Primitive v0.2 冻结（2026-11-27，企划基线 v0.8.5）。
- 企划工作版本号 v0.8.6（草稿在用户本地，不在仓库里）；P4.2 折入 v0.8.6 是 TODO.md B7 项。

## 核心设计（用户定）

- **语言系统 + 行为系统双系统并重**（2026-10-21 用户纠正）：不是给 LLM 打下手的
  轻量模型；行为模型内部含一部分语言能力以便互通；两者不用自然语言，
  改用权重/token 等高效方式交流。
- **函数级/代码块级训练取代 token 级训练**（2026-11-24）：多数代码块映射几乎固定、
  近似带状态的黑盒；推理层分步细化，最后用一种只有 AI 能理解的超高级语言做推理与接线。
- **IR 分层次、组合算子是用户本人的想法**（2026-11-24 用户纠正），不是 ChatGPT 提出的；
  没有这些就不是推理而是模拟，是核心不是可选项。
- **多轮推理本身就是目的**（2026-11-29 用户纠正）：大任务要拆成小任务、展示思维过程；
  组合的正确方向是 DECOMPOSE 优先，绝不是做一个高层复合 Primitive 把多步压成一步绕过去。
- **语言层直接引用行为层的代码、不自己生成**（2026-11-27 用户纠正），不是哈希比对。

## 默认机制（2026-12-01 用户澄清）

写时只写简洁代码，再用各语言 profile 补充、翻译，得到完整有语义的 BIR/BCS。
翻译器修复的正解就是补上 profile 展开这一步。

## 教师提示词规则（2026-11-29 live 测试取证）

以下规则来自 T1/T19/T20 的 Store 原始记录取证，提示词缺失是根因，
不是 Runtime 逻辑问题，也不是教师能力问题：

- **DECOMPOSE 优先**：优先 DECOMPOSE；DECOMPOSE 不了且无合法 BIR 时，才 REQUIRE。
  （修正 8a81067“没有 bundle/Primitive 就 REQUIRE”写得过死的问题。）
- **binding_node**：持有该绑定的节点，合法值只有当前节点的 ID（target 名）
  或一个已关闭的子节点 ID；不填默认当前节点。**绝不能填 Primitive ID**
  （如 `list.int_sum`、`str.strip`），填了会 FAIL。
- **BIR plan 必须带 bundle 或 bundle_ref**（二选一）：只写
  `{"kind": "bir", "function": "..."}` 是无效提案，会被 schema 拒掉；
  手头没有 bundle（也没有 bundle_ref）时不要用 BIR IMPLEMENT，改用 REQUIRE。
- **做不了就 REQUIRE**：`allowed_primitives` 为空，或 BIND 对所有候选都失败时，
  用 REQUIRE 陈述缺什么；不要重复 IMPLEMENT（没有绑定的 Primitive，
  IMPLEMENT 一定返回 UNKNOWN“binding missing”，重复只是烧调用）。
- **多 Primitive 组合**：一个任务可能需要多个 Primitive 组合成 DAG
  （如 T1 求和 + 负数钳制）；不要重复绑同一个 Primitive；
  VERIFY 失败后先想“是不是少了一步”，再补绑、把 plan 扩展成多步 DAG。
- **教师禁改可信 BCS 及证据**，但允许自主生成 BIR body；由确定性工具组装 bundle，
  复用现有校验链。
- 失败归因要区分“教师错误”与“实验配置缺失”；分开统计全部任务成功率、
  可执行任务成功率、协议错误率、业务错误率和配置阻塞率。
- **教师评估四组对照**：人工 BIR Replay、Python→BIR、教师直接 BIR、有无示例，用相同契约与 Oracle；冷启动数据复用逆向转译器生成。

## 协议能力审查（2026-12-05，093dac5）

结论：**无法支持本次要求的完整 chain 协议语义**。8 个维度均无法支持：
延迟效果、身份与别名、共享状态、跨调用义务、异常后状态、重入/并发/释放、
状态机位置、域外拒绝。输入域实为宽域，不是窄域。
这是现有验证路径的能力结论，不是断言所有未来方案都必须修改 wire，也不是批准。

## P4.2 七项决策（2026-12-05 用户审查，全部接受；3/4/5/7 按审查意见进一步明确）

1. **记录存放位置与格式**：证据卷宗放 `p4-primitive-admission/evidence/`，
   准入记录放 `p4-primitive-admission/admissions/decisions/`，
   撤销记录放 `p4-primitive-admission/admissions/revocations/`，
   安装记录放 `behavior_proto/data/installations.json`。目录名称只是示意，不必强制采用。
2. **check_completeness 随 M1 重构**：它是记录分离的前提；重构后满足
   `Complete(D) ⇏ Admitted(D)`。
3. **效果策略初始范围：卷宗层不能独自支持正式 PASS**：卷宗层、Wire 层、调用层
   三者不能互相替代；正式效果策略实现之前先做协议能力审查；返回迭代器的义务
   不能可靠传播时，chain 正式安装与 M7 正例仍阻塞。
4. **BIR/BCS 表达能力不足时补协议语义**：先提案、先审批、先验证，再进入正式使用
   与 M7 正例；形式待定，本文件不批准 wire 修改；不要提前假定一定需要修改 Wire；
   M1/M2 的记录与分派测试可先推进；能力未补齐时 M3/M5/M7 正例保持阻塞。
5. **PASS 语义字段形状：保持 `(verdict, proof)` 接口，但约束 proof 结构**：
   proof 按 §2.5 五字段逻辑结构，五项不变量，区分两类义务
   （当前调用必须履行但尚未履行的义务；合法产生、能够传递给后续节点的义务）；
   调用方必须消费范围、假设和义务，不可只读顶层 PASS。
6. **unsupported 路径的重构补救不实现**：已安装的走 M4 正常路径，未安装的保持
   UNKNOWN 即正确的失败关闭行为；另增回归测试，确保 unsupported 路径不会因为
   其他认证策略的加入而意外获得 PASS。
7. **撤销机制：支持追加式撤销，暂缓完整工作流，但必须实际执行撤销门禁**：
   追加撤销记录后原准入记录失效，`Usable(p)` 四条件共同决定有效安装状态，
   撤销后旧缓存不得继续支持新的正式认证。

另：P4.2 不代替 P4 的逐卷审批、DECOMPOSE 规则、用户保留准入决定，
也不把演示 verdict 说成正式安装。等级（E1/E2/E3）是证据的强度刻度，
不是准入的自动阶梯；E1/E2 永远不是 IR 等价；准入决定永远是用户逐卷单独作出的。

## B1 §11 D1–D6（2026-12-06 用户直接回复：架构方向与范围约束获原则同意）

允许形成具体 B3 实施工单；**具体实施范围仍待独立审批**；不批准正式 wire 修改、
Primitive 准入、安装或正式生产资格。

| 编号 | 议题 | 方向 | 约束 |
|---|---|---|---|
| D1 | 表示形式 | 独立 Profile 状态账本；BCS/Profile 可选字段作为备选 | 允许按该方向准备 B3 工单；不批准 wire 改动 |
| D2 | 最小语义集合 | referent、状态集合、阶段转移、共享依赖、义务、控制流传播，加上凭据/有效性 | 不把类型、自然语言或卷宗完整性当状态语义 |
| D3 | 输入域 | 第一阶段精确内置 list[list[int]]，附可检查访问/修改约束 | 是新范围，不重写历史宽域，不授予 chain 准入 |
| D4 | 工程顺序 | B2 的独立机制先按工单推进；协议正例等语义落地 | 本提案不代替 B2 的相应工单批准 |
| D5 | 证据门槛 | 文档准入、实现验证、具体 Primitive 准入三层分开 | 本文只有设计与既有反例；不声称新机制已跑通 |
| D6 | 受限先行 | 当前没有已证明可先行正式使用的范围 | 单调用、立即消费、窄输入均不豁免状态与延迟义务 |

B1 的六个问题真源：`reports/data_factory/CHATGPT_P42_BLOCKERS_AND_DECISIONS_20261205.md`
「待决策的问题」1–6，D1–D6 一一对应。
