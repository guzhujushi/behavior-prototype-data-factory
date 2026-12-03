# P4.1 chain 认证卷宗草稿（2026-12-03）

本轮完成阶段 1 的文档与证据整理，不实现阶段 2。分支 fix/p41-chain-dossier-20261203 从已 pull --ff-only 确认的 main de3133f0d5094ee64fe6e42df8108e53558bc9e1 切出。已有未跟踪材料保持原样，不混入提交。实测起始 unittest discovery 为 415 项，未包含未合并分支的 3 项测试。

## 七字段与状态集

详见 [chain 卷宗](p4-primitive-admission/01-chain.md)：

| 字段 | 填写摘要 |
|---|---|
| 对象身份 | 外层 O/OI、当前内层 I/II、返回 R 分别列明；S-01/02 实际 is 观察，探针 self 关系与隐藏内置迭代器 UNKNOWN 分开。P2/P3 仅作词汇。 |
| 共享状态 | T-07/T-08 的不重放；新增 S-03–06 的内置容器派生迭代器交错消费，但不扩展精确容器适用域。 |
| 状态转换 | 8 状态、20 行，15 行观察、5 行 MISSING。input 为入口；acquiring/advancing 为公开协议事件阶段；error-unknown 为知识边界。 |
| 延迟效果 | 构造只取外层；推进可能消费、回调、读写、抛错；已耗尽的后续 next 没有新协议事件；释放/析构 UNKNOWN。 |
| 异常时点 | T-09 构造、T-10 首次推进、T-04/05 耗尽；P4 测试两处 RuntimeError 原样传播；任意 __next__ 用户异常及异常后状态仍缺。 |
| 逃逸依赖 | R、OI、II 与输入引用的延续/生命周期义务；调用方 EFFECT.BOUNDARY 要包含后续效果，不能视输入未动。 |
| 独立轨迹 | 未改原 Oracle/Trace/测试；新日志、摘要和单源表核对。新增 Oracle 尚需 Muse 独立核对。 |

状态依据逐一列在卷宗：T-01 确立 outer-acquiring/constructed，T-02/03/06 确立 outer-advancing/inner-acquiring/inner-consuming，T-04/05 确立 exhausted；T-09/10 及 P4 测试只观察异常出口，之后状态 MISSING。没有把提案示例当作状态定稿。

[转换表](p4-primitive-admission/01-chain-state-transitions.json) 由 [构建脚本](p4-primitive-admission/p41-build-table.py) 可复现，[渲染/检查脚本](p4-primitive-admission/p41-render-check.py) 从 JSON 生成可读表，检查每行证据/MISSING、manifest、两处 state_certification 一致及受保护字段不变。

## E2 三条判据与剩余问题

1. 无沉默缺行：满足，20 行均有证据或明确 MISSING。
2. 每种异常阶段观察：不满足，任意推进 __next__ 用户异常没有观察，对应第 3 项；第 16–18 行。构造、首次推进与耗尽均有固定边界观察，不能泛化为域内异常全覆盖。
3. 每个共享断言不重放观察：T-07/08 在协议层满足，S-03–06 补充实际内置派生迭代器的观察；严格精确容器域内共享证据仍 UNKNOWN。容器本身无预推进 next 状态，不能将派生迭代器冒充容器。

因此 E2 partial。第 19–20 行的重入/并发/修改仍为 MISSING 第 4 项。E1 complete 不等于 E2 complete，更不等于 E3。E3 NOT_RUN，方法需求是声明的有限域上的穷尽验证，明确观测等价关系、状态及异常时点和独立核对；在 E1+E2 完成后另行提案，此轮不发明方法。

第二阶段须消费实际证据边界，先处理适用域与别名共享的差异；不能凭 manifest/pins 变更放行，不能把 error-unknown 当吸收态，不能把边界探针当精确输入域的全称证明。DECOMPOSE 不变；P1 Iterator 与 P2/P3 引用依赖不由本卷批准。

## 八项 MISSING 与 C0

[逐项处置](p4-primitive-admission/01-chain-missing-disposition.md)：已补 1 项（2），仍缺 5 项（1、3、4、6、7），域外 2 项（5、8）。第 3 项的 __iter__ RuntimeError 部分已补，但整项仍缺；不把部分补齐算作整项完成。历史 [边界清单](p4-primitive-admission/EVIDENCE_BOUNDARIES.md) 未改。

