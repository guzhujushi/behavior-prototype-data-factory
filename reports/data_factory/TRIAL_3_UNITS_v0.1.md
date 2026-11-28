# 试产试验：3 个单元（2026-11-28）

教师：`deepseek-chat`（学校 API，reasoning 路）。证据在 `trial-3-units/`。

## 第一轮：作废（答案泄漏）

输入里带了期望的 `actions` 数组，模型 3/3 原样抄回，
连 rationale「expected decomposition (human-authored)」都抄了。
这轮不能当教师能力的证据。教训：live 输入只给任务 + base_revision，
不给期望动作。

## 第二轮：真实试验（任务 + base_revision，不含 actions）

| 单元 | 模型提议 | base_revision | MockRunner 门 |
|---|---|---|---|
| T1 order_total | DECOMPOSE，params `{}` | 回显正确 | FAIL：invalid decomposition |
| T2 click decorator | DECOMPOSE，params `{}` | 回显正确 | FAIL：invalid decomposition |
| T3 requests GET | DECOMPOSE，params `{}` | 回显正确 | FAIL：invalid decomposition |

3 个提议的 rationale 都是对的（“单函数，不需要拆分子任务”），
但动作都选了 DECOMPOSE 又不给 children，门直接判 FAIL。
base_revision 3/3 回显正确，说明修订号回显协议本身是通的。

## 结论：协议错配，不是模型笨

模型想表达“不用拆”，但动作枚举里没有合适的表达方式，
于是选了 DECOMPOSE 空 params。修法（按从小到大）：

1. 先改提示词（`prompts/reasoning_teacher.md`）：DECOMPOSE 必须列 ≥1 个 child；
   单体任务就拆成恰好一个 child（任务本身），或用约定的非 DECOMPOSE 动作。
   改完重跑这 3 个单元，期望 3/3 PASS。
2. 不放宽 MockRunner——空 DECOMPOSE 放行等于把问题藏起来。
3. 只有提示词修不好，再考虑加 DIRECT/IMPLEMENT 动作。

## 附带发现：live 路径不切可见片

`data_factory/cli.py` 的 live 分支把整个 fixture JSON 原样发给模型，
`Client.request` 不做切分。冒烟用的 fixture 里有
`reference: "SECRET ANSWER"`、`hidden_tests: "DO NOT EXPOSE"`——
只是占位字符串，没泄真秘密，但设计上 live 输入必须只含可见片。
修法：live 入口处校验并拒绝含 reference/hidden_tests 的输入（见工单 A）。

## 预算

trial-1 根（作废轮）：3 次调用；trial-2 根（真实轮）：3 次调用。
