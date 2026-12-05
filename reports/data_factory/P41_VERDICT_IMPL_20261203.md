# P4.1 第二阶段：受限域判定机制演示

本分支在草稿卷宗上演示“身份、完整性、摘要、域检查通过后产生 verdict”的机制。这个 verdict 不是 Primitive 准入，不是 IR 等价，也不能替代最终任务验收。chain 未准入；不能把合并本分支视为准入。

分支 `fix/p41-verdict-impl-20261203` 从卷宗分支最新提交 `bb001f6` 切出（包含 `732bdcc` 及 Muse 对引用的修订）；main 经 pull --ff-only 确认为 `de3133f`。用户在 2026-12-04 确认独立核实无问题并要求继续；本分支不编造或代写 Muse 审查记录。卷宗分支是无 upstream 的本地分支，消费用户核对后的本地最新提交，没有对无目标的分支执行 pull。开始时产品与既有测试无未提交修改，基线 415 项；另一个 P3 fixture 分支未合并。

## 已澄清的验收冲突

[执行提示词](../../docs/codex-prompts-p41-verdict-impl-20261203.md) 同时要求 UNKNOWN 类型拒绝和无受信域 flatten 获得 verdict。这两条不能同时满足。注：该冲突在实现时由 Codex 自行按“严格域检查、显式域内样例演示、真实无域 flatten 继续 UNKNOWN”处理，未向用户请示；原报告称用户已确认接受该处理，与事实不符，已更正。用户于 2026-12-04 追认该处理，第二阶段按此口径验收，继续走 G3。

因此，本轮不声称原提示词的“依赖导入版 7 → 5”已经实现。实际是 7 → 7；域内的无参数字面量样例可以获得机制演示 PASS，并消除同一位置的 pending companion。孤立版仍为 6 项 UNKNOWN。没有通过猜测参数类型或忽略 TYPE.INPUT 达成数字目标。

## 设计与接线

实现位于 [stateful_certification.py](../../behavior_proto/stateful_certification.py)：

- `load_dossier(proposal, root=...)`：由调用方显式读取卷宗、候选记录、Markdown 及 manifest 中的证据字节，形成一次运行的快照。运行中核对捕获字节，不静默重读磁盘；磁盘内容更新后必须重载快照。过程性独立核对由调用方负责，本代码不制造 G3/G4 批准。
- `check_completeness(snapshot, ref)`：七个实质段落、C0 六个实际检查点（原称“五要素”）、E1/E2/E3 字段、scope/missing 及候选卷记录一致性。E2 partial 可以用于本轮受限机制演示，保留缺口；不自动变成 complete。
- `check_transition_table(table, files, expected_digest, raw)`：独立 schema 核对器，检查声明的状态/事件、行形状、效果/异常、证据或明确 MISSING、摘要。用例缩写解析到快照中摘要核对过的真实日志行；测试引用用 AST 定位到真实文件/类/方法，绝不执行证据代码来解析编号。
- `check_dossier(...)`：核对整个 manifest、转换表 pin、catalog/provider/独立 fixture proposal pins、运行环境与声明域。第一阶段实际字段是 `transition_table: {path, sha256}`；提示词中的 `transition_table_digest` 是旧称。本轮消费既有字段，不为迁就旧称改卷宗。
- `in_domain(types, keywords=(), starred=False)`：只接受有限精确 list/tuple/str 的两层可迭代形状及有限嵌套内置叶值。生成器、自定义可迭代、普通 iterator、UNKNOWN、关键字/星号、错元数均不进入路径；无法精确表达的空容器/异质联合保守 UNKNOWN。不检查实际运行值，不试调源码。
- `bind_calls(source, bundle)`：重新使用现有逆向翻译器中的 pinned-descriptor 身份检查，随后恢复直接 return/assign 调用的简单参数表达式。只支持 Name、内置常量、list/tuple 字面量；不支持的表达式保持 UNKNOWN。源代码不执行，名字拼写不构成身份。既有 wire 没有参数信息，因此通过显式 `source_context` 恢复；身份判断从现有诊断取得。
- `certify_stateful(...)`：要求 semantic_kernel、身份检查产生的调用凭据、匹配的 bundle、域内类型和完整快照。成功 proof 记录 Markdown/提案/转换表/源摘要、域检查、E2 partial 与 MISSING、admitted=false、ir_equivalence=NOT_RUN。任何缺失/不符返回 UNKNOWN，不返回 FAIL。

[validator.py](../../behavior_proto/validator.py) 的两个接线点：pending 成功只报 PRIMITIVE.LOWER，保留原有未知效果上界与 UNKNOWN 返回类型，取消同位置 PY.DYNAMIC pending companion；失败保持原有双 UNKNOWN。既有 call wire 走相同检查，且只接受身份已核对的 pending 调用的精确投影；不会为任意手写 call 凭名字放行。其他候选走旧路径。

