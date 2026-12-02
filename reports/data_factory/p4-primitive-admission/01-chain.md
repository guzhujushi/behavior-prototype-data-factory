# P4 单卷 01-chain：itertools.chain.from_iterable

状态 PARTIAL / BLOCKED_BY_APPROVAL；admitted=false；formal_library_modified=false。单独审批。

| 必填字段 | 材料 |
|---|---|
| 真实目标 | itertools.chain.from_iterable，不能凭拼写认定身份 |
| 版本 | CPython 3.12.3；提案 p4-proposal-1 |
| 签名 | `(iterable, /)` |
| 参数绑定 | 上述形态独立审查；动态星号/关键字不猜测；现有定长 catalog 尚不能描述全部形态 |
| 契约 | Acquire outer iterator now; inner acquisition and consumption are lazy; preserve ordering and exception timing. |
| 状态 | 不复制或重放输入；固定状态测试不证明一般动态协议 |
| 效果 | 输入协议、目标及 Equality 回调可能读写、抛错；无纯度假设 |
| 异常时点 | Acquire outer iterator now; inner acquisition and consumption are lazy; preserve ordering and exception timing. |
| 惰性行为 | Acquire outer iterator now; inner acquisition and consumption are lazy; preserve ordering and exception timing. |
| 引用关系 | 捕获输入引用，不假定身份独立；P2.0/P3.1 待定 |
| 环境 | CPython 3.12.3；take 另钉 more-itertools 源码 |
| 独立证据 | [测试](../../../tests/test_p4_primitive_admission.py)：test_existing_chain_oracle_and_traces |
| 是否隐藏任务需求、契约、决策 | **DECOMPOSE**：尚不能证明复用不隐藏 P1 Iterator; P2.0/P3.1 references；当前不放行复用 |

## 认证与提案

建议扩展现有 native 身份绑定路线；当前 certify 返回 UNKNOWN。canonical 无调用小函数不能表达惰性回调、共享推进、耗尽。

外部依赖：P1 Iterator; P2.0/P3.1 references。不替 P1/P2/P3 决定。现有 link_primitives 对 effectful provider 仍判 UNKNOWN；不能仅添加 pins 取得 PASS。

[catalog/provider/pins 提案](01-chain.json) 保留字段形状；类型 UNKNOWN 是占位，IMPLEMENTATIONS 不存在，当前原型不加载本提案。变长接口须独立修订，不冒充当前合法绑定。ir_equivalence=NOT_RUN；有限观察不能填补 IR 等价缺口。

## 独立证据与缺口

既有上游正例 10 个、机械反例 5 个、状态轨迹 10 个，均在常规及 -O 重跑全过。新增外层/内层 __iter__ 的 RuntimeError 时点及异常对象传播观察，并有普通列表有限差分。 常规与 -O 均通过。

O-P08 为 list-of-lists，O-P09 为 tuple/空内层，均经上游 flatten 包装。直接 chain.from_iterable doctest 不存在，直接正例来源是上游单元测试。

[首卷证据报告](../P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md)、[Oracle 日志](chain-oracle.log)、[轨迹日志](chain-trace.log)；[八项 MISSING 核对](EVIDENCE_BOUNDARIES.md)。

[测试](../../../tests/test_p4_primitive_admission.py)；[上游逐字片段及摘要](upstream-excerpts.json)。示例证明固定值，机械反例证明对这些错误期望的区分，状态轨迹/有限差分证明所列输入的公开行为；均不能证明全称动态协议、IR 等价或准入。

剩余：__next__ 非 TypeError 异常后行为、重入/并发、跨实现及 IR 等价仍未证明。 ir_equivalence=NOT_RUN；no universal Python dynamic-protocol proof。
