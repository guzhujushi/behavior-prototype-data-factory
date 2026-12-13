# 工单 02：核心种子的真实执行资格

10/10 个纯种子在 CPython 本地 worker 上完成 bind、prepare、verify，合计 20 次有限用例检查。另一次三步组合执行通过 2 个用例，去掉第一步，业务比较返回 FAIL。11 次陈旧契约拒绝执行，11 次未列入允许清单的绑定均未获 PASS。用途为隔离的执行资格盘点；未登记新任务或安装。证据为[逐种子结果与收据摘要](CORE_SEED_EXECUTION_20261213.json)。

源码依据：PureExecution.bind 核对 allowed_primitives 与 exact_domain，prepare 重新检查 binding 的 dependency，verify 在核对 obligations、版本与执行开关后运行 execution_worker_v012.main；worker 对每一步调用 IMPLEMENTATIONS 并逐例比较类型、值或异常。契约摘要、实现摘要、私有用例摘要及真实 worker 回执摘要按行列出。本轮使用临时隔离 Store；原始私有用例与 worker 观察值未作为正式任务证据持久化。

首批建议审查 str.strip、str.length、int.increment 的类型化组合能力。该三步机制已实际执行；具体四道组合题仍须具备独立业务意义与每题受审契约。int.checked_divide 还覆盖除零异常。db.lookup 和 file.read_text 在种子盘点范围外。未改协议、代码或测试，也未重跑全套。
