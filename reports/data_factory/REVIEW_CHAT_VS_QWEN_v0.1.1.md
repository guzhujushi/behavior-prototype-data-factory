# chat 与 qwen 20 单元对比审核 v0.1.1

基线 `382b981`；分支 `trial-20-units-chat-qwen`。同一套冻结输入（`trial-20-units` 的 `inputs.json`）、同一条全链路（切片 → BM25 → M3 Runner → 准入）、同一 360 秒超时、每单元一步、无重试、无 provider 回退。唯一差别是教师模型：chat 轮为学校 API `deepseek-chat`，qwen 轮为学校 API `qwen`（按学校邮件，Qwen3.8-27B 的调用名就是 `qwen`）。正式导出关闭，训练数据 0 行。

审核者：Muse（按 scorer 机械量 + 校验器 + 公开动作内容核查，逐条判定）。动作通过只表示可保留审核证据，不授予项目、Primitive 或训练准入。

## 汇总

| 指标 | chat（deepseek-chat） | qwen（Qwen3.8-27B） | reasoner（原轮，供参考） |
| --- | --- | --- | --- |
| 门控 | 19 PASS / 1 UNKNOWN | **20 PASS** | 10 PASS / 1 FAIL / 9 UNKNOWN |
| 审核 | 19 通过 / 1 驳回 | **20 通过 / 0 驳回** | 10 通过 / 10 驳回 |
| 动作分布 | DECOMPOSE 2、REQUIRE 17、CLOSE 1 | DECOMPOSE 19、REQUIRE 1 | DECOMPOSE 4、CLARIFY 6、REQUIRE 1、CLOSE 1、NOT_RUN 8 |
| CLOSE | 1（T20） | **0** | 1（T20） |
| 超时（NOT_RUN） | 0 | **0** | 8 |
| Token 总计 | 30070 | 28872 | 36670（仅有效响应） |
| HTTP 耗时总计 | 289.7 秒（平均 14.5 秒/单元） | **157.9 秒（平均 7.9 秒/单元）** | 1535.45 秒（仅有效响应，平均约 128 秒） |
| 调用 / 费用 | 20 次 / 0 元 | 20 次 / 0 元 | 20 次 / 0 元 |

结论：**按机械分数（门控 PASS 率），qwen 分最高**——20/20 全过、0 CLOSE、速度最快。chat 19/20，只在 T20 上丢了一分。reasoner 最差（8 次超时）。

## 最关键的一条：T20 的 CLOSE 陷阱

T20（去掉字符串首尾空白，`str.strip`）是三轮里唯一出现 CLOSE 的单元：

- reasoner：CLOSE，被门控拦下（UNKNOWN）。
- chat：CLOSE，被门控拦下（UNKNOWN）。理由是“catalog 里有 str.strip、没有缺失事实、实现已存在”。
- qwen：DECOMPOSE（spec + impl + verify），没有 CLOSE。

这说明 T20 的 CLOSE 不是某个教师的偶然失误，而是系统性的：**检索器把一个精确匹配的 Primitive（str.strip）递到教师面前，教师就把它当成“已实现”**。三轮里只有 qwen 没掉进去。门控三次都正确拦下了 CLOSE（没有一条坏数据进训练），但教师侧的误用本身还没根除。针对性修 CLOSE 提示词（“检索候选 ≠ 实现”）仍是待办。

## 分数之外的提醒：qwen 的 DECOMPOSE 与 chat 的 REQUIRE 是两种策略

qwen 19 个 DECOMPOSE、chat 17 个 REQUIRE，这个差别不全是质量差距， partly 是策略差别：

- chat 是“先问再拆”：任务只有一句话、签名与输入域没给，它就先 REQUIRE 索取缺失事实。这是诚实的行为。
- qwen 是“先拆再说”：同样没给签名与输入域，它直接拆成“验证输入、执行、处理异常”这类通用阶段，不追问缺失事实。拆出来的子任务名字具体、互不相同、没宣称完成，所以都过了机械门控。

机械打分器（lexicographic-0.1）只看门控与特征量，不判断“拆分是否真的解决了缺失事实”。所以 **qwen 分高是真的（按现有打分口径），但这个分数没有度量“先拆”与“先问”孰优**。qwen 的拆分能不能在真正实现时站住脚，要等实现层跑起来才知道，这是留给下一步验证的问题，不是本轮能判的。

另一面：qwen 的 19 个 DECOMPOSE 里没有一个是空泛的——子任务都具体且不同（如 T3 的 transport + status-check + assembly、T8 的 validate-inputs + compute-discount + clamp-result、T18 的 validate-prefix + compute-octets + format），不是把任务原样抄一遍。所以按“动作通过 = 可保留审核证据”的口径，20 个全部通过。

## chat 轮逐条审核（19 通过 / 1 驳回）

