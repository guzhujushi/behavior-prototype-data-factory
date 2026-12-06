# C2 教师正式执行入口审计（2026-12-06）

结论：已有可复用的多步 Workspace/SearchRunner 执行栈及教师适配、探索、组装、独立验证机制；不需要重新开发教师系统。`reasoning_teacher` 的普通 CLI 是 Mock replay，live 是单步 proposal，D2 是范围限定的脚本轨迹；三者均不能代替新任务库的完整真实多步试生产。当前未找到适配新合格任务清单、统一配置/预算/恢复/汇总且完成批量验收的真实入口；新增独立 C2a 工单，仅做接线和验收，C3 之前完成。

## 结论总表

| 层 / 入口 | 真实职责 | 验收判断 |
|---|---|---|
| reasoning_teacher.Policy | 单次 reasoning_action 请求 | 有接口，不是循环 Runtime |
| reasoning_teacher 普通 CLI | MockRunner replay | 不是真实业务轨迹 |
| teacher --live | proposal-only | 不推进 Workspace、无业务闭环 |
| reasoning_teacher d2 | 特定 REQUIRE→VERIFY→CLOSE | 可验证范围限定 D2；不是通用多步教师 |
| TeacherHarness | 有限探索与正式动作提议 | 不自行推进 Workspace，不授予独立证据 |
| AssemblyPolicy | 公共视图、可信接口组装、原始响应与 Validator 留证 | 有实现与 fixture 测试；不是执行器 |
| SearchRunner / Workspace / PureExecution | 搜索、多步状态、绑定、验证与关闭 | 当前应复用的多步路径 |
| workspace_experiment / workspace_batch CLI | offline ScriptedPolicy 批次 | 不能当免费教师真实试生产 |
| teacher_experiment_v013.run_experiment | 可注入教师的代表性试验编排 | 绑定内置代表任务；无通用 live 批量 CLI，默认网络/执行关闭 |
| 真实多步历史证据 | 报告记载 T1 成功及探索失败 | 不外推当前 10 题入口稳定；部分原始输出当前缺失 |
| 当前新合格任务 / 本轮真实轨迹 / 正式导出 | 0 / 0 / 0 | 前者见 C0，后两者本轮未生产 |

## 逐项证据

### 单步与限定 D2 的边界

[reasoning_teacher.py](../../data_factory/reasoning_teacher.py) 模块原文 `One-step Policy, Mock replay and the scoped real D2 pilot`；`Policy.propose` 直接 `self.client.request(...)` 后返回，无状态循环。`replay` 原文 `runner = MockRunner(state, max_calls=max_calls)`、`"training_eligible": False`、`"terminal": "UNKNOWN"`。不能把结构 gate PASS 视为业务通过。

[cli.py](../../data_factory/cli.py) `_run` live 分支原文 `"mode": "live-proposal-only"`、`requires local validation/review before merge`，静态 teacher 分支调用 `replay(...)`。两者未构造 Workspace/SearchRunner。

[d2_pilot.py](../../data_factory/d2_pilot.py) `PLAN` 固定 REQUIRE/VERIFY/CLOSE；`stage_d2` 原文 `for index, (kind, params, rationale) in enumerate(PLAN)`。最多首步由已捕获响应替代：`if index == 0 and response is not None: action = response["data"]`。默认记录的 `label_scope` 原文 `d2_scripted_require_with_independent_oracle`，即使 `mode=real`，也不是每一步由教师自主提议的通用轨迹。`_captured_require` 还核对初始 visible、prompt 摘要及 transport；这是真实证据约束，应保留。

[teacher_trials.py](../../data_factory/teacher_trials.py) `main` 原文 `gate: mock_workspace`，`run_trials` 是三个请求的试验；不能当完整 Workspace 批次。

### 应复用的多步路径与分工

建议正式接线顺序：受审任务及公共契约 → ExplorationClient → TeacherHarness → AssemblyPolicy → SearchRunner → Workspace → PureExecution（只在显式允许时）。公共视图传给教师，独立 Oracle 仅由执行端持有。

1. [teacher_client.py](../../data_factory/teacher_client.py) `ExplorationClient.__init__` 原文 `teacher API disabled; explicit authorization required`、`paid exploration routes are not supported`；`self.mode = 'real' if client.transport is None else 'http-fixture'`，区分真实与 HTTP fixture；`max_retries=0`，fallback 需要下一次预算调用。学校免费路由的凭证可用性本轮未证实，没有读取/打印密钥。
2. [teacher_harness.py](../../data_factory/teacher_harness.py) 模块原文 `Nothing here advances Workspace, executes business candidates or grants evidence`；类原文 `wrap in AssemblyPolicy before SearchRunner`。`propose` 记录 teacher-visible-input、protocol-pass、响应和预算结算；COMMIT 时原文 `预算将尽，请提交正式动作`；这些只提供候选/提议，不代替正式绑定、VERIFY/CLOSE。类构造器原文 `exploration producer and search must share the budget/evidence Store`。
3. [protocol_assembly.py](../../data_factory/protocol_assembly.py) `AssemblyPolicy` 原文 `preserve raw proposals before assembly`；`propose` 先 artifact(raw)，再 `assemble_action(proposal, projected_contracts(...))`，IMPLEMENT BIR 经 ValidatorAdapter.check；`capture_feedback` 原文 `Join Runtime's unchanged event to the actual proposal/context artifacts`，关联实际反馈，保留真实教师输入与失败。
4. [runner_v012.py](../../data_factory/runner_v012.py) `SearchRunner.__init__` 原文 `self.workspace = Workspace(...)`，具有配置预算、frontier、signature、checkpoint；`run` 原文 `candidate = parent.fork()`、`ordered = rank_progress(siblings)`、`self.store.append('workspace_runs', ...)`。`_load` 原文 `resume inputs/policy/evaluator/code/config changed; use a new run ID`，不是无条件复用旧轨迹。
5. [workspace_v012.py](../../data_factory/workspace_v012.py) `Workspace._perform` IMPLEMENT 返回 `independent verification pending`；VERIFY 记录 `independent finite-case evidence recorded`；CLOSE 拒绝 `current independent evidence missing or STALE`。这才是正式状态推进与关闭边界。SearchRunner.result 的 business_verified 还结合 PASS 与 `independent-local-cases`，但 mode 单独为 mixed-or-real 并不能证明每步真实模型生成；汇总必须检查传输和动作来源。
6. [execution_v012.py](../../data_factory/adapters/execution_v012.py) `PureExecution.verify` 原文 `execution disabled by operator configuration`、`independent cases/obligation coverage unavailable`；未开启或缺少覆盖时 UNKNOWN。独立 worker 执行、Oracle 校验和业务反例由这里承担；不应将其移入模型提议层。

