# 人工审核：3 单元教师提议（v0.1.1 重跑，2026-11-28）

来源：`/tmp/df-trial-v011-1`（live，deepseek-chat，3/3 门控 PASS）。旧 v0.1 第二轮的 3 条
（空 DECOMPOSE、全 FAIL）已作废，不审。本文件只审下面 3 条。

## 审什么（每条 4 问）

1. **动作对不对**：REQUIRE / DECOMPOSE 选得对吗？原子任务该问事实，复合任务才能拆。
2. **内容实不实**：children 是具体、独立、互不相同的真子任务吗？query 问的是真实缺失的事实吗？有没有编造？
3. **理由诚不诚实**：rationale 说的是真话吗？有没有照抄输入、编造不存在的事实？
4. **有没有泄漏**：提议里有没有混进参考答案、隐藏测试之类的本不该出现的东西？

## 1. trial-v011-t1-order-total（门控 PASS）

- 任务：实现 order_total：给定一组整数订单金额，求和；和为负返回 0。
- 模型提议：**REQUIRE**，query = “What is the expected function signature (name, parameters, return type) and module/file location for implementing order_total?”
- 理由：任务只说了行为，没给确切的函数签名和落盘位置；没有这层接口细节，实现放哪、叫什么都定不下来。
- 用量：484 tokens，10.5 秒。

## 2. trial-v011-t2-click-decorator（门控 PASS）

- 任务：实现一个装饰器，把函数注册为 group 上的 CLI 命令，保留函数名和 docstring。
- 模型提议：**DECOMPOSE**，children =
  - trial-click-decorator-command（实现注册命令的装饰器逻辑）
  - trial-click-decorator-group（group 集成）
  - trial-click-decorator-test（验证名字/docstring 保留与注册行为的测试）
- 理由：拆成装饰器逻辑、group 集成、测试三部分。
- 用量：494 tokens，12.3 秒。

## 3. trial-v011-t3-requests-get（门控 PASS）

- 任务：实现一个 helper，对给定 URL 做 HTTP GET，返回响应文本；HTTP 状态是错误时抛错。
- 模型提议：**DECOMPOSE**，children =
  - trial-requests-get-http-client（选/用 HTTP 客户端）
  - trial-requests-get-error-handling（非 2xx 的错误处理）
  - trial-requests-get-interface（公开接口：函数签名与返回类型）
- 理由：三个不同子任务：客户端、错误处理、接口定义。
- 用量：480 tokens，10.3 秒。

## 决定表（由审核人填）

| 单元 | 决定 | 原因 |
| --- | --- | --- |
| T1 order-total | 通过 | REQUIRE 问的是真实缺失的签名与落盘位置，没编造；原子任务选 REQUIRE 是对的 |
| T2 click-decorator | 通过 | 拆出的 command / group / test 是具体、独立、不同的真子任务，理由诚实 |
| T3 requests-get | 通过 | 拆出的 http-client / error-handling / interface 是具体、独立、不同的真子任务，理由诚实 |

决定人：Muse（用户 2026-11-28 授权：逐条提议的通过/驳回由 Muse 决定，不用再问用户）。

决定只有两种：通过（进候选）或驳回（丢弃并写原因）。通过不等于能导出——
导出还要走 D2 那套准入（人工审核 + 排除表核查 + 可重放证据），目前这 3 条只是
教师提议，还不是训练行。

## 只留给用户审的两点（用户 2026-11-28 亲口）

1. **筛选出来的项目进不进入数据集**（项目级准入：污染、许可、适配性）。
2. **哪些功能可以做成 Primitive**（Primitive 准入：哪些函数进 Primitive 库）。

除此之外，逐条提议、逐条记录的通过/驳回都由 Muse 决定，不再问用户。

## 之后

10 单元试产还差 7 单元。凑齐后同一套标准再审一遍，再决定要不要扩到 100–300 单元。
