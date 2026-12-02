# P4 单卷 06-take：more_itertools.recipes.take

状态 PARTIAL / BLOCKED_BY_APPROVAL；admitted=false；formal_library_modified=false。单独审批。

| 必填字段 | 材料 |
|---|---|
| 真实目标 | more_itertools.recipes.take，不能凭拼写认定身份 |
| 版本 | CPython 3.12.3；提案 p4-proposal-1 |
| 签名 | `(n, iterable)` |
| 参数绑定 | 上述形态独立审查；动态星号/关键字不猜测；现有定长 catalog 尚不能描述全部形态 |
| 契约 | Pinned source returns list(islice(iterable, n)); eagerly consumes at most n for nonnegative n; retains element references. |
| 状态 | 不复制或重放输入；固定状态测试不证明一般动态协议 |
| 效果 | 输入协议、目标及 Equality 回调可能读写、抛错；无纯度假设 |
| 异常时点 | Pinned source returns list(islice(iterable, n)); eagerly consumes at most n for nonnegative n; retains element references. |
| 惰性行为 | Pinned source returns list(islice(iterable, n)); eagerly consumes at most n for nonnegative n; retains element references. |
| 引用关系 | 捕获输入引用，不假定身份独立；P2.0/P3.1 待定 |
| 环境 | CPython 3.12.3；take 另钉 more-itertools 源码 |
| 独立证据 | [测试](../../../tests/test_p4_primitive_admission.py)：test_take_locked_target_and_source_doctests |
| 是否隐藏任务需求、契约、决策 | **DECOMPOSE**：尚不能证明复用不隐藏 islice admission pending; P1 element type；当前不放行复用 |

## 认证与提案

DECOMPOSE 为 list + islice；islice 未准入，take 不得绕过依赖。锁定目标执行已补齐，IR/源码全称等价仍 NOT_RUN。

外部依赖：islice admission pending; P1 element type。不替 P1/P2/P3 决定。现有 link_primitives 对 effectful provider 仍判 UNKNOWN；不能仅添加 pins 取得 PASS。

[catalog/provider/pins 提案](06-take.json) 保留字段形状；类型 UNKNOWN 是占位，IMPLEMENTATIONS 不存在，当前原型不加载本提案。变长接口须独立修订，不冒充当前合法绑定。ir_equivalence=NOT_RUN；有限观察不能填补 IR 等价缺口。

## 独立证据与缺口

独立 Oracle 3/3；真实锁定目标两个 doctest、n=0 不消费、共享输入消费上限、短输入、耗尽与负 n 拒绝。 常规与 -O 均通过。

上游 more-itertools 锁定 recipes.py 的 take(3, range(10)) 与 take(10, range(3)) 两个 doctest，期望均为 [0, 1, 2]；运行前核对提交、函数源码摘要与实际模块路径。

[独立 Oracle](other_oracle.py)、[常规结果](other-oracle.json)、[-O 结果](other-oracle-opt.json)。每个形态单独记录，不继承别卷批准。

[测试](../../../tests/test_p4_primitive_admission.py)；[上游逐字片段及摘要](upstream-excerpts.json)。示例证明固定值，机械反例证明对这些错误期望的区分，状态轨迹/有限差分证明所列输入的公开行为；均不能证明全称动态协议、IR 等价或准入。

剩余：islice 尚未准入，take 不具有独立准入条件；IR/源码全称等价与完整参数协议异常矩阵仍未证明。 ir_equivalence=NOT_RUN；no universal Python dynamic-protocol proof。

源码锁：aa9977698a5e6ae15d3fdfac08a5fc5621c4e179；source_sha256 b570dd814cdab8bf0a669c22c3d0998ac74c05b03fd43216c454144fcf792b91。islice 状态未解除前不建议准入 take。
