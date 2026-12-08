# 门3：B2 正式安装机制具体实施范围（2026-12-08，待独立范围确认）

结论：现有 B2 只有 M1/M2/M4/M6 的方向，缺具体数据格式、受信入口与逐项验收工单。本文件将其收敛为可评审的实施范围。**尚未实施，不是机制验收通过，也不授予任何 Primitive 准入或实际安装权限。** B3.1–B3.4 沿用既有工单规划，必须独立确认范围，不能由“先打通门3”的排期决定推导批准。

依据：[TODO.md](../../TODO.md) C1 门3原文“B2（M1/M2/M4/M6，须工单批准）与 B3（B3.1–B3.4，须范围审批）实现”“本决定不等同于批准”。本次用户要求“先按照TODO.md里面的门1和门3晋升证据和安装机制”，具体批准范围已发问，尚无答复时不在生产代码中推定其包含全部 B2/B3。

## 1. 已核实的当前接口与缺口

| 事实 | 文件、符号、原文 |
|---|---|
| 完整性与候选身份混在一起 | [stateful_certification.py](../../behavior_proto/stateful_certification.py) `check_completeness`：`record['admitted'] is not False`、`candidate identity/admission boundary differs` |
| 正式统一入口只有现有种子策略 | [primitive_semantics.py](../../behavior_proto/primitive_semantics.py) `certify`：`if ref in NATIVE_TARGETS:`、`if pin is None or ref not in SOURCES:`；非种子返回 `no reviewed semantic expansion` |
| native 边界不能借机放宽 | 同文件 `certify_native`：`semantic['effects'] or semantic['obligations']`、`native contract outside reviewed binding boundary` |
| P4.2 已规定记录分离及稳定引用 | [P4.2](P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md) §2.1：“证据文件已经被修改、但安装记录仍然引用原来的文件路径并继续获得 PASS”是禁止情形 |
| B2 工程不能解决完整状态语义 | [能力审查](P42_CAPABILITY_AUDIT_20261205.md) §6 M2：“不得让 stateful 分派直接因卷宗完整给正式 PASS”；M7 正例 BLOCKED |

## 2. M1：记录、授权与摘要

拟新增独立生命周期模块及单独测试，不改冻结 wire、版本、历史卷宗或种子内容。建议采用 P4.2 §2.1 的证据、准入决定、撤销、安装四类记录；具体文件名在实现时确定并写进实现报告。

- Evidence：不可变版本，稳定 ID、内容摘要及证据等级/范围；完整性验证与候选身份验证分别调用。历史卷宗 `admitted=false` 原样保留。
- Admission：不可变记录，记录 ID、Primitive/契约身份、证据 ID/摘要、允许输入域/效果/环境、决定来源与原文引用。模型 JSON、候选晋升记录和 `active=true` 不能构造有效用户授权。
- Revocation：追加事件，钉住所撤销的准入 ID/摘要；授权查询每次读取当前撤销集合，不依赖历史缓存。
- Installation：版本化安装记录，固定 `primitive_id`、`contract_version`、`certification_strategy`、证据/准入/契约/Provider/效果策略/输入域 ID 及摘要、依赖与 active/inactive 状态。路径仅用于取字节，不能作为摘要替代。
- 受信入口显式注入经过操作员审核的决定来源及根目录；不把模型字段 `reviewer=user` 当真实性证明。隔离测试数据只能进入临时 registry；不向正式目录写测试准入。
- 安装构建先完整校验再原子发布，任何缺引用、摘要变化、撤销、范围不符均失败关闭；重复相同事务幂等，冲突同 ID 拒绝。路径越界、符号链接逃逸及无效 JSON 不能被当作合法依赖。

`check_completeness` 拆分须保留替代门禁：候选专用检查仍拒绝假称准入的候选；正式安装授权检查必须读取独立有效 Admission。不得只删除原判断。

## 3. M2：统一认证分派

在既有 `certify()` 扩展显式 registry/context 参数，默认缺省保持现有种子兼容；未安装的非种子继续 UNKNOWN。有显式安装记录时先验证当前有效性再分派；失效记录不得回退到种子路径绕过撤销。

