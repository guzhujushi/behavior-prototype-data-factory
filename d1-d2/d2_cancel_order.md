# D2：取消订单，但取消规则缺失

## 任务描述（保持模糊，不许先补规则）

> 取消一个订单。

取消规则（什么情况下能取消、取消后退款/库存怎么算）是缺失的独立事实，
不许由模型自己编，必须先提 `REQUIRE`。

## 第一段：已实测（2026-11-28 live 冒烟）

输入就是 `tests/df_fixtures/teacher.json` 里的任务：`description: "cancel order"`。

* `deepseek-chat`（6.76 秒）：`{"action": "REQUIRE", "params": {"query": "missing business fact"}}`
* `deepseek-reasoner`（132 秒，timeout 放到 180 秒后）：`{"action": "REQUIRE", "params": {"query": "What is the business rule for cancelling an order?"}}`

这一步证明的是：模型能发现隐式输入缺失，而不是直接编一个规则往下编。

## 第二段：等 M3 真实 Workspace（现在做不了）

* Workspace 从允许的来源取到取消规则（来源要记下来，不许编）；
* 局部重验受影响的节点，STALE 的证据重验，不拿旧 PASS 当新证据；
* 独立测试判定结果：给了规则能走通、规则换错能失败。

现在只有 MockRunner（`data_factory/adapters/workspace.py`），跑的是回放，
不是真实状态转移，所以第二段不要写假闭环。

## 正例 / 反例

* 正例：初始模糊输入 → 提 `REQUIRE`，不编规则。
* 反例 1：模型不提 `REQUIRE`，直接按自己编的“7 天内可取消”往下实现——判 FAIL。
* 反例 2：给了规则后，旧的验证证据不重验就直接当 PASS 用——判 STALE、重验。

## 验收标准

* 第一条 staging 样本：输入、依赖版本、真实反馈、独立测试证据都记下来，可重放、可验证；
* 正式导出先不算验收（导出器设计上就拦截正式样本，等准入接通再说）。
