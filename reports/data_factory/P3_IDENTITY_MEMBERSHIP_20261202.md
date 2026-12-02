# P3 Identity / Membership：实现与验收报告

状态：**PARTIAL**。本分支完成纯身份操作的保守原型、受限成员表达式逐案证明展开及 P3.3 待审材料；未达成 flatten 闭环或正式协议晋升。

基线：69be281；分支：fix/p3-identity-membership-20261202。P1/P2 分支未合入，不修改 main，不 merge/push。

## 交付边界

- [正式规格修订工作稿](P3_SPEC_V086_DRAFT.md)：v0.8.6；语言无关身份关系与 Python 协议分层；具体字段待审，冻结版本常量不变。
- [原型实现记录](P3_IMPLEMENTATION_20261202.md)：实现与 UNKNOWN 边界、证据指纹、源回放。
- [迁移方案](P3_MIGRATION_20261202.md)：旧 bundle/训练证据钉版、失效重验及兼容风险。
- [P3.3 待审材料](P3_GENERAL_MEMBERSHIP_REVIEW_20261202.md)：动态协议、identity 快捷路径、Equality 分派/效果/异常、短路及共享状态；不作准入决定。

P3.1：identity/not_identity 的两个操作数按原顺序各求值一次，生成原生 is/is not，不调用 Equality。None 单例、同一已解析 symbol、两个直接 list 构造的局部关系可验证；缺 P2 实例、绑定、生命周期证据时 P3.IDENTITY UNKNOWN。类型为 bool 不等于关系已确定。

P3.2：仅闭合 int/str 常量 needle + 同类型常量元素的精确 list/tuple 字面量；用现有 eq/or/not 展开，每处保存输入域、效果、短路理由、span 和展开树。没有新通用 membership 算子；输入参数、回调、自定义容器、混合类型、None/bool、共享 iterator 都 UNKNOWN。范围刻意小，未覆盖全部精确标量容器。

P3.3：仅材料。特别保留 iter(callable,sentinel) 以 Equality 终止、与 P4 单独审查的边界。

默认反向翻译开关 False，identity 验证默认 UNKNOWN，默认教师 OPS/schema 不扩展。Data Factory 的实验语义路径由 P3 新加显式开启（reverse() 向 elaborate_reverse 传 semantic_kernel=True 为 P3 新增，非既有行为）。实验成员展开本身已经是合法旧 eq/or/not wire，既有验证器对该明确交付的展开按原规则验证；其源 artifact 另行钉死翻译开关。没有修改 coverage、gate_status、gates，也没有拿 syntax_coverage 当验收指标。

## 三试点：全新 Store 与同一源切片

使用 [重跑脚本](p3-identity-membership/pilots_p3.py)，包含隔离源及机械补依赖导入两组、实际 CLI/API bundle 一致性核验。逐条非 PASS 清单及原始报告见 [对照](p3-identity-membership/pilot-comparison.json) 和 [完整结果](p3-identity-membership/pilots-p3-current.json)。

|源|基线非 PASS|P3 非 PASS|行为 coverage|
|---|---:|---:|---|
|flatten isolated|6|6|0/7 → 0/7|
|flatten dependency imports|6|6|0/7 → 0/7|
|chunked isolated|20|18|0/56 → 0/56|
|chunked dependency imports|24|22|0/56 → 0/56|
|first isolated|15|15|0/16 → 0/16|
|first dependency imports|15|15|0/16 → 0/16|

指定位置的实际结果：

- chunked op:20:4：identity 显式产生 P3.IDENTITY UNKNOWN（n 对象与 None 的引用证据未建立）；原 n<0 的数值/真值域仍 UNKNOWN。不会把条件视为已通过。
- chunked op:25:8：identity UNKNOWN，理由同为 P2 精确引用来源缺失；已经保留 bool 能力，无需谎称动态 equality。
- first op:20:4：P3.IDENTITY UNKNOWN，同时 `_marker` 为未建立的全局值，保留名称/环境 UNKNOWN；不能拿 None 代替 sentinel，不能把省略当显式 None。

检查条数减少只表示诊断更精确，不表示行为覆盖增加。

