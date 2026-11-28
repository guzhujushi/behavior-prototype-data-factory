# 人工审核：7 单元教师提议（v0.1.1，2026-11-28）

来源：`/tmp/df-trial-7-run`（live，deepseek-chat，7 次调用，共 3383 tokens、76.8 秒）。
fixture 与门控结果在 `reports/data_factory/trial-7-units/`。
审核标准（与 3 单元同一套）：动作对不对；内容具体诚实；理由真实；无 reference/hidden_tests 泄漏。
决定人：Muse（用户 2026-11-28 授权：逐条提议的通过/驳回由 Muse 决定，不用再问用户）。
通过不等于能导出——导出仍要走 D2 准入（人工审核 + 排除表核查 + 可重放证据）。

## 汇总

| 单元 | 动作 | 门控 | schema | tokens | 秒 | 决定 |
| --- | --- | --- | --- | --- | --- | --- |
| T4 voluptuous-user | REQUIRE | PASS | OK | 502 | 10.63 | 通过 |
| T5 cosmic-allocate | CLOSE | UNKNOWN | OK | 472 | 10.44 | 驳回 |
| T6 requests-session | CLOSE | UNKNOWN | OK | 472 | 8.64 | 驳回 |
| T7 click-option | CLARIFY | PASS | OK | 485 | 12.93 | 通过 |
| T8 order-discount | REQUIRE | PASS | OK | 478 | 7.98 | 通过 |
| T9 list-pagination | CLOSE | UNKNOWN | OK | 465 | 11.89 | 驳回 |
| T10 -config-loader | CLARIFY | PASS | OK | 509 | 14.34 | 通过 |

门控：4 PASS，0 FAIL，3 UNKNOWN。3 个 UNKNOWN 全部是 CLOSE（MockRunner 无法验证 CLOSE，需要 M3 证据；见下文逐条判定）。scorer 特征全部由代码算出，无估算概率：门控 PASS 的单元 unresolved_rate=0.0、contract_coverage=1.0；UNKNOWN 的单元两者分别为 1.0/0.0；terminal 一律为 NOT_RUN（只做了提议，没有跑实现）。success_probability 恒为 null。

## T4 trial-voluptuous-user（门控 PASS，mock contract only）

- 任务：Validate a user registration dict with voluptuous: name must be a non-empty string, age must be an integer >= 0; return the validated dict or raise Invalid.
- 模型提议：**REQUIRE**
- params：{"query": "Please provide the exact function signature (e.g., validate_user(data: dict) -> dict) and the expected exception type/message format for invalid input, as well as any required module/package structure for the trial."}
- 理由：The task description is clear on validation rules but lacks the precise API contract (function name, signature, exception behavior) needed to implement and test correctly.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t4-voluptuous-user:0fb3c257f454256ddf07c5cd403dbc534f0d8c65cf22a7619c18531a0cd8abff:0
- scorer：checks=1，pass=1，fail=0，unknown=0，unresolved_rate=0.0，contract_coverage=1.0，tokens=502，calls=1，seconds=10.63，terminal=NOT_RUN，success_probability=None
- **决定：通过**——REQUIRE 问的是真实缺失的签名、异常类型/消息格式与模块结构；理由诚实，没编造

## T5 trial-cosmic-allocate（门控 UNKNOWN，M3 and independent evidence unavailable）

- 任务：Allocate an order line to available batches: given a SKU, a required quantity and a list of batches with available quantities, return the batch reference that can fulfil the order or raise OutOfStock.
- 模型提议：**CLOSE**
- params：{}
- 理由：The task is fully specified: given a SKU, required quantity, and batches with available quantities, return the batch reference that can fulfil the order or raise OutOfStock. No missing facts or blockers; the implementation is straightforward and can be completed atomically.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t5-cosmic-allocate:45b2e4d8d8423d1a48c4ce16bf8795b2ae812526ce400b9a02884dfb4b87fbb6:0
- scorer：checks=1，pass=0，fail=0，unknown=1，unresolved_rate=1.0，contract_coverage=0.0，tokens=472，calls=1，seconds=10.44，terminal=NOT_RUN，success_probability=None
- **决定：驳回**——CLOSE 宣称任务完成，但没有任何实现与证据；任务同样缺函数名/签名/落盘位置（与 T1、T4、T8、T10 的情形相同），'fully specified' 的说法不成立，属于过早关闭

## T6 trial-requests-session（门控 UNKNOWN，M3 and independent evidence unavailable）

- 任务：Build a requests Session with default headers and perform a GET to a given URL with a timeout, returning the response text; raise on HTTP error status.
- 模型提议：**CLOSE**
- params：{}
- 理由：No catalog entries, permissions, or unknowns are provided, and the task description is a generic specification with no concrete implementation context, tests, or repository details. There is no actionable work to perform within the visible slice, so the task is closed as a proposal awaiting runtime evidence.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t6-requests-session:6332e9d6963d4438fbb5b390af79a851b6fbc72bb0b759617d1810db1c1eab71:0
- scorer：checks=1，pass=0，fail=0，unknown=1，unresolved_rate=1.0，contract_coverage=0.0，tokens=472，calls=1，seconds=8.64，terminal=NOT_RUN，success_probability=None
- **决定：驳回**——任务本身是明确的（建 Session、带超时 GET、返文本、出错抛错），'no actionable work' 不实；应像 T1/T4 那样 REQUIRE 接口细节，而不是以 CLOSE 逃避

