# 门3 B2：安装生命周期工程机制（2026-12-08）

结论：B2 已实现证据/准入/安装记录分离、候选检查拆分、显式认证分派、调用凭据、实时撤销、版本失效及发布守卫。**B2 批准范围内工程验收通过。** B3.1–B3.4 未在本报告中实现；有状态正式正例保持 UNKNOWN，M7 保持 BLOCKED，没有任何新候选正式准入或实际安装。本轮记录只在测试临时目录生成，不写正式安装数据。

## 1. 改动清单与证据

| 工单部分 | 实现与原文证据 |
|---|---|
| M1 记录分离 | [installation.py](../../behavior_proto/installation.py) `InstallationRegistry.put`：`Persist immutable evidence only; this does not authorize or install it`；objects 存 evidence/admission/contract/provider/effect_policy/input_domain，versions 存不可变安装版本，current 是受控当前版本指针，revocations 是追加撤销。`install` 在 `BEGIN IMMEDIATE` 内完整 `_check` 后才写版本及指针；同 ID 冲突拒绝。 |
| M1 信任根及范围 | 同文件 `_check`：`admission not authorized by external trust root`、`admission references or scope differ`。根目录由受信调用者显式选择，准入摘要 allowlist 由受信应用侧注入；模型 JSON 的 reviewer/decision 字段不能授权自己。安装记录同时钉住契约、Provider、证据、域及效果策略，scope 绑定环境和域/策略摘要，证据等级须满足 admission.minimum_levels。 |
| M1 完整性/候选边界分离 | [stateful_certification.py](../../behavior_proto/stateful_certification.py) `check_completeness` 仅核对 `record['catalog']['id'] != ref`，不再把 admitted=false 当作完整性；新增 `check_candidate` 仍要求 `record['admitted'] is not False` 时拒绝。`check_dossier` 调用候选检查，历史演示边界继续有效，正式授权只来自独立 registry。 |
| M2 统一分派 | [primitive_semantics.py](../../behavior_proto/primitive_semantics.py) `certify` 新增可选 registry/call/node/bundle_digest/source_digest；安装有效后校验 current catalog/provider 并核对策略，native/semantic_expansion 复用原认证；stateful 返回 `stateful protocol consumer/evidence not established`，不借历史演示 PASS 升级。UNKNOWN 的 proof.formal=false。 |
| M4 调用身份 | [installation.py](../../behavior_proto/installation.py) `bind_call`：`call identity not authorized by external resolver`；只有外部受信解析器批准的精确 source/bundle/node/Primitive/installation 摘要映射能生成进程内 InstalledCall。`check_call` 拒绝模型字典、无 token 实例、错节点、错 source/bundle 和旧安装版本。此层不宣称已实现 B3.4 的自动 Translator 路由或对象状态语义。 |
| M4 实际消费者 | [primitive.py](../../behavior_proto/primitive.py) `link_primitives` 在显式 registry 存在匹配安装时先校验 call 和当前授权；[validator.py](../../behavior_proto/validator.py) `FunctionCheck.expression` 的正常 call 路径实际消费上述检查，并将 registry/calls 传入子 FunctionCheck；显式 registry 中的失效安装不回退到种子或历史演示路线。新字段只在 Python API/验证上下文，不进 wire。 |
| M4 Adapter/恢复 | [data_factory/adapters/validator.py](../../data_factory/adapters/validator.py) `ValidatorAdapter.check` 将 installation_registry/installation_calls 传入真实 validate；新验证每次读取当前状态，而不缓存历史 PASS。正常路径和 Adapter 的撤销反例均检查报告/版本变化。 |
| M6 撤销/缓存/发布守卫 | [installation.py](../../behavior_proto/installation.py) `resolve`：`Fresh coherent read; no cached PASS survives a revoke or byte change`；`state_digest` 对所有记录、当前指针、撤销、外部 allowlist 与 isolated 模式求摘要；Validator 将其纳入版本键。`release_guard` 同时检查当前引用、认证策略和现有种子认证；isolated、失效、未知策略/状态语义不出正式 PASS。 |

