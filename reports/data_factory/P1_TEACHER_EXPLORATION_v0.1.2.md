# P1 教师主动探索实现报告（未运行验收）

日期：2026-11-29。继承工作区 P0 修改，按 Task 4 → 5 → 6 → 7 实现。本轮没有执行测试、import/编译检查、工具调用演练、Python 转译、业务 worker、候选生成或模型 API；只编辑代码、配置、文档和测试，并检查差异/空白。没有训练数据、成功率或实测能力提升结论；未提交或推送。

完整接口与接入说明见 [teacher-exploration-v012.md](../../docs/teacher-exploration-v012.md)。[P0 报告](P0_ENGINEERING_REPAIRS_v0.1.2.md) 仍单独保留。

## Task 4：Schema 分离

新增 [teacher_schema.py](../../data_factory/teacher_schema.py)，由原 [schema loader](../../data_factory/common/schema.py) 注册六个 Schema 名：TeacherToolCall、TeacherToolResult、PrimitiveSuggestion、BIRBody、WorkspaceAction 及教师响应 oneOf。

类别使用 kind discriminator，根对象关闭，工具名称/参数、结果 data 逐工具分支。TeacherToolResult 不属于教师响应，教师不能借输出声称工具观察或审批已经发生。WorkspaceAction 的 action 继续复用旧 Workspace/protocol-body envelope，不增加 Runtime 动作。

BIR 定义动态来自 STATEMENTS、OPS、EXPRESSION_OPS、BUILTINS、Profile，DAG 值引用定义直接复用原 Workspace Schema。覆盖递归表达式/语句、arity、Profile 类型；validate_body 进一步按可信 BCS 限制真实 symbol IDs，之后仍经过原 Shape/Resolver/Validator。原 protocol_body/protocol_action 通过 loader 加载时也使用该 body 定义，未维护第二份静态操作表。

未来类型建议用显式 proposed_type 字段保留为建议，不扩展 BIR 语义。原静态 JSON envelope 文件不是新递归语法的权威快照，调用方须使用公共 loader。

## Task 5：11 个工具

新增 [teacher_tools.py](../../data_factory/teacher_tools.py)：list_bir_capabilities、get_bir_reference、inspect_interface、search_primitives、inspect_primitive、validate_body、validate_primitive_plan、get_diagnostics、get_task_context、get_task_fact、translate_python_candidate。

每项有关闭参数 Schema、工具结果分支、explore:* 权限、2/5 秒期限、1/3 成本单位及明确 OK/FAIL/UNKNOWN 语义。复用完整 BM25 目录、PureExecution.bind/prepare、Assembler、ValidatorAdapter、原静态转译和 Store。get_diagnostics 按 scope 查询自身候选/观察和已可见正式动作，长诊断支持分页，不开放任意 artifact/path 读取。

接口检查和搜索只暴露公共签名/契约/effects/provider 版本与兼容性，不暴露私有审批白名单、隐藏 Oracle、参考实现文件或凭据。可见节点缺少可信接口时如实报告不可用；不因缺契约而阻止读取其已获准公共上下文。

预校验使用隔离的假设绑定和禁执行的 executor，不写正式 BIND/IMPLEMENT/VERIFY。事实查询复用已注册且获准的 QueryRegistry，返回 Observation、来源与 revision；必须再经过正式 REQUIRE/CLARIFY 和 Workspace 合并。Python 只静态转译，不执行候选模块/函数，不加载其声明的第三方 provider。

## Task 6：轻量 Harness

新增 [teacher_harness.py](../../data_factory/teacher_harness.py)，作为 AssemblyPolicy 的内侧 producer；不重写 Workspace Runtime。教师可多轮读工具、提交候选、预校验、查看诊断和修复，最终只能经 WorkspaceAction 返回一个正式动作。repair_of 可关联原失败候选；声明候选或静态 PASS 都不推进 Workspace。

[ExplorationClient](../../data_factory/teacher_client.py) 复用 Client transport、ledger、cache 和公开输出记录。支持原生 tools 定义与 call_id/role=tool 消息配对；Provider 拒绝格式时可在下一次明确预算轮次切换到独立结构化工具协议，无内部重试/付费回退。该选定格式随 checkpoint 恢复。[提示词](../../prompts/teacher_exploration_v012.md) 先解释工具和提交边界，不要求教师背诵 BIR，不引入学生 Skill Library。

预算分别覆盖模型请求、工具次数/成本、Token、时间/单请求期限、候选、建议和 transcript 大小。调用前落盘预留，中断不退款。缺失 usage 计入保守预留并单列；已知实际 Token 超预算则停止，不继续提交动作。单请求有输出 Token cap，但没有声称能事先精确预测所有 Provider 的输入 Token 或计费。

同样本、Context、策略/代码/Schema/配置指纹形成稳定 namespace。模型公开提案、响应 metadata、wire receipt、工具请求/观察、候选、失败、建议和 checkpoint 均可追踪；拒答/坏 JSON 仍保留公开记录，敏感信息不得落盘。已完成恢复不重调模型；中断模型请求保留消耗，已落盘工具观察可恢复而不重复查询。

SearchRunner 额外保留 exploration_counts，并在结果单列 exploration_model_calls、exploration_tool_calls、exploration_candidates；原 calls 继续代表正式决策数。默认配置 [teacher_exploration_v012.json](../../configs/teacher_exploration_v012.json) 禁网络/执行/导出。旧入口不自动启用新 Harness，接入方式为显式注入。

## Task 7：Primitive 建议

新增 [teacher_suggestions.py](../../data_factory/teacher_suggestions.py)。建议必须包含功能/场景、候选签名、requires/ensures/effects、适用范围、既有库不足原因、可能 provider、验证方法和关联任务/失败。related_task 必须可见，related_failures 只能引用本 scope 实际观察到的失败。

按规范化内容摘要去重，关联另存 occurrence；这不是一般语义等价算法。支持域内建议转换为既有 primitive_proposal，复用 Ingest、排除表、Candidate 池及审核晋升流程；不支持的未来类型保留 Suggestion 和具体阻塞原因，不伪造兼容类型。不会调用审核/晋升，不修改冻结 Catalog，不注册 provider。所有建议结果 approval=pending、available_for_bind=false，不因提出建议就能 BIND。

## 回归用例与边界

新增 [20 个用例](../../tests/test_teacher_exploration_v012.py)，均未执行：关闭协议/禁止伪造结果、核心语法/arity 一致、接口与私有信息隔离、全库搜索但不授权绑定、错误符号及诊断范围、权限/超时/幂等、业务观察须正式合并、预校验不安装实现、修复后正式提交、模型/工具/候选预算、工具观察崩溃恢复、DAG 前向引用、Python 不执行模块代码、建议去重/不晋升、未来类型保留、原生消息配对/transport fixture、显式预算的格式回退、默认禁止 live。

还需要未来获准后在 CPython 3.12、POSIX 主线程中执行新增用例及既有 P0、protocol、workspace、Client/Primitive 回归。本轮未进行语法或运行验收。

期限实现 [teacher_deadline.py](../../data_factory/teacher_deadline.py) 使用 POSIX 主线程信号；不支持的环境或已有 alarm 返回未执行诊断，不启后台线程后假称任务已经终止。真实 Provider 的原生协议兼容性和工具超时表现尚未实测。静态 PASS、Mock 流程和未来有限案例 PASS 的证据范围分别保留，不能互相替代。
