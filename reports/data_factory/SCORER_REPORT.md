# Deterministic Scorer 实测

版本 lexicographic-0.1，所有特征都是机械量及适用范围，没有训练 Critic。features 输出原始 check 计数、必要义务数量、未解析率、契约覆盖、真实成本和终局状态。空分母输出 null，未运行的 token/概率保持 null。

本次 demo 的真实 validator 有 11 个检查，10 PASS、1 UNKNOWN。唯一待处理义务为独立业务证据，因此 unresolved_rate=1、contract_coverage=0，终局 UNKNOWN。该比例只描述已知义务集合，不能衡量尚未发现的业务遗漏。原始量见 examples/data-factory-demo/report.json。

排序先硬门槛，再已知独立结果，再 token/call 成本，最后固定 ID 破同分。UNKNOWN 不变成概率，发现新必要 UNKNOWN 不以低分拒绝。Mock 允许 REQUIRE/DECOMPOSE 发现事实。比较要求 state/policy/catalog/evaluator/budget/domain 全同，未探索候选不生成 rejected 标签。test_DF_T20 实测昂贵正确轨迹优先于便宜错误轨迹，不同状态直接拒绝偏好比较。

Mock demo 中三个候选的终局均 UNKNOWN，依次是 CLOSE（阻塞）、REQUIRE（Mock 合法）、重复 REQUIRE（拒绝）。选择 ID 1。消耗调用 3 次不因重复或失败退还；这 3 次是 MockRunner 候选合同检查次数，远程教师调用为 0。该结果不用于训练导出。

v0.2 固定错误注入回归实际检出 10/10、合法误拒绝 0/4、静态放行后独立执行失败 1/5。原始结果见 scorer-regression.json。demo 也真实复现 -3→-4 fallback 改动：结构 PASS、fixture Oracle FAIL。由此保持语义标签独立，局部最高的机械表现不保证最终业务正确。

可测性能为 5 次真实 adapter.check，P50 约 3.77 ms、P95 最近秩约 4.17 ms。包含真实校验及 artifact 存储，样本仅一个小 bundle。每次原始秒数保留在 demo report。模型 token、供应商账单、真实 rollout、校准、pass@k 提升和统计显著收益均未执行。