flatten 剩余非 P3 阻塞逐项为 TYPE.INPUT（list_of_lists 无可信精确输入域）、TYPE.RETURN（返回 Iterator 类型仍未知，待 P1）、chain.from_iterable 的名称/契约与 P4 单独 Primitive 准入、EFFECT.BOUNDARY（共享效果边界）、FUNCTION.LOCAL 聚合和 EVIDENCE.INDEPENDENT（未摄入独立集成验收证据）。本分支未完成 flatten 非零 coverage + 独立 Oracle，不能声称闭环。

## 固定 361 函数扫描

安全复制 [yield_scan_p3.py](p3-identity-membership/yield_scan_p3.py) 到可写临时目录运行，独立新 Store，结果写入 [yield_results_p3.json](p3-identity-membership/yield_results_p3.json)，没有就地执行原扫描器。固定 184 more-itertools + 177 boltons，361 总数，2 fully_lowerable、359 rejected、0 error，sliced 360，耗时 158.7 秒。

只读历史基线为 2 fully_lowerable、sliced 149；当前 sliced 360 不全是 P3 改动，既有主线工程已经改变切片和 docstring 处理。fully_lowerable 为结构指标（切片成功且无 unsupported），不是 Validator/Oracle 通过率，更不能替代 coverage。

另从 git archive 69be281 导出只读代码，在独立 Store 用同一 361 项重扫：[基线结果](p3-identity-membership/yield_results_baseline_69be281.json)、[逐项对照](p3-identity-membership/yield-comparison-69be281.json)。69be281 同样为 2 fully_lowerable、359 rejected、0 error、sliced 360；P3 未提高完全结构收率。83 项记录的结构 unsupported 数量或 verdict/sliced 发生变化，均列在对照中，不能据此推断行为通过。两个 fully_lowerable 仍为 boltons iterutils.default_visit 和 timeutils._cardinalize_time_unit。

[基线前 SHA](p3-identity-membership/baseline-hashes-before.json) 与 [基线后 SHA](p3-identity-membership/baseline-hashes-after.json) 完全一致；包含 yield_results.json 与 pilots-current.json。

## 回归与冻结审计

|检查|最终结果|
|---|---|
|全量常规模|358 项：357 PASS + 1 既有 DF_T21 parquet skip，1023.578 秒|
|全量 -O|358 项：357 PASS + 1 同一 skip，1032.267 秒|
|P3 独立测试|8/8，常规模和 -O 均通过|
|P3 + reverse AST/semantic + kernel 定向回归|57/57，常规模和 -O 均通过|
|D2|6/6|
|D1 + teacher trials|10/10|
|teacher mechanism|10/10|
|冻结审计|0 违规，coverage/gate_status/gates AST 与冻结基线一致|

原始证据：[常规模全量](p3-identity-membership/full-tests.log)、[-O 全量](p3-identity-membership/full-tests-opt.log)、[定向](p3-identity-membership/targeted-final.log)、[-O 定向](p3-identity-membership/targeted-final-opt.log)、[D1/D2](p3-identity-membership/d1-d2.log)、[teacher](p3-identity-membership/teacher-tests.log)、[审计](p3-identity-membership/frozen-audit.log)、[实现及规格钉版](p3-identity-membership/review-pins.json)。

一次辅助回归命令误写了不存在的 tests.test_teacher_schema 模块名，产生导入错误；已改用实际存在的 teacher mechanism 测试通过，全量双模式亦已通过。该错误日志不作为成功证据。

四个最小反例均有测试：相等但不同身份的列表；带副作用 __eq__（身份操作不回调、未知 equality/membership 不获 PASS）；sentinel 与 None、f()/f(None) 的差别；共享 iterator 前进后两次查询结果不同且不能缓存。另测逐处成员证明、独立 native fixture Oracle、默认开关、identity 两参数结构约束、可达性歧义及 source/guarded patch 回放。

## P2 接口、返工风险与未完成项

只读核对 P2 fcf2fb9 的 Heap/ObjectRef/Cell；此分支没有该模块，未复制对象模型。现用 Value/alias 做严格受限的局部检查；Value locations 可能表达容器可达性，因此不足以判定两个不同 symbol/get_item 是否为同一对象。缺口包括默认对象定义实例、实际对象引用、闭包实例、生命周期、跨调用状态与可信证据入口。P2 接入后适配层可能返工，必须重新验证，不能继承现在的局部 PASS。

一般 Membership 未实现、输入参数上的受限成员展开尚未开放；正式字段和版本、默认晋升、P1/P4 决定均保留。未执行 50 任务、训练导出或付费 API；未修改密钥、保留集、冻结开发任务或 recipe。
