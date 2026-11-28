# 8 个超时单元 deepseek-chat 重跑审核 v0.1.1

基线 `382b981`；分支 `trial-8-units-chat-rerun`。教师仅学校 API `deepseek-chat`，超时 360 秒，8 次真实 HTTP 调用，每单元一步，无重试或 provider 回退。正式导出关闭，训练数据 0 行。

审核者：Muse（按 scorer 机械量 + 校验器 + 公开动作内容核查，逐条判定）。动作通过只表示可保留审核证据，不授予项目、Primitive 或训练准入。

## 汇总

| 批次 | 门控 | 审核 |
| --- | --- | --- |
| 本轮重跑 8 单元 | 8 PASS / 0 FAIL / 0 UNKNOWN | 8 通过 / 0 驳回 |
| 20 单元 reasoner 轮 | 10 PASS / 1 FAIL / 9 UNKNOWN | 10 通过 / 10 驳回 |
| 20 单元合并（reasoner 12 + chat 8） | 18 PASS / 1 FAIL / 1 UNKNOWN | 18 通过 / 2 驳回 |

CLOSE：本轮 0 次。原 3 个 CLOSE 单元（T5/T6/T9）本轮全部返回 REQUIRE，未再 CLOSE。有效输出 schema：8/8 通过；离线事件回放：8/8。动作分布：`{"REQUIRE": 8}`。超时：0。

已回传 Token 总计 12612；有效响应 HTTP 耗时累计 134.0 秒（整轮 146 秒，含 Runner 与校验开销）；预算实际 8/20，付费金额 0。

结论：8 个超时单元全部补上有效动作，20 单元至此 20/20 都有可审动作；CLOSE 0 次，原 3 个 CLOSE 单元未再 CLOSE；chat 的可用性与速度显著优于 reasoner（8/8 有效、0 超时，单次 11.5–35.7 秒）。

## 解释与边界

- 本轮 8 个全部是 REQUIRE：任务本身只有一句话描述，缺失事实真实存在，教师拒绝猜测是正确行为；但这也意味着本批没有产生 DECOMPOSE 或实现轨迹，任务描述过简是瓶颈。
- CLOSE 修复的观察：T5/T6/T9 在第一轮是 CLOSE、reasoner 轮超时未观察，本轮 chat 下全部 REQUIRE，未再 CLOSE；T19 与 T20 是同类任务（T20 把 BM25 检索到的 str.strip 当成已实现而 CLOSE，本轮 T19 因 catalog 里没有 str.lower 而 REQUIRE）。提示词修复 + chat 组合下未再出现过早 CLOSE。但教师也换了，不能把 0 CLOSE 单独归因于提示词修复。
- 合并口径：20 单元的合并门控（18/1/1）混合了两个教师（reasoner 12 + chat 8），只作完整性陈述，不作同一教师下的可比统计。
- 速度对比：chat 单次 11.5–35.7 秒（平均约 17 秒），reasoner 有效响应平均约 128 秒且 40% 超时。放量试产应以 chat 为主力，reasoner 只留给难例。
- 语义未验证：单步 gate 是动作校验结果，terminal 仍为 UNKNOWN（根义务未实现）；无独立业务实现及 oracle，语义 UNKNOWN 不升级为 PASS。动作通过只表示可保留审核证据。

## 每单元门控、分数与审核

