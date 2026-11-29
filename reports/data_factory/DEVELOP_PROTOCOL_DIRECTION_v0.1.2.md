# 协议方向调整开发报告 v0.1.2

日期：2026-11-29。基线 main `a21d8e4`；工作分支 `codex/protocol-body-assembly`。依据 [本轮提示词](../../docs/codex-prompts-protocol-direction-20261129.md)、[失败归因报告](./FAILURE_ATTRIBUTION_v0.1.2.md)、[旧 BIR Replay 设计](./BIR_REPLAY_EXPERIMENT_v0.1.2.md) 与当前源码增量开发。

**交付为未测试实现。** 本轮没有执行测试、Python import/编译检查、重放、教师 API、业务 worker、冷启动生成脚本或训练；没有产生训练数据，没有修改凭据/环境。仅查看源码/既有 JSON，写配置和代码，检查 Git 空白。没有新的成功率或实测改进结论。代码尚未提交、推送或合并。

## 1. 冻结范围

没有修改 Workspace、SearchRunner、PureExecution、worker、核心 Validator/lower/profile、Scorer 或原 workspace action/context schema。新协议仅位于实验适配层；进入 Runtime 的最终动作仍为原 workspace-0.1.2，最终 bundle 仍为 prototype-0.2。独立 VERIFY、可信 BCS hash、UNKNOWN/STALE 与 CLOSE 门槛保持。

[原提示词](../../prompts/workspace_action_v012.md) 删除了“教师不能自主生成 BIR”这一表达冲突；原 workspace-only 入口仍要求合法 bundle/ref，不会因文字变更接受新 envelope。新 body envelope 必须通过新增 AssemblyPolicy 接入；不宣称历史实验脚本已自动切换到新协议。

## 2. 配置完整性与明确不支持的任务

新增 [protocol_tasks_v012.json](../../configs/protocol_tasks_v012.json)：逐项引用原 20 单元定义，保持旧定义与结果文件不变。提供公共执行 profile、接口参数/局部符号/返回类型、确定性 BCS 构造输入、子契约、绑定中间接口及独立字面量 Oracle。

| 范围 | 配置状态（不是运行结果） |
|---|---|
| T1 整数列表求和及截断 | 原 BIR 循环/比较可表达；可信 BCS、接口摘要、sum/clamp 子接口及各自 Oracle；人工 body、Python 源及 Primitive DAG 均已写入 |
| T11 SKU 字符串成员判断 | 原 BIR foreach/eq 可表达；完整 BCS 与同 SKU 比较子接口/Oracle；人工 body、Python 与 Primitive DAG。明确限定已声明的精确 SKU 字符串列表 profile，不冒充任意 Batch 对象实现 |
| T8 百分比计算 | 既有有限 float Primitive 组合、明确 Python round 语义及 Oracle；round/clamp 子接口。原 BIR type/profile 不支持 float，**不构造伪造 float BCS**；仅 Primitive 路径 |
| T19/T20 lower/strip | 可信 str 接口及 BCS、独立 Unicode/空串/空白案例；现有 Primitive 路径。原 lower 无 str.lower/strip 调用 emitter，BIR 直接执行路径单列不支持 |
| T2–T7、T9/T10、T12–T18 | 配置中逐项 blocked：涉及 CLI/HTTP/文件/对象副作用、未明确对象协议/显示宽度/排序、或冻结执行域缺少切片/join/IP 能力。没有用 STR 假接口伪装成业务支持，也没有编造这些任务的 Oracle |

因此，本轮是 **5 个既有纯执行 profile 的配置补全，其中 2 个具备当前 BIR 对照条件；15 个仍明确阻塞**。不能声称 20 个真实任务均可执行。这个边界由冻结核心与原能力限制决定；补齐文件不等于已经通过验收。

原 T1/D1 的 gold 预期被保留为独立字面量（当前源 JSON 是 5 行，不沿用旧报告“6 行”的表述），并补充各子接口案例；其他 Oracle 也由人工声明，不从待测实现运行结果计算。T8 数值域与 T11 数据 profile 明确显示给教师，避免暗中改变任务定义。

## 3. 教师生成 body，工具组装 bundle

新增 [protocol_assembly.py](../../data_factory/protocol_assembly.py)、[body schema](../../schemas/protocol_body_v012.schema.json)、[完整响应 schema](../../schemas/protocol_action_v012.schema.json) 和 [新提示词](../../prompts/protocol_action_v012.md)。

流程：