适用域限 CPython 3.12.3、有限精确 list/tuple/str 嵌套、单位置实参；生成器内层另审，所有域外行为 UNKNOWN。O-P06 使用 repeat/range、O-P10 为生成器外层，不能按提示词笼统描述为域内。O-P05 是坏内层，构造坏外层应引用 T-09。O-P08/O-P09 的 flatten 形状及文档来源与原报告吻合，不冒称直接 doctest。已核对 [上游测试新摘录](p4-primitive-admission/p41-upstream-test-excerpts.json) 和本地 CPython itertools 文档 222–227。

C0 原名“五要素”实际列六个检查点，已全部填写：规格追溯（P4/P4.1 条款）、语义依据、独立重跑与环境日志、适用域、源码/环境/Profile/域/批准变化的失效分析、正确性标准保持。模板原称 16 项但实际项目符号 19 项，全部覆盖，不因数字差异删字段。

coverage()、聚合检查与 EVIDENCE.INDEPENDENT 均不变；行为验证与最终任务准入分开。未改 behavior_proto、data_factory、既有测试、catalog/provider/pins 或判定路径。其他五条候选未改；chain 只在 admission_volumes[0] 增加 state_certification。

## 验证结果

可复现命令（仓库根目录，所有脚本无付费 API）：

```bash
.venv-df/bin/python -m unittest discover -s tests
.venv-df/bin/python -O -m unittest discover -s tests
.venv-df/bin/python -m unittest tests.test_p4_primitive_admission -v
.venv-df/bin/python -O -m unittest tests.test_p4_primitive_admission -v
.venv-df/bin/python -m unittest tests.test_d1_and_teacher_trials tests.test_d2_pilot -v
.venv-df/bin/python reports/data_factory/semantic-kernel-v03/audit_frozen.py
.venv-df/bin/python reports/data_factory/p4-primitive-admission/p41-render-check.py
.venv-df/bin/python -O reports/data_factory/p4-primitive-admission/p41-render-check.py
```

<!-- p41-validation:start -->

| 验证 | 实测结果与日志 |
|---|---|
| 起始基线 | discovery 415 项，main de3133f；[基线环境记录](p4-primitive-admission/p41-starting-baseline.json)。 |
| 全量常规 | 415 项，414 通过 + 1 跳过 DF_T21，956.979 秒，进程退出 0；[日志](p4-primitive-admission/p41-baseline.log)。该轮启动于编辑前，未改任何产品代码/既有测试，亦作为本轮常规回归。 |
| 全量 -O | 415 项，414 通过 + 1 跳过 DF_T21，966.243 秒，进程退出 0；[日志](p4-primitive-admission/p41-regression-opt.log)。 |
| P4 相关测试 | 常规与 -O 各 12 项通过，含指定 chain 用例及 RuntimeError 时点/身份；[常规](p4-primitive-admission/p41-targeted.log)、[优化](p4-primitive-admission/p41-targeted-opt.log)。 |
| E1 原 Oracle | 双模均 positive=10 negative=5 failures=0，stdout 逐字一致；[常规](p4-primitive-admission/p41-chain-oracle.log)、[优化](p4-primitive-admission/p41-chain-oracle-opt.log)。 |
| E1 原轨迹 | 双模均 trace=10 failures=0，stdout 逐字一致；[常规](p4-primitive-admission/p41-chain-trace.log)、[优化](p4-primitive-admission/p41-chain-trace-opt.log)。 |
| 新共享 Oracle | 双模均 sharing=6 failures=0，stdout 逐字一致；S-01/02 域内身份、S-03–06 域外派生迭代器边界观察；[常规](p4-primitive-admission/p41-sharing.log)、[优化](p4-primitive-admission/p41-sharing-opt.log)。 |
| D1/D2 | D1 10/10、D2 6/6，合计 16 项通过；[日志](p4-primitive-admission/p41-d1-d2.log)。 |
| 冻结审计 | violations=[]；coverage / gate_status / gates AST 不变；[新日志](p4-primitive-admission/p41-audit.log)。 |
| JSON/Markdown 核对 | 20 行、manifest 全摘要、两处 state_certification、保护字段及其他候选不变，常规与 -O 均通过；[核对日志](p4-primitive-admission/p41-check.log)。 |

<!-- p41-validation:end -->

提交前 diff --check 仅报告两份原始 Oracle stdout 的 `got=StopIteration: ` 行尾空格；按“输出逐字一致”要求保留原始日志，不修剪证据。文档、JSON 与脚本没有空白错误。

审计脚本按原行为重生成 [冻结审计报告](semantic-kernel-v03/frozen-audit.json)，这是报告重生成，不是冻结基线改动；结果与起始版本一致时不纳入本次提交。未覆盖历史日志或试点结果。

chain 仍为 `admitted=false`，G3/G4 待用户之后单独决定。