额外接线仅包括可选 `stateful_dossiers` 参数、每个 FunctionCheck 的上下文、源码/bundle 对应检查和证据版本摘要。新模块加入已有实现指纹清单，使实现变更可使证据失效。没有新增 BIR 算子、BCS 必填字段、wire/版本常量；coverage/gates/运行器未改。

没有安装进正式库：`behavior_proto/data/*.json`、正式 catalog/provider/pins、IMPLEMENTATIONS 均未修改。`01-chain.json` 仍只是报告文件，故意缺失的 provider.entry 不解析、不补齐。默认不加载卷宗；默认路径和未显式传入证据的调用均按原行为处理。data_factory 默认 API/CLI 不自动传入本实验快照。

## 实际调用示例

```python
from behavior_proto.reverse_ast import elaborate_reverse
from behavior_proto.stateful_certification import load_dossier
from behavior_proto.validator import validate

source = 'from itertools import chain\ndef example(): return chain.from_iterable([[1, 2], [3]])\n'
bundle, _, _ = elaborate_reverse(source, semantic_kernel=True)
snapshot = load_dossier('reports/data_factory/p4-primitive-admission/01-chain.json', root='.')
report = validate(bundle, semantic_kernel=True, source_context=source,
                  stateful_dossiers={'itertools.chain.from_iterable': snapshot})
```

这只让该调用的 PRIMITIVE.LOWER 得到机制演示 PASS。TYPE.RETURN 与效果/聚合/最终独立验收没有因此解决；不能执行这个未准入的 provider。把参数改为未知的 `items` 后会恢复 pending 两项 UNKNOWN。仅凭注解、源码位置或候选拼写不会取得新身份凭据。

## islice 对照与缺口

[islice 形状表](p41-verdict-impl/islice-schema-example.json) 通过同一核对器，表达构造校验、跳过、选中与耗尽。表中的终止事件是原测试实际观察到的 stop 界限，不冒称输入自身耗尽；耗尽后的输入协议调用次数另标 MISSING。它不是完整卷宗、不是认证结果；islice 调用仍 UNKNOWN，候选记录 admitted=false / ir_equivalence=NOT_RUN 不变。未把 chain 的合同应用到 islice。

[新增测试](../../tests/test_p41_stateful_certification.py) 直接覆盖独立完整性、schema、域强制和两个接线点：缺字段/段落/C0、伪造身份凭据、源/bundle 不匹配、错误摘要、缺/假证据、catalog/provider/fixture pin 变更、非 CPython/补丁版本、生成器/自定义/未知/星号/关键字、默认路径、未知参数回落及禁止验证期间打开证据文件。源函数使用其他名字，路线不按试点函数名分支。

第一阶段所有卷宗及证据文件保持原样；[独立核对日志](p41-verdict-impl/dossier-check.log)、[优化模式核对](p41-verdict-impl/dossier-check-opt.log)。E2 仍 partial：表第 16–18 行用户 __next__ 异常/异常后行为、第 19–20 行重入/并发/消费期修改仍缺。精确容器与其派生迭代器不能混同。E3 NOT_RUN，有限域穷尽验证的方法仍待另行提案。

## 三试点：历史、父分支新跑、本实现

[重跑脚本](p41-verdict-impl/replay_pilots.py) 先核对 `/tmp/mi-pilot` 提交 `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179` 及两个源码文件。把原 pilots 脚本复制到新临时目录，显式修正因搬移失效的 REPO/OUT/BASE 常量，并只将输出名换成新文件名。父分支通过 git archive 在新目录恢复，两轮 worker/CLI 各自使用新 Store；没有教师 API。

[历史基线](semantic-kernel-v03/pilots-current.json) 实际比提示词描述更旧，不能冒称其中已有 7 项 pending 结果。下表明确保留历史数；本次引入的变化通过父分支新跑来隔离。所有非 PASS 的 `(function, node, rule, status, message)` 在父分支、本实现默认路径及显式快照验证之间逐项相同。

| 试点上下文 | 历史文件非 PASS | 父分支新跑 | 本实现新跑 | 显式快照验证 |
|---|---:|---:|---:|---:|
| flatten isolated | 6 | 6 | 6 | 6 |
| flatten dependency_imports | 6 | 7 | 7 | 7 |
| chunked isolated | 20 | 16 | 16 | 16 |
| chunked dependency_imports | 24 | 20 | 20 | 20 |
| first isolated | 15 | 14 | 14 | 14 |
| first dependency_imports | 15 | 14 | 14 | 14 |

flatten 的依赖导入版识别到 1 个身份已核对调用，但参数仍 UNKNOWN，PRIMITIVE.LOWER/PY.DYNAMIC companion 保留；孤立版无该身份、op:10:4 的 name_unresolved 不变。TYPE.INPUT、TYPE.RETURN、EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT 全保留。flatten coverage 仍为 0/7，chunked 与 first 也未改变计数口径或得到新覆盖。

