# Primitive 相关决议

> 真源：`reports/data_factory/P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md`（P4.2）、
> `reports/data_factory/P42_CAPABILITY_AUDIT_20261205.md`（协议能力审查）、
> `reports/data_factory/B1_STATEFUL_PROTOCOL_CHANGE_PROPOSAL_20261206.md`（B1 §11）、
> `reports/data_factory/B3_WORK_ORDER_PLAN_20261206.md`（B3 工单规划）、
> `docs/chatGPT-answer-on-g4.md`（G4 建议）、`DATA_FACTORY_README.md`（晋升规则）。
> P4.2 七项决策与 B1 D1–D6 见 `protocol-bir-bcs.md`，本文件只记 Primitive 侧的决议。

## 晋升阶梯

`Candidate -> Verified -> Reusable` 逐级晋升，不可跳级。

- Verified 需要：独立 PASS 测试、允许的许可、绑定 candidate 的当前排除表证据。
- Reusable 需要：独立 PASS 复用证据。
- 每次晋升写入固定 `primitive_promotions` 通道，保存 authority、时间、理由、
  证据引用、catalog/排除表哈希和前置晋升 ID；`primitive_status()` 可回查完整历史。
- Reusable 不等于已正式安装或可正式绑定；正式安装与正式绑定另有准入程序。

## 准入、安装、撤销（P4.2 §2、§7）

- **准入决定永远是用户逐卷单独作出的**：批准一个候选不自动批准其他候选、
  recipe、任务或 50 任务生产。**准入决定本身不安装任何东西。**
- 安装记录必须通过稳定 ID 和内容摘要绑定证据、准入决定以及正式契约；
  不能出现证据文件已被修改、但安装记录仍然引用原来的文件路径并继续获得 PASS 的情况。
- **撤销**：追加撤销记录后原准入记录失效，`Usable(p)` 四条件共同决定有效安装状态；
  撤销后旧缓存不得继续支持新的正式认证。撤销工作流可以暂缓，撤销的实际语义不能暂缓。
  后补自动工作流也不得原地改写准入记录。
- 不许自动批准其他 Primitive；不许针对试点函数硬编码
  （生产代码里不许出现 `flatten` / `chain` / `from_iterable` 等试点名，提交前 grep 自查）。

## chain 与 M7

- chain 仍 `admitted=false`；M7 正例 BLOCKED；coverage 仍为 0/7（三项聚合须 W5）。
- **G3 通过**：接受 P4.1 为 chain 的认证路线，chain 仍未准入。
- **G4 准入章只由用户盖**；正式准入另行决定。G4 准备发现正式安装机制不存在
  （三个正式认证入口都拒绝、Validator 丢弃 certify 结论、
  `check_completeness` 要求 admitted 为 False）。
- 演示 verdict 路径在保留的历史卷宗上仍能跑通；机制演示通过不等于准入通过。
- P4.1 的卷宗与证据等级继续有效；P4.2 不把演示 verdict 说成正式安装。

## G1、G2、W3（已完成）

- G1 批准：受信输入域文档（写 + 批）。
- G2 机制 B 实现并合入（d825518），G2 重审签字（9de215e）。
- W3 完成合入（a3878a8）：P1 Iterator 子集端到端，flatten 轨迹 7→6→4→3；
  剩余非 PASS 仅 EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT
  （须 W5 聚合 + 独立 Oracle，G4 也不直接给 7/7）。

## B2、B3（批准范围与实施记录）

- **B2**：优先实施不依赖新协议语义的部分——M1（证据、准入、安装记录分离及
  `check_completeness` 重构）、M2（统一 `certify()` 分派机制）、M4（正常 Primitive Call、
  身份验证、绑定和撤销机制的可隔离部分）、M6（生命周期不变量、发布守卫和测试迁移准备）；
  M3、M5、M7 中不依赖完整状态语义的失败关闭、隔离拒绝和回归部分可以单独实施；
  但不得因此宣称 chain 已获得正式认证。
- **B3**：B3.1→B3.4 串行、各独立验收，V01–V18 全量追踪（分首期/拒绝/未来三类，
  不删原矩阵）；三层审批；首期精确内置 list[list[int]]；正式 wire 不变；
  具体范围已于 2026-12-08 按 TODO 获批并分项验收（报告见下）。通用递归、闭包、并发、重入、GC、跨进程对象
  及任意动态 Python 协议暂不要求完整支持，但须正确拒绝。
