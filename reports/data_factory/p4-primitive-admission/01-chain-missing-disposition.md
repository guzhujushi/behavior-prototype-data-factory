# P4.1 chain：八项 MISSING 处置

依据 [P4 权威清单](EVIDENCE_BOUNDARIES.md)，不改历史记录。结论按整项是否闭合统计；第 3 项部分已补，但整项结论仍缺。所有观察限 CPython 3.12.3。

| 项 | 结论 | 处置与证据 |
|---|---|---|
| 1 直接 doctest | **仍缺** | 不存在，不补造。直接正例来自上游单元测试 236–242、1888–1889、2485–2491；原报告末尾 1727 是 stale 引用。见 [核对后报告](../P4_CHAIN_EVIDENCE_DEEPSEEK_20261202.md)。 |
| 2 外层用户异常 | **已补** | P4 原有 [test_chain_user_exception_timing_and_identity](../../../tests/test_p4_primitive_admission.py) 观测 Bad.__iter__ 的同一个 RuntimeError 在构造时原样传播。只补固定观察，不推广到任意异常；构造失败没有返回 chain。双模 [常规](p41-targeted.log)、[优化](p41-targeted-opt.log)。 |
| 3 内层用户异常与异常后行为 | **仍缺** | 上述 P4 测试已补第一次 next 调用内层 __iter__ 的 RuntimeError 身份与时点；没有继续 next，没有任何 __next__ 用户异常观察。异常后能否恢复、保留状态及异常身份一律 UNKNOWN；转换表第 16–18 行。 |
| 4 重入/并发/修改 | **仍缺** | 顺序探针不能覆盖线程交错、重入、消费期修改；转换表第 19–20 行保留 MISSING。本分支不扩展动态协议实验。 |
| 5 跨版本/实现 | **不在本卷适用域内** | 环境严格 CPython 3.12.3；provider 的 3.12.* 声明不是跨补丁认证，另行审查。 |
| 6 动态协议全称证明 | **仍缺** | no universal Python dynamic-protocol proof。有限样例与边界探针均不能代替全称证明。 |
| 7 IR 等价 | **仍缺** | ir_equivalence=NOT_RUN。E3 需求是声明的有限域上的穷尽验证；须明确观测等价关系、状态、异常时点及独立重跑程序。在 E1+E2 完成后另行提案；本分支不发明方法。 |
| 8 flatten 闭环 | **不在本卷适用域内** | 本卷不关闭 flatten。见 [闭环计划](../FLATTEN_MINIMAL_CLOSED_LOOP_PLAN_20261203.md) §3(a)(c)(e)：TYPE.INPUT 受信域、TYPE.RETURN 的 P1 Iterator 子集、EFFECT.BOUNDARY / FUNCTION.LOCAL / EVIDENCE.INDEPENDENT 三项聚合仍需各自证据；孤立版另需 G2，依赖导入版 op:11:4 仍待准入。 |

| 结论 | 项数 | 编号 |
|---|---:|---|
| 已补 | 1 | 2 |
| 仍缺 | 5 | 1、3、4、6、7 |
| 不在本卷适用域内 | 2 | 5、8 |
| 合计 | 8 | 1–8 |

新增 [共享 Oracle](../P41_CHAIN_SHARING_ORACLE_20261203.py) S-01/02 为域内身份观察；S-03–06 是精确内置容器派生迭代器的边界观察。后者不等于精确 list/tuple 输入，不把它们冒充域内共享证明，也不改变上述八项处置。