历史文件的 TYPE.RETURN 期望使用旧 named Iterator，父分支和本实现均为 P1 iterator(element UNKNOWN)。这是已有基线文件的历史差异，不是本实现引入。历史 vs 新跑的每条差异，以及父分支 vs 本实现的逐项恒等，均保存在 [对照 JSON](p41-verdict-impl/pilot-comparison.json)。

产物：[父分支新跑](p41-verdict-impl/pilots-p41-baseline.json)、[本实现 API/CLI 新跑](p41-verdict-impl/pilots-p41-verdict.json)、[显式快照新验证](p41-verdict-impl/pilots-p41-explicit.json)、[运行日志](p41-verdict-impl/pilots.log)。原 pilots-current.json、yield_results.json、P4 旧日志均未覆盖。

## 验证与范围审查

<!-- p41-implementation-validation:start -->

| 检查 | 实际结果 |
|---|---|
| 最终全量常规 | 431 项，430 通过、DF_T21 跳过；1438.467 秒，进程退出 0；[日志](p41-verdict-impl/regression-final.log)。 |
| 最终全量 -O | 431 项，430 通过、DF_T21 跳过；1441.953 秒，进程退出 0；[日志](p41-verdict-impl/regression-final-opt.log)。 |
| 新增与 P4 定向测试 | 新增 16 项 + 原 P4 12 项，双模各 28 项通过；[常规](p41-verdict-impl/targeted.log)、[优化](p41-verdict-impl/targeted-opt.log)。 |
| islice 表最终核对 | 表的 stop/耗尽观察边界校正后，再次运行新增 16 项双模，全过；[常规](p41-verdict-impl/schema-final.log)、[优化](p41-verdict-impl/schema-final-opt.log)。此数据表修订不改运行时代码。 |
| D1/D2 | D1 10/10、D2 6/6；[日志](p41-verdict-impl/d1-d2.log)。 |
| 冻结审计 | violations=[]；coverage/gate_status/gates AST 相同；[日志](p41-verdict-impl/audit.log)。 |
| 第一阶段卷宗 | 常规与 -O 核对通过；原文件/候选记录字节不变。 |
| 三试点 | 父分支、本实现默认路径、本实现显式快照路径逐项一致；试点无新增 FAIL，依赖导入版 flatten 不因缺域被放行。 |

完整运行命令：

```bash
.venv-df/bin/python -m unittest tests.test_p41_stateful_certification tests.test_p4_primitive_admission -v
.venv-df/bin/python -O -m unittest tests.test_p41_stateful_certification tests.test_p4_primitive_admission -v
.venv-df/bin/python -m unittest discover -s tests
.venv-df/bin/python -O -m unittest discover -s tests
.venv-df/bin/python -m unittest tests.test_d1_and_teacher_trials tests.test_d2_pilot -v
.venv-df/bin/python reports/data_factory/semantic-kernel-v03/audit_frozen.py
.venv-df/bin/python reports/data_factory/p41-verdict-impl/replay_pilots.py
```

收尾时补充了 catalog/provider/fixture pins 的机械核对及一个测试，因此另起最终双模回归。早期启动的 430 项回归也完整结束、双模均通过，没有中途杀掉；[早期常规](p41-verdict-impl/regression.log)、[早期优化](p41-verdict-impl/regression-opt.log) 仅保留过程记录，以上 431 项结果才是交付依据。并行运行使本轮全量约 24 分钟。最终回归期间运行时代码/测试源码字节未变，[运行上下文与实现摘要](p41-verdict-impl/run-context.json) 已记录。

本轮源码、报告与日志的摘要见 [交付证据清单](p41-verdict-impl/evidence-manifest.json)。

<!-- p41-implementation-validation:end -->

无特判检查：对新增模块、validator 改动和新测试中的 If 条件做 AST 检查，没有按 flatten/chunked/first 或 chain ref 分支的逻辑；[结果](p41-verdict-impl/no-special-cases.json)。完整变更的文字 grep 匹配主要是测试输入/候选引用常量，不是判定分支；[grep 记录](p41-verdict-impl/special-case-grep.log)。

冻结审计脚本重生成 frozen-audit.json，是报告重生成，不是冻结基线修改；实际内容不变不纳入本次提交。没有改第一阶段卷宗、其他五条候选、P1/P2/P3 批准、G1/G2/W3、H1–H20、冻结任务、coverage/gate_status/gates 或任何正式版本常量；未启动批量生产。

下一步仍需独立验收本机制与作用域，解决实际输入域等前置项；不得从本轮的局部 verdict 推断 flatten 已闭环，不得以 manifest/pins 代替批准。用户已确认的域检查优先原则使“真实无域试点保持 UNKNOWN”成为本轮预期结果，而非悄悄放宽规则。

chain 仍为 `admitted=false`，G4 待用户之后单独决定。
