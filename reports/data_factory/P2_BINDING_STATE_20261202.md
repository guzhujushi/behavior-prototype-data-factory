# P2 参数绑定与对象状态实现记录（2026-12-02）

分支 `fix/p2-binding-state-20261202`，从 `69be281` 切出。P1 分支与其提交保留，未合并到本分支。状态：**P2.0–P2.3 受限模型已实现，三试点及整体闭环仍 PARTIAL**。没有合并 main、准入 Primitive 或启动正式训练导出。

## P2.0–P2.3 实现

| 阶段 | 实现与证据 | 未宣称支持的范围 |
|---|---|---|
| P2.0 | 实际对象记录、定义实例、调用 activation、共享 Cell、生命周期及外部 evidence；复用 Value/alias/join/resolve_symbols。真实引用有所属 Heap 和实际保存对象，不能仅凭字符串认定共享 | 任意 Python GC/finalizer、未知输入对象的身份、其他 Heap 的引用 |
| P2.1 | BCS signature 的模式、required、默认引用、定义 scope/environment；shape 严格校验；实际调用绑定及同步词法调用的参数映射；保留 /、*、variadics 的 AST | 动态 *args/**kwargs 展开、未确定目标的 callable、超过 4 层的抽象调用；pack exact 域 |
| P2.2 | 受限字面默认描述、外部授权定义阶段构造、每个定义实例保存一次默认对象、跨调用共享；未知 Name/调用保留环境义务；默认类型独立检查 | 将 default 当参数类型证据；执行任意源码/default；未知 sentinel 当普通 None |
| P2.3 | define_function 原位置定义、closure 父子/free/nonlocal 字段、实际共享 cell、原位置嵌套 AST、同步调用上下文及 nonlocal 状态/异常传播；切片保留所有词法后代 | 异步闭包、任意递归、生成器恢复/close/throw、捕获迭代器的完整推进语义、逃逸 callable 的完整类型与运行验收 |

[规格修订与版本迁移草稿](P2_SPEC_V086_DRAFT.md) 与 [实现记录](P2_IMPLEMENTATION_20261202.md) 分开。正式版本常量未更改，字段仍须按修订草稿单独审批。

最小验收的独立测试：省略调用与显式 None 不同；多次调用不增加默认对象分配次数；默认列表跨调用共享；重新定义产生独立可变默认；错误 posonly/kwonly/重复绑定拒绝；同外层 activation 的兄弟闭包共享实际 cell、不同 activation 隔离；外层返回后继续共享、释放证据窗口后拒绝访问；未知环境不获 PASS；静态分析禁用 eval/default materialize。固定 fixture 的受验证 native lowering 验证两次 nonlocal 调用及重复外层调用的隔离。

补充反例：位置专用参数的同名关键字合法进入 **kwargs；元素标注不能冒充 tuple/dict 参数包类型；None 默认与 int 声明冲突拒绝；嵌套函数相同分配源码位置不能变成跨调用 MUST_ALIAS。没有通过放宽门禁实现这些测试。

## 三试点对照（全新 Store）

重放脚本每次创建新的临时 Store，API/CLI 同 bundle 检查通过。[逐条非 PASS 对照](p2-binding-state/pilot-comparison.json) 保留六种上下文的完整基线和新记录；[完整重放](semantic-kernel-v03/pilots-p2-current.json) 保留 bundle、报告与 CLI 记录。

| 试点/上下文 | 基线非 PASS | P2 非 PASS | coverage |
|---|---:|---:|---|
| flatten / isolated | 6 | 6 | 0/7 → 0/7 |
| flatten / dependency imports | 6 | 6 | 0/7 → 0/7 |
| chunked / isolated | 20 | 18 | 0/56 → 0/56 |
| chunked / dependency imports | 24 | 22 | 0/56 → 0/56 |
| first / isolated | 15 | 14 | 0/16 → 0/16 |
| first / dependency imports | 15 | 14 | 0/16 → 0/16 |

新增检查和嵌套上下文会改变非 PASS 条数，不能把净减少条数当作功能验收通过；coverage 的原公式不变。

### P2 责任项逐条结果

- chunked signature-obligation：删除占位，strict=False 写入真实默认对象描述与 signature；参数模式及字面描述检查 PASS，输入域仍未确立。
- chunked op:28:8：原 binding_protocol_gap 替换为原位置 define_function；ret 的 free 变量 n/iterator 与父符号关联，调用记录真实参数绑定。不存在只将内层函数提升到顶层的处理。ret 为 generator，其调用/恢复保持 UNKNOWN；新增 final CLOSURE.INSTANCE 也未冒充已提供运行证据。
- first signature-obligation：删除占位，default 明确指向 `_marker` 的未知 binding 描述；BIND.DEFAULT UNKNOWN 保留真实定义环境和身份问题。
- first context-obligation：孤立切片没有 `_marker` 定义；补依赖 imports 的切片仍含未审模块初始化，继续 UNKNOWN。P2 的通用 prelude 分析只识别未重绑定 builtin object() 的无回调分配形态，不执行它、不推测身份，也不为 first 补造模块环境。
- first op:21:8：孤立切片的 exception constructor binding 仍 UNKNOWN，因为定义环境未确立。不能为减少数量而猜定 ValueError 未被未知初始化影响。依赖导入版本对应源码行号移动，完整对照保留原记录。

### flatten 剩余阻塞与外部依赖

1. TYPE.INPUT：需要真实受信输入域、其授权和 source/bundle 绑定；signature 不是信任凭据。
2. TYPE.RETURN：本分支仍使用 `69be281` 类型语法；P1 的 Iterator 元素及可信调用返回事实接口尚未集成，P2 不另造语法。
3. chain.from_iterable 调用：P4 的单独契约/准入、惰性读取、异常、输入借用和环境证据。
4. 其他聚合项与终审：上述项非 PASS，coverage 全有或全无门控和终审独立证据要求保持。没有受验证 flatten lowering，不能声称 Oracle 闭环通过。

chunked 捕获 Iterator 的类型、生成器恢复与共享推进由 P1 提供执行语义；P2 只保证引用/定义/activation/cell 不混淆。first 的身份比较是 P3.1，P2 不新增 identity 算子，也不将 is 改写为 eq。

## 固定 361 函数扫描

原脚本无输出路径参数。已复制改写到可写临时目录 `/tmp/vscode-agent-codex-sandbox-lEsZRk`，只执行副本；[副本源码](p2-binding-state/yield_scan_p2.py) 供复现。结果写入 [yield_results_p2.json](p2-binding-state/yield_results_p2.json)，Store 与基线完全分开。基线摘要在 [baseline-sha256.json](p2-binding-state/baseline-sha256.json) 固定，并在结束时复核。

当前扫描：361 函数，fully_lowerable 从 2 到 3（0.8%），rejected 358，error 0；新增结构可翻译项为 boltons/funcutils.py 的 noop。其可变参数包尚无 exact 域，结构可翻译不代表行为 coverage 或正式训练准入。历史 sliced 从 149 到 360 包含 main 已有的 translator 改进，不归功于 P2。

## 回归与审计

定向 P2 测试 15 项，常规及 -O 通过；原有语义翻译 24 项、kernel 15 项、默认教师接口 21 项均通过。全量与最终审计结果在完成后记录于下表。没有修改冻结独立 Oracle worker，也没有修改 coverage/gate_status/gates。

### 最终检查结果（CPython 3.12.3）

| 检查 | 结果 | 证据 |
|---|---|---|
| 全量常规 | 365 项，364 通过，既有 DF_T21 parquet 跳过 1；964.337 秒 | [日志](p2-binding-state/tests-final.log) |
| 全量 -O | 365 项，364 通过，同一跳过 1；972.755 秒 | [日志](p2-binding-state/tests-final-opt.log) |
| 新增 P2 正反/状态轨迹 | 15/15，常规及 -O | [常规](p2-binding-state/targeted.log)、[-O](p2-binding-state/targeted-opt.log) |
| 原有语义翻译 | 24/24，常规及 -O，含冻结独立 Oracle | [常规](p2-binding-state/reverse-final.log)、[-O](p2-binding-state/reverse-final-opt.log) |
| 原有 kernel | 15/15，常规及 -O | [常规](p2-binding-state/kernel-final.log)、[-O](p2-binding-state/kernel-final-opt.log) |
| 默认教师接口 | 21/21 | [日志](p2-binding-state/teacher-schema.log) |
| D2 | 6/6 | [日志](p2-binding-state/d2.log) |
| D1 与教师试验 | 10/10 | [日志](p2-binding-state/d1.log) |
| 冻结审计 | PASS，0 违规，coverage/gate_status/gates AST 一致 | [日志](p2-binding-state/audit-final.log) |
| 361 重扫 | 3 fully_lowerable、358 rejected、0 error；139.0 秒 | [日志](p2-binding-state/yield-scan-verified.log) |
| 基线完整性 | PASS，前后 SHA-256 完全相同 | [记录](p2-binding-state/baseline-integrity.json) |

既有两项测试文件仅迁移旧占位断言为真实 signature/closure 字段及 UNKNOWN 边界检查，并将 guarded patch 防删除断言指向真实受保护字段。冻结独立执行 worker 未改。

结论：P2.0–P2.3 的受限对象/绑定/默认/闭包模型和同步 native lowering 可审查，工程回归通过；三试点与整体工程仍 PARTIAL。不能将这些结果解释为任意 Python 调用、生成器生命周期或 flatten 闭环已通过，也不构成具体规格字段、P1/P3/P4 的审批。