| 单元 | 动作 | gate | terminal | schema | 决定 | 理由 |
| --- | --- | --- | --- | --- | --- | --- |
| T4 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；name 字段空串与空白串的边界、额外键的处理确未指定且影响实现，未宣称完成。 |
| T5 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；allocate 的输入域（参数类型与顺序、批次结构）与错误语义确未给定；第一轮的 CLOSE 误用本轮未再现，改为索取缺失事实。 |
| T6 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；URL、超时值、默认请求头三项缺失事实具体且阻塞实现，未宣称完成。 |
| T7 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；目标命令签名、输出路径用途与默认行为确未给定，问题具体，未预置实现。 |
| T9 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；输出结构（元组/字典/自定义对象）与非法输入行为确未指定；第一轮的 CLOSE 误用本轮未再现。 |
| T17 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；catalog 里没有 cookiejar 类型，输入类型与输出格式是真实缺失事实，未把检索候选当答案。 |
| T18 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；前缀长度的有效范围（0–32）与越界行为、边界输出格式确未给定，问题具体。 |
| T19 | REQUIRE | PASS | UNKNOWN | PASS | 通过 | schema、身份/根义务与 REQUIRE 校验通过；catalog 里只有 upper/strip 等，没有 str.lower，索取小写操作的准入/条目是诚实缺失；与 T20 的 CLOSE 误用形成直接对照。 |

## 逐条证据

### T4

任务：Validate a user registration dict with voluptuous: name must be a non-empty string, age must be an integer >= 0; return the validated dict or raise Invalid.

原始证据：[T4.json](./trial-8-units-chat-rerun/T4.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1617，15.1 秒。query：name 字段空串与空白串的预期行为，以及额外键的处理。审核：通过。

### T5

任务：Allocate an order line to available batches: given a SKU, a required quantity and a list of batches with available quantities, return the batch reference that can fulfil the order or raise OutOfStock.

原始证据：[T5.json](./trial-8-units-chat-rerun/T5.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1621，12.7 秒。query：allocate 的精确输入域（SKU 类型、数量类型、批次对象结构）与错误语义。审核：通过。原 CLOSE 单元本轮未再 CLOSE。

### T6

任务：Build a requests Session with default headers and perform a GET to a given URL with a timeout, returning the response text; raise on HTTP error status.

原始证据：[T6.json](./trial-8-units-chat-rerun/T6.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1558，11.6 秒。query：要取的 URL、超时值、默认请求头。审核：通过。原 CLOSE 单元本轮未再 CLOSE。

### T7

任务：Add an --output option decorator to a click command that stores the output path on the command and preserves the function name and docstring.

原始证据：[T7.json](./trial-8-units-chat-rerun/T7.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1600，18.3 秒。query：目标命令的签名与行为、输出路径的用途。审核：通过。

### T9

任务：Return one page from a list: given a list, a page number (1-based) and a page size, return the page items and the total count.

原始证据：[T9.json](./trial-8-units-chat-rerun/T9.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1564，16.2 秒。query：页内容与总数的输出格式、非法输入行为。审核：通过。原 CLOSE 单元本轮未再 CLOSE。

### T17

任务：Convert a cookie jar into a dictionary of cookie names and values.

原始证据：[T17.json](./trial-8-units-chat-rerun/T17.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1595，12.9 秒。query：dict_from_cookiejar 的精确输入类型（catalog 无 cookiejar 类型）。审核：通过。

### T18

任务：Convert an IPv4 prefix length into a dotted-decimal netmask.

原始证据：[T18.json](./trial-8-units-chat-rerun/T18.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1560，11.5 秒。query：前缀长度的有效范围与越界行为、边界输出格式。审核：通过。

### T19

任务：Normalize a supplied string to lowercase.

原始证据：[T19.json](./trial-8-units-chat-rerun/T19.json)。

动作 REQUIRE，gate PASS，terminal UNKNOWN，tokens 1497，35.7 秒。query：catalog 里没有小写转换条目，请提供 str.lower 的准入/条目。审核：通过。与 T20 的 CLOSE 误用（把 str.strip 当实现）形成直接对照。

## 回归与完整性核验

- 测试套件在分支上重跑（见提交记录），132 项、131 通过、1 跳过（双模式），d1-d2 6/6。
- 修改仅在本重跑报告目录及本审核文件；D1/D2、DF2、任务 1–3、configs/.env 和 .venv-df 未修改。未修改 main、未 force-push。
