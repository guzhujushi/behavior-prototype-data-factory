# P0 工程缺陷修复（未运行验收）

日期：2026-11-29。本轮只读取源码、规格与既有报告，修改代码、夹具和测试用例，检查 Git 差异及空白。没有运行测试、import/编译检查、业务 worker、冷启动生成器或模型 API；没有生成候选数据或训练数据。以下是实现说明，不是实测通过结论。

依据：[方向文档](DEVELOP_PROTOCOL_DIRECTION_v0.1.2.md)、[失败归因](FAILURE_ATTRIBUTION_v0.1.2.md)、[Runtime 报告](RUNTIME_FIX_REPORT_v0.1.2.md)、[既有测试报告](TEST_REPORT.md)、[最近 CLOSE 验收报告](acceptance-2026-11-28-fix-close-escape-hatch/REPORT.md)及[延时复测](acceptance-2026-11-28-close-timeout-360/REPORT.md)。同时核对仓库上层 Core、Python Profile 和 Runtime 规格，尤其 Runtime 的身份/事务边界、最小失败记录和 UNKNOWN 分类。既有测试数字不代表本轮代码通过。

## Task 1：身份与恢复

- [SearchRunner](../../data_factory/runner_v012.py) 的运行签名新增 identity_version=2 与完整 run_id。上层四臂入口已有 run/task/arm 前缀；策略 fingerprint 固定模型、endpoint、generation、示例和契约。样本 ID 使用完整 SHA-256，纳入运行签名、父 revision、候选序号和调用序号，不再仅用不含 run_id 的配置签名。
- Client request hash 继续固定模型、endpoint、prompt、schema、sample、seed 和 generation，新增 response_contract_version=2；HTTP attempt 使用数据库 ledger 序号。缓存结果与错误的公共响应均有可追溯 ID。
- 同一 run ID 改输入、模型、策略或代码仍拒绝 resume，要求新 run ID；不自动迁移旧 checkpoint，不修改历史文件。旧证据可继续保留和读取。
- 崩溃发生在 event append 后、checkpoint CAS 前时，恢复已落盘事件并审计 hash，恢复对应动作和成本；没有已落盘事件则保持 INTERRUPTED，已预留调用预算不返还。
- AssemblyPolicy 重复处理相同样本时复用首次 proposal/response/Validator 证据，不重新计时制造冲突。历史 M3 步记录和公共记录构造保留首次 creation time；M3 恢复保留首次已落盘 latency，其他内容不一致仍拒绝。逆向补丁验证记录按 proposal、域/写权限和 Validator versions 分区，相同候选复用首次验证结果，避免 seconds 不同导致冲突。
- 旧 Mock replay event ID 改为完整事件内容摘要，覆盖 candidate 集合和预算；旧教师 Policy 的模型路由 fingerprint 进入 M3 签名。新 M3 样本/任务 ID 同样使用完整摘要，run 记录标明 identity_version=2；旧版样本格式仍可由 verify_run 识别。
- Store 的 immutable 冲突检查保留，报错增加 channel、ID 和双方 hash。未覆盖不可变记录、未关闭校验、未丢弃旧数据。

## Task 2：反馈链

[公共错误封装](../../data_factory/common/feedback.py) 保留 stage、category、reason、error_type 与可得 details，结构/schema 错误可携带字段、实际值、期望和约束。原始 proposal 通过 artifact 关联；AssemblyPolicy 使用专门 ProposalError 传递诊断，不再统一抛出泛化 ValueError。

- Client 在解析内容和检查 finish_reason 前保存公开 content、公开 tool arguments、refusal、finish_reason；不保存 provider reasoning 字段。schema/JSON 失败保留 request/public-response 引用及具体原因。协议错误、配置预算阻塞、基础设施错误分别标记。
- Shape Checker 只增强诊断，不改变接受语法：实际结构、所需 keys、表达式 arity、operator、指令节点和相关字段。Validator 报告继续保留 SCHEMA 错误的 details。
- ValidatorAdapter 不再裁掉 message、function、node、expected、observed、next_action 等静态诊断。UNKNOWN 原因和修复线索可传入教师。
- Workspace 的 IMPLEMENT 失败保留完整 preparation/validation，而非只留 reason；VERIFY 区分真正执行的业务 FAIL、配置/执行问题与合理 UNKNOWN。worker 超时不公开异常携带的输入/输出，避免泄露私有案例。
- SearchRunner 在 schema/assembly 阶段失败后也保留教师可见历史，下一步 Context Slice 包含 last_failed_candidate，包含实际候选及诊断。修复分支可以继续进入有限搜索；硬门槛和总预算保持。
- 静态语义错误单独分类。原协议质量指标按既有定义仍包含 Validator enter_behavior FAIL，另列 static_semantic_errors，避免更改历史统计含义。

静态约束的 expected 不是业务 Oracle。没有把 gold、私有案例输入或期望业务结果加入教师上下文；不可取得的信息不补造。独立验证、UNKNOWN/STALE 和 CLOSE 的验收门槛保持。

## Task 3：冷启动生成

根因来自原 contains_sku 修复夹具：冻结 Validator 对精确列表输入域只支持 list[int]，字符串列表会触发 TYPE.INPUT UNKNOWN。因此原“修复后 PASS”要求在该夹具上不可达，方向文档中“配置具备接口”和“当前 Validator 可进入执行”必须区别。

[修复夹具](../../examples/protocol-v012/repair-cases.json) 改用 order_total 的整数列表接口，错误 body 明确引用不存在的符号。生成器要求错误侧 enter_behavior=FAIL，且出现预期 REF.SCOPE 规则；修复侧必须 enter_behavior=PASS。其他 UNKNOWN 不当作已修复，final_acceptance 不改成 PASS；仍需未来授权后的独立业务验证和人工审核。

[生成器](../../data_factory/protocol_coldstart.py) 按 kind/task、单个历史 event 或单个 repair case 隔离。失败输出 FAILED 记录及具体原因，继续其他条目；缺材料记录 SKIPPED。每条输出携带 unit、generation_id、status，并 flush/fsync，末尾报告真实 GENERATED/FAILED/SKIPPED 数量。

显式生成仍需原 offline config/root/output 门槛。未来授权生成时，同一命令增加 `--resume` 可续写完整 checkpoint，跳过包括失败在内的已处理 unit。输入、夹具、关键生成代码或记录集合改变时要求新输出。无末尾换行的损坏/部分写入不被静默截断；保留该输出，选择新输出恢复。失败条目修复后应使用新输出，不重写历史。

所有正常候选仍 semantic=NOT_RUN、review=pending、training_eligible=false、formal_export_enabled=false。FAILED/SKIPPED 是生成诊断，不是训练正负样本。默认 CLI 仍只显示计划。

## 待未来授权验收

新增 [11 个回归用例](../../tests/test_p0_engineering_repairs.py)：跨运行 ID 与幂等恢复、不可变冲突、schema 失败传入下一教师决策、event/checkpoint 崩溃窗口、Shape/schema 具体诊断、截断公开输出与 reasoning 隔离、Assembly 幂等、修复夹具的真实静态改进、单条失败隔离、生成续写与数量统计。均未执行。

后续应在 CPython 3.12 环境执行新增用例及已有 protocol/workspace/Client 回归；涉及已有本地 worker 的用例也需要届时允许执行。本轮没有执行这些命令，也没有运行生成器来验证新样本数量。