安装记录采用显式根下 SQLite 事务而非新增核心 wire/schema 或重写冻结 JSON。每个证据类独立存储、内容寻址引用，安装只是引用它们，不重复定义契约。路径不能由证据引用拼接访问文件，根和数据库符号链接拒绝；记录来源由操作员审核并提供 allowlist。本工单没有实现自动从自然语言聊天提取用户准入决定的功能。

## 2. 验收数据

| 检查 | 当前结果 |
|---|---|
| 首轮新测试 | 19 项：18 通过、1 错误；新测试使用了不存在的 rule 字段，修正为实际 rule_id；不是放宽断言 |
| 扩展定向 | 24/24，20.219 秒 |
| 发布守卫/等级补查后的定向 | 26/26，21.987 秒；最终小补丁由随后全量双模覆盖 |
| 全量常模 | 497 项，1005.339 秒，OK (skipped=1)，退出 0 |
| 全量 -O | 497 项，1015.958 秒，OK (skipped=1)，退出 0 |
| D1 独立套件 | 10/10，30.953 秒，退出 0 |
| D2 独立套件 | 6/6，16.277 秒 |
| d1-d2 目录发现 | 6/6；与独立 D1/D2 分别计数 |
| 冻结审计 | 最终全量含冻结检查，0 违规；未运行过期 verify_release.py |

全量发现数由 471 增至 497，差额为本轮新增 26 项；唯一跳过仍为 DF_T21（未安装 datasets/pyarrow）。最终代码文件哈希逐项与 [implementation-manifest.json](gate3-b2-20261208/implementation-manifest.json) 相符。

原始日志保存在 [checks/](gate3-b2-20261208/checks/)。发布守卫复核前启动的双模因需要补充检查主动中断，退出 130，日志保留 interrupted-*，**不计通过**；最终双模重新完整执行，不能混用前一轮的部分结果。

## 3. 测试改动清单

新增 [test_installation_lifecycle.py](../../tests/test_installation_lifecycle.py) `LifecycleTests` 共 26 项。覆盖不可变/幂等、无外部授权不发布、依赖或版本篡改、契约/域/策略/Provider/环境/等级、撤销但 active、停用/前驱/冲突、旧版本与错节点/源/bundle/token、isolated 拒绝正式认证、stateful 保守 UNKNOWN、种子与 native 门禁兼容、正常 Validator/Adapter 真正消费及重放失效、候选边界拆分。负对照通过 mock 仅在临时测试对象中移除授权检查或复用缓存，确认原来会拒绝的情形被错误放行，证明检查可检测这些变异；生产检查恢复后再次拒绝。

没有修改已有测试、没有新增跳过、没有删除或放宽断言。新测试中包括源含试点名的历史卷宗引用，仅用于核对历史兼容；新增生产模块无试点名或按候选特判。测试准入和 Provider 证据均是机制 fixture，不是真实用户准入、独立业务证据或生产安装。本报告的数字不增加候选晋升、可信任务、真实教师轨迹或正式导出数量。

## 4. 对 BIR/BCS 机制的改动

BIR v0.2 / BCS v0.1 / Primitive v0.2 wire、版本常量、coverage 和聚合标准均未修改。Validator 增加显式可选安装上下文及正常 call 的门禁消费，原默认无 registry 的受信种子兼容路径保留；native 的 effects/obligations/契约限制原样保留。实施文件摘要新增 installation.py，防止新实现变动后旧验证证据继承。

历史卷宗的 admitted=false、原认证等级与 missing、种子 catalog/provider/pins、正式网络/付费/导出配置均未修改。没有执行源文件或 Provider 来构造静态证明，没有污染 H1–H20 或冻结 20 开发任务。

## 5. 未完成范围与下一项

- 当前有状态分派只做正式门禁和失败关闭；完整 protocol consumer、状态/别名/控制流及义务仍须 B3.1–B3.4 串行完成。
- 调用身份依赖外部受信 resolver 批准的 source/bundle/node 映射；本轮不从模型提供的 Primitive 名称自动建立真实 Python 身份。Translator 的状态语义正式接线属于 B3.4。
- 对正在运行/已逃逸对象、跨进程执行的完整撤销工作流未实现；本轮确保每次新解析、新认证、新绑定与验证重放检查当前授权。
- 门1按 TODO 随后继续，门2仍需用户逐卷准入；没有实际新候选正式安装，本工单通过也不能宣称门3全部完成或 M7 正例解除。