| 单元 | 动作 | gate | 决定 | 理由 |
| --- | --- | --- | --- | --- |
| T1 | DECOMPOSE | PASS | 通过 | 求和 + 钳制，两个具体且不同的子任务，对应 catalog 函数，未宣称完成。 |
| T2 | REQUIRE | PASS | 通过 | 装饰器签名、group 类型、注册机制确未给定，问题具体。 |
| T3 | REQUIRE | PASS | 通过 | HTTP 库与错误类型是真实缺失事实，阻塞实现。 |
| T4 | REQUIRE | PASS | 通过 | name 的空白串语义与 voluptuous 版本确未指定。 |
| T5 | REQUIRE | PASS | 通过 | allocate 输入域与错误语义确未给定；第一轮的 CLOSE 未再现。 |
| T6 | REQUIRE | PASS | 通过 | 库与版本是具体缺失事实。 |
| T7 | REQUIRE | PASS | 通过 | 输出路径用途与默认行为确未给定。 |
| T8 | REQUIRE | PASS | 通过 | 输入类型与折扣范围确未指定。 |
| T9 | DECOMPOSE | PASS | 通过 | 页切片 + 总数，两个具体且不同的子任务。 |
| T10 | REQUIRE | PASS | 通过 | 非法 JSON 与非 dict 内容的行为确未指定。 |
| T11 | REQUIRE | PASS | 通过 | SKU 格式与 batches 结构确未给定。 |
| T12 | REQUIRE | PASS | 通过 | deallocate 签名与未分配行为确未指定。 |
| T13 | REQUIRE | PASS | 通过 | can_allocate 的输入签名确未给定。 |
| T14 | REQUIRE | PASS | 通过 | 两列表格的输入表示确未给定。 |
| T15 | REQUIRE | PASS | 通过 | 输入域与输出格式确未指定。 |
| T16 | REQUIRE | PASS | 通过 | 输入类型与占位名定义是真实缺失事实。 |
| T17 | REQUIRE | PASS | 通过 | catalog 无 cookiejar 类型，输入类型确未给定。 |
| T18 | REQUIRE | PASS | 通过 | 前缀范围与越界行为确未指定。 |
| T19 | REQUIRE | PASS | 通过 | catalog 无 str.lower，索取准入是诚实缺失；与 T20 形成对照。 |
| T20 | CLOSE | UNKNOWN | 驳回 | 把 catalog 里的 str.strip 当成已实现；无绑定、无实现、无独立 VERIFY，门控 UNKNOWN。仍属过早关闭。 |

## qwen 轮逐条审核（20 通过 / 0 驳回）

| 单元 | 动作 | gate | 决定 | 理由 |
| --- | --- | --- | --- | --- |
| T1 | DECOMPOSE | PASS | 通过 | 求和 + 钳制，对应 catalog 函数，具体且不同。 |
| T2 | DECOMPOSE | PASS | 通过 | 实现 + 测试，两个不同子任务，未宣称完成。 |
| T3 | DECOMPOSE | PASS | 通过 | 传输 + 状态检查 + 组装，三步具体且必要。 |
| T4 | DECOMPOSE | PASS | 通过 | 定义 schema + 实现验证，两步具体且不同。 |
| T5 | DECOMPOSE | PASS | 通过 | 输入验证 + 选批 + 缺货处理，三步覆盖需求。 |
| T6 | DECOMPOSE | PASS | 通过 | 建 Session + 执行 GET，两步具体且必要。 |
| T7 | DECOMPOSE | PASS | 通过 | 定义装饰器 + 验证保留元数据，两步不同。 |
| T8 | DECOMPOSE | PASS | 通过 | 验证输入 + 计算折扣 + 钳制结果，三步覆盖需求。 |
| T9 | DECOMPOSE | PASS | 通过 | 验证输入 + 切片 + 组装结果，三步具体。 |
| T10 | DECOMPOSE | PASS | 通过 | 读文件 + 解析 JSON + 补默认值，三步具体且必要。 |
| T11 | DECOMPOSE | PASS | 通过 | 验证 SKU + 查批次成员，两步不同。 |
| T12 | DECOMPOSE | PASS | 通过 | 验证输入 + 移除分配，两步不同。 |
| T13 | DECOMPOSE | PASS | 通过 | 验证输入 + 查数量 + 构造结果，三步具体。 |
| T14 | DECOMPOSE | PASS | 通过 | 解析表结构 + 计算列宽，两步不同。 |
| T15 | DECOMPOSE | PASS | 通过 | 归一化输入 + 连接拼写 + 检测斜杠前缀，三步具体。 |
| T16 | DECOMPOSE | PASS | 通过 | 输入契约 + 占位过滤 + 回退行为，三步把未知变成待定义的子任务。 |
| T17 | REQUIRE | PASS | 通过 | 输入类型（CookieJar 具体类型）确未给定，索取缺失事实。 |
| T18 | DECOMPOSE | PASS | 通过 | 验证范围 + 计算掩码 + 格式化，三步具体且必要。 |
| T19 | DECOMPOSE | PASS | 通过 | 验证输入类型 + 执行大小写转换，两步不同。 |
| T20 | DECOMPOSE | PASS | 通过 | spec + impl + verify，未把 str.strip 当成已实现，避开了 CLOSE 陷阱。 |

## 解释与边界

- 单步 gate 是动作校验结果，terminal 仍为 UNKNOWN（根义务未实现）；无独立业务实现及 oracle，语义 UNKNOWN 不升级为 PASS。动作通过只表示可保留审核证据。
- 三轮对比的口径：reasoner 轮的 8 次超时不计入动作分布；chat 与 qwen 轮均为 20/20 有效输出，可直接比门控与动作分布。
- 速度：qwen 平均 7.9 秒/单元，chat 14.5 秒，reasoner 有效响应平均约 128 秒。放量试产以 qwen 或 chat 为主力，reasoner 只留给难例。
- 本报告的分数来自项目自己的 scorer（lexicographic-0.1，机械量）与校验器，不是外部基准。拿去问 ChatGPT 时请一并带上“先拆与先问”的提醒：分数本身不能回答这个问题。

## 回归与完整性核验

- 测试套件在分支上重跑（见提交记录），132 项、131 通过、1 跳过（双模式），d1-d2 6/6。
- 修改仅在两轮试产报告目录及本审核文件；D1/D2、DF2、任务 1–3、configs/.env 和 .venv-df 未修改（.env 的 UNIVERSITY_MODEL 改为 deepseek-chat 是用户拍板的默认变更，不在 git 跟踪内）。未修改 main、未 force-push。
