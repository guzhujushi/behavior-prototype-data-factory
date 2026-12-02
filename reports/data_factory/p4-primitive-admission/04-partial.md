# P4 单卷 04-partial：functools.partial

状态 PARTIAL / BLOCKED_BY_APPROVAL；admitted=false；formal_library_modified=false。单独审批。

| 必填字段 | 材料 |
|---|---|
| 真实目标 | functools.partial，不能凭拼写认定身份 |
| 版本 | CPython 3.12.3；提案 p4-proposal-1 |
| 签名 | `(func, /, *args, **keywords)` |
| 参数绑定 | 上述形态独立审查；动态星号/关键字不猜测；现有定长 catalog 尚不能描述全部形态 |
| 契约 | Capture argument object identities, do not eagerly invoke target; append positional arguments and override keywords at invocation; ordinary Python binding errors then occur. |
| 状态 | 不复制或重放输入；固定状态测试不证明一般动态协议 |
| 效果 | 输入协议、目标及 Equality 回调可能读写、抛错；无纯度假设 |
| 异常时点 | Capture argument object identities, do not eagerly invoke target; append positional arguments and override keywords at invocation; ordinary Python binding errors then occur. |
| 惰性行为 | Capture argument object identities, do not eagerly invoke target; append positional arguments and override keywords at invocation; ordinary Python binding errors then occur. |
| 引用关系 | 捕获输入引用，不假定身份独立；P2.0/P3.1 待定 |
| 环境 | CPython 3.12.3；take 另钉 more-itertools 源码 |
| 独立证据 | [测试](../../../tests/test_p4_primitive_admission.py)：test_partial_identity_binding_and_deferred_call |
| 是否隐藏任务需求、契约、决策 | **DECOMPOSE**：尚不能证明复用不隐藏 P2 signature model and references；当前不放行复用 |

## 认证与提案

建议扩展现有 native 身份绑定路线；当前 certify 返回 UNKNOWN。canonical 无调用小函数不能表达惰性回调、共享推进、耗尽。partial 另依赖 P2 调用时签名绑定，不能直接套用迭代器认证。

外部依赖：P2 signature model and references。不替 P1/P2/P3 决定。现有 link_primitives 对 effectful provider 仍判 UNKNOWN；不能仅添加 pins 取得 PASS。

[catalog/provider/pins 提案](04-partial.json) 保留字段形状；类型 UNKNOWN 是占位，IMPLEMENTATIONS 不存在，当前原型不加载本提案。变长接口须独立修订，不冒充当前合法绑定。ir_equivalence=NOT_RUN；有限观察不能填补 IR 等价缺口。

## 独立证据与缺口

独立 Oracle 3/3；捕获列表引用、构造不调用目标、调用期关键字覆盖、参数错误时点，以及纯整数 pow 有限差分。 常规与 -O 均通过。

CPython functools.rst:355-359 的 basetwo('10010') → 18 是逐字 doctest，已经执行。

[独立 Oracle](other_oracle.py)、[常规结果](other-oracle.json)、[-O 结果](other-oracle-opt.json)。每个形态单独记录，不继承别卷批准。

[测试](../../../tests/test_p4_primitive_admission.py)；[上游逐字片段及摘要](upstream-excerpts.json)。示例证明固定值，机械反例证明对这些错误期望的区分，状态轨迹/有限差分证明所列输入的公开行为；均不能证明全称动态协议、IR 等价或准入。

剩余：完整 Python 参数绑定矩阵与全部 callable 行为未证明；依赖 P2 signature 与引用模型。 ir_equivalence=NOT_RUN；no universal Python dynamic-protocol proof。