认证策略名字只表示证明方式；未知策略、缺证明字段或不支持的范围均 UNKNOWN。Stateful 策略在 B3 语义和正式证据未满足时必须保留 UNKNOWN，不能直接调用历史演示函数得到正式 PASS。保留 `(verdict, proof)`，明确 scope、证据等级、假设、义务、各子检查与最终状态，不能用统一布尔 PASS 抹去缺口。

## 4. M4：正常调用、身份与撤销的可隔离接线

仅凭名字命中 catalog 不产生正式 call；通过受信解析身份、契约/Provider/源与 bundle 摘要及节点凭据关联安装记录。未安装候选仍走 unsupported/UNKNOWN。绑定、认证、Validator 的每次新调用共享同一当前有效性查询。

先实现可隔离授权、身份及拒绝路径；涉及对象状态推进与跨调用义务的正式正例由 B3.4 负责集成。停用、撤销或证据变动后，旧 proof、旧 bundle、缓存和恢复不能支持新绑定。已运行任务、已逃逸对象及跨进程撤销的完整工作流保持未解决，不在本工单声称完成。

## 5. M6：生命周期不变量与发布守卫

完成数据/源码/pins 摘要及状态不变量检查；测试迁移不得更改冻结种子、降低 native 门禁或放宽独立证据与 coverage。守卫应检查正式数据中的有效引用，不能仅检查 JSON 字段齐全。

隔离机制测试通过只能报告工程机制可用；发布守卫不得凭测试 fixture 为正式候选填 active 安装。B3 和独立准入未完成时，正式 stateful 正例仍 BLOCKED。

## 6. 具体验收矩阵

| 项 | 必须验证 |
|---|---|
| M1 | 候选与完整性分离；无授权、伪造来源、范围不符、缺文件、摘要篡改、路径越界、同 ID 冲突拒绝；原子失败与幂等；历史卷宗不变 |
| M2 | 现有两策略兼容；未知策略/缺安装/失效安装 UNKNOWN；完整演示卷宗不得变正式 PASS；scope/义务不丢 |
| M4 | 正常 call 的身份与节点绑定；伪装函数/错节点/错源和 bundle 拒绝；撤销但 active 仍拒绝；旧缓存不复活；unsupported 不绕过 |
| M6 | 契约/Provider/域/效果策略变化失效；缺摘要和陈旧快照拒绝；正式数据无测试授权；旧无状态路径回归 |
| 端到端负对照 | 移除授权检查、替换依赖摘要、强行复用旧缓存时，测试必须检测出错误放行；不靠修改生产数据完成反例 |
| 项目验收 | 全量常模与 -O 完整通过；D1 10、D2 6 及目录 Oracle 6 分别计数；冻结检查零违规，唯一既有 DF_T21 跳过单列 |

## 7. 与 B3 的依赖和交付顺序

先 M1 数据与授权，再 M2 分派，再 M4 拒绝接线和 M6 守卫，逐步定向验证；B2 一项完成全量验收再提交。B3.1–B3.4 仍按 [既有工单](B3_WORK_ORDER_PLAN_20261206.md) 串行实施、分别验收，各 V01–V18 继续追踪；不因 B2 通过承诺完整门3通过。

B3.1 的账本不依赖具体候选准入；B3.4 的生产接线依赖 B2 真实接口。B2/B3 全部通过后还必须独立核对门1证据与门2用户准入，不自动触发正式安装或 C1 批量建设。

## 对 BIR/BCS 机制的改动、测试改动

本文件只是具体范围提案，实际改动均为零。未改代码/Schema/配置/测试/历史卷宗/准入/安装数据，未跑本工单 unittest 或冻结审计；本表是待执行验收矩阵，不能作为测试结果。没有批准正式协议变化、Primitive 准入、实际安装或正式训练导出。

## 后续记录（2026-12-08）

TODO 最新记录已批准本具体范围及 B3 范围；本文件前述“待范围确认”为形成时的历史状态，保留不改写。
B2 当前批准范围实现与真实验收见 [实现报告](GATE3_B2_IMPLEMENTATION_20261208.md)。
B3 仍按子工单串行推进，不因 B2 通过预先勾选。