1. 操作者接口声明 → trusted_interface 构造 BCS → 按现有 canonical digest 计算 bcs/function hash；这些值只由工具产生。
2. 教师得到白名单公共接口、符号和说明，不得到 Oracle、人工 body、Python 参考实现或审批白名单。
3. 教师可提交 `protocol-body-0.1.2` IMPLEMENT，params 只含 function/body。BCS、证据、source_map、hash 等字段在此 envelope 禁止；符号引用必须使用公共 BCS 的 ID。
4. assemble 复制冻结 BCS，确定性分配 op ID，使用空工具 source_map，调用原 shape 检查；不增加核心操作或类型。
5. AssemblyPolicy 转为原 workspace IMPLEMENT bundle；先记录原 ValidatorAdapter 静态报告，再交给原 Runtime 独立检查。静态 Validator 结果不能替代 VERIFY。
6. 允许沿用原 workspace 的其他动作与 Primitive DAG。子节点只依据可信父 subtask 模板/可见接口一致性解析契约，不给教师创建新审批权。

旧 bundle 示例仍可用于人工 replay；教师不能在 inline bundle 注入 source_map 证据或改可信 BCS。原 schema 没有放宽。新协议 schema 包含现有 workspace schema 的静态副本；后续 workspace schema 变化时需同步并检查，不能自动假定兼容。

## 4. 四臂与示例控制

新增 [protocol_suite.py](../../data_factory/protocol_suite.py)。四臂为：

1. manual_bir：操作者人工 body，经同一组装器形成 bundle；
2. python_to_bir：复用现有 reverse_translate.reverse，只取 BIR body；检查函数名、参数/返回接口与符号集合，不信任其自动推导 BCS 来替换操作者契约；
3. teacher_without_example：教师自主生成 body，无示例；
4. teacher_with_example：与上一臂相同，仅增加语法示例。

两道支持 BIR 的任务 × 四臂，共 8 个计划格。每题四臂共享契约、Oracle、base revision、预算上限与验收门槛。人工/Python 臂是控制组，不是教师成功样本；实际调用数可以不同，需如实记录。

[语法示例](../../examples/protocol-v012/body-example.json) 使用非评测 is_positive，不包含本配置任务的参考 body 或 gold。人工 replay body/Python 文件只在评估器侧读取，教师臂不会读取这些文件。

CLI 默认只规划。以后获准 local replay 时只运行人工/Python 控制组；两个教师臂如果没有显式注入 producer 则记录 NOT_RUN，不伪造教师回答。新增 [protocol_teacher.py](../../data_factory/protocol_teacher.py) 可在未来另获授权后注入既有 Client；构造默认拒绝 API，单次请求无重试、无付费回退，与 Runner 使用同一个预算 Store。未新增 live CLI，未调用该适配器。

## 5. 原始证据保存

每个 proposal 使用原 Store 的 raw 通道及内容寻址 artifacts，不增加 Runtime 数据库协议：

- `protocol-request:<sample_id>`：教师请求的 Context Slice；
- `protocol-proposal:<sample_id>`：原始 proposal（包括无效 JSON）、组装动作、示例开关、mode、解析/协议失败分类、Validator report_ref；
- `protocol-feedback:<sample_id>`：原 Runtime 事件、feedback、after snapshot 与前述记录的关联；
- Client 路径额外保存实际发送上下文（含完整响应 schema）、request hash 与 public response record ID，复用 Client 已有的“结构校验前保存公开响应”能力。保留原始公开输出，不保存 provider 私有 reasoning 字段或凭据。

合法 bundle 静态验证失败同样留 report；协议错误不被塞入业务错误。所有材料 `training_eligible=false`。Mock/人工与 real/http-fixture 的 provenance 分开，不把 Mock proposal 当真实教师响应。

## 6. 冷启动生成脚本（只准备，未生成）

新增 [protocol_coldstart.py](../../data_factory/protocol_coldstart.py)，支持：

- python_bir：复用逆向转译、组装与原 Validator；
- primitive_composition：操作者 DAG，经原 bind/prepare；
- state_action：读取实际记录的 Context/proposal/Runtime feedback 引用，保留 real/mock 来源；
- error_repair：操作者声明错误与修复 body，要求原 Validator 的结构门槛从非 PASS 改进到 PASS；不据此宣称业务正确。

