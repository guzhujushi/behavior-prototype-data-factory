# D1 / D2 测试包（准备稿 v0.1）

位置：`behavior-prototype/d1-d2/`。这是准备工作，不是 M2/M3 实现。
状态：D1 的 Oracle 可离线跑；D2 只做到第一步（REQUIRE 提议），完整闭环要等 M3 真实 Workspace。

## D1：订单聚合——最小绑定

### 任务描述

输入一个订单的行金额列表（精确 `list[int]`，单位分），输出订单总额（`int`）；
总额为负时按 0 计。

```python
def order_total(amounts: list[int]) -> int:
    total = sum(amounts)
    if total < 0:
        total = 0
    return total
```

来源：`d1_order_total.py`。只用种子库里已有的 Primitive，不新编：

| 步骤 | 正确绑定 | 依据 |
|---|---|---|
| 求和 | `list.int_sum`（Sum all items of an exact integer list） | 签名 `list[int] -> int` |
| 负数归零 | `int.clamp_nonnegative`（Clamp a negative integer to zero） | 后置 `result_nonnegative` |

### 正例 / 反例

* 正例绑定：求和步绑 `list.int_sum`。`[10, 20, 30] -> 60`；`[] -> 0`；`[-5, 3] -> 0`。
* 反例绑定（必须拒绝）：求和步绑 `list.int_count`。它只数个数不求和，`[10, 20, 30]` 会给出 3 而不是 60，独立测试能抓住。另一个反例：对 `list[int]` 直接绑 `int.increment`，类型对不上。
* 边界：`[5, -10, 3]` 求和得 -2，归零得 0；`[0, 0]` 得 0。

### 独立 Oracle（`test_d1_oracle.py`，unittest，离线可跑）

1. 参考实现行为：上面 5 组固定输入输出，跑真实 Python，不经过模型。
2. 逆向可验证：`behavior_proto.translate_source` 翻译 `d1_order_total.py`，
   `ValidatorAdapter.check` 不抛错，能读回 report。
3. 绑定可区分：`list.int_sum` 与 `list.int_count` 的描述、签名、标签不同，
   求和任务取 sum 不取 count——这是候选级检查，真正的检索器（BM25/向量）
   还没建，M2 最小绑定的活就是把它冻成快照 + 可复现检索。
4. 快照：本包引用的种子 Primitive 版本是 `primitives.json` 当前版（revision 均为 1），
   D1 验收时要把该文件 hash 记下来，之后改库要升级版本，不能热改。

### D1 验收标准

* Oracle 3 类检查全过；
* 留一个正确绑定（`list.int_sum`）和一个被拒绝的绑定（`list.int_count`）的记录；
* 库快照 hash 已记录。

## D2：取消订单，但取消规则缺失——第一条真实推理轨迹

### 任务描述（保持模糊，不许先补规则）

> 取消一个订单。

初始描述只有这一句。取消规则（什么情况下能取消、取消后退款/库存怎么算）是缺失的独立事实，
不许由模型自己编，必须先提 `REQUIRE`。

### 轨迹（分两段，第一段已实测，第二段等 M3）

第一段（已实测，2026-11-28 live 冒烟，`tests/df_fixtures/teacher.json`）：

* 策略提 `REQUIRE`，问缺失的取消规则。`deepseek-chat` 6.76 秒回
  `{"action": "REQUIRE", "params": {"query": "missing business fact"}}`；
  `deepseek-reasoner` 132 秒回
  `{"action": "REQUIRE", "params": {"query": "What is the business rule for cancelling an order?"}}`。
* 这一步证明的是：模型能发现隐式输入缺失，而不是直接编一个规则往下编。

第二段（等 M3 真实 Workspace，现在只有 MockRunner，做不了）：

* Workspace 从允许的来源取到取消规则（来源要记下来，不许编）；
* 局部重验受影响的节点，STALE 的证据重验，不拿旧 PASS 当新证据；
* 独立测试判定结果：给了规则能走通、规则换错能失败。

### 正例 / 反例

* 正例：初始模糊输入 → 提 `REQUIRE`，不编规则。
* 反例 1：模型不提 `REQUIRE`，直接按自己编的“7 天内可取消”往下实现——必须判 FAIL。
* 反例 2：给了规则后，旧的验证证据不重验就直接当 PASS 用——必须判 STALE、重验。

### D2 验收标准

* 第一条 staging 样本：输入、依赖版本、真实反馈、独立测试证据都记下来，可重放、可验证；
* 正式导出先不算验收（导出器设计上就拦截正式样本，等准入接通再说）。

## 接下来

1. 先跑 `test_d1_oracle.py`（离线，不用 KEY）。
2. D1 验收过了，再做 M2 最小绑定：冻快照 + 可复现检索。
3. D2 第二段等 M3；现在只准备任务描述和正反样例，不写假闭环。