### 已有编排与缺失的统一批量入口

[workspace_experiment.py](../../data_factory/workspace_experiment.py) 模块原文 `No teacher/network CLI is exposed`；`build_runner` 接受注入 policy，构造 QueryRegistry/PureExecution/SearchRunner。`main` 委托 [workspace_batch.py](../../data_factory/workspace_batch.py)，该文件模块原文 `no live teacher route`，`main` 原文 `policy = ScriptedPolicy(job.get('mock_actions', []))`、`mode='offline-scripted-mock'`。已有 manifest、预算和恢复机制可复用，但不应把 offline CLI 改名就称真实生产验收。

[teacher_experiment_v013.py](../../data_factory/teacher_experiment_v013.py) `run_experiment` 原文 `Live producers must be explicitly injected by an operator`、`manifest, jobs = build_representative_jobs()`；有 producer_factory、TeacherHarness、AssemblyPolicy、PureExecution、SearchRunner 接线与 RepairQueue/capture_feedback，证明已有编排组件。它不接收新的已验收任务 manifest，没有 main/argparse 命令入口。默认 [teacher_experiment_v013.json](../../configs/teacher_experiment_v013.json) 原文 network_enabled=false、execution_enabled=false、formal_export_enabled=false、training_enabled=false。不能把配置可打开或 Python 函数可调用当作 C3 通用批量验收通过。

### 验收证据层级与限制

[tests/test_live_teacher_path.py](../../tests/test_live_teacher_path.py) `SequenceProducer` 原文 `mode, name = 'mock', 'live-path-sequence-fixture'`；`test_future_independent_primitive_execution_after_formal_bindings` 断言 business_verified，属于本地 fixture 驱动的业务执行验证，不能冒充真实教师 HTTP。

[tests/test_teacher_exploration_v012.py](../../tests/test_teacher_exploration_v012.py) `ScriptedExplorer` 原文 `mode, name = 'mock', 'scripted-exploration'`；测试包含观察修复、恢复、预算、工具权限、默认禁用 live 等覆盖，源码存在不代表本轮重跑通过。

[MECHANISM_ISSUES_20261129.md](MECHANISM_ISSUES_20261129.md) 背景原文 `qwen-A、deepseek-chat-A 均 business_verified=true`；问题 1 原文 `0 次 BIND/IMPLEMENT`，说明历史真实路径曾通，但 F 组也曾不收敛。报告引用的 trial-prompt-fix-r1 和 trial-live-teacher-path 原始目录本轮未找到，当前完整原始证据未证实；不据此宣称当前批量入口已完成真实验收。后续机制源码虽包含修复，也不能只凭代码存在推断真实验收结果。

## 缺口清单及独立工单 C2a

**C2a：复用多步 Runtime 的教师批量试生产接线及验收。** 输入 C1 已全部验收的新任务 manifest；显式免费教师配置、执行许可、独立输出 Store、run ID 和持久报告目录。禁止把内置冻结开发任务复制充数。

验收要求：

- 复用上述组件；输入前置校验可信接口、独立 Oracle、合法 Runtime 域与来源，缺失时 CONFIGURATION_BLOCKED，不计模型负例。
- 分离计划/离线 fixture/真实模式；真实响应、教师可见上下文、检索与正式绑定、Workspace 状态、Validator、独立验证、终局完整留证；区分 harness prerequisite 与模型原生动作。
- 跨题/重启的模型和 HTTP/Token 预算有统一上限，无付费 fallback；恢复不重复消费，配置/代码/任务改变拒绝旧 checkpoint。
- 单题协议/基础设施/配置/业务失败隔离并按类别汇总；UNKNOWN、失败及未探索均不自动变负例。
- 先本地 fixture 验收，再在已授权免费环境对 C1 的 10 个代表新合格任务各执行一次；原始记录与汇总可对账，不能仅给 PASS 数。正式导出与训练始终关闭。

本次只新增工单，不实现接线、不启动 C3、不修改配置。C1 当前合格库存为 0，见 [C0 报告](C0_COLDSTART_DATA_AUDIT_20261206.md)。

## 本轮验证范围

静态调用链与测试源码审计，读取历史报告与目录存在性检查；未运行任何教师/Runtime/业务 worker 或写 Store 的测试，零网络/模型请求。未改生产代码、配置、测试、BIR/BCS、认证、coverage、导出标准；未跑全量双模及 D1/D2，不宣称本轮冻结审计重新通过。A0 的临时 fixture Store 执行偏差已单列披露，本项未重复。