- **B4 W5**：通用聚合机制和独立 Oracle 证据接入，与 chain 特有的状态语义依赖分开分析；
  不得通过聚合规则变更掩盖 UNKNOWN、FAIL 或独立证据不足。
- **B5**：在必要协议能力、安装机制、独立证据及人工准入条件满足后，完成 chain 正式安装
  与端到端验收；随后结合 W5 验证 flatten 是否真正形成完整逆向闭环。

## 候选与硬阻断

- DF2 候选 more-itertools 与 boltons 均 APPROVED（候选批准，不是正式准入）；
  boltons 的 Store 不可变冲突记录保持原样，不重写旧记录。
- **Llama 3 当前范围硬阻断**（2026-12-06，A1 lineage/许可证审查）：
  `models/llama3/LICENSE` 1.b.v 明确限制用相关材料或结果改进其他大语言模型；
  当前通用训练来源未证明符合例外或取得单独授权。这不是用途软拒绝，
  不能把同一来源的小函数重新命名就洗掉许可限制。其他模型目录各有条款，
  不把 Llama 3 限制自动外推成整仓永久禁止，也不反向拿其他版本条款批准当前 Llama 3 文件。
- 三试点 coverage 仍 0/7、0/56、0/16；收率 fully_lowerable 2/361。
  coverage 是函数级全有或全无，不降低标准、不改 coverage 口径仍是硬约束。

## B2 工程机制验收（2026-12-08）

B2 的 M1/M2/M4/M6 可隔离范围已实现并经全量双模验收，详见
[实现报告](../reports/data_factory/GATE3_B2_IMPLEMENTATION_20261208.md)。使用显式根目录
`InstallationRegistry`，证据/准入/撤销/安装版本分离；准入与调用身份均依赖外部受信
摘要 allowlist，模型记录不能自授权。无默认 registry 时保留既有受信种子兼容；显式
registry 中的失效安装不走种子或历史演示回退。每次新认证/绑定/验证重放读取当前授权。

Stateful 分派仍失败关闭，B3 对象状态/义务语义与 Translator 完整接线未完成；
B2 通过不等于门3全部通过、候选正式准入、实际安装或 M7 正例解除。

## B3 受限协议接线（2026-12-08 实施记录）

用户本轮指令为：“好，先按照TODO.md里面门3的最新范围，完善门3，门1我看了没问题，就按照TODO.md里面做”。
实施按 B3.1→B3.4 分项，验收分别见
[账本](../reports/data_factory/GATE3_B31_STATE_LEDGER_20261208.md)、
[Profile](../reports/data_factory/GATE3_B32_ITERATION_PROFILE_20261208.md)、
[控制流](../reports/data_factory/GATE3_B33_CONTROL_FLOW_20261208.md)、
[调用接线](../reports/data_factory/GATE3_B34_INSTALLED_PROTOCOL_20261208.md)。
本记录更新上一节 B2 当时“stateful 分派仍失败关闭、B3 未完成”的时间性结论，不改历史验收报告。

- 通过显式 `analyze_protocol` → `project_protocol_calls` → 重审变更后的域摘要 →
  `bind_protocol_context`，将封闭源码、正常 call 和当前 B2 安装记录绑定；
  `validate` / `ValidatorAdapter` 消费同一个上下文。无显式上下文/安装根目录不自动启用。
- 精确内置 list[list[int]]、只读封闭作用域、单线程；状态、别名、正常/异常出口和
  continuation owner 进入独立账本及 proof。有限循环不收敛、未知调用、外部逃逸、
  finally、递归、捕获闭包、动态协议等保守 UNKNOWN。
- 每个操作及认证重查当前准入、依赖摘要、撤销、域/定义环境 authority；验证期间
  registry epoch 改变追加 UNKNOWN。旧凭据不因对象仍存在或 active 字段而继续有效。
- 隔离 fixture 的语义 PASS 明确 `formal=False`；正式模式还要求受审独立 E3/Oracle
  记录、精确 Provider/环境及有限域覆盖。接口校验不会产生独立证明或替用户准入。
  本轮没有真实 E3 正例、正式准入或正式安装。
- W5 得到阶段效果、对象、依赖和义务接口；EFFECT/FUNCTION/EVIDENCE 聚合和 coverage
  口径保持原样。实际 Provider 执行/代码生成的端到端运行未在本项宣称完成；
  chain admitted=false、M7 BLOCKED、原始 flatten 闭环和 B4/B5 独立门禁继续保留。
