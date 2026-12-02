# P4 单卷 02b-iter-sentinel：builtins.iter

状态 PARTIAL / BLOCKED_BY_APPROVAL；admitted=false；formal_library_modified=false。单独审批。

| 必填字段 | 材料 |
|---|---|
| 真实目标 | builtins.iter，不能凭拼写认定身份 |
| 版本 | CPython 3.12.3；提案 p4-proposal-1 |
| 签名 | `(callable, sentinel, /)` |
| 参数绑定 | 上述形态独立审查；动态星号/关键字不猜测；现有定长 catalog 尚不能描述全部形态 |
| 契约 | Check callable without invoking; on next call until value == sentinel (Equality, not Identity); after exhaustion do not call again. Unlike ordinary iter, invokes callable during consumption, not iterable protocol at construction. |
| 状态 | 不复制或重放输入；固定状态测试不证明一般动态协议 |
| 效果 | 输入协议、目标及 Equality 回调可能读写、抛错；无纯度假设 |
| 异常时点 | Check callable without invoking; on next call until value == sentinel (Equality, not Identity); after exhaustion do not call again. Unlike ordinary iter, invokes callable during consumption, not iterable protocol at construction. |
| 惰性行为 | Check callable without invoking; on next call until value == sentinel (Equality, not Identity); after exhaustion do not call again. Unlike ordinary iter, invokes callable during consumption, not iterable protocol at construction. |
| 引用关系 | 捕获输入引用，不假定身份独立；P2.0/P3.1 待定 |
| 环境 | CPython 3.12.3；take 另钉 more-itertools 源码 |
| 独立证据 | [测试](../../../tests/test_p4_primitive_admission.py)：test_iter_sentinel_equality_laziness_and_exhaustion |
| 是否隐藏任务需求、契约、决策 | **DECOMPOSE**：尚不能证明复用不隐藏 P1 state; P2 references; Equality callback effects；当前不放行复用 |

## 认证与提案

建议扩展现有 native 身份绑定路线；当前 certify 返回 UNKNOWN。canonical 无调用小函数不能表达惰性回调、共享推进、耗尽。

外部依赖：P1 state; P2 references; Equality callback effects。不替 P1/P2/P3 决定。现有 link_primitives 对 effectful provider 仍判 UNKNOWN；不能仅添加 pins 取得 PASS。

[catalog/provider/pins 提案](02b-iter-sentinel.json) 保留字段形状；类型 UNKNOWN 是占位，IMPLEMENTATIONS 不存在，当前原型不加载本提案。变长接口须独立修订，不冒充当前合法绑定。ir_equivalence=NOT_RUN；有限观察不能填补 IR 等价缺口。

## 分级证据及缺口

- 上游逐字示例：已核对 CPython v3.12.3 对应章节，详见下节；不存在直接 doctest 的形态明确记录为 MISSING。
- 正反 Oracle：PARTIAL：有固定契约测试，独立可执行 Oracle 与机械变异结果已补在下节。
- 状态轨迹/有限差分：PARTIAL：固定共享/惰性/耗尽用例，固定状态轨迹与纯值有限差分见下节；动态协议全称等价未证明。

证据只能证明这些固定输入；不能证明跨实现、并发、重入、全部用户协议或 IR 等价。no universal Python dynamic-protocol proof。当前材料尚非完整可准入卷。

## 本分支补齐的独立证据

[独立 Oracle](other_oracle.py) 和 [常规结果](other-oracle.json) / [-O 结果](other-oracle-opt.json) 为每种绑定形态分别记录正例与机械错误期望，逐条区分；不是候选准入。首卷使用现有 chain Oracle，不重复收集。

[上游逐字片段及摘要](upstream-excerpts.json) 来自 CPython v3.12.3 tag。partial 的 basetwo('10010') → 18 是逐字 doctest；islice 四个示例是注释，不冒称 doctest；iter 两形态与 next 两形态对应章节是契约文字，不伪造直接 doctest。take 的两个原始 doctest 在锁定真实目标执行通过，提交号及切片摘要均核对。

[单元测试](../../../tests/test_p4_primitive_admission.py) 另含有限纯值差分（list 索引/切片、整数运算参考）与共享状态、耗尽、消费时点测试。共享状态观察不是 P2 对象身份模型的批准，固定差分不是全等证明。take 真实目标已执行，不再是 NOT_RUN；islice 准入依赖仍未解除。

上游无直接 doctest处按 MISSING 记录。ir_equivalence 仍 NOT_RUN，当前机制不足，不宣称首卷已满足全部验收。
