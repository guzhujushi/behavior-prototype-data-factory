# P1 类型系统实现与验收记录（2026-12-02）

分支 `fix/p1-type-system-20261202`，基线 `69be281`。状态 **PARTIAL / 未达到 flatten 闭环验收**。没有合并 main，没有准入 Primitive，没有正式生产或导出。

## 交付与边界

- P1.0：严格 wire 校验、可信标注解析、函数局部类型变量显式替换接口；见 [规格与迁移草稿](P1_SPEC_V086_DRAFT.md)。未实现源 TypeVar 声明和自动调用绑定，不伪称泛型推断完整。
- P1.1：三值相容、元素协变、send 逆变、同形 join、规范 Union；既有 named 的 UNKNOWN 分类和覆盖门控保持原样。
- P1.2：foreach 元素传播与效果保留、已有 reverse element 接入 wire、next 类型关联。能力不证明自定义迭代实现或状态，协议效果继续 UNKNOWN。
- P1.3：Generator 的 yield/send/return 类型，与 body_return_type 分离。恢复/close/throw/终值调用贯通未建模。
- P1.4：有限 Union 展平、去重、排序、Optional 复用；未知成员不被包装为全知集合。next 默认值产生 T/D 关联，不构成 next Primitive 准入。
- [实现记录](P1_IMPLEMENTATION_20261202.md) 与规格分开；冻结版本号不动。未改 Runtime、Primitive 或输入域授权协议。

## 三试点：全新 Store，与同源基线逐条对照

[pilot-comparison.json](p1-type-system/pilot-comparison.json) 保存六种输入上下文的每条非 PASS（包括节点、规则、分类与消息）。重放脚本每次创建临时新 Store，不复用旧数据；CLI/API 同 bundle 检查通过。

| 试点 | 原始 coverage | P1 coverage | P1 责任项结果与原因 |
|---|---|---|---|
| flatten | 0/7 | 0/7 | isolated TYPE.RETURN 双 UNKNOWN 不变：没有可信 chain 解析；补依赖导入后期望由 named Iterator 改为 iterator(element UNKNOWN)，实际 unsupported 仍 UNKNOWN；没有输入元素事实 |
| chunked | 0/56 | 0/56 | 两条 TYPE.RETURN 保持 UNKNOWN：iter callable/sentinel、partial/take/闭包状态及契约未批准；已有 Iterator 类别转为含 element 的 wire，但无据补不出元素 |
| first | 0/16 | 0/16 | 两条 TYPE.RETURN 和 op:18:4 foreach 仍 UNKNOWN：未供受信输入域，元素无静态事实；未知参数不自动视为 exact-int |

独立通用测试对 `f(items): return chain.from_iterable(items)` 显式供应 nested-list[int] 分析事实后，spec.returns 为 Iterator[int]。独立 CPython 轨迹覆盖空输入、嵌套空列表、顺序及重复耗尽。该测试不构成 Validator 的调用效果证据；未准入表达式仍 unsupported，因此不能声称端到端 TYPE.RETURN 已 PASS。

flatten 剩余逐项阻塞：

1. TYPE.INPUT：P2 的受信参数供给与状态模型；本分支不扩张 exact-builtin-task-domain。
2. chain 调用：P4 单独准入、签名/延迟读取/异常/借用输入与环境契约。
3. P1 可信事实接口：未准入调用的正常返回事实尚不能进入 Validator 的表达式类型，不能以 translator 自证替代独立契约。保留 UNKNOWN。
4. 聚合项：依赖项非 PASS，coverage 全有或全无门控保持；不改用 syntax_coverage。
5. 终审证据：尚无完整已验证 lowering 的独立 Oracle，不能把 CPython 参考轨迹冒充本函数闭环验收。

## 361 函数扫描

只运行输出路径已改写的独立副本 [yield_scan_p1.py](p1-type-system/yield_scan_p1.py)，新 Store。原 [yield_results.json](reverse-pilot/yield_results.json) 为只读对照，未执行原脚本，未覆盖。

新结果 [yield_results_p1.json](p1-type-system/yield_results_p1.json)：361 函数，fully_lowerable 2（0.6%），359 rejected，0 error；more-itertools 0/184、boltons 2/177。历史基线同为 2/361；sliced 从历史 149 变为 360，这包含 69be281 之前的 translator 工程变化，不能归功于 P1。fully_lowerable 是结构可翻译指标，不是全 coverage 或正式验收。

## 检查与已知限制

定向测试 14 项，常规与 -O 均通过，涵盖独立正反例及不错误消除共享/耗尽义务的静态轨迹。耗尽/共享推进的完整 BCS 执行证明仍 UNKNOWN。

全量、D1/D2、冻结审计的最终结果见本节后续记录和 [检查日志](p1-type-system/)。所有剩余 UNKNOWN 均保留，规格字段仍需逐项审批；本分支不替 P2、P3、P4 作决定。

### 最终检查结果（Python 3.12.3）

| 检查 | 结果 | 证据 |
|---|---|---|
| 全量常规 | 364 项，363 通过，既有 DF_T21 parquet 跳过 1；873.571 秒 | [日志](p1-type-system/tests-final.log) |
| 全量 -O | 364 项，363 通过，同一跳过 1；882.111 秒 | [日志](p1-type-system/tests-final-opt.log) |
| 新增 P1 | 14/14，常规及 -O | [常规](p1-type-system/targeted.log)、[-O](p1-type-system/targeted-opt.log) |
| 语义翻译回归 | 24/24，常规及 -O，含冻结独立 Oracle | [常规](p1-type-system/reverse-final.log)、[-O](p1-type-system/reverse-final-opt.log) |
| D2 | 6/6 | [日志](p1-type-system/d2.log) |
| D1 与教师试验 | 10/10 | [日志](p1-type-system/d1.log) |
| 冻结审计 | PASS，0 违规，coverage/gate_status/gates AST 均一致 | [日志](p1-type-system/audit-final.log) |
| 361 重扫 | 2 fully_lowerable、359 rejected、0 error；最终新 Store 耗时 199.2 秒 | [日志](p1-type-system/yield-scan-final.log) |

原有两项测试文件仅迁移 Iterator wire 断言，并增加 Generator capability_type 断言；不修改冻结独立执行 worker。诊断 type 保留旧类别接口，capability_type 与 inferred.type 保存新类型。

结论：工程回归通过，P1 类型基础与保守传播可审查；原型仍为 PARTIAL，不能声称完整泛型调用、全部 P1 最小验收或 flatten 闭环通过。具体规格与剩余接口另审。
