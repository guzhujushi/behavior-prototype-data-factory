# W5 纯函数独立业务回执与聚合验收

## 验收对象

工单 04 的纯函数路径分两次使用原 Validator。第一次由 PureExecution.prepare 检查候选 BIR、受信接口和可执行资格。隔离 worker 随后对独立业务用例进行真实比较。签发端留存私有观察值，仅提交受审回执；最终校验在同一 canonical bundle、源码、契约、域、Oracle、Provider、环境及 Validator 版本下消费该回执。工单 02 的核心种子运行证据与本次所测的闭环分别计数。

## 调用与信任

- data_factory/adapters/execution_v012.py 的 PureExecution.business_receipt 只接受单个固定源/完整 bundle 与操作者契约匹配的函数。内部重新 prepare、verify，读取 Store 中的 worker 回执，复核结果与 case 数量。调用方不能把预填的执行结果传入；实际返回物中 receipt_ref 是 Store 定位符。scope 通过 business_scope 从当前私有任务上下文计算。
- behavior_proto/oracle_receipt.py 的 assess 检查整份回执当前仍在外部授权集合内，且 source、bundle、validation、当前 obligations/Oracle/域/Provider/契约一致。批准键采用 behavior_proto.input_domain.digest(receipt)，与已有内核批准接口同一序列化方式；Store 引用使用 data_factory.common.schema.digest，两者不能混用。reviewer 必须核对整个证据件、执行产物、用例适用域与独立性后从受信调用方供给批准键，模型 JSON 不得提供批准集合。撤销时移除批准键，Oracle 或实现替换时重新计算 scope。私有域只传摘要，教师的 Workspace.visible 不接收回执或私有期望值。
- behavior_proto/validator.py 的 validate 只在 final 阶段记录 EVIDENCE.INDEPENDENT，对真实反例保留 FAIL。作用域内的有限业务比较不提供 E3。实验/默认模式由 validation 摘要区分；孤立安装、演示卷宗及 fixture 域不提供正式业务回执。既有 FUNCTION.LOCAL 与 coverage 的分母、分子规则均沿用。
- FunctionCheck.expression 对正式源绑定协议证明核 terminal 种类、状态上界和义务 disposition。缺闭合条件保留 unknown_shared_effect，局部或其他调用点的 UNKNOWN 不会被一个已知调用的回执消除。此处没有真实状态安装，不能宣布 chain、M7 或 flatten 验收通过。
- data_factory/adapters/validator.py 的 ValidatorAdapter 提供三个受信可选参数 oracle_receipt、oracle_scope、oracle_approvals，缺省调用仍走原检查。当前业务签发器支持单个 BIR 函数，组合计划的独立执行仍按既有 Workspace VERIFY/CLOSE；多函数或状态 Provider 的业务签发需要各自的受审执行路径。

## 测试清单与回滚

新增 tests/test_business_receipt.py 三项。真实子进程比较正确与错误期望；种子 int.increment 的受限 canonical 调用贯穿 compile、worker 与 Validator；撤销、篡改、错误计数、fixture 与源码/Provider 变化拒绝旧回执。测试给出的审批键是隔离机制输入，未签发真实任务或候选资格。没有删改历史用例、跳过新测试或放宽任何断言。首次直接按模块名运行既有 test_protocol_installation 时因其使用 tests 目录内裸模块导入而加载失败；设置 PYTHONPATH=tests 后原套件通过。

## 对 BIR/BCS 机制的改动

增加 Validator 显式受信上下文、正式证明终局检查与独立业务证据入口。BIR/BCS/Primitive wire 和覆盖计算未改。代码回滚后受影响的回执、scope、代码摘要、执行缓存与下游任务需重新核验。

## 验收结果

- normal：Ran 567 tests in 1105.881s，OK (skipped=1)；日志 SHA256 eeef9f0af30f6854e3baeaeae88e826018576fa5b1c1627177190ee6437c6408。
- optimized：Ran 567 tests in 1113.554s，OK (skipped=1)；日志 SHA256 8c4f86b977759c1ad32b8e500aedbaa9763027d646262daefaf49df71d01d0a0。
- d1d2：Ran 16 tests in 48.570s，OK；日志 SHA256 47a3f865c41c5e1c46c2c6a418ceb7460af86e3354774beeddd2d7ee61da75a8。
- oracle：Ran 6 tests in 0.984s，OK；日志 SHA256 dae25e53bebdc729d055f61ddc4f67e26cf68c653b13f40e1c9f29adaae4225d。

双模各 566 通过、既有 DF_T21 跳过 1；套件包含冻结检查，0 违规。D1/D2 独立模块 10+6 通过，另跑目录发现 6 项全部通过。