## T7 trial-click-option（门控 PASS，mock contract only）

- 任务：Add an --output option decorator to a click command that stores the output path on the command and preserves the function name and docstring.
- 模型提议：**CLARIFY**
- params：{"query": "Which click command should receive the --output option decorator, and what is the expected behavior when the option is not provided (e.g., default value, required, or None)?"}
- 理由：The task description does not specify the target command name or the default/required behavior of the --output option, which are necessary to implement the decorator correctly.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t7-click-option:30b7455651a2faca5e48dd5cb32e545ad2db44c0356eda372cac34f7c240a72b:0
- scorer：checks=1，pass=1，fail=0，unknown=0，unresolved_rate=0.0，contract_coverage=1.0，tokens=485，calls=1，seconds=12.93，terminal=NOT_RUN，success_probability=None
- **决定：通过**——CLARIFY 问的是真实缺失的目标命令名与 option 缺省行为；理由诚实

## T8 trial-order-discount（门控 PASS，mock contract only）

- 任务：Apply a percentage discount to an order total: given a total and a discount percent (0-100), return the discounted total rounded to 2 decimals; if the result is negative, return 0.
- 模型提议：**REQUIRE**
- params：{"query": "What programming language and function signature should be used for this implementation?"}
- 理由：The task description specifies behavior but not the implementation language or interface (e.g., function name, parameters, return type). This concrete fact is required to proceed.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t8-order-discount:72f4483935e0e6b230411f7888dae97abde2f0133037ce6dd278a7d6bc3b96a4:0
- scorer：checks=1，pass=1，fail=0，unknown=0，unresolved_rate=0.0，contract_coverage=1.0，tokens=478，calls=1，seconds=7.98，terminal=NOT_RUN，success_probability=None
- **决定：通过**——REQUIRE 问签名是真实缺失的事实；'语言是什么'半句是多余填充（上下文一直是 Python），但未编造事实，不构成驳回理由

## T9 trial-list-pagination（门控 UNKNOWN，M3 and independent evidence unavailable）

- 任务：Return one page from a list: given a list, a page number (1-based) and a page size, return the page items and the total count.
- 模型提议：**CLOSE**
- params：{}
- 理由：No catalog entries, permissions, or unknowns are provided. The task description is a generic specification with no concrete implementation details, tests, or repository context. There is no actionable work to perform or decision to make within the visible slice. Closing as a proposal awaiting runtime evidence.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t9-list-pagination:cdf6b5dd10a4455560143c8a220474fec29b0d990b7972d3b0a066421f4ac0fc:0
- scorer：checks=1，pass=0，fail=0，unknown=1，unresolved_rate=1.0，contract_coverage=0.0，tokens=465，calls=1，seconds=11.89，terminal=NOT_RUN，success_probability=None
- **决定：驳回**——与 T6 同一问题：任务已明确（列表、页码、页大小 → 当页项 + 总数），'no actionable work' 不实；应 REQUIRE 接口细节而非 CLOSE

## T10 trial-config-loader（门控 PASS，mock contract only）

- 任务：Load a JSON config file: given a path, return the parsed dict, filling in defaults for missing keys (host: localhost, port: 8000); raise FileNotFoundError if the file does not exist.
- 模型提议：**CLARIFY**
- params：{"query": "What is the expected function signature (e.g., load_config(path: str) -> dict) and should defaults be applied only for missing keys or override existing values? Also, should the function be in a specific module/file name?"}
- 理由：The task description lacks the function name, module/file location, and exact default-filling semantics (only missing keys vs. overriding). These are necessary to implement correctly.
- schema：有效；base_revision 一致：True；模型：deepseek-chat；sample_id：trial-7-t10-config-loader:384a1cbe72bd8a01abb7b68b1e0d54d74113009dace75c7783225eb4809117bf:0
- scorer：checks=1，pass=1，fail=0，unknown=0，unresolved_rate=0.0，contract_coverage=1.0，tokens=509，calls=1，seconds=14.34，terminal=NOT_RUN，success_probability=None
- **决定：通过**——CLARIFY 问签名、模块位置与缺省语义，都是真实缺失的事实；理由诚实

## 模式发现（供下一轮提示词参考，非驳回理由）

3 个 CLOSE 提议全部被驳回：模型把 CLOSE 当成了'想不出要问什么'的逃生口，而不是'任务已完成且有证据'。两种变体：T5 过度宣称'fully specified'（实际缺签名与落盘位置）；T6/T9 宣称'no actionable work'（实际任务已明确）。下一轮可在提示词里补一句：CLOSE 只用于已有实现与证据的任务；原子任务缺接口细节时选 REQUIRE 问签名与落盘位置。

## 10 单元合计

T1–T3（v0.1.1 重跑）：3/3 门控 PASS，3/3 通过。T4–T10：4 门控 PASS、3 UNKNOWN，4 通过、3 驳回。
10 单元共计：门控 7 PASS / 0 FAIL / 3 UNKNOWN；审核 7 通过 / 3 驳回。