[Primitive 清单](../../examples/protocol-v012/primitive-plans.json) 与 [修复夹具](../../examples/protocol-v012/repair-cases.json) 都是人工功能配置，不是教师样本。脚本默认只显示计划；生成必须配置 coldstart_generation_enabled=true，并显式传 --generate、新 output/root。输出仍为隔离候选材料，semantic=NOT_RUN、review=pending、正式导出关闭；不会调用 teacher、训练器或正式数据导出器。本轮未执行脚本，没有输出候选集或训练集。

## 7. 统计口径

quality 按臂统计，不能把人工 replay 与教师臂混合：

- 全部任务成功率：独立执行终局 PASS 数 / 全 20 项，并报告未测项数；
- 可执行任务成功率：同一臂成功数 / 该臂可执行任务集合。当前 BIR 臂分母为 2，跨实现路线配置分母为 5，必须区分；
- 协议错误率：解析/组装/schema/Validator enter_behavior FAIL 的 proposal 数 / 有公开 proposal 的次数；
- 业务错误率：独立执行产生反例的次数 / 真正执行且得到 PASS/FAIL 的 VERIFY 次数；未执行/超时 UNKNOWN 不当业务 FAIL；
- 全局配置阻塞率：20 项中未配置可执行 profile 的比例；另列 arm_route_block_rate，表明 Primitive-only 任务不参加 BIR 对照。

没有任何实际 run 时成功率/协议错误率/业务错误率返回 null，不报告 0%。配置集合比例是静态配置统计，不是实验效果。部分运行的“成功数/全部集合”须与覆盖率一起解释，未测项不作为负训练样本。

## 8. 用例与未来命令（本轮全部未运行）

新增 [test_protocol_direction_v012.py](../../tests/test_protocol_direction_v012.py) 16 个测试方法：20 项完整分类、子接口/Oracle/hash、一致 BCS、浮点能力边界、拒绝证据修改、双 schema、示例与 gold 隔离、四臂一致性、原始无效提案与 Validator 留档、统计分母、默认不生成、API 默认禁止、Python 逆向和人工 replay 完整链路。

以下只有在之后允许验收时执行：

```bash
# CPython 3.12，仓库根目录；第一条中的 replay 测试会实际运行纯 worker
.venv-df/bin/python -B -m unittest tests.test_protocol_direction_v012 -v
.venv-df/bin/python -B -m unittest tests.test_bir_replay_v012 -v
.venv-df/bin/python -B -m unittest discover -s tests -v
.venv-df/bin/python -B -O -m unittest discover -s tests -v
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
```

规划入口（同样未运行）：

```bash
.venv-df/bin/python -B -m data_factory.protocol_suite
.venv-df/bin/python -B -m data_factory.protocol_coldstart
```

以后单独获准本地重放时：复制 [新配置](../../configs/protocol_direction_v012.json) 到新文件，将 local_replay_enabled 与 execution_enabled 设为 true，保持 network_enabled/formal_export_enabled 为 false，再运行：

```bash
.venv-df/bin/python -B -m data_factory.protocol_suite \
  --run-local --allow-execution --config /tmp/protocol-local.json \
  --root /tmp/protocol-local-store --run-id protocol-local-01
```

未来获准生成隔离候选时，另复制配置，将 coldstart_generation_enabled 设为 true，使用新文件名：

```bash
.venv-df/bin/python -B -m data_factory.protocol_coldstart --generate \
  --config /tmp/protocol-candidates.json --root /tmp/protocol-local-store \
  --output /tmp/protocol-candidates-01.jsonl \
  --kinds python_bir primitive_composition state_action error_repair
```

上述生成命令会执行静态转译/校验并写候选材料，因此本轮没有执行。真实教师实验仍需另行授权及注入 producer，不提供自动启用学校 API 的命令。

## 9. 未测试实现、Mock 与未完成边界

- 本轮全部代码/配置都是未测试实现，没有语法、运行或回归通过声明；旧报告已有测试数字不可移用。
- 人工 body/Python/Primitive/修复配置属于控制夹具；即使未来通过，也不能证明教师能力。
- 没有补齐冻结域之外 15 题的 Oracle，也没有绕过这类阻塞。BCS 输入完整不等于当前 lower 支持其实现；float 等边界显式保留。
- 当前两个 BIR 对照都是开发 profile，不是 holdout 泛化结果；保留集、旧实验和旧配置文件未改。
- body 协议适配是显式注入，没有改所有历史脚本、没有自动替换任何正在跑的实验。
- 原 worker 的隔离限制保持；本地资源限制/audit hook 仍不是任意不可信代码的内核沙箱。
